"""Einfacher Funktionstest fuer ical_parser ohne Home-Assumption."""

import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, "/home/a646ec8c/outlook_calendar/custom_components")

from outlook_calendar.ical_parser import expand_events, parse_ics

ICS = """BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//Test//Test//EN
BEGIN:VEVENT
UID:1-single@example.com
SUMMARY:Einfaches Ereignis
DTSTART:20260210T090000Z
DTEND:20260210T100000Z
LOCATION:Buero
DESCRIPTION:Beschreibung hier
END:VEVENT
BEGIN:VEVENT
UID:2-recurring@example.com
SUMMARY:Taegliches Standup
DTSTART:20260101T080000Z
DTEND:20260101T081500Z
RRULE:FREQ=DAILY;UNTIL=20261231T000000Z
EXDATE:20260210T080000Z
END:VEVENT
BEGIN:VEVENT
UID:3-allday@example.com
SUMMARY:Urlaub
DTSTART;VALUE=DATE:20260212
DTEND;VALUE=DATE:20260213
END:VEVENT
END:VCALENDAR
"""


def main() -> None:
    calendar = parse_ics(ICS)
    now = datetime(2026, 2, 10, 7, 0, tzinfo=timezone.utc)
    events = expand_events(calendar, now - timedelta(days=1), now + timedelta(days=5), now)

    print(f"Anzahl Ereignisse: {len(events)}")
    for ev in events:
        print(f"  {ev['summary']}: {ev['dtstart']} -> {ev['dtend']} (allday={ev['all_day']})")

    # Erwartungen
    summaries = [e["summary"] for e in events]
    assert "Einfaches Ereignis" in summaries, "Einfaches Ereignis fehlt"
    assert "Urlaub" in summaries, "Allday-Event fehlt"
    # Taeglich von 10.02 bis 15.02 = 6 Occurrences, EXDATE 10.02 -> 5
    daily = [e for e in events if e["summary"] == "Taegliches Standup"]
    assert len(daily) == 5, f"Taegliches Standup: {len(daily)} (erwartet 5)"
    assert all(e["dtstart"].day != 10 or e["dtstart"].hour != 8 for e in daily), "EXDATE nicht respektiert"
    all_day = [e for e in events if e["summary"] == "Urlaub"]
    assert all_day[0]["all_day"] is True, "Allday-Erkennung fehlgeschlagen"
    print("\nAlle Tests bestanden ✅")


if __name__ == "__main__":
    main()
