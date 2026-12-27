"""Local shared Familyhub storage, calendar relay and Alexa to-do adapter."""
from __future__ import annotations

import asyncio
from copy import deepcopy
import json
from datetime import date as Date
import logging
from pathlib import Path
import re
import time
from urllib.parse import urljoin, urlsplit, urlunsplit

import voluptuous as vol
from homeassistant.components import frontend as ha_frontend, panel_custom, websocket_api
from aiohttp import web
from homeassistant.components.http import HomeAssistantView
from homeassistant.core import Context, ServiceCall, SupportsResponse
from homeassistant.helpers import config_validation as cv
from homeassistant.util import dt as dt_util
from homeassistant.exceptions import HomeAssistantError
import uuid
from homeassistant.auth.permissions.const import POLICY_READ, POLICY_CONTROL
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.storage import Store
from datetime import timedelta

from . import mealplan
from .const import DOMAIN, VERSION, DEFAULT_TODO, DEFAULT_WEATHER

_LOGGER = logging.getLogger(__name__)

HOUSEHOLD = "haushaltszentrale-v1"
AVATARS = "haushaltszentrale-avatars-v1"
PEOPLE = "haushaltszentrale-klender-people-v1"
RULES = "haushaltszentrale-klender-rules-v1"
FEED = "haushaltszentrale-klender-v1"
SHOP = "familyhub-shopping-meta-v1"
SHOP_CACHE = "familyhub-shopping-cache-v1"
CATEGORIES = "familyhub-calendar-categories-v1"
SHOP_CATEGORIES = "familyhub-shop-categories-v1"
CALENDAR_MOVES = "familyhub-calendar-moves-v1"
KEYS = {CALENDAR_MOVES, SHOP_CATEGORIES, CATEGORIES, HOUSEHOLD, AVATARS, PEOPLE, RULES, FEED, SHOP, SHOP_CACHE}
MEMBERS = {f"member-{number}" for number in range(1, 6)}
EVENT = "familyhub_updated"
# Shared meal plan with the Kochbuch integration, if it is installed.
KOCHBUCH = "kochbuch"
KOCHBUCH_EVENT = "kochbuch_plan_geaendert"
KOCHBUCH_BASE = "familyhub-kochbuch-v1"


def calendar_url(value):
    """Accept HTTPS export links from Klender only, including redirects."""
    value = re.sub(r"^webcal:", "https:", value.strip(), flags=re.I)
    parts = urlsplit(value)
    if (parts.scheme != "https" or parts.username or parts.password
        or parts.port not in (None, 443)
        or not re.fullmatch(r"(?:[a-z0-9-]+\.)*klender\.(?:nl|de|co\.uk)", parts.hostname or "", re.I)):
        raise ValueError("Bitte verwende den Exportlink direkt aus Klender.")
    return urlunsplit((parts.scheme, parts.netloc, parts.path, parts.query, ""))


def validate_value(key, value):
    """Reject malformed or excessively large shared data before saving."""
    if value is None:
        return
    if not isinstance(value, dict) or len(json.dumps(value)) > 4_000_000:
        raise ValueError("Ungültige oder zu große Daten.")
    if key == CALENDAR_MOVES:
        if len(value) > 10000:
            raise ValueError("Zu viele lokale Verschiebungen.")
        for uid, move in value.items():
            if not isinstance(uid, str) or not uid.startswith("klender:") or not isinstance(move, dict):
                raise ValueError("Ungültige lokale Verschiebung.")
            for field in ("date", "originalDate"):
                Date.fromisoformat(move.get(field, ""))
    if key == HOUSEHOLD:
        entries = value.get("entries")
        if value.get("version") != 1 or not isinstance(entries, list) or len(entries) > 10000:
            raise ValueError("Ungültiger Datenbestand.")
        ids = set()
        for row in entries:
            if (not isinstance(row, dict) or row.get("type") not in
                {"task", "routine", "buy", "calendar", "meal", "mealidea", "outing"}
                or not isinstance(row.get("id"), str) or row["id"] in ids
                or not isinstance(row.get("title"), str) or not row["title"].strip()):
                raise ValueError("Ungültiger Eintrag.")
            ids.add(row["id"])
            for field in ["title", "notes", "category", "url", "time", "date", "quantity", "list"]:
                if field in row and (not isinstance(row[field], str) or len(row[field]) > 5000):
                    raise ValueError("Ungültiges Textfeld.")
            if row.get("date"):
                Date.fromisoformat(row["date"])
            if row.get("time") and not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", row["time"]):
                raise ValueError("Ungültige Uhrzeit.")
            if row.get("assignee") and row["assignee"] not in MEMBERS:
                raise ValueError("Unbekannte Person.")
            if row.get("suggestedBy") and row["suggestedBy"] not in MEMBERS:
                raise ValueError("Unbekannte Person.")
            if row.get("completedBy") and (not isinstance(row["completedBy"], str) or row["completedBy"] not in MEMBERS):
                raise ValueError("Unbekannte Person.")
            if not isinstance(row.get("completedByList", []), list) or not set(row.get("completedByList", [])).issubset(MEMBERS):
                raise ValueError("Unbekannte Person.")
            if not isinstance(row.get("attendees", []), list) or not set(row.get("attendees", [])).issubset(MEMBERS):
                raise ValueError("Unbekannte Person.")
        names = value.get("memberNames", {})
        if not isinstance(names, dict) or not set(names).issubset(MEMBERS):
            raise ValueError("Ungültige Familiennamen.")
        if any(not isinstance(name, str) or len(name) > 45 for name in names.values()):
            raise ValueError("Ungültige Familiennamen.")
    if key == AVATARS:
        if not set(value).issubset(MEMBERS):
            raise ValueError("Unbekannte Person.")
        for photo in value.values():
            if not isinstance(photo, str) or len(photo) > 100000 or not re.fullmatch(r"data:image/(?:jpeg|png|webp);base64,[a-zA-Z0-9+/=]+", photo):
                raise ValueError("Ungültiges Profilbild.")


class Hub:
    def __init__(self, hass, entry):
        self.hass = hass
        self.entry = entry
        self.store = Store(hass, 1, DOMAIN)
        self.lock = asyncio.Lock()
        self.feed_lock = asyncio.Lock()
        self.values = {HOUSEHOLD: {"version": 1, "entries": [
            {"id": f"idea-{i}", "type": kind, "title": title, "category": category, "priority": "low", "date": "", "done": False}
            for i, (kind, title, category) in enumerate([
                ("mealidea", "Ofengemüse mit Feta", "Vorschlag"),
                ("mealidea", "Wraps zum Selbstfüllen", "Vorschlag"),
                ("mealidea", "Kartoffelsuppe", "Vorschlag"),
                ("outing", "Spaziergang mit den Hunden", "Draußen"),
                ("outing", "Kletterwald", "Sport"),
                ("outing", "Spieleabend zu Hause", "Zu Hause"),
            ])
        ], "memberNames": {}}}
        self.revisions = {}
        self.feed_error = ""
        self.feed_attempt = 0
        self.meal_lock = asyncio.Lock()

    async def load(self):
        saved = await self.store.async_load()
        if saved is not None:
            self.values = saved["values"]
            self.revisions = saved["revisions"]

    async def write(self, key, value, expected=None):
        async with self.lock:
            if expected is not None and expected != self.revisions.get(key, 0):
                raise ValueError("Der Datenstand wurde auf einem anderen Gerät geändert. Bitte erneut versuchen.")
            validate_value(key, value)
            next_values = {**self.values, key: deepcopy(value)}
            next_revisions = {**self.revisions, key: self.revisions.get(key, 0) + 1}
            await self.store.async_save({"values": next_values, "revisions": next_revisions})
            self.values, self.revisions = next_values, next_revisions
            self.hass.bus.async_fire(EVENT)
            return {"value": value, "revision": self.revisions[key]}

    def kochbuch(self):
        return self.hass.services.has_service(KOCHBUCH, "plan_setzen")

    async def sync_meals(self, _event=None):
        """Bring the meals here and the plan in the Kochbuch to the same state."""
        if not self.kochbuch():
            return
        async with self.meal_lock:
            try:
                start = (dt_util.now().date() - timedelta(days=400)).isoformat()
                plan = await self.kochbuch_plan({})
                household = self.values.get(HOUSEHOLD) or {"version": 1, "entries": []}
                base = (self.values.get(KOCHBUCH_BASE) or {}).get("days")
                changes = mealplan.local_changes(household["entries"], plan, base, start)
                if changes:
                    plan = await self.kochbuch_plan(changes)
                seen = {day: mealplan.norm(row["title"]) for day, row in mealplan.meals_by_day(household["entries"]).items()}
                async with self.lock:
                    current = self.values.get(HOUSEHOLD) or {"version": 1, "entries": []}
                    entries = mealplan.apply_plan(current["entries"], plan, start, seen)
                    update = {}
                    if entries is not current["entries"]:
                        update[HOUSEHOLD] = {**current, "entries": entries}
                        validate_value(HOUSEHOLD, update[HOUSEHOLD])
                    agreed = {"days": mealplan.agreed(plan, start)}
                    if agreed != self.values.get(KOCHBUCH_BASE):
                        update[KOCHBUCH_BASE] = agreed
                    if update:
                        next_values = {**self.values, **update}
                        next_revisions = {**self.revisions, **{key: self.revisions.get(key, 0) + 1 for key in update}}
                        await self.store.async_save({"values": next_values, "revisions": next_revisions})
                        self.values, self.revisions = next_values, next_revisions
                        self.hass.bus.async_fire(EVENT)
            except Exception as error:  # Familyhub keeps working on its own; the next change tries again.
                _LOGGER.warning("Essensplan konnte nicht mit dem Kochbuch abgeglichen werden: %s", error)

    async def kochbuch_plan(self, changes):
        response = await self.hass.services.async_call(KOCHBUCH, "plan_setzen", {"eintraege": changes}, blocking=True, return_response=True)
        return response["plan"]

    async def recipes(self):
        """Recipe names for the suggestions while typing a dish."""
        if not self.kochbuch():
            return []
        response = await self.hass.services.async_call(KOCHBUCH, "uebersicht", {}, blocking=True, return_response=True)
        return sorted((row["titel"] for row in response["rezepte"]), key=str.casefold)

    async def fetch_calendar(self, value=None):
        async with self.feed_lock:
            current = self.values.get(FEED) or {}
            if value is None:
                value = current.get("url")
            if not value:
                return None
            self.feed_attempt = time.time()
            try:
                url = calendar_url(value)
                session = async_get_clientsession(self.hass)
                async with asyncio.timeout(20):
                    for _ in range(4):
                        async with session.get(url, allow_redirects=False, headers={"Accept": "text/calendar", "Cache-Control": "no-cache"}) as response:
                            if response.status in {301, 302, 303, 307, 308}:
                                location = response.headers.get("Location")
                                if not location:
                                    raise ValueError("Ungültige Weiterleitung.")
                                url = calendar_url(urljoin(url, location))
                                continue
                            response.raise_for_status()
                            raw = bytearray()
                            async for chunk in response.content.iter_chunked(65536):
                                raw.extend(chunk)
                                if len(raw) > 2_000_000:
                                    raise ValueError("Der Kalender ist größer als 2 MB.")
                            text = raw.decode("utf-8-sig")
                            if "BEGIN:VCALENDAR" not in text or "END:VCALENDAR" not in text:
                                raise ValueError("Dieser Link liefert keinen ICS-Kalender.")
                            payload = {"url": calendar_url(value), "raw": text, "updatedAt": round(time.time() * 1000)}
                            await self.write(FEED, payload)
                            self.feed_error = ""
                            return payload
                    raise ValueError("Zu viele Weiterleitungen.")
            except Exception as error:
                self.feed_error = "Klender konnte nicht aktualisiert werden. Der letzte Kalender bleibt verfügbar."
                if isinstance(error, ValueError):
                    self.feed_error = str(error)
                raise ValueError(self.feed_error) from error

    async def refresh(self, _now):
        if self.values.get(FEED):
            try:
                await self.fetch_calendar()
            except ValueError:
                pass

    def todo_entity(self):
        """Return the configured shopping list, or find one automatically."""
        entity_id = self.entry.data.get("todo_entity") or DEFAULT_TODO
        if entity_id:
            return entity_id
        candidates = sorted(self.hass.states.async_entity_ids("todo"))
        for word in ("einkauf", "shopping"):
            for candidate in candidates:
                if word in candidate:
                    return candidate
        return ""

    def weather_entity(self):
        """Return the configured weather entity, or the first one available."""
        entity_id = self.entry.data.get("weather_entity") or DEFAULT_WEATHER
        if self.hass.states.get(entity_id) is not None:
            return entity_id
        candidates = sorted(self.hass.states.async_entity_ids("weather"))
        return candidates[0] if candidates else ""

    async def weather(self, user):
        """Current conditions and a daily forecast for the overview."""
        entity_id = self.weather_entity()
        if not entity_id:
            raise ValueError("Keine Wetter-Entität gefunden.")
        if not user.permissions.check_entity(entity_id, POLICY_READ):
            raise ValueError("Für die Wetter-Entität fehlen die Berechtigungen.")
        state = self.hass.states.get(entity_id)
        forecast = []
        try:
            response = await self.hass.services.async_call(
                "weather", "get_forecasts", {"entity_id": entity_id, "type": "daily"},
                blocking=True, return_response=True, context=Context(user_id=user.id))
            forecast = (response or {}).get(entity_id, {}).get("forecast", []) or []
        except Exception:  # The current state is still useful without a forecast.
            forecast = []
        keep = ("datetime", "condition", "temperature", "templow", "precipitation_probability", "precipitation")
        return {
            "entity": entity_id,
            "condition": state.state if state else "",
            "temperature": state.attributes.get("temperature") if state else None,
            "unit": state.attributes.get("temperature_unit", "°C") if state else "°C",
            "forecast": [{k: day.get(k) for k in keep if k in day} for day in forecast[:10]],
        }

    def snapshot(self):
        return {"values": self.values, "revisions": self.revisions,
                "todo_entity": self.todo_entity(),
                "weather_entity": self.weather_entity(),
                "kochbuch": self.kochbuch(),
                "calendar_error": self.feed_error}

    async def shopping(self, operation, payload, user_id):
        entity_id = self.todo_entity()
        if not re.fullmatch(r"todo\.[a-z0-9_]+", entity_id or "") or self.hass.states.get(entity_id) is None:
            raise ValueError("Die Alexa-To-do-Entität ist nicht verfügbar. Prüfe Alexa Devices und die Familyhub-Einstellungen.")
        data = {"entity_id": entity_id}
        context = Context(user_id=user_id)
        if operation == "list":
            response = await self.hass.services.async_call("todo", "get_items", data, blocking=True,
                                                          return_response=True, context=context)
            items = (response or {}).get(entity_id, {}).get("items", [])
            cache = self.values.get(SHOP_CACHE) or {}
            if cache.get("entity") != entity_id or cache.get("items") != items:
                await self.write(SHOP_CACHE, {"entity": entity_id, "items": items, "updatedAt": round(time.time() * 1000)})
            return items
        if operation == "add":
            title = payload.get("title", "").strip()
            if not title or len(title) > 140:
                raise ValueError("Bitte einen Artikelnamen eingeben.")
            service = "add_item"
            data["item"] = title
        elif operation == "check":
            uid = payload.get("uid")
            if not isinstance(uid, str) or not uid:
                raise ValueError("Ungültiger Artikel.")
            service = "update_item"
            data.update(item=uid, status="completed" if payload.get("done") else "needs_action")
        else:
            raise ValueError("Unbekannte Listenaktion.")
        await self.hass.services.async_call("todo", service, data, blocking=True, context=context)
        self.hass.bus.async_fire(EVENT)
        return True


async def async_setup(hass, config):
    websocket_api.async_register_command(hass, ws_hub)
    return True


ASSETS = Path(__file__).parent / "frontend"


def _asset_path(build, filename):
    """Find an asset; fall back to the newest build folder.

    After a Marketplace update the old build folder is gone while Home Assistant
    still runs the previous version until it restarts. Serving the files from
    the current folder keeps the panel working in that window.
    """
    if not re.fullmatch(r"build-[0-9]+(?:\.[0-9]+)*", build):
        return None
    folder = ASSETS / build
    if not folder.is_dir():
        builds = [p for p in ASSETS.glob("build-*") if p.is_dir()]
        if not builds:
            return None
        folder = max(builds, key=lambda p: [int(x) for x in p.name[6:].split(".") if x.isdigit()])
    path = (folder / filename).resolve()
    if folder.resolve() not in path.parents or not path.is_file():
        return None
    return path


class FamilyhubAssetsView(HomeAssistantView):
    """Static Familyhub frontend files (no secrets, like the former static path)."""

    url = "/familyhub-assets/{build}/{filename:.+}"
    name = "familyhub:assets"
    requires_auth = False

    async def get(self, request, build, filename):
        path = await request.app["hass"].async_add_executor_job(_asset_path, build, filename)
        if path is None:
            raise web.HTTPNotFound()
        return web.FileResponse(path, headers={"Cache-Control": "no-cache"})


async def async_setup_entry(hass, entry):
    hub = Hub(hass, entry)
    await hub.load()
    hass.data[DOMAIN] = hub
    if not hass.services.has_service(DOMAIN, "add_task"):
        async def handle_add_task(call):
            return await async_add_task(hass, call)
        hass.services.async_register(DOMAIN, "add_task", handle_add_task, schema=ADD_TASK_SCHEMA,
                                     supports_response=SupportsResponse.OPTIONAL)
    if not hass.services.has_service(DOMAIN, "complete_task"):
        async def handle_complete_task(call):
            return await async_complete_task(hass, call)
        hass.services.async_register(DOMAIN, "complete_task", handle_complete_task, schema=COMPLETE_TASK_SCHEMA,
                                     supports_response=SupportsResponse.OPTIONAL)
    if not hass.data.get("familyhub_static_registered"):
        hass.http.register_view(FamilyhubAssetsView())
        hass.data["familyhub_static_registered"] = True
    await panel_custom.async_register_panel(
        hass, frontend_url_path="familyhub", webcomponent_name="familyhub-panel",
        sidebar_title="Familyhub", sidebar_icon="mdi:home-heart",
        module_url=f"/familyhub-assets/build-{VERSION}/panel.js",
        embed_iframe=False, require_admin=False,
    )
    entry.async_on_unload(async_track_time_interval(hass, hub.refresh, timedelta(minutes=15)))
    # The Kochbuch reports every change of its plan, and once when it is ready.
    entry.async_on_unload(hass.bus.async_listen(KOCHBUCH_EVENT, hub.sync_meals))
    await hub.sync_meals()
    return True


PRIORITIES = {"none", "high", "normal", "low"}
ADD_TASK_SCHEMA = vol.Schema({
    vol.Required("title"): vol.All(cv.string, vol.Length(min=1, max=200)),
    vol.Optional("notes", default=""): vol.All(cv.string, vol.Length(max=2000)),
    vol.Optional("category", default="Haushalt"): vol.All(cv.string, vol.Length(max=60)),
    vol.Optional("priority", default="normal"): vol.In(PRIORITIES),
    vol.Optional("assignees", default=[]): vol.All(cv.ensure_list, [cv.string]),
    vol.Optional("skip_if_open", default=True): cv.boolean,
})


async def async_add_task(hass, call: ServiceCall):
    """Add a task from an automation, e.g. when the washing machine is done."""
    hub = hass.data.get(DOMAIN)
    if hub is None:
        raise HomeAssistantError("Familyhub ist nicht geladen.")
    data = call.data
    title = data["title"].strip()
    household = deepcopy(hub.values.get(HOUSEHOLD) or {"version": 1, "entries": []})
    entries = household.setdefault("entries", [])
    # People may be given as member-1 … member-5 or by the name shown in Familyhub.
    names = {str(name).strip().casefold(): member for member, name in (household.get("memberNames") or {}).items() if name}
    attendees = []
    for person in data["assignees"]:
        member = person if person in MEMBERS else names.get(person.strip().casefold())
        if not member:
            raise HomeAssistantError(f"Unbekannte Person: {person}")
        if member not in attendees:
            attendees.append(member)
    if data["skip_if_open"]:
        for row in entries:
            if row.get("type") == "task" and not row.get("done") and row.get("title", "").strip().casefold() == title.casefold():
                return {"created": False, "id": row["id"], "reason": "Offene Aufgabe mit diesem Titel existiert bereits."}
    row = {
        "id": str(uuid.uuid4()), "type": "task", "title": title, "notes": data["notes"],
        "category": data["category"], "priority": data["priority"],
        "date": dt_util.now().date().isoformat(), "time": "",
        "attendees": attendees, "assignee": "", "repeat": "none",
        "done": False, "demo": False, "source": "automation",
    }
    entries.append(row)
    try:
        await hub.write(HOUSEHOLD, household)
    except ValueError as error:
        raise HomeAssistantError(str(error)) from error
    return {"created": True, "id": row["id"]}


MATCH_MODES = {"exact", "starts_with", "ends_with", "contains"}
COMPLETE_TASK_SCHEMA = vol.Schema({
    vol.Required("title"): vol.All(cv.string, vol.Length(min=1, max=200)),
    vol.Optional("match", default="exact"): vol.In(MATCH_MODES),
    vol.Optional("only_before_today", default=False): cv.boolean,
})


async def async_complete_task(hass, call: ServiceCall):
    """Mark open tasks as done from an automation, e.g. when the water tank is full again.

    No person is recorded: the device reported it, nobody ticked it off.
    """
    hub = hass.data.get(DOMAIN)
    if hub is None:
        raise HomeAssistantError("Familyhub ist nicht geladen.")
    data = call.data
    wanted = data["title"].strip().casefold()
    test = {
        "exact": lambda title: title == wanted,
        "starts_with": lambda title: title.startswith(wanted),
        "ends_with": lambda title: title.endswith(wanted),
        "contains": lambda title: wanted in title,
    }[data["match"]]
    today = dt_util.now().date().isoformat()
    household = deepcopy(hub.values.get(HOUSEHOLD) or {"version": 1, "entries": []})
    done = []
    for row in household.get("entries", []):
        if row.get("type") != "task" or row.get("done"):
            continue
        if not test(str(row.get("title", "")).strip().casefold()):
            continue
        # Lets the bins automation finish yesterday's task without touching one made today.
        if data["only_before_today"] and str(row.get("date") or today) >= today:
            continue
        row.update({"done": True, "completedBy": "", "completedByList": [], "completedOn": today, "completedAuto": True})
        done.append(row["title"])
    if done:
        try:
            await hub.write(HOUSEHOLD, household)
        except ValueError as error:
            raise HomeAssistantError(str(error)) from error
    return {"completed": len(done), "titles": done}


async def async_unload_entry(hass, entry):
    ha_frontend.async_remove_panel(hass, "familyhub")
    hass.data.pop(DOMAIN, None)
    return True


@websocket_api.websocket_command({
    vol.Required("type"): "familyhub/request",
    vol.Required("action"): str,
    vol.Optional("payload", default={}): dict,
})
@websocket_api.async_response
async def ws_hub(hass, connection, msg):
    hub = hass.data.get(DOMAIN)
    if hub is None:
        connection.send_error(msg["id"], "not_loaded", "Familyhub ist nicht geladen.")
        return
    action, payload = msg["action"], msg["payload"]
    try:
        if action == "snapshot":
            result = hub.snapshot()
        elif action == "write":
            key = payload.get("key")
            if key not in KEYS - {FEED, SHOP_CACHE}:
                raise ValueError("Unbekannter Speicherbereich.")
            result = await hub.write(key, payload.get("value"), payload["revision"])
            if key == HOUSEHOLD and hub.kochbuch():
                await hub.sync_meals()
                result = {"value": hub.values[key], "revision": hub.revisions[key]}
        elif action == "recipes":
            result = await hub.recipes()
        elif action == "calendar":
            # Link configuration may be changed by administrators.
            if payload.get("url") and not connection.user.is_admin:
                raise ValueError("Den Kalenderlink kann nur ein Administrator ändern.")
            result = await hub.fetch_calendar(payload.get("url"))
        elif action == "calendar_remove":
            if not connection.user.is_admin:
                raise ValueError("Das Kalender-Abo kann nur ein Administrator entfernen.")
            async with hub.feed_lock:
                result = await hub.write(FEED, None)
        elif action == "settings/todo":
            if not connection.user.is_admin:
                raise ValueError("Die Listenverbindung kann nur ein Administrator ändern.")
            entity = payload.get("entity", "")
            if not re.fullmatch(r"todo\.[a-z0-9_]+", entity):
                raise ValueError("Bitte eine gültige todo.-Entitäts-ID eingeben.")
            hass.config_entries.async_update_entry(hub.entry, data={**hub.entry.data, "todo_entity": entity})
            result = True
        elif action == "weather":
            result = await hub.weather(connection.user)
        elif action == "settings/weather":
            if not connection.user.is_admin:
                raise ValueError("Die Wetter-Entität kann nur ein Administrator ändern.")
            entity = payload.get("entity", "")
            if not re.fullmatch(r"weather\.[a-z0-9_]+", entity) or hass.states.get(entity) is None:
                raise ValueError("Bitte eine vorhandene weather.-Entität eingeben.")
            hass.config_entries.async_update_entry(hub.entry, data={**hub.entry.data, "weather_entity": entity})
            result = True
        elif action.startswith("shopping/"):
            entity = hub.todo_entity()
            policy = POLICY_READ if action == "shopping/list" else POLICY_CONTROL
            if not connection.user.permissions.check_entity(entity, policy):
                raise ValueError("Für diese Liste fehlen die Berechtigungen.")
            result = await hub.shopping(action.split("/")[1], payload, connection.user.id)
        else:
            raise ValueError("Unbekannte Familyhub-Aktion.")
        connection.send_result(msg["id"], result)
    except Exception as error:
        connection.send_error(msg["id"], "familyhub_error",
                              str(error) if isinstance(error, ValueError) else "Aktion fehlgeschlagen. Prüfe die Home-Assistant-Protokolle und die Verbindung zur Integration.")
