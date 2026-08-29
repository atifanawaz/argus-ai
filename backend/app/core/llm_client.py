"""
LLM client wrapper - Groq backend.

Talks to Groq's hosted, OpenAI-compatible chat completions API.

`agents/base.py` and every specialist agent build Anthropic-shaped message
content and tool schemas, because that's what Module 1 was built against
and it is frozen. This module is a translation layer: Anthropic-shaped
input in, OpenAI-compatible request out, response translated back into the
same `LLMResponse` shape the rest of the system already consumes.

Rate-limit handling: on a 429 response, this client reads Groq's
`Retry-After` header and sleeps for that exact duration before retrying,
rather than a fixed short exponential backoff. This matters specifically
for Groq's free tier: its per-minute rate-limit windows can require waits
of many seconds to low minutes to clear, and a fixed 1-2s backoff (correct
for transient 5xx errors) would retry into the same still-active rate
limit every time, guaranteeing failure. Honoring the server's own stated
wait time is what actually makes a 429 retry succeed.
"""
from __future__ import annotations

import asyncio
import json
import logging
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import httpx

from app.config import get_settings
from app.core.exceptions import LLMProviderError

logger = logging.getLogger("argus.llm_client")

_RETRYABLE_STATUS_CODES = {429, 500, 502, 503}
# Upper bound on how long we'll wait on a single retry even if the server asks for
# longer - keeps a single investigation from hanging indefinitely on one call while
# still giving a real rate-limit window a genuine chance to clear.
_MAX_RATE_LIMIT_WAIT_SECONDS = 30.0
# Groq's error code for malformed tool-call JSON emitted by the model itself (not a
# client bug - the model occasionally produces invalid JSON when formatting tool
# arguments, more often on smaller/faster models). This is a stochastic generation
# glitch: retrying the same request has a real chance of succeeding on the next
# sampling attempt, so it's treated as retryable even though Groq returns 400 for it.
_TOOL_USE_FAILED_CODE = "tool_use_failed"


@dataclass
class LLMResponse:
    text: str
    tool_calls: List[Dict[str, Any]] = field(default_factory=list)
    stop_reason: Optional[str] = None
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    model: str = ""


def _anthropic_tools_to_openai(tools: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    return [
        {
            "type": "function",
            "function": {
                "name": tool["name"],
                "description": tool["description"],
                "parameters": tool["input_schema"],
            },
        }
        for tool in tools
    ]


def _anthropic_messages_to_openai(messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    openai_messages: List[Dict[str, Any]] = []

    for message in messages:
        role = message["role"]
        content = message["content"]

        if isinstance(content, str):
            openai_messages.append({"role": role, "content": content})
            continue

        if role == "assistant":
            text_parts = [block["text"] for block in content if block.get("type") == "text"]
            tool_calls = [
                {
                    "id": block["id"],
                    "type": "function",
                    "function": {"name": block["name"], "arguments": json.dumps(block["input"])},
                }
                for block in content
                if block.get("type") == "tool_use"
            ]
            entry: Dict[str, Any] = {"role": "assistant", "content": "\n".join(text_parts) or None}
            if tool_calls:
                entry["tool_calls"] = tool_calls
            openai_messages.append(entry)
            continue

        tool_result_blocks = [block for block in content if block.get("type") == "tool_result"]
        if tool_result_blocks:
            for block in tool_result_blocks:
                openai_messages.append({
                    "role": "tool",
                    "tool_call_id": block["tool_use_id"],
                    "content": str(block.get("content", "")),
                })
            continue

        text_parts = [block.get("text", "") for block in content]
        openai_messages.append({"role": "user", "content": "\n".join(text_parts)})

    return openai_messages


def _parse_retry_after(response: httpx.Response) -> Optional[float]:
    """Parses Groq's `Retry-After` header (seconds, per RFC 9110) into a float.

    Falls back to scanning the JSON error body for a stated wait time (Groq's error
    messages sometimes state it in prose, e.g. "Please try again in 6m11.52s") if the
    header itself is absent or unparseable - better to try than to fall back to a
    fixed short backoff we already know is too short for a real rate-limit window.
    """
    header_value = response.headers.get("retry-after")
    if header_value:
        try:
            return float(header_value)
        except ValueError:
            pass

    try:
        detail = response.json()
        message = str(detail.get("error", {}).get("message", ""))
    except Exception:  # noqa: BLE001 - best-effort parse of an error body we don't control the shape of
        return None

    import re

    minutes_match = re.search(r"(\d+)m", message)
    seconds_match = re.search(r"(\d+(?:\.\d+)?)s", message)
    if minutes_match or seconds_match:
        minutes = float(minutes_match.group(1)) if minutes_match else 0.0
        seconds = float(seconds_match.group(1)) if seconds_match else 0.0
        return minutes * 60 + seconds

    return None


def _is_tool_use_failed(response: httpx.Response) -> bool:
    """True if this 400 is Groq's tool_use_failed error - the model generated
    syntactically invalid JSON for a tool call, not a genuine bad request."""
    try:
        detail = response.json()
    except Exception:  # noqa: BLE001 - best-effort parse of an error body we don't control the shape of
        return False
    return detail.get("error", {}).get("code") == _TOOL_USE_FAILED_CODE


class LLMClient:
    def __init__(self, api_key: Optional[str] = None, base_url: Optional[str] = None):
        settings = get_settings()
        self._api_key = api_key or settings.groq_api_key
        self._base_url = (base_url or settings.groq_base_url).rstrip("/")
        self._timeout = settings.agent_call_timeout_seconds
        self._max_tokens = settings.max_tokens_per_call
        self._http = httpx.AsyncClient(timeout=self._timeout)

    async def call(
        self,
        model: str,
        system: str,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        max_retries: int = 3,
    ) -> LLMResponse:
        payload: Dict[str, Any] = {
            "model": model,
            "messages": [{"role": "system", "content": system}, *_anthropic_messages_to_openai(messages)],
            "max_tokens": self._max_tokens,
        }
        if tools:
            payload["tools"] = _anthropic_tools_to_openai(tools)

        headers = {"Authorization": f"Bearer {self._api_key}", "Content-Type": "application/json"}
        last_error: Optional[Exception] = None

        for attempt in range(max_retries):
            try:
                response = await self._http.post(
                    f"{self._base_url}/chat/completions", json=payload, headers=headers,
                )
                response.raise_for_status()
                return self._to_llm_response(response.json(), model)

            except httpx.TimeoutException as exc:
                last_error = exc
                logger.warning("Groq call timed out (attempt %s/%s)", attempt + 1, max_retries)
                await asyncio.sleep(min(2 ** attempt, 8))

            except httpx.ConnectError as exc:
                last_error = exc
                logger.warning("Could not reach Groq (attempt %s/%s): %s", attempt + 1, max_retries, exc)
                await asyncio.sleep(min(2 ** attempt, 8))

            except httpx.HTTPStatusError as exc:
                last_error = exc

                if exc.response.status_code == 400 and _is_tool_use_failed(exc.response):
                    logger.warning(
                        "Groq rejected malformed tool-call JSON generated by the model (attempt %s/%s) - "
                        "retrying, since this is a stochastic generation glitch rather than a persistent error.",
                        attempt + 1, max_retries,
                    )
                    await asyncio.sleep(min(2 ** attempt, 8))
                    continue

                if exc.response.status_code not in _RETRYABLE_STATUS_CODES:
                    raise LLMProviderError(
                        f"Non-retryable Groq error {exc.response.status_code}: {exc.response.text}"
                    ) from exc

                if exc.response.status_code == 429:
                    wait_seconds = _parse_retry_after(exc.response)
                    if wait_seconds is not None:
                        wait_seconds = min(wait_seconds, _MAX_RATE_LIMIT_WAIT_SECONDS)
                        logger.warning(
                            "Groq free-tier rate limit hit (attempt %s/%s) - honoring server-specified "
                            "wait of %.1fs before retrying.",
                            attempt + 1, max_retries, wait_seconds,
                        )
                        await asyncio.sleep(wait_seconds)
                    else:
                        logger.warning(
                            "Groq free-tier rate limit hit (attempt %s/%s), no wait time in response - "
                            "using default backoff. Consider reducing concurrent investigations.",
                            attempt + 1, max_retries,
                        )
                        await asyncio.sleep(min(2 ** attempt, 8))
                else:
                    logger.warning(
                        "Retryable Groq error (status=%s, attempt %s/%s)",
                        exc.response.status_code, attempt + 1, max_retries,
                    )
                    await asyncio.sleep(min(2 ** attempt, 8))

        raise LLMProviderError(f"Groq call failed after {max_retries} attempts: {last_error}")

    @staticmethod
    def _to_llm_response(data: Dict[str, Any], model: str) -> LLMResponse:
        choice = (data.get("choices") or [{}])[0]
        message = choice.get("message", {}) or {}
        text = message.get("content") or ""

        raw_tool_calls = message.get("tool_calls") or []
        tool_calls: List[Dict[str, Any]] = []
        for call in raw_tool_calls:
            function = call.get("function", {}) or {}
            try:
                arguments = json.loads(function.get("arguments") or "{}")
            except json.JSONDecodeError:
                arguments = {}
            tool_calls.append({
                "id": call.get("id") or f"call_{uuid.uuid4().hex[:8]}",
                "name": function.get("name"),
                "input": arguments,
            })

        usage = data.get("usage", {}) or {}

        return LLMResponse(
            text=text,
            tool_calls=tool_calls,
            stop_reason="tool_use" if tool_calls else "end_turn",
            input_tokens=usage.get("prompt_tokens", 0),
            output_tokens=usage.get("completion_tokens", 0),
            cost_usd=0.0,
            model=model,
        )

    async def aclose(self) -> None:
        await self._http.aclose()


_client_singleton: Optional[LLMClient] = None


def get_llm_client() -> LLMClient:
    global _client_singleton
    if _client_singleton is None:
        _client_singleton = LLMClient()
    return _client_singleton