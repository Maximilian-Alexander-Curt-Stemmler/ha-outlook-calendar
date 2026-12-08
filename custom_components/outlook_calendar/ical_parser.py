"""Hilfsfunktionen zum Parsen und Erweitern von iCalendar-Daten (Outlook-ICS)."""

from __future__ import annotations

import logging
from datetime import date, datetime, time, timedelta, timezone
from typing import Any

from dateutil.rrule import rrulestr
from icalendar import Calendar

_LOGGER = logging.getLogger(__name__)

# Maximale Wiederholungen, um Endlosschleifen zu begrenzen.
_MAX_OCCURRENCES = 3650


def parse_ics(text: str) -> Calendar:
    """Parst iCalendar-Text zu einem icalendar.Calendar-Objekt."""
    return Calendar.from_ical(text)


def _is_date_only(value: Any) -> bool:
    """True wenn der Wert ein reines Datum (keine Uhrzeit) ist."""
    return isinstance(value, date) and not isinstance(value, datetime)


def _to_datetime(value: Any) -> datetime:
    """Normalisiert date/datetime auf datetime; naive Zeiten gelten als UTC."""
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value
    return datetime.combine(value, time.min, tzinfo=timezone.utc)


def _is_all_day(component: Any) -> bool:
    """Allday-Ereignisse: DTSTART ist ein DATE (kein DATETIME)."""
    return _is_date_only(component.get("dtstart").dt)


def _get_events(calendar: Calendar) -> list:
    """Liefert alle VEVENT-Komponenten (auch in Recurring-Containern)."""
    events = []
    for component in calendar.walk("VEVENT"):
        events.append(component)
    return events


def expand_events(
    calendar: Calendar,
    range_start: datetime,
    range_end: datetime,
    now: datetime | None = None,
) -> list[dict]:
    """Erzeugt Einzel-Ereignisse (inkl. RRULE-Expansion) innerhalb des Zeitraums."""
    if now is None:
        now = datetime.now(timezone.utc)
    if range_start.tzinfo is None:
        range_start = range_start.replace(tzinfo=timezone.utc)
    if range_end.tzinfo is None:
        range_end = range_end.replace(tzinfo=timezone.utc)

    events: list[dict] = []
    for component in _get_events(calendar):
        try:
            events.extend(_expand_component(component, range_start, range_end, now))
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Fehler beim Verarbeiten eines VEVENT")
    events.sort(key=lambda e: e["dtstart"])
    return events


def _expand_component(
    component: Any, range_start: datetime, range_end: datetime, now: datetime
) -> list[dict]:
    uid = str(component.get("uid", ""))
    summary = str(component.get("summary", "")) or "(ohne Titel)"
    description = _optional_str(component.get("description"))
    location = _optional_str(component.get("location"))
    all_day = _is_all_day(component)

    dtstart = _to_datetime(component.get("dtstart").dt)
    duration = _resolve_duration(component)
    dtend = dtstart + duration

    rrule = component.get("rrule")
    rdates = _flatten_dates(component.get("rdate"))
    exdates = {_to_datetime(d) for d in _flatten_dates(component.get("exdate"))}

    # Einfaches Ereignis ohne Wiederholung
    if rrule is None and not rdates:
        if _overlaps(dtstart, dtstart + duration, range_start, range_end):
            return [_make_event(uid, summary, description, location, dtstart, dtstart + duration, all_day)]
        return []

    # Wiederholende Ereignisse: Rules + RDATEs expandieren
    occurs: set[datetime] = set()
    if rrule is not None:
        try:
            rule = rrulestr(rrule.to_ical().decode("utf-8"), dtstart=component.get("dtstart").dt)
            rule_until = min(range_end + timedelta(days=1), _rrule_horizon(now))
            occurs.update(rule.between(range_start - timedelta(days=1), rule_until, inc=True))
        except Exception:  # noqa: BLE001
            _LOGGER.warning("RRULE fuer '%s' konnte nicht ausgewertet werden", summary)
    for rdate in rdates:
        occurs.add(_to_datetime(rdate.dt))

    events: list[dict] = []
    for occurrence in sorted(occurs)[:_MAX_OCCURRENCES]:
        if occurrence in exdates:
            continue
        if not _overlaps(occurrence, occurrence + duration, range_start, range_end):
            continue
        events.append(
            _make_event(uid, summary, description, location, occurrence, occurrence + duration, all_day)
        )
    return events


def _rrule_horizon(now: datetime) -> datetime:
    """Begrenzt die RRULE-Auswertung auf max. 10 Jahre in der Zukunft."""
    return now + timedelta(days=3650)


def _resolve_duration(component: Any) -> timedelta:
    duration = component.get("duration")
    if duration is not None:
        return duration.dt
    dtend = component.get("dtend")
    if dtend is not None:
        return _to_datetime(dtend.dt) - _to_datetime(component.get("dtstart").dt)
    return timedelta(hours=1)


def _optional_str(value: Any) -> str | None:
    if value is None:
        return None
    return str(value) or None


def _overlaps(start: datetime, end: datetime, range_start: datetime, range_end: datetime) -> bool:
    return start < range_end and end > range_start


def _flatten_dates(value: Any) -> list:
    """Normalisiert date/period/vDDDLists-Werte auf eine flache Liste von dates."""
    if value is None:
        return []
    if isinstance(value, list):
        out = []
        for item in value:
            out.extend(_flatten_dates(item))
        return out
    # vDDDLists (RDATE/EXDATE als Liste in einer Property)
    if hasattr(value, "dts"):
        return [d.dt for d in value.dts]
    return [value]


def _make_event(
    uid: str,
    summary: str,
    description: str | None,
    location: str | None,
    start: datetime,
    end: datetime,
    all_day: bool,
) -> dict:
    return {
        "uid": uid,
        "summary": summary,
        "description": description,
        "location": location,
        "dtstart": start,
        "dtend": end,
        "all_day": all_day,
    }
