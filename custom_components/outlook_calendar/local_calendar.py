"""Lokaler, schreibbarer Kalender-Store fuer Home Assistant.

Keine Authentifizierung noetig - Events werden in <config>/outlook_calendar/
gespeichert und koennen aus Automationen/Voice heraus beschrieben werden.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

_LOGGER = logging.getLogger(__name__)

STORAGE_SUBDIR = "outlook_calendar"


def _storage_path(hass) -> Path:
    """Pfad zum lokalen Kalender-Store."""
    return Path(hass.config.path(STORAGE_SUBDIR))


def load_events(hass) -> list[dict[str, Any]]:
    """Laedt alle Events aus dem lokalen Store."""
    store = _storage_path(hass)
    if not store.exists():
        return []

    events: list[dict[str, Any]] = []
    for ics_file in store.glob("*.ics"):
        try:
            text = ics_file.read_text(encoding="utf-8")
            events.extend(_parse_local_ics(text, ics_file.name))
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Lokale ICS-Datei %s konnte nicht geladen werden", ics_file.name)
    return events


def save_event(
    hass,
    *,
    summary: str,
    start: datetime,
    end: datetime,
    description: str | None = None,
    location: str | None = None,
    uid: str | None = None,
    source: str | None = None,
) -> str:
    """Schreibt ein Event in den lokalen Store. Gibt die UID zurueck."""
    event_uid = uid or f"ha-{uuid.uuid4().hex[:12]}@homeassistant"
    store = _storage_path(hass)
    store.mkdir(parents=True, exist_ok=True)

    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//HomeAssistant//Outlook Calendar Local//DE",
        "BEGIN:VEVENT",
        f"UID:{event_uid}",
        f"DTSTAMP:{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}",
        f"DTSTART:{_fmt(start)}",
        f"DTEND:{_fmt(end)}",
        f"SUMMARY:{_esc(summary)}",
    ]
    if description:
        lines.append(f"DESCRIPTION:{_esc(description)}")
    if location:
        lines.append(f"LOCATION:{_esc(location)}")
    if source:
        lines.append(f"COMMENT:{_esc(source)}")
    lines += ["END:VEVENT", "END:VCALENDAR"]

    path = store / f"{event_uid}.ics"
    path.write_text("\r\n".join(lines), encoding="utf-8")
    return event_uid


def delete_event(hass, uid: str) -> bool:
    """Loescht ein Event aus dem lokalen Store."""
    store = _storage_path(hass)
    path = store / f"{uid}.ics"
    if path.exists():
        path.unlink()
        return True
    return False


def _fmt(dt: datetime) -> str:
    """Formatiert datetime als iCalendar-Wert."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _esc(text: str) -> str:
    """Escaped iCalendar-Special-Chars."""
    return text.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _parse_local_ics(text: str, filename: str) -> list[dict[str, Any]]:
    """Parst eine einfache lokale ICS-Datei (eine Event pro Datei)."""
    from icalendar import Calendar

    try:
        cal = Calendar.from_ical(text)
    except Exception:  # noqa: BLE001
        return []

    events: list[dict[str, Any]] = []
    for component in cal.walk("VEVENT"):
        try:
            events.append(
                {
                    "uid": str(component.get("uid", filename)),
                    "summary": str(component.get("summary", "")),
                    "description": str(component.get("description", "")) if component.get("description") else None,
                    "location": str(component.get("location", "")) if component.get("location") else None,
                    "dtstart": component.get("dtstart").dt,
                    "dtend": component.get("dtend").dt if component.get("dtend") else None,
                }
            )
        except Exception:  # noqa: BLE001
            continue
    return events
