# Outlook Calendar — Home Assistant Custom Integration

Bindet einen Outlook-/Microsoft-365-Kalender in Home Assistant ein — **ohne Login, ohne
Entra ID / Azure-App-Registrierung**, einfach per **öffentlichem Kalender-Link (ICS)**.

## Features

- 📅 Kalendereinbindung via oeffentlicher ICS-URL (Share-/Embed-Link)
- 🔁 Erkennung wiederholender Ereignisse (RRULE, RDATE, EXDATE)
- ⏰ Konfigurierbares Poll-Intervall (Standard: 15 Minuten)
- 🔭 Konfigurierbarer Vorausschau-Zeitraum (Standard: 90 Tage)
- 🌍 Allday-Ereignisse werden korrekt behandelt

## Installation

1. Den Ordner `outlook_calendar` nach
   `<config>/custom_components/outlook_calendar` kopieren.
2. Home Assistant neu starten.
3. **Einstellungen → Geräte & Dienste → Integration → Integration hinzufügen**
   → „Outlook Calendar (ICS Link)".

## Outlook-Kalender-Link erstellen (einmalig, ~1 Minute)

1. [outlook.office.com](https://outlook.office.com) öffnen → **Kalender**
2. Bei einem **geteilten Kalender**: Rechtsklick auf den Kalender →
   **Freigeben** → *Erlauben Benutzern, die über die Linkadresse auf Ihren Kalender
   zugreifen können*. Kopiere die Linkadresse (endet auf `.../calendar.ics`-Typ).
3. Bei einem **privaten Kalender**: **Teilen → "Anonen veröffentlichen"/"Publish a calendar"**
   (bzw. in der neuen Outlook-Oberflaeche: *Teilen → Oeffentlichen Link erstellen*).
4. Die resultierende URL (https://outlook.office.com/calendar/0/... oder
   https://outlook.office365.com/...) in die Integration eintragen.

> Hinweis: Oeffentliche Links funktionieren nur bei Konten mit
> freigegebenen/oeffentlichen Kalendern. Wenn dein Tenant oeffentliche Links
> deaktiviert hat, frage deinen Admin. Alternativ: einen Kalender per
> "In Outlook exportieren" (.ics-Datei) via `file://` bzw. lokalen Pfad nutzen.

## Konfiguration

| Feld | Beschreibung | Standard |
|---|---|---|
| Kalender-URL | Oeffentlicher ICS-Link | – |
| Name | Anzeigename in HA | Outlook Kalender |
| Aktualisierungsintervall | Poll-Intervall in Minuten | 15 |
| Tage voraus | Vorausschau-Zeitraum in Tagen | 90 |

## Beispiel-Automation

```yaml
automation:
  - alias: "Erinnerung naechster Outlook-Termin"
    trigger:
      - platform: time_pattern
        minutes: "/15"
    condition:
      - condition: template
        value_template: >
          {{ states('sensor.naechster_outlook_term') != 'unknown' }}
    action:
      - service: notify.persistent_notification
        data:
          title: "Anstehender Termin"
          message: "{{ states('sensor.naechster_outlook_term') }}"
```

## Requirements

Wird automatisch von HA nachinstalliert (manifest `requirements`):
- `icalendar`
- `python-dateutil`
