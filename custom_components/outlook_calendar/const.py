"""Konstanten fuer die Outlook Calendar Integration."""

from __future__ import annotations

from homeassistant.util import slugify

DOMAIN = "outlook_calendar"

CONF_URL = "url"
CONF_NAME = "name"
CONF_UPDATE_INTERVAL = "update_interval"
CONF_LOOKAHEAD_DAYS = "lookahead_days"

# Schreib-Optionen (weder noetig fuer Anzeige, nor fuer Basis-Betrieb)
CONF_WRITE_MODE = "write_mode"          # "none" | "graph" | "caldav"
CONF_CALDAV_URL = "caldav_url"
CONF_CALDAV_USER = "caldav_username"
CONF_CALDAV_PASSWORD = "caldav_password"
CONF_CALDAV_CALENDAR_PATH = "caldav_calendar_path"
CONF_GRAPH_TENANT_ID = "graph_tenant_id"
CONF_GRAPH_CLIENT_ID = "graph_client_id"
CONF_GRAPH_CLIENT_SECRET = "graph_client_secret"

WRITE_MODE_NONE = "none"
WRITE_MODE_GRAPH = "graph"
WRITE_MODE_CALDAV = "caldav"
WRITE_MODE_LOCAL = "local"

# Duplikat-Option: Firmenkalender (read-only) -> lokaler HA-Kalender (write)
CONF_DUPLICATE = "duplicate"
CONF_DUPLICATE_TARGET = "duplicate_target"
CONF_LOCAL_NAME = "local_name"

DEFAULT_UPDATE_INTERVAL_MINUTES = 15
DEFAULT_LOOKAHEAD_DAYS = 90

DEFAULT_NAME = "Outlook Kalender"


def default_unique_id(url: str) -> str:
    """Erzeugt eine stabile, lesbare Unique ID aus der URL."""
    return slugify(url.rsplit("/", 1)[-1]) or slugify(url)
