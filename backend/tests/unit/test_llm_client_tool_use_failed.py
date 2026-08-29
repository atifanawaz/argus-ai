import httpx
import pytest

from app.core.exceptions import LLMProviderError
from app.core.llm_client import LLMClient, _is_tool_use_failed


_REAL_TOOL_USE_FAILED_BODY = {
    "error": {
        "message": "Failed to parse tool call arguments as JSON",
        "type": "invalid_request_error",
        "code": "tool_use_failed",
        "failed_generation": (
            '{"name": "query_logs", "arguments": {"level":"ERROR",'
            '"service":"checkout-api","since_seconds":3600,"limit":20"}"}'
        ),
    }
}


class TestIsToolUseFailed:
    def test_detects_real_tool_use_failed_body(self):
        response = httpx.Response(400, json=_REAL_TOOL_USE_FAILED_BODY)
        assert _is_tool_use_failed(response) is True

    def test_does_not_flag_unrelated_400_errors(self):
        response = httpx.Response(400, json={"error": {"message": "Invalid model", "code": "model_not_found"}})
        assert _is_tool_use_failed(response) is False

    def test_does_not_flag_malformed_body(self):
        response = httpx.Response(400, content=b"not json")
        assert _is_tool_use_failed(response) is False


class TestToolUseFailedRetry:
    @pytest.mark.asyncio
    async def test_retries_on_tool_use_failed_and_succeeds_on_next_attempt(self):
        call_count = {"n": 0}

        async def handler(request: httpx.Request) -> httpx.Response:
            call_count["n"] += 1
            if call_count["n"] == 1:
                return httpx.Response(400, json=_REAL_TOOL_USE_FAILED_BODY)
            return httpx.Response(200, json={
                "choices": [{
                    "message": {
                        "role": "assistant", "content": None,
                        "tool_calls": [{
                            "id": "call_1", "type": "function",
                            "function": {"name": "query_logs", "arguments": '{"service": "checkout-api"}'},
                        }],
                    },
                }],
                "usage": {"prompt_tokens": 100, "completion_tokens": 20},
            })

        client = LLMClient(api_key="fake-key", base_url="http://fake-groq")
        client._http = httpx.AsyncClient(transport=httpx.MockTransport(handler))

        response = await client.call(
            model="openai/gpt-oss-20b", system="sys", messages=[{"role": "user", "content": "hi"}],
            tools=[{"name": "query_logs", "description": "d", "input_schema": {"type": "object"}}],
            max_retries=3,
        )

        assert call_count["n"] == 2
        assert response.tool_calls[0]["name"] == "query_logs"

    @pytest.mark.asyncio
    async def test_raises_llm_provider_error_if_every_attempt_produces_malformed_json(self):
        async def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(400, json=_REAL_TOOL_USE_FAILED_BODY)

        client = LLMClient(api_key="fake-key", base_url="http://fake-groq")
        client._http = httpx.AsyncClient(transport=httpx.MockTransport(handler))

        with pytest.raises(LLMProviderError):
            await client.call(
                model="openai/gpt-oss-20b", system="sys", messages=[{"role": "user", "content": "hi"}], max_retries=3,
            )

    @pytest.mark.asyncio
    async def test_non_tool_use_failed_400_still_raises_immediately_no_retry(self):
        call_count = {"n": 0}

        async def handler(request: httpx.Request) -> httpx.Response:
            call_count["n"] += 1
            return httpx.Response(400, json={"error": {"message": "Invalid model", "code": "model_not_found"}})

        client = LLMClient(api_key="fake-key", base_url="http://fake-groq")
        client._http = httpx.AsyncClient(transport=httpx.MockTransport(handler))

        with pytest.raises(LLMProviderError):
            await client.call(
                model="does-not-exist", system="sys", messages=[{"role": "user", "content": "hi"}], max_retries=3,
            )
        assert call_count["n"] == 1