"""Config Flow fuer die Outlook Calendar Integration (einfach, ein Schritt)."""

from __future__ import annotations

import logging
from typing import Any

import aiohttp
import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers import config_validation as cv

from .const import (
    CONF_CALDAV_CALENDAR_PATH,
    CONF_CALDAV_PASSWORD,
    CONF_CALDAV_USER,
    CONF_CALDAV_URL,
    CONF_DUPLICATE,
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
    WRITE_MODE_LOCAL,
    WRITE_MODE_NONE,
)

_LOGGER = logging.getLogger(__name__)

STEP_USER_DATA_SCHEMA = vol.Schema(
    {
        vol.Required("source", default="url"): vol.In(["url", "local"]),
        vol.Required(CONF_URL): str,
        vol.Optional(CONF_NAME, default=DEFAULT_NAME): str,
        vol.Optional(CONF_UPDATE_INTERVAL, default=DEFAULT_UPDATE_INTERVAL_MINUTES): cv.positive_int,
        vol.Optional(CONF_LOOKAHEAD_DAYS, default=DEFAULT_LOOKAHEAD_DAYS): cv.positive_int,
        vol.Optional(CONF_WRITE_MODE, default=WRITE_MODE_NONE): vol.In(
            [WRITE_MODE_NONE, WRITE_MODE_GRAPH, WRITE_MODE_CALDAV, WRITE_MODE_LOCAL]
        ),
        vol.Optional(CONF_DUPLICATE, default=False): bool,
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
    """Handelt den Einrichtungsassistenten fuer Outlook-Kalender (einziger Schritt)."""

    VERSION = 3

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Einziger Setup-Schritt: Quelle + Felder in einem Formular."""
        errors: dict[str, str] = {}

        if user_input is not None:
            try:
                source = user_input.get("source", "url")
                raw = str(user_input[CONF_URL]).strip()

                if source == "url":
                    if not raw.startswith(("http://", "https://")):
                        errors[CONF_URL] = "invalid_url"
                    else:
                        await self.async_set_unique_id(raw)
                        self._abort_if_unique_id_configured()
                        if not await self._test_url(raw):
                            errors["base"] = "cannot_connect"
                        else:
                            return self._create_entry(user_input, raw, "url")
                else:
                    # Lokale .ics-Datei relativ zum HA-Config
                    rel = raw
                    if rel.startswith("/config/"):
                        rel = rel[len("/config/"):]
                    full_path = self.hass.config.path(rel)
                    if not self._test_local_file(full_path):
                        errors[CONF_URL] = "invalid_path"
                    else:
                        await self.async_set_unique_id(f"local:{rel}")
                        self._abort_if_unique_id_configured()
                        return self._create_entry(user_input, raw, "local")
            except Exception as err:  # noqa: BLE001
                _LOGGER.exception("Fehler im Config-Flow: %s", err)
                errors["base"] = "unknown"

        return self.async_show_form(step_id="user", data_schema=STEP_USER_DATA_SCHEMA, errors=errors)

    def _create_entry(self, user_input: dict[str, Any], value: str, source_type: str) -> ConfigFlowResult:
        """Erstellt den Config-Eintrag."""
        data = dict(user_input)
        data[CONF_URL] = value
        data["source_type"] = source_type
        return self.async_create_entry(title=data.get(CONF_NAME, DEFAULT_NAME), data=data)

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

    def _test_local_file(self, full_path: str) -> bool:
        """Prueft ob die lokale ICS-Datei existiert und lesbar ist."""
        try:
            from pathlib import Path

            p = Path(full_path)
            if not p.is_file():
                return False
            text = p.read_text(encoding="utf-8")
            return "BEGIN:VCALENDAR" in text
        except Exception:  # noqa: BLE001
            return False
