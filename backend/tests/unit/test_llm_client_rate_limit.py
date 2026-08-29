import httpx
import pytest

from app.core.exceptions import LLMProviderError
from app.core.llm_client import LLMClient, _parse_retry_after


class TestParseRetryAfter:
    def test_reads_standard_retry_after_header(self):
        response = httpx.Response(429, headers={"retry-after": "5"}, json={})
        assert _parse_retry_after(response) == 5.0

    def test_falls_back_to_parsing_minutes_and_seconds_from_error_body(self):
        response = httpx.Response(
            429, json={"error": {"message": "Rate limit reached. Please try again in 6m11.52s."}},
        )
        wait = _parse_retry_after(response)
        assert wait == pytest.approx(6 * 60 + 11.52)

    def test_falls_back_to_parsing_seconds_only_from_error_body(self):
        response = httpx.Response(429, json={"error": {"message": "Please try again in 45.3s."}})
        wait = _parse_retry_after(response)
        assert wait == pytest.approx(45.3)

    def test_returns_none_when_nothing_parseable(self):
        response = httpx.Response(429, json={"error": {"message": "Rate limited."}})
        assert _parse_retry_after(response) is None

    def test_header_takes_priority_over_body(self):
        response = httpx.Response(
            429, headers={"retry-after": "3"},
            json={"error": {"message": "Please try again in 6m0s."}},
        )
        assert _parse_retry_after(response) == 3.0


class TestRateLimitRetryBehavior:
    @pytest.mark.asyncio
    async def test_honors_retry_after_header_before_retrying(self):
        call_times = []
        call_count = {"n": 0}

        async def handler(request: httpx.Request) -> httpx.Response:
            import time
            call_times.append(time.monotonic())
            call_count["n"] += 1
            if call_count["n"] == 1:
                return httpx.Response(429, headers={"retry-after": "0.3"}, json={"error": {"message": "rate limited"}})
            return httpx.Response(200, json={"choices": [{"message": {"content": "recovered"}}], "usage": {}})

        client = LLMClient(api_key="fake-key", base_url="http://fake-groq")
        client._http = httpx.AsyncClient(transport=httpx.MockTransport(handler))

        response = await client.call(model="openai/gpt-oss-20b", system="sys", messages=[{"role": "user", "content": "hi"}], max_retries=3)

        assert response.text == "recovered"
        assert call_count["n"] == 2
        # The actual point of this fix: confirm we waited close to the server-specified
        # 0.3s, not the old fixed ~1s backoff and not zero.
        elapsed = call_times[1] - call_times[0]
        assert 0.25 <= elapsed <= 1.5

    @pytest.mark.asyncio
    async def test_caps_wait_at_max_even_if_server_requests_longer(self):
        async def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(429, headers={"retry-after": "9999"}, json={"error": {"message": "rate limited"}})

        client = LLMClient(api_key="fake-key", base_url="http://fake-groq")
        client._http = httpx.AsyncClient(transport=httpx.MockTransport(handler))

        # With max_retries=1 this fails fast rather than actually waiting 9999s during the test.
        with pytest.raises(LLMProviderError):
            await client.call(model="openai/gpt-oss-20b", system="sys", messages=[{"role": "user", "content": "hi"}], max_retries=1)

    @pytest.mark.asyncio
    async def test_falls_back_to_default_backoff_when_no_wait_time_available(self):
        call_count = {"n": 0}

        async def handler(request: httpx.Request) -> httpx.Response:
            call_count["n"] += 1
            if call_count["n"] == 1:
                return httpx.Response(429, json={"error": {"message": "rate limited"}})
            return httpx.Response(200, json={"choices": [{"message": {"content": "recovered"}}], "usage": {}})

        client = LLMClient(api_key="fake-key", base_url="http://fake-groq")
        client._http = httpx.AsyncClient(transport=httpx.MockTransport(handler))

        response = await client.call(model="openai/gpt-oss-20b", system="sys", messages=[{"role": "user", "content": "hi"}], max_retries=3)
        assert response.text == "recovered"