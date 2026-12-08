"""Minimaler CalDAV Client fuer Schreiboperationen (iCloud, Nextcloud, Radicale, u.a.).

Kein Entra/Graph noetig - funktioniert mit jedem CalDAV-Server.
"""

from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Any

import aiohttp

_LOGGER = logging.getLogger(__name__)


class CalDavError(Exception):
    """CalDAV Fehler."""


class CalDavClient:
    """Schreibt Events via CalDAV PUT/DELETE."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        base_url: str,
        username: str,
        password: str,
        calendar_path: str | None = None,
    ) -> None:
        self._session = session
        self._base_url = base_url.rstrip("/")
        self._username = username
        self._password = password
        self._calendar_path = calendar_path  # z.B. "/calendars/private/" oder None = automatisch

        self._auth = aiohttp.BasicAuth(username, password)

    async def _find_calendar_path(self) -> str:
        """Findet den ersten Kalenderpfad via PROPFIND."""
        headers = {"Depth": "1", "Content-Type": "application/xml"}
        body = """<?xml version="1.0" encoding="utf-8"?>
<d:propfind xmlns:d="DAV:">
  <d:prop><d:resourcetype/><d:displayname/></d:prop>
</d:propfind>"""
        async with self._session.request(
            "PROPFIND", self._base_url + "/", headers=headers, data=body, auth=self._auth
        ) as resp:
            if resp.status not in (207, 200):
                raise CalDavError(f"PROPFIND fehlgeschlagen: {resp.status}")
            text = await resp.text()
            # Einfacher XML-Scan nach Calendar-Resourcen
            import re

            hrefs = re.findall(r"<d:href[^>]*>([^<]+)</d:href>", text)
            for href in hrefs:
                if "calendar" in href.lower() and href.rstrip("/").count("/") >= 1:
                    return href
            raise CalDavError("Kein Kalender unter dieser URL gefunden")

    async def _calendar_url(self) -> str:
        if self._calendar_path is None:
            self._calendar_path = await self._find_calendar_path()
        return self._base_url + self._calendar_path

    async def create_event(
        self,
        subject: str,
        start: datetime,
        end: datetime,
        description: str | None = None,
        location: str | None = None,
        uid: str | None = None,
        all_day: bool = False,
    ) -> str:
        """Erstellt ein Event via PUT. Gibt die Event-UID zurueck."""
        event_uid = uid or f"{uuid.uuid4()}@homeassistant"

        # VEVENT bauen (einfaches iCalendar-Textformat)
        if all_day:
            dt_start = start.strftime("%Y%m%d")
            dt_end = end.strftime("%Y%m%d")
        else:
            fmt = "%Y%m%dT%H%M%SZ"
            dt_start = start.astimezone(timezone.utc).strftime(fmt)
            dt_end = end.astimezone(timezone.utc).strftime(fmt)

        lines = [
            "BEGIN:VCALENDAR",
            "VERSION:2.0",
            "PRODID:-//HomeAssistant//Outlook Calendar//DE",
            "BEGIN:VEVENT",
            f"UID:{event_uid}",
            f"DTSTAMP:{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}",
            f"DTSTART:{dt_start}",
            f"DTEND:{dt_end}",
            f"SUMMARY:{subject}",
        ]
        if description:
            lines.append(f"DESCRIPTION:{description}")
        if location:
            lines.append(f"LOCATION:{location}")
        lines += ["END:VEVENT", "END:VCALENDAR"]
        ics_text = "\r\n".join(lines)

        url = await self._calendar_url()
        async with self._session.put(
            url + f"/{event_uid}.ics",
            data=ics_text.encode("utf-8"),
            headers={"Content-Type": "text/calendar; charset=utf-8"},
            auth=self._auth,
        ) as resp:
            if resp.status not in (200, 201, 204):
                text = await resp.text()
                raise CalDavError(f"PUT fehlgeschlagen: {resp.status} - {text}")
        return event_uid

    async def delete_event(self, uid: str) -> None:
        """Loescht ein Event via DELETE."""
        url = await self._calendar_url()
        async with self._session.delete(
            url + f"/{uid}.ics", auth=self._auth
        ) as resp:
            if resp.status not in (200, 204, 404):
                text = await resp.text()
                raise CalDavError(f"DELETE fehlgeschlagen: {resp.status} - {text}")

    async def list_events(self) -> list[dict[str, Any]]:
        """Listet Events via REPORT (vereinfacht: nur UIDs)."""
        url = await self._calendar_url()
        body = """<?xml version="1.0" encoding="utf-8"?>
<d:calendar-query xmlns:d="DAV:" xmlns:c="urn:ietf:params:xml:ns:caldav">
  <d:prop><d:getetag/></d:prop>
  <c:filter><c:comp-filter name="VCALENDAR"><c:comp-filter name="VEVENT"/></c:comp-filter></c:filter>
</d:calendar-query>"""
        headers = {"Depth": "1", "Content-Type": "application/xml"}
        async with self._session.request(
            "REPORT", url, headers=headers, data=body, auth=self._auth
        ) as resp:
            if resp.status not in (207, 200):
                raise CalDavError(f"REPORT fehlgeschlagen: {resp.status}")
            text = await resp.text()
            import re

            return [{"uid": m} for m in re.findall(r"<D:href>([^<]+\.ics)</D:href>", text, re.IGNORECASE)]
