"""Graph API Client fuer Outlook Kalender Schreib-Operationen.

Unterstuetzt:
- Token-Authentifizierung via App-Token (Client Credentials) oder Device-Code-Flow
- Events erstellen, aktualisieren, loeschen
- Kalender-Liste abrufen
"""

from __future__ import annotations

import asyncio
import logging
import uuid
from datetime import datetime, timedelta
from typing import Any

import aiohttp

_LOGGER = logging.getLogger(__name__)

GRAPH_BASE = "https://graph.microsoft.com/v1.0"
TOKEN_SCOPE = "https://graph.microsoft.com/.default"


class GraphAuthError(Exception):
    """Authentifizierungsfehler."""


class GraphApiError(Exception):
    """Graph API Fehler."""


class GraphClient:
    """Client fuer Microsoft Graph API (Kalender-Schreiboperationen)."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        tenant_id: str,
        client_id: str,
        client_secret: str | None = None,
        refresh_token: str | None = None,
        access_token: str | None = None,
    ) -> None:
        self._session = session
        self._tenant_id = tenant_id
        self._client_id = client_id
        self._client_secret = client_secret
        self._refresh_token = refresh_token
        self._access_token = access_token
        self._token_url = f"https://login.microsoftonline.com/{tenant_id}/oauth2/v2.0/token"

    @property
    def has_write_access(self) -> bool:
        return self._access_token is not None or self._client_secret is not None or self._refresh_token is not None

    async def _get_access_token(self) -> str:
        """Holt ein Access Token (cached bis abgelaufen)."""
        if self._access_token:
            return self._access_token

        if not self._client_secret:
            raise GraphAuthError("Kein Client Secret oder Refresh Token konfiguriert")

        data = {
            "client_id": self._client_id,
            "scope": TOKEN_SCOPE,
            "client_secret": self._client_secret,
            "grant_type": "client_credentials",
        }
        async with self._session.post(self._token_url, data=data) as resp:
            result = await resp.json()
            if resp.status != 200:
                raise GraphAuthError(f"Token Fehler {resp.status}: {result.get('error_description', 'unbekannt')}")
            self._access_token = result["access_token"]
            return self._access_token

    async def _headers(self) -> dict[str, str]:
        token = await self._get_access_token()
        return {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }

    async def list_calendars(self) -> list[dict[str, Any]]:
        """Listet alle Kalender des Users."""
        url = f"{GRAPH_BASE}/me/calendars"
        async with self._session.get(url, headers=await self._headers()) as resp:
            if resp.status != 200:
                raise GraphApiError(f"Kalenderliste fehlgeschlagen: {resp.status}")
            data = await resp.json()
            return data.get("value", [])

    async def create_event(
        self,
        calendar_id: str,
        subject: str,
        start: datetime,
        end: datetime,
        body: str | None = None,
        location: str | None = None,
        is_all_day: bool = False,
        timezone: str = "UTC",
        recurrence: str | None = None,
    ) -> dict[str, Any]:
        """Erstellt ein Event in einem Kalender."""
        url = f"{GRAPH_BASE}/me/calendars/{calendar_id}/events"

        event_data: dict[str, Any] = {
            "subject": subject,
            "start": {
                "dateTime": start.isoformat(),
                "timeZone": timezone,
            },
            "end": {
                "dateTime": end.isoformat(),
                "timeZone": timezone,
            },
            "isAllDay": is_all_day,
        }
        if body:
            event_data["body"] = {"contentType": "text", "content": body}
        if location:
            event_data["location"] = {"displayName": location}
        if recurrence:
            event_data["recurrence"] = {"pattern": {"type": recurrence.get("type", "daily")}}

        async with self._session.post(url, headers=await self._headers(), json=event_data) as resp:
            result = await resp.json()
            if resp.status not in (200, 201):
                raise GraphApiError(f"Event Erstellung fehlgeschlagen: {resp.status} - {result.get('error', {}).get('message', '')}")
            return result

    async def update_event(
        self,
        calendar_id: str,
        event_id: str,
        **kwargs: Any,
    ) -> dict[str, Any]:
        """Aktualisiert ein Event."""
        url = f"{GRAPH_BASE}/me/calendars/{calendar_id}/events/{event_id}"
        async with self._session.patch(url, headers=await self._headers(), json=kwargs) as resp:
            result = await resp.json()
            if resp.status != 200:
                raise GraphApiError(f"Event Update fehlgeschlagen: {resp.status} - {result.get('error', {}).get('message', '')}")
            return result

    async def delete_event(self, calendar_id: str, event_id: str) -> None:
        """Loescht ein Event."""
        url = f"{GRAPH_BASE}/me/calendars/{calendar_id}/events/{event_id}"
        async with self._session.delete(url, headers=await self._headers()) as resp:
            if resp.status not in (200, 204):
                text = await resp.text()
                raise GraphApiError(f"Event Loeschung fehlgeschlagen: {resp.status} - {text}")

    async def get_event(self, calendar_id: str, event_id: str) -> dict[str, Any]:
        """Holt ein Event."""
        url = f"{GRAPH_BASE}/me/calendars/{calendar_id}/events/{event_id}"
        async with self._session.get(url, headers=await self._headers()) as resp:
            if resp.status != 200:
                raise GraphApiError(f"Event Abruf fehlgeschlagen: {resp.status}")
            return await resp.json()


async def device_code_login(session: aiohttp.ClientSession, client_id: str, tenant_id: str = "common") -> dict[str, str]:
    """Fuehrt den Device-Code-Flow aus ( fuer persoenliche Konten ohne Client Secret)."""
    url = f"https://login.microsoftonline.com/{tenant_id}/oauth2/v2.0/devicecode"
    data = {
        "client_id": client_id,
        "scope": TOKEN_SCOPE,
    }
    async with session.post(url, data=data) as resp:
        result = await resp.json()
        if resp.status != 200:
            raise GraphAuthError(f"Device Code Fehler: {result.get('error_description', '')}")
        return {
            "user_code": result["user_code"],
            "verification_uri": result["verification_uri"],
            "expires_in": result.get("expires_in", 900),
            "interval": result.get("interval", 5),
        }


async def poll_token(session: aiohttp.ClientSession, client_id: str, device_code: str, interval: int = 5, tenant_id: str = "common") -> str:
    """Pollt bis der Device-Code-Flow abgeschlossen ist."""
    url = f"https://login.microsoftonline.com/{tenant_id}/oauth2/v2.0/token"
    deadline = asyncio.get_event_loop().time() + 900  # 15 Minuten Timeout
    while asyncio.get_event_loop().time() < deadline:
        data = {
            "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
            "client_id": client_id,
            "device_code": device_code,
        }
        async with session.post(url, data=data) as resp:
            result = await resp.json()
            if resp.status == 200:
                return result["access_token"]
            error = result.get("error", "")
            if error == "authorization_pending":
                await asyncio.sleep(interval)
                continue
            if error == "authorization_declined":
                raise GraphAuthError("Device Code Flow wurde abgelehnt")
            raise GraphAuthError(f"Device Code Fehler: {error}")
        await asyncio.sleep(interval)
    raise GraphAuthError("Device Code Flow Timeout")
