"""Keeps the meals in Familyhub and the plan of the Kochbuch integration in step.

Pure functions without Home Assistant imports, so they can be tested on their own.
A plan is {"2027-01-05": {"titel": "Lasagne", "rezept": "id or empty"}}.
"""
from __future__ import annotations

import re
import uuid

# A deliberate edit touches one or two days. More at once is a restored backup
# or a reset store, and must not empty or overwrite the plan in the Kochbuch.
MAX_EDITS = 4


def norm(title) -> str:
    """Title for comparing. Placeholders such as "-" count as an empty day."""
    text = " ".join(re.sub(r"[\ufeff\u200b\u00ad]", "", str(title or "")).casefold().split())
    return text if re.search(r"\w", text) else ""


def clean(title) -> str:
    return re.sub(r"[\ufeff\u200b\u00ad]", "", str(title or "")).strip()[:140]


def meals_by_day(entries) -> dict:
    """One dish per day. A placeholder never hides a real dish."""
    days = {}
    for row in entries:
        if row.get("type") == "meal" and row.get("date") and not row.get("demo"):
            if row["date"] not in days or not norm(days[row["date"]]["title"]):
                days[row["date"]] = row
    return days


def local_changes(entries, plan, base, start) -> dict:
    """Days changed in Familyhub since the last sync, to be sent to the Kochbuch."""
    hub = meals_by_day(entries)
    known = base if base and plan else None  # first run, or the Kochbuch was reset
    changes = {}
    for day in set(hub) | set(plan) | set(known or {}):
        if day < start:
            continue
        here = norm(hub[day]["title"]) if day in hub else ""
        there = norm(plan[day]["titel"]) if day in plan else ""
        if known is None:
            changed = bool(here) and not there
        else:
            before = norm(known.get(day))
            # If both sides changed, the Kochbuch wins.
            changed = here != before and there == before and here != there
        if changed:
            changes[day] = {"titel": clean(hub[day]["title"]), "rezept": str(hub[day].get("recipe") or "")} if here else None
    if known is not None and len(changes) > MAX_EDITS:
        changes = {day: value for day, value in changes.items() if value and day not in plan}
    return changes


def apply_plan(entries, plan, start, seen=None) -> list:
    """Entries with the meals of the plan. Returns the same list if nothing changes.

    `seen` holds the titles the comparison was based on; a day edited in the
    meantime is left alone and handled by the next sync.
    """
    hub = meals_by_day(entries)
    current = {day: norm(row["title"]) for day, row in hub.items()}
    days = [day for day in set(hub) | set(plan) if day >= start and (seen is None or seen.get(day, "") == current.get(day, ""))]
    todo = [day for day in days if (norm(plan[day]["titel"]) if day in plan else "") != current.get(day, "")]
    removed = {hub[day]["id"]: hub[day] for day in todo if current.get(day)}
    spare = list(removed.values())
    replaced = {}
    for day in sorted(day for day in todo if day in plan):
        title = norm(plan[day]["titel"])
        row = next((r for r in spare if norm(r["title"]) == title), None)
        if row:  # moved or swapped: keep notes, link and the rest
            spare.remove(row)
            replaced[day] = {**row, "date": day}
        else:
            replaced[day] = {"id": str(uuid.uuid4()), "type": "meal", "title": clean(plan[day]["titel"]), "date": day, "category": "Abendessen",
                             "priority": "none", "notes": "", "url": "", "done": False, "demo": False}
    placeholders = {hub[day]["id"] for day in replaced if day in hub and not current[day]}
    result = [row for row in entries if row["id"] not in removed and row["id"] not in placeholders] + [replaced[day] for day in sorted(replaced)]
    # Link every dish to its recipe, and drop links of dishes without one.
    linked, changed = [], bool(todo)
    for row in result:
        if row.get("type") == "meal" and row.get("date") in days:
            item = plan.get(row["date"])
            recipe = item["rezept"] if item and norm(item["titel"]) == norm(row["title"]) else ""
            if row.get("recipe", "") != recipe:
                row = {key: value for key, value in row.items() if key != "recipe"}
                if recipe:
                    row["recipe"] = recipe
                changed = True
        linked.append(row)
    return linked if changed else entries


def agreed(plan, start) -> dict:
    """State to compare with next time. After a sync this is always the plan of the Kochbuch."""
    return {day: clean(item["titel"]) for day, item in sorted(plan.items()) if day >= start}
