import json

import pytest
from app.agent.llm_client import LLMResponse, OfflineClient, ProviderError, ToolCall
from app.agent.orchestrator import AgentError, ReviewAgent
from app.agent.tool_registry import ToolRegistry
from app.agent.validators import validate_findings
from app.schemas.finding import AgentOutput, FindingDraft
from app.utils.redaction import Redactor

from backend.tests.unit.test_tools import new_file


@pytest.fixture(autouse=True)
def isolated_orchestration(settings):
    # These unit tests script model responses. Integration tests exercise real preflight tools.
    settings.deterministic_preflight = False


class ScriptedClient:
    def __init__(self, responses):
        self.responses = iter(responses)
        self.messages = []

    async def complete(self, messages, tools, max_output_tokens):
        self.messages.append(json.dumps(messages))
        response = next(self.responses)
        if isinstance(response, Exception):
            raise response
        return response


def draft(**updates):
    data = dict(
        file_path="code.py",
        line_number=1,
        severity="HIGH",
        category="SECURITY",
        title="Untrusted execution",
        description="Untrusted data is evaluated as code.",
        evidence="eval(user_input)",
        suggested_fix="Parse data without evaluating code.",
        confidence=0.95,
        source="LLM",
    )
    data.update(updates)
    if "hypothesis" not in updates:
        ref = dict(
            artifact_id=f"diff:{data['file_path']}",
            side="head",
            start_line=data["line_number"],
            end_line=data["line_number"],
            quote=data["evidence"],
        )
        data["hypothesis"] = dict(
            contract="External input must remain data (scripted structural fixture).",
            contract_provenance=[ref],
            trigger="An external expression reaches this statement.",
            impact="It may execute with process privileges.",
            introduced_by_change="The added statement evaluates the external expression.",
            changed_statement=ref,
            supporting_evidence=[],
            symbol="module",
            causal_mechanism="External data reaches eval",
            alternatives_considered=[],
        )
    return data


def final(findings=None, **kwargs):
    return LLMResponse(
        content=json.dumps(
            {
                "summary": "Review completed.",
                "findings": findings or [],
            }
        ),
        **kwargs,
    )


async def test_agent_requests_context_then_validates(settings):
    files = new_file("code.py", "eval(user_input)")
    client = ScriptedClient(
        [
            LLMResponse(
                tool_calls=[
                    ToolCall(
                        id="context",
                        name="retrieve_file_context",
                        arguments='{"file_path":"code.py","line_number":1}',
                    )
                ],
                token_usage=12,
            ),
            final([draft()], token_usage=20),
        ]
    )
    result = await ReviewAgent(client, settings).run(files, {}, Redactor())
    assert len(result.findings) == 1 and result.token_usage == 32
    assert "eval(user_input)" in client.messages[1]
    assert "tool_call_id" in client.messages[1]


async def test_agent_redacts_secrets_and_excludes_env(settings):
    secret = "sk-" + "a" * 32
    diff1 = new_file("code.py", f'api_key="{secret}"')
    diff2 = new_file(".env", "TOPSECRET=sensitive-content-only")
    client = ScriptedClient([final()])
    result = await ReviewAgent(client, settings).run(
        diff1 + diff2, {}, Redactor(f'api_key="{secret}"')
    )
    assert not result.findings
    assert secret not in client.messages[0]
    assert "sensitive-content-only" not in client.messages[0]


async def test_offline_uses_actual_tools_and_static_provenance(settings):
    files = new_file("code.py", "import pickle\npickle.loads(raw)")
    result = await ReviewAgent(OfflineClient(), settings).run(files, {}, Redactor())
    assert result.token_usage == 0 and "No LLM" in result.summary
    assert any("B301" in finding.title for finding in result.findings)
    assert all(f.source == "STATIC_ANALYSIS" for f in result.findings)


async def test_registry_rejects_unknown_and_invalid_arguments(settings):
    registry = ToolRegistry(new_file("code.py", "x=1"), settings, Redactor())
    assert (await registry.execute("shell", '{"command":"whoami"}')).status == "error"
    assert (await registry.execute("run_ruff", '{"command":"whoami"}')).status == "error"
    assert (
        await registry.execute("retrieve_file_context", '{"file_path":"../.env","line_number":1}')
    ).status == "error"
    assert (await registry.execute("get_changed_files", "{}")).status == "ok"


async def test_context_budget_and_call_budget(settings):
    settings.max_context_bytes = 1000
    settings.max_tool_calls = 2
    registry = ToolRegistry(new_file("code.py", 'x="' + "a" * 2000 + '"'), settings, Redactor())
    result = await registry.execute(
        "analyze_code_context", '{"file_path":"code.py","line_number":1}'
    )
    assert result.status == "error" and "budget" in result.warnings[0]
    await registry.execute("get_changed_files", "{}")
    with pytest.raises(ValueError):
        await registry.execute("get_changed_files", "{}")


@pytest.mark.parametrize(
    "updates",
    [
        {"file_path": "other.py"},
        {"line_number": 99},
        {"evidence": "invented evidence"},
        {"source": "STATIC_ANALYSIS"},
    ],
)
def test_invalid_findings_rejected(updates):
    output = AgentOutput(summary="Review", findings=[FindingDraft(**draft(**updates))])
    with pytest.raises(ValueError):
        validate_findings(output, new_file("code.py", "eval(user_input)"), Redactor(), [])


def test_duplicate_findings_and_secret_safe_output():
    secret = "sk-" + "a" * 32
    finding = FindingDraft(**draft(description=f"Potential secret {secret}"))
    output = AgentOutput(summary="Review", findings=[finding, finding])
    result = validate_findings(
        output, new_file("code.py", "eval(user_input)"), Redactor(secret), []
    )
    assert len(result) == 1
    assert secret not in result[0].model_dump_json()


@pytest.mark.parametrize(
    "field,value",
    [
        ("confidence", 1.1),
        ("confidence", float("nan")),
        ("line_number", 0),
        ("line_number", "1"),
        ("file_path", "../secret"),
        ("evidence", ""),
        ("severity", "URGENT"),
    ],
)
def test_pydantic_rejects_invalid_findings(field, value):
    with pytest.raises(ValueError):
        FindingDraft(**draft(**{field: value}))


async def test_malformed_model_output_recovers(settings):
    client = ScriptedClient([LLMResponse(content="not json"), final()])
    result = await ReviewAgent(client, settings).run(new_file("code.py", "x=1"), {}, Redactor())
    assert not result.findings and "failed validation" in client.messages[1]


async def test_iteration_limit_and_provider_failure(settings):
    settings.max_tool_iterations = 2
    with pytest.raises(AgentError):
        await ReviewAgent(ScriptedClient([LLMResponse(content="bad")] * 2), settings).run(
            new_file("code.py", "x=1"), {}, Redactor()
        )
    with pytest.raises(AgentError):
        await ReviewAgent(ScriptedClient([ProviderError("failed")]), settings).run(
            new_file("code.py", "x=1"), {}, Redactor()
        )


async def test_token_budget_prevents_provider_call(settings):
    settings.max_token_budget = 1000
    client = ScriptedClient([])
    with pytest.raises(AgentError):
        await ReviewAgent(client, settings).run(new_file("code.py", "x=1"), {}, Redactor())
    assert not client.messages


async def test_timeout(settings):
    import asyncio

    class SlowClient:
        async def complete(self, *args):
            await asyncio.sleep(1)

    settings.review_timeout_seconds = 0.01
    with pytest.raises(AgentError):
        await ReviewAgent(SlowClient(), settings).run(new_file("code.py", "x=1"), {}, Redactor())
