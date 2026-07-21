"""
LLM client wrapper.

Wraps the Anthropic Messages API with:
  - bounded retries with exponential backoff on transient errors
  - a hard per-call timeout
  - automatic cost metering via `cost_tracker`
  - a uniform return type (`LLMResponse`) so agents never touch the raw SDK
    response shape, which keeps agent code testable with a fake client.
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

import anthropic
from anthropic import APIError, APIStatusError, APITimeoutError

from app.config import get_settings
from app.core.cost_tracker import estimate_cost
from app.core.exceptions import LLMProviderError

logger = logging.getLogger("argus.llm_client")

_RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 529}


@dataclass
class LLMResponse:
    text: str
    tool_calls: List[Dict[str, Any]] = field(default_factory=list)
    stop_reason: Optional[str] = None
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    model: str = ""


class LLMClient:
    """One instance is shared across the process; the underlying SDK client is thread-safe."""

    def __init__(self, api_key: Optional[str] = None):
        settings = get_settings()
        self._client = anthropic.AsyncAnthropic(api_key=api_key or settings.anthropic_api_key)
        self._timeout = settings.agent_call_timeout_seconds
        self._max_tokens = settings.max_tokens_per_call

    async def call(
        self,
        model: str,
        system: str,
        messages: List[Dict[str, Any]],
        tools: Optional[List[Dict[str, Any]]] = None,
        max_retries: int = 3,
    ) -> LLMResponse:
        last_error: Optional[Exception] = None

        for attempt in range(max_retries):
            try:
                response = await asyncio.wait_for(
                    self._client.messages.create(
                        model=model,
                        system=system,
                        messages=messages,
                        max_tokens=self._max_tokens,
                        tools=tools or anthropic.NOT_GIVEN,
                    ),
                    timeout=self._timeout,
                )
                return self._to_llm_response(response, model)

            except APITimeoutError as exc:
                last_error = exc
                logger.warning("LLM call timed out (attempt %s/%s)", attempt + 1, max_retries)

            except APIStatusError as exc:
                last_error = exc
                if exc.status_code not in _RETRYABLE_STATUS_CODES:
                    raise LLMProviderError(f"Non-retryable API error {exc.status_code}: {exc.message}") from exc
                logger.warning(
                    "Retryable LLM error (status=%s, attempt %s/%s)", exc.status_code, attempt + 1, max_retries
                )

            except APIError as exc:
                last_error = exc
                logger.warning("LLM API error (attempt %s/%s): %s", attempt + 1, max_retries, exc)

            await asyncio.sleep(min(2 ** attempt, 8))

        raise LLMProviderError(f"LLM call failed after {max_retries} attempts: {last_error}")

    @staticmethod
    def _to_llm_response(response: Any, model: str) -> LLMResponse:
        text_parts: List[str] = []
        tool_calls: List[Dict[str, Any]] = []

        for block in response.content:
            if block.type == "text":
                text_parts.append(block.text)
            elif block.type == "tool_use":
                tool_calls.append({"id": block.id, "name": block.name, "input": block.input})

        input_tokens = response.usage.input_tokens
        output_tokens = response.usage.output_tokens

        return LLMResponse(
            text="\n".join(text_parts),
            tool_calls=tool_calls,
            stop_reason=response.stop_reason,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_usd=estimate_cost(model, input_tokens, output_tokens),
            model=model,
        )


_client_singleton: Optional[LLMClient] = None


def get_llm_client() -> LLMClient:
    global _client_singleton
    if _client_singleton is None:
        _client_singleton = LLMClient()
    return _client_singleton
