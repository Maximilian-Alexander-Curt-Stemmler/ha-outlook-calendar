"""Config Flow fuer die Outlook Calendar Integration."""

from __future__ import annotations

import logging
from typing import Any

import aiohttp
import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers import config_validation as cv

from .const import (
    WRITE_MODE_LOCAL,
    CONF_CALDAV_CALENDAR_PATH,
    CONF_DUPLICATE,
    CONF_DUPLICATE_TARGET,
    CONF_LOCAL_NAME,
    CONF_CALDAV_PASSWORD,
    CONF_CALDAV_USER,
    CONF_CALDAV_URL,
    CONF_GRAPH_CLIENT_ID,
    CONF_GRAPH_CLIENT_SECRET,
    CONF_GRAPH_TENANT_ID,
    CONF_LOOKAHEAD_DAYS,
    CONF_NAME,
    CONF_UPDATE_INTERVAL,
    CONF_URL,
    CONF_WRITE_MODE,
    DEFAULT_LOOKAHEAD_DAYS,
    DEFAULT_NAME,
    DEFAULT_UPDATE_INTERVAL_MINUTES,
    DOMAIN,
    WRITE_MODE_CALDAV,
    WRITE_MODE_GRAPH,
    WRITE_MODE_NONE,
)

_LOGGER = logging.getLogger(__name__)

STEP_USER_DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_URL): str,
        vol.Optional(CONF_NAME, default=DEFAULT_NAME): str,
        vol.Optional(CONF_UPDATE_INTERVAL, default=DEFAULT_UPDATE_INTERVAL_MINUTES): cv.positive_int,
        vol.Optional(CONF_LOOKAHEAD_DAYS, default=DEFAULT_LOOKAHEAD_DAYS): cv.positive_int,
        vol.Optional(CONF_WRITE_MODE, default=WRITE_MODE_NONE): vol.In(
            [WRITE_MODE_NONE, WRITE_MODE_GRAPH, WRITE_MODE_CALDAV, WRITE_MODE_LOCAL]
        ),
        vol.Optional(CONF_DUPLICATE, default=False): bool,
        vol.Optional(CONF_DUPLICATE_TARGET, default=""): str,
        vol.Optional(CONF_LOCAL_NAME, default=""): str,
        vol.Optional(CONF_CALDAV_URL, default=""): str,
        vol.Optional(CONF_CALDAV_USER, default=""): str,
        vol.Optional(CONF_CALDAV_PASSWORD, default=""): str,
        vol.Optional(CONF_CALDAV_CALENDAR_PATH, default=""): str,
        vol.Optional(CONF_GRAPH_TENANT_ID, default=""): str,
        vol.Optional(CONF_GRAPH_CLIENT_ID, default=""): str,
        vol.Optional(CONF_GRAPH_CLIENT_SECRET, default=""): str,
    }
)


class OutlookCalendarConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handelt den Einrichtungsassistenten fuer Outlook-Kalender."""

    VERSION = 2

    def __init__(self) -> None:
        """Initialise."""
        self._user_input: dict[str, Any] = {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Erster Setup-Schritt: Quelle waehlen (URL oder lokale Datei)."""
        return await self.async_step_source()

    async def async_step_source(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Waahlt die Kalender-Quelle (http(s)-URL oder lokale .ics-Datei)."""
        errors: dict[str, str] = {}

        if user_input is not None:
            source = user_input.get("source", "url")
            if source == "url":
                return await self.async_step_url(user_input)
            return await self.async_step_local(user_input)

        return self.async_show_form(
            step_id="source",
            data_schema=vol.Schema({vol.Required("source", default="url"): vol.In(["url", "local"])}),
            errors=errors,
        )

    async def async_step_url(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Kalender per http(s)-URL einbinden."""
        errors: dict[str, str] = {}

        if user_input is not None:
            url = user_input[CONF_URL].strip()
            if not url.startswith(("http://", "https://")):
                errors[CONF_URL] = "invalid_url"
            else:
                await self.async_set_unique_id(url)
                self._abort_if_unique_id_configured()

                if not await self._test_url(url):
                    errors["base"] = "cannot_connect"
                else:
                    data = dict(user_input)
                    data[CONF_URL] = url
                    data["source_type"] = "url"
                    return self.async_create_entry(title=data.get(CONF_NAME, DEFAULT_NAME), data=data)

        return self.async_show_form(step_id="url", data_schema=STEP_USER_DATA_SCHEMA, errors=errors)

    async def async_step_local(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Kalender aus lokaler .ics-Datei einbinden (config/outlook_calendar/...)."""
        errors: dict[str, str] = {}

        if user_input is not None:
            path = user_input[CONF_URL].strip()
            if not path:
                errors[CONF_URL] = "invalid_path"
            else:
                # Erlaubt: /config/... oder relativen Pfad (ohne /config/ prefix)
                full_path = path if path.startswith("/") else f"/config/{path}"
                local_path = full_path[len("/config/"):] if full_path.startswith("/config/") else full_path

                await self.async_set_unique_id(f"local:{local_path}")
                self._abort_if_unique_id_configured()

                if not self._test_local_file(local_path):
                    errors[CONF_URL] = "invalid_path"
                else:
                    data = dict(user_input)
                    data[CONF_URL] = path
                    data["source_type"] = "local"
                    return self.async_create_entry(title=data.get(CONF_NAME, DEFAULT_NAME), data=data)

        return self.async_show_form(
            step_id="local",
            data_schema=STEP_USER_DATA_SCHEMA,
            description_placeholders={"example": "outlook_calendar/firmenkalender.ics"},
            errors=errors,
        )

    def _test_local_file(self, relative_path: str) -> bool:
        """Prueft ob die lokale ICS-Datei existiert und lesbar ist."""
        full_path = self.hass.config.path(relative_path)
        try:
            from pathlib import Path

            p = Path(full_path)
            if not p.exists() or not p.is_file():
                return False
            text = p.read_text(encoding="utf-8")
            return "BEGIN:VCALENDAR" in text
        except Exception:  # noqa: BLE001
            return False

    async def _test_url(self, url: str) -> bool:
        """Prueft ob die ICS-URL erreichbar ist."""
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(url, timeout=aiohttp.ClientTimeout(total=15)) as resp:
                    if resp.status != 200:
                        return False
                    text = await resp.text()
                    return "BEGIN:VCALENDAR" in text
        except Exception:  # noqa: BLE001
            return False
