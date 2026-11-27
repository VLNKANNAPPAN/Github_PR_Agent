import json

import httpx
import pytest
from app.agent.llm_client import OpenAIClient, ProviderError
from app.core.config import Settings


def settings():
    return Settings(
        _env_file=None,
        llm_provider="openai",
        openai_api_key="mock-only",
        openai_base_url="https://provider.test/v1",
    )


async def test_native_tools_and_structured_output():
    def handler(request):
        data = json.loads(request.content)
        assert data["response_format"]["json_schema"]["strict"]
        assert data["tools"][0]["function"]["name"] == "get_changed_files"
        assert data["max_completion_tokens"] == 100
        assert request.headers["authorization"] == "Bearer mock-only"
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "finish_reason": "tool_calls",
                        "message": {
                            "content": None,
                            "tool_calls": [
                                {
                                    "id": "call_1",
                                    "function": {"name": "get_changed_files", "arguments": "{}"},
                                }
                            ],
                        },
                    }
                ],
                "usage": {"total_tokens": 50},
            },
        )

    client = OpenAIClient(settings(), httpx.MockTransport(handler))
    result = await client.complete(
        [], [{"type": "function", "function": {"name": "get_changed_files"}}], 100
    )
    assert result.tool_calls[0].name == "get_changed_files" and result.token_usage == 50


async def test_transient_retry():
    calls = []

    def handler(request):
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(429, json={"error": "transient"})
        return httpx.Response(
            200,
            json={
                "choices": [{"finish_reason": "stop", "message": {"content": "{}"}}],
                "usage": {"total_tokens": 10},
            },
        )

    result = await OpenAIClient(settings(), httpx.MockTransport(handler)).complete([], [], 100)
    assert result.token_usage == 10 and len(calls) == 2


@pytest.mark.parametrize(
    "status,body",
    [
        (401, {"error": "secret provider message"}),
        (200, {"unexpected": "body"}),
        (200, {"choices": [{"finish_reason": "length", "message": {"content": "partial"}}]}),
        (200, {"choices": [{"finish_reason": "stop", "message": {"refusal": "cannot"}}]}),
    ],
)
async def test_safe_provider_errors(status, body):
    client = OpenAIClient(
        settings(), httpx.MockTransport(lambda _: httpx.Response(status, json=body))
    )
    with pytest.raises(ProviderError) as exc:
        await client.complete([], [], 100)
    assert "secret provider message" not in str(exc.value)
