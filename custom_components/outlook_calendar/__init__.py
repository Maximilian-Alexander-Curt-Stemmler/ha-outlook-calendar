"""Outlook Calendar Integration - Kalendereinbindung per oeffentlichem ICS-Link + optionales Schreiben."""

from __future__ import annotations

import logging

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[str] = ["calendar"]

CREATE_EVENT_SCHEMA = vol.Schema(
    {
        vol.Required("entity_id"): str,
        vol.Required("summary"): str,
        vol.Required("start"): cv.datetime,
        vol.Required("end"): cv.datetime,
        vol.Optional("description"): str,
        vol.Optional("location"): str,
    }
)

DELETE_EVENT_SCHEMA = vol.Schema(
    {
        vol.Required("entity_id"): str,
        vol.Required("uid"): str,
    }
)


def _find_entity(hass: HomeAssistant, entity_id: str):
    """Holt die Entity-Instanz aus hass.data (in calendar.py registriert)."""
    entity = hass.data.get(DOMAIN, {}).get("entities", {}).get(entity_id)
    if entity is None:
        raise HomeAssistantError(f"Outlook-Kalender-Entity nicht gefunden: {entity_id}")
    return entity


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Richtet die Integration ein und registriert Services (einmalig)."""
    hass.data.setdefault(DOMAIN, {})
    hass.data[DOMAIN].setdefault("entities", {})

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    if not hass.data[DOMAIN].get("services_registered"):
        hass.data[DOMAIN]["services_registered"] = True

        async def handle_create_event(call: ServiceCall) -> dict:
            """Erstellt einen Termin."""
            entity = _find_entity(hass, call.data["entity_id"])
            try:
                await entity.async_create_event(
                    summary=call.data["summary"],
                    start_date_time=call.data["start"],
                    end_date_time=call.data["end"],
                    description=call.data.get("description"),
                    location=call.data.get("location"),
                )
            except NotImplementedError as err:
                raise HomeAssistantError(str(err)) from err
            except Exception as err:  # noqa: BLE001
                raise HomeAssistantError(f"Termin konnte nicht erstellt werden: {err}") from err
            return {"success": True, "summary": call.data["summary"]}

        async def handle_delete_event(call: ServiceCall) -> dict:
            """Loescht einen Termin."""
            entity = _find_entity(hass, call.data["entity_id"])
            try:
                await entity.async_delete_event(uid=call.data["uid"])
            except NotImplementedError as err:
                raise HomeAssistantError(str(err)) from err
            except Exception as err:  # noqa: BLE001
                raise HomeAssistantError(f"Termin konnte nicht geloescht werden: {err}") from err
            return {"success": True, "uid": call.data["uid"]}

        hass.services.async_register(
            DOMAIN, "create_event", handle_create_event, schema=CREATE_EVENT_SCHEMA
        )
        hass.services.async_register(
            DOMAIN, "delete_event", handle_delete_event, schema=DELETE_EVENT_SCHEMA
        )

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Entlaedt die Integration."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        hass.data.get(DOMAIN, {}).pop("entities", None)
    return unloaded
