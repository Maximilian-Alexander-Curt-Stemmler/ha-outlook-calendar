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
                    return self.async_create_entry(title=data.get(CONF_NAME, DEFAULT_NAME), data=data)

        return self.async_show_form(step_id="user", data_schema=STEP_USER_DATA_SCHEMA, errors=errors)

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
