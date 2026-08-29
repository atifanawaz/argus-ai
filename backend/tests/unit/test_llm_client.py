
import json

import httpx
import pytest

from app.core.exceptions import LLMProviderError
from app.core.llm_client import (
    LLMClient,
    _anthropic_messages_to_openai,
    _anthropic_tools_to_openai,
)


class TestToolSchemaTranslation:
    def test_converts_anthropic_shape_to_openai_function_shape(self):
        anthropic_tools = [{
            "name": "query_logs",
            "description": "Search recent application logs.",
            "input_schema": {"type": "object", "properties": {"service": {"type": "string"}}, "required": []},
        }]

        openai_tools = _anthropic_tools_to_openai(anthropic_tools)

        assert openai_tools == [{
            "type": "function",
            "function": {
                "name": "query_logs",
                "description": "Search recent application logs.",
                "parameters": {"type": "object", "properties": {"service": {"type": "string"}}, "required": []},
            },
        }]

    def test_translates_multiple_tools_independently(self):
        anthropic_tools = [
            {"name": "tool_a", "description": "A", "input_schema": {"type": "object"}},
            {"name": "tool_b", "description": "B", "input_schema": {"type": "object"}},
        ]
        openai_tools = _anthropic_tools_to_openai(anthropic_tools)
        assert [t["function"]["name"] for t in openai_tools] == ["tool_a", "tool_b"]


class TestMessageTranslation:
    def test_plain_string_content_passes_through(self):
        messages = [{"role": "user", "content": "Investigate checkout-api."}]
        result = _anthropic_messages_to_openai(messages)
        assert result == [{"role": "user", "content": "Investigate checkout-api."}]

    def test_assistant_text_block_becomes_plain_content(self):
        messages = [{"role": "assistant", "content": [{"type": "text", "text": "Checking logs now."}]}]
        result = _anthropic_messages_to_openai(messages)
        assert result == [{"role": "assistant", "content": "Checking logs now."}]

    def test_assistant_tool_use_block_preserves_id_and_stringifies_arguments(self):
        messages = [{
            "role": "assistant",
            "content": [
                {"type": "text", "text": "Let me check."},
                {"type": "tool_use", "id": "toolu_123", "name": "query_logs", "input": {"service": "checkout-api"}},
            ],
        }]
        result = _anthropic_messages_to_openai(messages)
        assert result == [{
            "role": "assistant",
            "content": "Let me check.",
            "tool_calls": [{
                "id": "toolu_123",
                "type": "function",
                "function": {"name": "query_logs", "arguments": json.dumps({"service": "checkout-api"})},
            }],
        }]

    def test_user_tool_result_block_becomes_tool_role_message_with_matching_id(self):
        messages = [{
            "role": "user",
            "content": [{"type": "tool_result", "tool_use_id": "toolu_123", "content": '{"count": 1}'}],
        }]
        result = _anthropic_messages_to_openai(messages)
        assert result == [{"role": "tool", "tool_call_id": "toolu_123", "content": '{"count": 1}'}]

    def test_multiple_tool_results_preserve_distinct_ids(self):
        messages = [{
            "role": "user",
            "content": [
                {"type": "tool_result", "tool_use_id": "toolu_1", "content": "result 1"},
                {"type": "tool_result", "tool_use_id": "toolu_2", "content": "result 2"},
            ],
        }]
        result = _anthropic_messages_to_openai(messages)
        assert result == [
            {"role": "tool", "tool_call_id": "toolu_1", "content": "result 1"},
            {"role": "tool", "tool_call_id": "toolu_2", "content": "result 2"},
        ]

    def test_full_multi_turn_conversation_preserves_id_correlation(self):
        messages = [
            {"role": "user", "content": "Investigate checkout-api."},
            {"role": "assistant", "content": [
                {"type": "text", "text": "Checking."},
                {"type": "tool_use", "id": "t1", "name": "query_logs", "input": {"service": "checkout-api"}},
            ]},
            {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1", "content": "no errors found"}]},
        ]
        result = _anthropic_messages_to_openai(messages)
        assert len(result) == 3
        assistant_tool_call_id = result[1]["tool_calls"][0]["id"]
        tool_result_call_id = result[2]["tool_call_id"]
        assert assistant_tool_call_id == tool_result_call_id == "t1"


class TestLLMClientCall:
    @pytest.mark.asyncio
    async def test_parses_text_only_response(self):
        async def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={
                "choices": [{"message": {"role": "assistant", "content": "The root cause is a database timeout."}, "finish_reason": "stop"}],
                "usage": {"prompt_tokens": 120, "completion_tokens": 40},
            })

        client = LLMClient(api_key="fake-key", base_url="http://fake-groq")
        client._http = httpx.AsyncClient(transport=httpx.MockTransport(handler))

        response = await client.call(model="llama-3.1-8b-instant", system="You are an agent.", messages=[{"role": "user", "content": "hi"}])

        assert response.text == "The root cause is a database timeout."
        assert response.tool_calls == []
        assert response.stop_reason == "end_turn"
        assert response.input_tokens == 120
        assert response.output_tokens == 40
        assert response.cost_usd == 0.0

    @pytest.mark.asyncio
    async def test_parses_tool_call_response_and_deserializes_arguments(self):
        async def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={
                "choices": [{
                    "message": {
                        "role": "assistant", "content": None,
                        "tool_calls": [{
                            "id": "call_abc123", "type": "function",
                            "function": {"name": "query_logs", "arguments": json.dumps({"service": "checkout-api"})},
                        }],
                    },
                    "finish_reason": "tool_calls",
                }],
                "usage": {"prompt_tokens": 80, "completion_tokens": 10},
            })

        client = LLMClient(api_key="fake-key", base_url="http://fake-groq")
        client._http = httpx.AsyncClient(transport=httpx.MockTransport(handler))

        response = await client.call(
            model="llama-3.1-8b-instant", system="sys", messages=[{"role": "user", "content": "hi"}],
            tools=[{"name": "query_logs", "description": "d", "input_schema": {"type": "object"}}],
        )

        assert response.stop_reason == "tool_use"
        assert len(response.tool_calls) == 1
        assert response.tool_calls[0]["id"] == "call_abc123"
        assert response.tool_calls[0]["name"] == "query_logs"
        assert response.tool_calls[0]["input"] == {"service": "checkout-api"}

    @pytest.mark.asyncio
    async def test_sends_bearer_auth_header(self):
        captured_headers = {}

        async def handler(request: httpx.Request) -> httpx.Response:
            captured_headers.update(request.headers)
            return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}], "usage": {}})

        client = LLMClient(api_key="my-secret-groq-key", base_url="http://fake-groq")
        client._http = httpx.AsyncClient(transport=httpx.MockTransport(handler))

        await client.call(model="llama-3.1-8b-instant", system="sys", messages=[{"role": "user", "content": "hi"}])
        assert captured_headers.get("authorization") == "Bearer my-secret-groq-key"

    @pytest.mark.asyncio
    async def test_includes_tools_in_payload_only_when_provided(self):
        captured_payload = {}

        async def handler(request: httpx.Request) -> httpx.Response:
            captured_payload.update(json.loads(request.content))
            return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}], "usage": {}})

        client = LLMClient(api_key="fake-key", base_url="http://fake-groq")
        client._http = httpx.AsyncClient(transport=httpx.MockTransport(handler))

        await client.call(model="llama-3.1-8b-instant", system="sys", messages=[{"role": "user", "content": "hi"}])
        assert "tools" not in captured_payload

        await client.call(
            model="llama-3.1-8b-instant", system="sys", messages=[{"role": "user", "content": "hi"}],
            tools=[{"name": "t", "description": "d", "input_schema": {"type": "object"}}],
        )
        assert "tools" in captured_payload

    @pytest.mark.asyncio
    async def test_raises_llm_provider_error_after_exhausting_retries_on_connection_failure(self):
        async def handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("connection refused", request=request)

        client = LLMClient(api_key="fake-key", base_url="http://fake-groq")
        client._http = httpx.AsyncClient(transport=httpx.MockTransport(handler))

        with pytest.raises(LLMProviderError):
            await client.call(model="llama-3.1-8b-instant", system="sys", messages=[{"role": "user", "content": "hi"}], max_retries=2)

    @pytest.mark.asyncio
    async def test_recovers_after_rate_limit_within_retry_budget(self):
        call_count = {"n": 0}

        async def handler(request: httpx.Request) -> httpx.Response:
            call_count["n"] += 1
            if call_count["n"] == 1:
                return httpx.Response(429, json={"error": "rate limit exceeded"})
            return httpx.Response(200, json={"choices": [{"message": {"content": "recovered"}}], "usage": {}})

        client = LLMClient(api_key="fake-key", base_url="http://fake-groq")
        client._http = httpx.AsyncClient(transport=httpx.MockTransport(handler))

        response = await client.call(model="llama-3.1-8b-instant", system="sys", messages=[{"role": "user", "content": "hi"}], max_retries=3)
        assert response.text == "recovered"
        assert call_count["n"] == 2

    @pytest.mark.asyncio
    async def test_non_retryable_status_raises_immediately(self):
        call_count = {"n": 0}

        async def handler(request: httpx.Request) -> httpx.Response:
            call_count["n"] += 1
            return httpx.Response(401, json={"error": "invalid API key"})

        client = LLMClient(api_key="bad-key", base_url="http://fake-groq")
        client._http = httpx.AsyncClient(transport=httpx.MockTransport(handler))

        with pytest.raises(LLMProviderError):
            await client.call(model="llama-3.1-8b-instant", system="sys", messages=[{"role": "user", "content": "hi"}], max_retries=3)
        assert call_count["n"] == 1
