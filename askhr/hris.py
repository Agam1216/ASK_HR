"""Client for Corvane HRIS v2 (client/hris-api.md) with timeouts and retries (ADR-008).

Paths are built only from the employee_id the portal supplied for this turn.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any
from urllib.parse import quote

import httpx

from . import tracing
from .config import Settings


class HRISError(Exception):
    """An HRIS call that did not succeed.

    kind: not_configured | not_found | unauthorized | validation | bad_request |
          timeout | upstream_timeout | unavailable | unknown
    """

    def __init__(self, kind: str, message: str = "", status: int | None = None,
                 field: str | None = None, maybe_applied: bool = False) -> None:
        super().__init__(f"{kind}: {message}")
        self.kind = kind
        self.message = message
        self.status = status
        self.field = field
        self.maybe_applied = maybe_applied


@dataclass
class HRISClient:
    settings: Settings
    transport: httpx.AsyncBaseTransport | None = None

    def __post_init__(self) -> None:
        cfg = self.settings.cfg
        self._read_timeout = float(cfg("hris", "read_timeout_seconds", default=8))
        self._write_timeout = float(cfg("hris", "write_timeout_seconds", default=10))
        self._connect_timeout = float(cfg("hris", "connect_timeout_seconds", default=3))
        self._read_retries = int(cfg("hris", "read_retries", default=2))
        self._write_retries = int(cfg("hris", "write_retries", default=2))
        self._backoff = float(cfg("hris", "backoff_seconds", default=0.4))
        self._client: httpx.AsyncClient | None = None

    def _http(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(transport=self.transport)
        return self._client

    async def aclose(self) -> None:
        if self._client is not None:
            await self._client.aclose()

    @staticmethod
    def _path(employee_id: str, suffix: str = "") -> str:
        return f"/api/v2/employees/{quote(employee_id, safe='')}{suffix}"

    async def _request(self, method: str, path: str, span_name: str,
                       json_body: dict[str, Any] | None = None) -> Any:
        if not self.settings.hris_base_url:
            raise HRISError("not_configured", "HRIS_BASE_URL is not set")
        is_write = method != "GET"
        retries = self._write_retries if is_write else self._read_retries
        timeout = httpx.Timeout(self._write_timeout if is_write else self._read_timeout,
                                connect=self._connect_timeout)
        headers = {"X-API-Key": self.settings.hris_api_key, "Accept": "application/json"}
        sp = tracing.span(span_name, method=method)
        attempt = 0
        last: HRISError | None = None
        while True:
            try:
                resp = await self._http().request(method, self.settings.hris_base_url + path,
                                                  headers=headers, json=json_body, timeout=timeout)
            except httpx.ConnectError as exc:
                # Nothing reached the server: safe to retry reads and writes.
                last = HRISError("unavailable", f"connection error: {type(exc).__name__}")
            except httpx.TimeoutException as exc:
                if is_write and not isinstance(exc, httpx.ConnectTimeout):
                    # The write may have been processed: do not retry (ADR-008).
                    sp.end(error="timeout", attempts=attempt + 1)
                    raise HRISError("timeout", "HRIS did not answer in time", maybe_applied=True) from exc
                last = HRISError("timeout", "HRIS did not answer in time")
            except httpx.HTTPError as exc:
                last = HRISError("unavailable", type(exc).__name__)
            else:
                if resp.status_code < 300:
                    sp.end(status=resp.status_code, attempts=attempt + 1)
                    try:
                        return resp.json()
                    except ValueError as exc:
                        raise HRISError("unknown", "invalid JSON from HRIS", resp.status_code) from exc
                err = _error_from(resp)
                retryable = resp.status_code == 504 or (not is_write and resp.status_code >= 500)
                if not retryable:
                    sp.end(error=err.kind, status=resp.status_code, attempts=attempt + 1)
                    raise err
                last = err
            if attempt >= retries:
                sp.end(error=last.kind, attempts=attempt + 1)
                raise last
            await asyncio.sleep(self._backoff * (2 ** attempt))
            attempt += 1

    async def get_profile(self, employee_id: str) -> dict[str, Any]:
        return await self._request("GET", self._path(employee_id), "hris.get_profile")

    async def get_leave_balance(self, employee_id: str) -> dict[str, Any]:
        return await self._request("GET", self._path(employee_id, "/leave-balance"), "hris.get_leave_balance")

    async def create_leave_request(self, employee_id: str, leave_type: str, start: str, end: str) -> dict[str, Any]:
        body = {"type": leave_type, "start": start, "end": end}
        return await self._request("POST", self._path(employee_id, "/leave-requests"),
                                   "hris.create_leave_request", body)

    async def update_emergency_contact(self, employee_id: str, name: str, relationship: str,
                                       phone: str) -> dict[str, Any]:
        body = {"name": name, "relationship": relationship, "phone": phone}
        return await self._request("PATCH", self._path(employee_id, "/emergency-contact"),
                                   "hris.update_emergency_contact", body)


_KIND = {400: "bad_request", 401: "unauthorized", 403: "unauthorized", 404: "not_found",
         422: "validation", 504: "upstream_timeout"}


def _error_from(resp: httpx.Response) -> HRISError:
    message = ""
    try:
        body = resp.json()
        message = str(body.get("message", "")) if isinstance(body, dict) else ""
    except ValueError:
        pass
    kind = _KIND.get(resp.status_code, "unavailable" if resp.status_code >= 500 else "unknown")
    field = None
    if kind == "validation" and "'" in message:
        parts = message.split("'")
        if len(parts) >= 3:
            field = parts[1]
    return HRISError(kind, message, resp.status_code, field)
