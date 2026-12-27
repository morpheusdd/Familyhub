# Familyhub

Familienplaner als Seitenleisten-Panel für Home Assistant: Wochenkalender mit Klender-Abo und
Personenzuordnung, Essensplan (Do–Mi, verschiebbar), Aufgaben und Routinen mit „Erledigt von“,
Alexa-Einkaufsliste und Unternehmungen.

## Neu in 1.6.1

- Reiter „Kochbuch“ in der Navigation und als Symbol in der Kopfzeile des Wand-Tablets, sobald das Kochbuch installiert ist.

## Neu in 1.6.0

- Gemeinsamer Essensplan mit dem [Kochbuch](https://github.com/morpheusdd/Kochbuch) ab Version 0.10.0: Änderungen gelten jeweils auch im anderen, ein Gericht pro Tag. Beim ersten Abgleich werden beide Pläne zusammengeführt, bei Unterschieden gilt das Kochbuch.
- Gerichte mit Buchsymbol öffnen das Rezept im Kochbuch, von dort geht es in den Kochmodus und zurück. Bearbeiten über den Stift auf der Seite Essensplan.
- Beim Eintragen werden die Rezeptnamen aus dem Kochbuch vorgeschlagen.
- Ohne Kochbuch funktioniert der Essensplan wie bisher.

## Neu in 1.5.8

- Neuer Dienst `familyhub.complete_task`: Automationen können offene Aufgaben als erledigt markieren, z. B. wenn der Wassertank wieder voll oder der Kamera-Akku geladen ist. Titelvergleich genau, Anfang, Ende oder enthält; optional nur Aufgaben von vor heute. Es wird keine Person eingetragen.

## Neu in 1.5.7

- Bildschirmschoner zeigt den gerade laufenden Sonos-Titel mit Cover; Antippen öffnet das Sonos-Dashboard.

## Neu in 1.5.6

- Tablet-Vollbild: „Neuer Eintrag“ nur noch auf den Unterseiten (dort mit passender Kategorie).
- Bildschirmschoner zeigt Termine und Aufgaben auch beim Test aus den Einstellungen.

## Neu in 1.5.5

- Tablet-Einstellungen: Bildschirmschoner- und Rücksprungzeit als Auswahlliste, ohne Bildschirmtastatur bedienbar.
- Standard für den Bildschirmschoner jetzt 5 Minuten.

## Neu in 1.5.4

- Absprung „Energie“ führt zum Dashboard „Energie (Tablet)“ (Energie-Karten von Home Assistant mit Rückweg zum Family Hub).

## Neu in 1.5.3

- Tablet-Vollbild: Button „Neuer Eintrag“ in der Übersicht und „… hinzufügen“ auf allen Unterseiten.
- Bildschirmschoner zeigt zusätzlich die heute fälligen Aufgaben (gekennzeichnet als „Aufgabe“).
- Ein offen gelassener Dialog verhindert den Bildschirmschoner nicht mehr: nach 10 Minuten ohne Berührung wird er geschlossen.
- Absprung „Energie“ führt jetzt zum Energie-Dashboard von Home Assistant.

## Neu in 1.5.2

- Bildschirmschoner: Essen und Termine eine Stufe größer und besser lesbar.
- Dashboard-Absprünge zeigen Rahmen und Farbfläche jetzt auch auf älteren Tablets (z. B. Fire OS 5).

## Neu in 1.5.1

- Tablet-Vollbild: In der Übersicht erscheint unter der Kopfzeile eine Leiste mit gleich großen Absprüngen zu Musik, Sauger, Energy Flow, Energie, Sicherheit und Netzwerk. Außerhalb des Vollbilds bleibt die Ansicht unverändert.

## Neu in 1.5.0

- Neuer Dienst `familyhub.add_task`: Automationen können Aufgaben für heute anlegen (Titel, Notiz, Kategorie, Priorität, Zuständige per Name oder member-1 bis member-5). Gibt es schon eine offene Aufgabe mit gleichem Titel, wird keine zweite angelegt. Die Aufgabe erscheint nach spätestens 10 Sekunden ohne Neuladen.

## Neu in 1.4.9

- Behoben: In Klender gelöschte einzelne Termine einer Serie (z. B. jedes zweite Wochenende) wurden teils weiter angezeigt. Die Kalender-Bibliothek übersprang Ausnahmen nicht zuverlässig.
- Behoben: Die Übersicht zeigte „Neu“ (und nach Mitternacht „Heute“) mit dem Stand der letzten Anzeige. Übersicht und Kalender werden jetzt alle 15 Minuten neu gezeichnet, wenn niemand gerade tippt.

## Neu in 1.4.8

- Robuster gegen Updates ohne Neustart: Fehlt der angefragte Build-Ordner, liefert Familyhub die Dateien aus dem aktuellen Ordner aus. Die Meldung „Unable to load custom panel“ zwischen Update und Neustart tritt damit nicht mehr auf.
- Fester Name für das Panel-Element, damit altes Backend und neue Dateien zusammenpassen.

## Neu in 1.4.7
- Müllabfuhr-Termine (Bio-, Rest-, Papier-, Gelbe Tonne, Gelber Sack) ohne Ortsangabe.

## Neu in 1.4.6
- Klender: Ort wird angezeigt (📍, in der Termin-Ansicht als Link zu Apple Karten).
- Endzeit wird angezeigt (z. B. 18:10–19:00).
- Mehrtägige Termine erscheinen an jedem Tag („Tag 2/3“).
- „Neu“-Markierung für Termine, die in den letzten 2 Tagen in Klender angelegt oder geändert wurden.

## Neu in 1.4.5
- Beim Abhaken können mehrere Personen als „Erledigt von“ angegeben werden; die Auswertung zählt die Aufgabe bei jeder davon.

## Neu in 1.4.4
- Aufgaben und Routinen können mehreren Personen zugewiesen werden (nichts ankreuzen = freie Aufgabe).
- Beim Abhaken ist „Erledigt von“ optional.

## Neu in 1.4.3
- Übersicht: die Links „Einkaufsliste“ und „Unternehmungen“ unten entfallen (über die Seitenleiste bzw. die Symbolleiste im Vollbild erreichbar).

## Neu in 1.4.2
- Vollbild: farbige Symbole in der Kopfzeile springen zu Kalender, Essensplan, Aufgaben, Einkäufen und Unternehmungen.
- Unterseiten im Vollbild haben einen Knopf „← Übersicht“; nach 2 Minuten ohne Berührung geht es automatisch zurück (einstellbar).
- Kleine Ziehgriffe auf allen Seiten.

## Neu in 1.4.1
- Übersicht: heute über die ganze Breite, darunter 6 Tage; separate Wetterkachel entfernt.
- Kleinere Ziehgriffe bei Essensplan und Terminen.
- Vollbild passt ohne Scrollen auf den Bildschirm; Beenden-Symbol neben der Uhr.

## Neu in 1.4.0
- **Wetter** auf der Übersicht: aktuell im Kopfbereich, pro Tag im Kalender und als 7-Tage-Kachel
  (Wetter-Entität automatisch, Standard `weather.forecast_home`).
- **Übersicht** zeigt heute + 6 Tage.
- **Routinen** erscheinen in der Aufgabenkachel nur noch einmal (nächster offener Termin).
- **Lokale Termine** (in Familyhub angelegt) sind mit „Lokal“ gekennzeichnet, verschobene
  Klender-Termine mit „Verschoben“.
- **Vollbild für Tablets** (Knopf unten rechts auf der Übersicht): blendet Home Assistant aus,
  hält den Bildschirm wach und zeigt eine große Uhr.
- **Einbrennschutz**: Inhalt verschiebt sich alle 2 Minuten minimal, Nachtmodus (dunkel, nur Uhr,
  wandert jede Minute) und Bildschirmschoner nach einstellbarer Zeit. Einstellungen pro Gerät unter
  Einstellungen → Tablet & Vollbild.
- Keine persönlichen Entitäts-IDs mehr im Code.

## Installation über HACS / Marketplace
1. Dieses Repository als benutzerdefiniertes Repository (Kategorie *Integration*) hinzufügen.
2. „Familyhub“ herunterladen und Home Assistant neu starten.
3. Bestehende Daten bleiben erhalten (gespeichert in `.storage/familyhub`).
