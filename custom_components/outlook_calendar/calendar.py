"""Kalender-Entity fuer die Outlook Calendar Integration.

Unterstützt:
- Read-only: ICS-Link (Outlook, Google, CalDAV-Server)
- Write: lokaler HA-Store (keine Authentifizierung noetig)
- Duplikat: Firmentermine werden in den lokalen Store dupliziert (read-only source + write target)
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import local_calendar
from .const import (
    CONF_CALDAV_CALENDAR_PATH,
    CONF_CALDAV_PASSWORD,
    CONF_CALDAV_USER,
    CONF_CALDAV_URL,
    CONF_DUPLICATE,
    CONF_DUPLICATE_TARGET,
    CONF_GRAPH_CLIENT_ID,
    CONF_GRAPH_CLIENT_SECRET,
    CONF_GRAPH_TENANT_ID,
    CONF_LOCAL_NAME,
    CONF_LOOKAHEAD_DAYS,
    CONF_NAME,
    CONF_UPDATE_INTERVAL,
    CONF_URL,
    CONF_WRITE_MODE,
    DEFAULT_LOOKAHEAD_DAYS,
    DEFAULT_UPDATE_INTERVAL_MINUTES,
    DOMAIN,
    WRITE_MODE_CALDAV,
    WRITE_MODE_GRAPH,
    WRITE_MODE_LOCAL,
)
from .caldav_client import CalDavClient, CalDavError
from .graph_client import GraphApiError, GraphAuthError, GraphClient
from .ical_parser import expand_events, parse_ics

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Richtet die Kalender-Entity ein."""
    async_add_entities([OutlookCalendarEntity(hass, entry)], True)


class OutlookCalendarEntity(CalendarEntity):
    """Repraesentiert einen Outlook-/ICS-Kalender (lesen + optional schreiben)."""

    _attr_should_poll = True

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialise."""
        self._hass = hass
        self._entry = entry
        self._url = entry.data[CONF_URL]
        self._name = entry.data.get(CONF_NAME, "Outlook Kalender")
        self._update_interval = entry.data.get(CONF_UPDATE_INTERVAL, DEFAULT_UPDATE_INTERVAL_MINUTES)
        self._lookahead = entry.data.get(CONF_LOOKAHEAD_DAYS, DEFAULT_LOOKAHEAD_DAYS)
        self._event_list: list[CalendarEvent] = []

        # Schreib-Modus
        self._write_mode = entry.data.get(CONF_WRITE_MODE, "none")
        self._graph_client: GraphClient | None = None
        self._caldav_client: CalDavClient | None = None

        if self._write_mode == WRITE_MODE_GRAPH:
            tenant_id = entry.data.get(CONF_GRAPH_TENANT_ID, "")
            client_id = entry.data.get(CONF_GRAPH_CLIENT_ID, "")
            client_secret = entry.data.get(CONF_GRAPH_CLIENT_SECRET, "")
            if tenant_id and client_id and client_secret:
                self._graph_client = GraphClient(
                    session=async_get_clientsession(hass),
                    tenant_id=tenant_id,
                    client_id=client_id,
                    client_secret=client_secret,
                )
            else:
                _LOGGER.warning("Graph Schreibmodus gewaehlt, aber Tenant/Client/Secret fehlen")
                self._write_mode = "none"
        elif self._write_mode == WRITE_MODE_CALDAV:
            caldav_url = entry.data.get(CONF_CALDAV_URL, "")
            caldav_user = entry.data.get(CONF_CALDAV_USER, "")
            caldav_pass = entry.data.get(CONF_CALDAV_PASSWORD, "")
            if caldav_url and caldav_user and caldav_pass:
                self._caldav_client = CalDavClient(
                    session=async_get_clientsession(hass),
                    base_url=caldav_url,
                    username=caldav_user,
                    password=caldav_pass,
                    calendar_path=entry.data.get(CONF_CALDAV_CALENDAR_PATH) or None,
                )
            else:
                _LOGGER.warning("CalDAV Schreibmodus gewaehlt, aber URL/User/Password fehlen")
                self._write_mode = "none"

        # Duplikat-Option: Events aus source in lokalen Store spiegeln
        self._duplicate = entry.data.get(CONF_DUPLICATE, False)
        self._duplicate_target = entry.data.get(CONF_DUPLICATE_TARGET, "")
        self._local_name = entry.data.get(CONF_LOCAL_NAME, f"{self._name} (Kopie)")

        self._attr_name = self._name
        self._attr_unique_id = entry.entry_id
        self._attr_icon = "mdi:calendar-outline"

        # Hinweis: Registrierung in hass.data erfolgt in async_added_to_hass(),
        # da entity_id erst nach dem Hinzufuegen zur Plattform gesetzt wird.

    async def async_added_to_hass(self) -> None:
        """Nach dem Hinzufuegen: in hass.data registrieren + initiales Laden."""
        self.hass.data.setdefault(DOMAIN, {}).setdefault("entities", {})
        self.hass.data[DOMAIN]["entities"][self.entity_id] = self
        await self._async_update()

    @property
    def event(self) -> CalendarEvent | None:
        """Aktuelles oder naechstes Ereignis."""
        now = dt_util.now()
        for event in self._event_list:
            if event.end >= now:
                return event
        return None

    async def async_get_events(
        self, hass: HomeAssistant, start_datetime: datetime, end_datetime: datetime
    ) -> list[CalendarEvent]:
        """Liefert Ereignisse fuer einen Zeitraum."""
        return [
            ev
            for ev in self._event_list
            if ev.start < end_datetime and ev.end > start_datetime
        ]

    # ------------------------------------------------------------------
    # Schreib-Operationen
    # ------------------------------------------------------------------

    async def async_create_event(
        self,
        *,
        summary: str,
        start_date_time: datetime,
        end_date_time: datetime,
        description: str | None = None,
        location: str | None = None,
    ) -> None:
        """Erstellt einen Termin."""
        # Prioritaet: Graph > CalDAV > Local (lokal ist immer verfuegbar)
        if self._write_mode == WRITE_MODE_GRAPH and self._graph_client:
            try:
                await self._graph_client.create_event(
                    calendar_id="calendar",
                    subject=summary,
                    start=start_date_time,
                    end=end_date_time,
                    body=description,
                    location=location,
                    timezone=str(start_date_time.astimezone().tzinfo),
                )
            except (GraphApiError, GraphAuthError) as err:
                _LOGGER.error("Graph Event Erstellung fehlgeschlagen: %s", err)
                raise
        elif self._write_mode == WRITE_MODE_CALDAV and self._caldav_client:
            try:
                await self._caldav_client.create_event(
                    subject=summary,
                    start=start_date_time,
                    end=end_date_time,
                    description=description,
                    location=location,
                )
            except CalDavError as err:
                _LOGGER.error("CalDAV Event Erstellung fehlgeschlagen: %s", err)
                raise
        else:
            # Lokal schreiben (immer verfuegbar, keine Authentifizierung)
            local_calendar.save_event(
                self._hass,
                summary=summary,
                start=start_date_time,
                end=end_date_time,
                description=description,
                location=location,
                source=self._entry.entry_id,
            )

        await self._async_update()

    async def async_delete_event(
        self,
        uid: str,
        recurring_event_id: str | None = None,
    ) -> None:
        """Loescht einen Termin."""
        if self._write_mode == WRITE_MODE_CALDAV and self._caldav_client:
            try:
                await self._caldav_client.delete_event(uid)
            except CalDavError as err:
                _LOGGER.error("CalDAV Event Loeschung fehlgeschlagen: %s", err)
                raise
        elif self._write_mode == WRITE_MODE_GRAPH and self._graph_client:
            try:
                await self._graph_client.delete_event(calendar_id="calendar", event_id=uid)
            except (GraphApiError, GraphAuthError) as err:
                _LOGGER.error("Graph Event Loeschung fehlgeschlagen: %s", err)
                raise
        else:
            # Lokal loeschen
            if not local_calendar.delete_event(self._hass, uid):
                raise HomeAssistantError(f"Event {uid} nicht im lokalen Store gefunden")

        await self._async_update()

    # ------------------------------------------------------------------
    # Polling + Duplizieren
    # ------------------------------------------------------------------

    async def _async_update(self) -> None:
        """Laedt den Kalender (URL oder lokale Datei), expanded Events und dupliziert bei Bedarf."""
        session = async_get_clientsession(self._hass)
        try:
            if self._url.startswith(("http://", "https://")):
                async with session.get(self._url, timeout=30) as resp:
                    if resp.status != 200:
                        _LOGGER.warning("Outlook ICS HTTP %s fuer '%s'", resp.status, self._name)
                        return
                    text = await resp.text()
            else:
                # Lokale .ics-Datei (Pfad relativ zum HA-Config)
                from pathlib import Path

                path = self._url if self._url.startswith("/") else f"{self._hass.config.path()}/{self._url}"
                p = Path(path)
                if not p.is_file():
                    _LOGGER.warning("Lokale ICS-Datei '%s' nicht gefunden", path)
                    return
                text = p.read_text(encoding="utf-8")
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Konnte Kalender '%s' nicht laden: %s", self._name, err)
            return

        try:
            calendar = parse_ics(text)
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Outlook ICS '%s' konnte nicht geparst werden", self._name)
            self._event_list = []
            self.async_write_ha_state()
            return

        now = dt_util.now()
        range_start = now - timedelta(days=1)
        range_end = now + timedelta(days=self._lookahead)

        events = expand_events(calendar, range_start, range_end, now)

        # Duplikat: Events in den lokalen Store spiegeln (idempotent ueber UID)
        if self._duplicate:
            self._duplicate_to_local(events, range_start, range_end)

        # Lokale Events dazu mischen
        local_events = local_calendar.load_events(self._hass)
        for le in local_events:
            events.append(
                {
                    "uid": le["uid"],
                    "summary": le["summary"],
                    "description": le.get("description"),
                    "location": le.get("location"),
                    "dtstart": le["dtstart"],
                    "dtend": le.get("dtend") or le["dtstart"],
                }
            )

        new_list: list[CalendarEvent] = []
        for ev in events:
            new_list.append(
                CalendarEvent(
                    start=dt_util.as_local(ev["dtstart"]),
                    end=dt_util.as_local(ev["dtend"]),
                    summary=ev["summary"],
                    description=ev["description"],
                    location=ev["location"],
                    uid=ev["uid"],
                )
            )
        self._event_list = new_list
        self.async_write_ha_state()

    def _duplicate_to_local(self, events: list[dict], range_start: datetime, range_end: datetime) -> None:
        """Dupliziert Events in den lokalen Store (idempotent via UID-Prefix)."""
        existing_uids = {e["uid"] for e in local_calendar.load_events(self._hass)}
        duplicated = 0
        for ev in events:
            local_uid = f"dup-{ev['uid']}@homeassistant"
            if local_uid in existing_uids:
                continue
            local_calendar.save_event(
                self._hass,
                summary=ev["summary"],
                start=ev["dtstart"],
                end=ev["dtend"],
                description=ev.get("description"),
                location=ev.get("location"),
                uid=local_uid,
                source=f"duplikat von {self._name}",
            )
            duplicated += 1
        if duplicated:
            _LOGGER.info("%d Events aus '%s' in lokalen Store dupliziert", duplicated, self._name)

    async def async_update(self) -> None:
        """Pollt den ICS-Link."""
        await self._async_update()

    @property
    def scan_interval(self) -> timedelta:
        return timedelta(minutes=max(1, self._update_interval))
