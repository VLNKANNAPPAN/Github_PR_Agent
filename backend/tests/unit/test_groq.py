import json

import httpx
import pytest
from app.agent.llm_client import (
    GroqClient,
    ProviderError,
    create_llm_client,
    duration_seconds,
    strict_schema,
)
from app.core.config import Settings
from app.schemas.finding import AgentOutput
from app.utils.redaction import Redactor


def settings():
    return Settings(_env_file=None, llm_provider="groq", groq_api_key="mock-only")


async def test_groq_native_tools_and_strict_json_are_separate_requests():
    requests = []

    def handler(request):
        payload = json.loads(request.content)
        requests.append(payload)
        assert request.headers["authorization"] == "Bearer mock-only"
        if len(requests) == 1:
            assert "tools" in payload and "response_format" not in payload
            assert payload["tool_choice"]["function"]["name"] == "get_changed_files"
            assert "strict" not in payload["tools"][0]["function"]
            message = {
                "content": None,
                "tool_calls": [
                    {
                        "id": "context_1",
                        "function": {"name": "get_changed_files", "arguments": "{}"},
                    }
                ],
            }
        else:
            assert "tools" not in payload and payload["response_format"]["json_schema"]["strict"]
            assert payload["response_format"]["json_schema"]["schema"]["$defs"]["Source"][
                "enum"
            ] == ["LLM"]
            message = {"content": '{"summary":"Review complete","findings":[]}'}
        return httpx.Response(
            200,
            json={
                "choices": [{"finish_reason": "stop", "message": message}],
                "usage": {"total_tokens": 10},
            },
        )

    client = GroqClient(settings(), httpx.MockTransport(handler))
    messages = [{"role": "user", "content": "Synthetic diff"}]
    tool = {
        "type": "function",
        "function": {
            "name": "get_changed_files",
            "strict": True,
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    }
    response = await client.complete(messages, [tool], 512)
    assert response.tool_calls[0].name == "get_changed_files"
    final = await client.finalize(messages, 512)
    assert AgentOutput.model_validate_json(final.content).findings == []


def test_schema_preserves_title_property_and_removes_only_schema_keywords():
    schema = strict_schema(AgentOutput.model_json_schema())
    assert "title" in schema["$defs"]["FindingDraft"]["properties"]
    assert "title" in schema["$defs"]["FindingDraft"]["required"]
    assert "maxLength" not in schema["$defs"]["FindingDraft"]["properties"]["title"]


async def test_groq_error_does_not_echo_provider_body():
    client = GroqClient(
        settings(),
        httpx.MockTransport(
            lambda _: httpx.Response(401, json={"error": {"message": "credential-do-not-echo"}})
        ),
    )
    with pytest.raises(ProviderError) as exc:
        await client.finalize([], 512)
    assert exc.value.code == "authentication" and "credential-do-not-echo" not in str(exc.value)


def test_groq_key_redaction_and_provider_factory():
    value = "gsk_" + "x" * 40
    assert value not in Redactor().redact("Credential: " + value)
    assert isinstance(create_llm_client(settings()), GroqClient)


def test_production_configuration_fails_closed():
    with pytest.raises(ValueError):
        Settings(_env_file=None, environment="production", llm_provider="offline")


async def test_groq_retries_transient_rate_limit_and_bounds_attempts(monkeypatch):
    delays = []
    calls = []

    async def sleep(delay):
        delays.append(delay)

    monkeypatch.setattr("app.agent.llm_client.asyncio.sleep", sleep)

    def handler(request):
        calls.append(request)
        return httpx.Response(
            429,
            headers={"retry-after": "120"},
            json={
                "error": {"code": "rate_limit_exceeded", "message": "private upstream diagnostic"}
            },
        )

    with pytest.raises(ProviderError) as error:
        await GroqClient(settings(), httpx.MockTransport(handler)).finalize([], 512)
    assert len(calls) == 3 and delays == [60, 60]
    assert error.value.code == "rate_limit_exceeded" and "private" not in str(error.value)


@pytest.mark.parametrize("limit", ["tokens per day (TPD)", "requests per day (RPD)"])
async def test_daily_quota_stops_retries_shares_cooldown_and_recovers(monkeypatch, limit):
    clock = [0.0]
    calls = []
    monkeypatch.setattr("app.agent.llm_client.monotonic", lambda: clock[0])

    def handle(request):
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(
                429,
                json={
                    "error": {
                        "code": "rate_limit_exceeded",
                        "message": f"Private account exhausted {limit}. Please try again in 2m5s.",
                    }
                },
            )
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"content": '{"summary":"Done","findings":[]}'},
                    }
                ],
                "usage": {"total_tokens": 1},
            },
        )

    client = GroqClient(settings(), httpx.MockTransport(handle))
    for _ in range(2):
        with pytest.raises(ProviderError) as error:
            await client.finalize([], 512)
        assert error.value.code == "daily_quota_exhausted" and "Private" not in str(error.value)
    assert len(calls) == 1 and client.quota_reset_at == 125
    clock[0] = 126
    assert (await client.finalize([], 512)).token_usage == 1 and len(calls) == 2


@pytest.mark.parametrize(
    "duration,seconds", [("1m2.5s", 62.5), ("9ms", 0.009), ("1h", 3600), ("invalid", 0)]
)
def test_rate_limit_duration_units(duration, seconds):
    assert duration_seconds(duration) == pytest.approx(seconds)


async def test_oversized_provider_error_is_bounded():
    client = GroqClient(
        settings(), httpx.MockTransport(lambda _: httpx.Response(400, content=b"x" * 20_001))
    )
    with pytest.raises(ProviderError, match="Oversized"):
        await client.finalize([], 512)
