# Outlook Calendar — Home Assistant Custom Integration

Bindet einen Outlook-/Microsoft-365-Kalender in Home Assistant ein.
**Kein Login, kein Entra ID, keine App-Registrierung** — einfach per
öffentlichem Kalender-Link (ICS-URL).

## Inhalt

```
outlook_calendar/
└── custom_components/
    └── outlook_calendar/
        ├── __init__.py        # Setup/Unload
        ├── calendar.py        # Kalender-Entity (polling)
        ├── config_flow.py     # Einrichtungsassistent
        ├── const.py           # Konstanten
        ├── ical_parser.py     # ICS-Parser inkl. RRULE/RDATE/EXDATE
        ├── manifest.json
        ├── strings.json
        ├── translations/
        │   ├── de.json
        │   └── en.json
        └── README.md
```

## Installation

1. `custom_components/outlook_calendar` (den ganzen Ordner) nach
   `<HA-Config>/custom_components/` kopieren.
2. Home Assistant neu starten.
3. **Einstellungen → Geräte & Dienste → Integration hinzufügen**
   → „Outlook Calendar (ICS Link)".

## Kalender-Link in Outlook erstellen

1. [outlook.office.com](https://outlook.office.com) → **Kalender**
2. Geteilter Kalender: Rechtsklick → **Freigeben** → Freigabe per Link
   → Link-Adresse kopieren.
   Privater Kalender: **Teilen** → öffentlichen/freigegebenen Link erstellen.
3. Die URL (https://outlook.office.com/calendar/0/...) eintragen.

Die URL wird beim Setup direkt getestet (erreichbar? gültiges VCALENDAR?).

## Konfiguration

| Feld | Beschreibung | Standard |
|---|---|---|
| Kalender-URL | Öffentlicher ICS-Link | – |
| Name | Anzeigename in HA | Outlook Kalender |
| Aktualisierungsintervall | Poll-Intervall in Minuten | 15 |
| Tage voraus | Vorausschau-Zeitraum in Tagen | 90 |

## Requirements (自动 von HA installiert)

- `icalendar>=5.0.0`
- `python-dateutil>=2.8.0`
