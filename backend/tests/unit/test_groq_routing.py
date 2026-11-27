import asyncio
import json

import httpx
import pytest
from app.agent.llm_client import GroqRoutingClient, ProviderError
from app.agent.orchestrator import ReviewAgent
from app.core.config import Settings
from app.schemas.provider import MODEL_USAGE
from app.utils.redaction import Redactor

from backend.tests.unit.test_tools import new_file


def config(**kwargs):
    return Settings(
        _env_file=None,
        llm_provider="groq",
        groq_api_key="primary-mock",
        groq_api_key_fallback="backup-mock",
        **kwargs,
    )


def quota():
    return httpx.Response(
        429,
        json={
            "error": {
                "code": "rate_limit_exceeded",
                "message": "tokens per day (TPD). Try again in 1h.",
            }
        },
    )


def success(message=None):
    return httpx.Response(
        200,
        json={
            "choices": [
                {
                    "finish_reason": "stop",
                    "message": message or {"content": '{"summary":"Complete","findings":[]}'},
                }
            ],
            "usage": {"total_tokens": 1},
        },
    )


async def test_fallback_credential_used_only_after_quota_and_values_never_enter_provenance():
    calls, events = [], []

    def handle(request):
        calls.append(request.headers["authorization"])
        return quota() if calls[-1] == "Bearer primary-mock" else success()

    client = GroqRoutingClient(config(), httpx.MockTransport(handle))
    token = MODEL_USAGE.set(events)
    try:
        await client.finalize([], 512)
        await client.finalize([], 512)
    finally:
        MODEL_USAGE.reset(token)
    assert calls == ["Bearer primary-mock", "Bearer backup-mock", "Bearer backup-mock"]
    assert [event.credential_slot for event in events if event.status == "succeeded"] == [
        "fallback"
    ] * 2
    serialized = json.dumps([event.model_dump() for event in events])
    assert "primary-mock" not in serialized and "backup-mock" not in serialized


async def test_smaller_model_is_used_after_both_primary_model_routes_exhaust():
    calls, events = [], []

    def handle(request):
        model = json.loads(request.content)["model"]
        calls.append(model)
        return quota() if model.endswith("120b") else success()

    token = MODEL_USAGE.set(events)
    try:
        await GroqRoutingClient(config(), httpx.MockTransport(handle)).finalize([], 512)
    finally:
        MODEL_USAGE.reset(token)
    assert calls == ["openai/gpt-oss-120b"] * 2 + ["openai/gpt-oss-20b"]
    assert events[-1].model == "openai/gpt-oss-20b" and events[-1].credential_slot == "primary"


@pytest.mark.parametrize("status", [400, 401, 403])
async def test_nonquota_errors_do_not_trigger_model_or_key_shopping(status):
    calls = []

    def handle(request):
        calls.append(request)
        return httpx.Response(status, json={"error": {"message": "private"}})

    with pytest.raises(ProviderError):
        await GroqRoutingClient(config(), httpx.MockTransport(handle)).finalize([], 512)
    assert len(calls) == 1


async def test_duplicate_keys_are_not_retried_as_separate_capacity():
    configured = config()
    configured.groq_api_key_fallback = configured.groq_api_key
    calls = []

    def handle(request):
        calls.append(request)
        return quota()

    with pytest.raises(ProviderError):
        await GroqRoutingClient(configured, httpx.MockTransport(handle)).finalize([], 512)
    assert len(calls) == 2  # One request per distinct model, not four identical-key routes.


async def test_concurrent_reviews_have_isolated_model_usage():
    configured = config(deterministic_preflight=False)

    def handle(request):
        if "tools" in json.loads(request.content):
            return success(
                {
                    "content": None,
                    "tool_calls": [
                        {
                            "id": "metadata",
                            "function": {"name": "get_changed_files", "arguments": "{}"},
                        }
                    ],
                }
            )
        return success()

    client = GroqRoutingClient(configured, httpx.MockTransport(handle))
    agents = [ReviewAgent(client, configured), ReviewAgent(client, configured)]
    results = await asyncio.gather(
        *[agent.run(new_file("a.py", "value = 1"), {}, Redactor()) for agent in agents]
    )
    assert all(result.complete for result in results)
    assert agents[0].model_usage is not agents[1].model_usage
    assert all(len(agent.model_usage) == 3 for agent in agents)
