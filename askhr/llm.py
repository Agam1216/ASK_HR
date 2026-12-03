"""Chat-model client for the configured endpoint (Anthropic Messages or OpenAI-compatible).

The endpoint, key and model come only from the contract variables. India-based
employees are routed to the Central India endpoint when it is configured
(ADR-006).
"""
from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass
from typing import Any

import httpx

from . import tracing
from .config import Settings


class LLMError(Exception):
    def __init__(self, kind: str, message: str = "") -> None:
        super().__init__(f"{kind}: {message}")
        self.kind = kind


@dataclass
class LLMResult:
    text: str
    input_tokens: int = 0
    output_tokens: int = 0
    model: str = ""


@dataclass
class Endpoint:
    label: str
    base_url: str
    api_key: str


class LLMClient:
    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.settings = settings
        self.transport = transport
        self._client: httpx.AsyncClient | None = None
        cfg = settings.cfg
        self.timeout = float(cfg("llm", "timeout_seconds", default=20))
        self.retries = int(cfg("llm", "retries", default=1))
        self.anthropic_version = str(cfg("llm", "anthropic_version", default="2023-06-01"))
        self.router_model = cfg("llm", "router_model", default=None)
        self.india_residency = bool(cfg("llm", "india_residency", default=True))
        self.india_fallback = bool(cfg("llm", "india_fallback_to_global", default=False))

    @property
    def configured(self) -> bool:
        s = self.settings
        return bool(s.llm_base_url and s.llm_api_key and s.llm_model)

    def _http(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(transport=self.transport)
        return self._client

    async def aclose(self) -> None:
        if self._client is not None:
            await self._client.aclose()

    def endpoints_for(self, country: str | None) -> list[Endpoint]:
        s = self.settings
        main = Endpoint("global", s.llm_base_url, s.llm_api_key)
        if country == "IN" and self.india_residency and s.cin_configured:
            cin = Endpoint("central_india", s.llm_cin_base_url, s.llm_cin_api_key)
            return [cin, main] if self.india_fallback else [cin]
        return [main]

    def model_for(self, purpose: str) -> str:
        if purpose == "router" and self.router_model:
            return str(self.router_model)
        return self.settings.llm_model

    async def complete(self, *, system: str, messages: list[dict[str, str]], max_tokens: int,
                       purpose: str, country: str | None) -> LLMResult:
        if not self.configured:
            raise LLMError("not_configured", "LLM_BASE_URL, LLM_API_KEY and LLM_MODEL are required")
        last: LLMError | None = None
        for ep in self.endpoints_for(country):
            try:
                return await self._complete_on(ep, system, messages, max_tokens, purpose)
            except LLMError as exc:
                last = exc
        assert last is not None
        raise last

    async def _complete_on(self, ep: Endpoint, system: str, messages: list[dict[str, str]],
                           max_tokens: int, purpose: str) -> LLMResult:
        model = self.model_for(purpose)
        provider = self.settings.llm_provider
        sp = tracing.span(f"llm.{purpose}", model=model, endpoint=ep.label, provider=provider)
        attempt = 0
        while True:
            try:
                if provider == "openai":
                    result = await self._openai(ep, model, system, messages, max_tokens)
                else:
                    result = await self._anthropic(ep, model, system, messages, max_tokens)
                sp.end(input_tokens=result.input_tokens, output_tokens=result.output_tokens, attempts=attempt + 1)
                return result
            except LLMError as exc:
                retryable = exc.kind in ("timeout", "rate_limited", "server_error", "connection")
                if not retryable or attempt >= self.retries:
                    sp.end(error=exc.kind, attempts=attempt + 1)
                    raise
            await asyncio.sleep(0.5 * (attempt + 1))
            attempt += 1

    async def _post(self, url: str, headers: dict[str, str], body: dict[str, Any]) -> dict[str, Any]:
        try:
            resp = await self._http().post(url, headers=headers, json=body,
                                           timeout=httpx.Timeout(self.timeout, connect=5.0))
        except httpx.TimeoutException as exc:
            raise LLMError("timeout", type(exc).__name__) from exc
        except httpx.HTTPError as exc:
            raise LLMError("connection", type(exc).__name__) from exc
        if resp.status_code == 429:
            raise LLMError("rate_limited", "429")
        if resp.status_code >= 500 or resp.status_code == 529:
            raise LLMError("server_error", str(resp.status_code))
        if resp.status_code >= 400:
            raise LLMError("client_error", str(resp.status_code))
        try:
            return resp.json()
        except ValueError as exc:
            raise LLMError("bad_response", "invalid JSON") from exc

    async def _anthropic(self, ep: Endpoint, model: str, system: str, messages: list[dict[str, str]],
                         max_tokens: int) -> LLMResult:
        base = ep.base_url.rstrip("/")
        url = f"{base}/messages" if base.endswith("/v1") else f"{base}/v1/messages"
        headers = {"x-api-key": ep.api_key, "anthropic-version": self.anthropic_version,
                   "content-type": "application/json"}
        body = {"model": model, "max_tokens": max_tokens, "temperature": 0, "system": system,
                "messages": messages}
        data = await self._post(url, headers, body)
        text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
        usage = data.get("usage") or {}
        return LLMResult(text=text, model=model,
                         input_tokens=int(usage.get("input_tokens", 0) or 0)
                         + int(usage.get("cache_read_input_tokens", 0) or 0)
                         + int(usage.get("cache_creation_input_tokens", 0) or 0),
                         output_tokens=int(usage.get("output_tokens", 0) or 0))

    async def _openai(self, ep: Endpoint, model: str, system: str, messages: list[dict[str, str]],
                      max_tokens: int) -> LLMResult:
        base = ep.base_url.rstrip("/")
        url = f"{base}/chat/completions" if base.endswith("/v1") else f"{base}/v1/chat/completions"
        headers = {"Authorization": f"Bearer {ep.api_key}", "content-type": "application/json"}
        body = {"model": model, "max_tokens": max_tokens, "temperature": 0,
                "messages": [{"role": "system", "content": system}, *messages]}
        data = await self._post(url, headers, body)
        try:
            text = data["choices"][0]["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError("bad_response", "no choices") from exc
        usage = data.get("usage") or {}
        return LLMResult(text=text, model=model, input_tokens=int(usage.get("prompt_tokens", 0) or 0),
                         output_tokens=int(usage.get("completion_tokens", 0) or 0))


def parse_json_object(text: str) -> dict[str, Any] | None:
    """Return the first JSON object in a model reply, tolerating code fences."""
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
    try:
        obj = json.loads(text)
        return obj if isinstance(obj, dict) else None
    except ValueError:
        pass
    start = text.find("{")
    while start != -1:
        depth = 0
        in_str = False
        esc = False
        for i in range(start, len(text)):
            ch = text[i]
            if in_str:
                if esc:
                    esc = False
                elif ch == "\\":
                    esc = True
                elif ch == '"':
                    in_str = False
                continue
            if ch == '"':
                in_str = True
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    try:
                        obj = json.loads(text[start:i + 1])
                        return obj if isinstance(obj, dict) else None
                    except ValueError:
                        break
        start = text.find("{", start + 1)
    return None
