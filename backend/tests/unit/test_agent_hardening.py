import json

import pytest
from app.agent.llm_client import LLMResponse, ProviderError, ToolCall
from app.agent.orchestrator import ReviewAgent
from app.agent.tool_registry import ToolRegistry
from app.agent.tools.context_retriever import ContextRequest, ContextRetriever
from app.agent.tools.static_analyzer import StaticAnalyzer
from app.schemas.finding import FindingDraft
from app.utils.redaction import Redactor

from backend.tests.unit.test_agent import draft
from backend.tests.unit.test_tools import new_file


def finding(path="a.py", line=1):
    return draft(
        file_path=path,
        line_number=line,
        severity="HIGH",
        category="SECURITY",
        title="Untrusted evaluation",
        description="Input is evaluated as code.",
        evidence="eval(raw)",
        suggested_fix="Use a safe parser.",
        confidence=0.95,
        source="LLM",
    )


async def test_one_invalid_model_finding_does_not_drop_valid_findings(settings):
    settings.deterministic_preflight = False

    class Client:
        async def complete(self, *args):
            return LLMResponse(
                content=json.dumps(
                    {"summary": "Review", "findings": [finding(), finding(line=999)]}
                )
            )

    result = await ReviewAgent(Client(), settings).run(
        new_file("a.py", "eval(raw)"), {}, Redactor()
    )
    assert len(result.findings) == 1 and not result.complete
    assert any("Rejected 1" in warning for warning in result.warnings)


async def test_large_diff_batches_preserve_findings_and_original_line_numbers(settings):
    settings.deterministic_preflight = False
    settings.model_batch_bytes = 2000
    settings.max_token_budget = 100_000
    source = "\n".join(["# context " + "x" * 80] * 20 + ["eval(raw)"] + ["# more " + "y" * 80] * 20)

    class Client:
        def __init__(self):
            self.batches = []

        async def complete(self, messages, *args):
            data = json.loads(messages[1]["content"])
            self.batches.append(data["metadata"]["batch"])
            lines = data["parsed_diff"][0]["lines"]
            matches = [
                finding(line=line["new_line"]) for line in lines if line["content"] == "eval(raw)"
            ]
            return LLMResponse(
                content=json.dumps({"summary": "Review", "findings": matches}), token_usage=10
            )

    client = Client()
    result = await ReviewAgent(client, settings).run(new_file("a.py", source), {}, Redactor())
    assert len(client.batches) > 1 and result.findings[0].line_number == 21
    assert result.token_usage == len(client.batches) * 10 and result.complete


async def test_prior_batch_results_survive_later_provider_failure(settings):
    settings.deterministic_preflight = False
    settings.model_batch_bytes = 2000

    class Client:
        calls = 0

        async def complete(self, messages, *args):
            self.calls += 1
            if self.calls > 1:
                raise ProviderError("not for display")
            return LLMResponse(content=json.dumps({"summary": "Review", "findings": [finding()]}))

    source = "eval(raw)\n" + "\n".join(["# " + "x" * 90] * 30)
    result = await ReviewAgent(Client(), settings).run(new_file("a.py", source), {}, Redactor())
    assert not result.complete and len(result.findings) == 1
    assert "not for display" not in " ".join(result.warnings)


async def test_static_tools_use_full_context_and_only_report_changed_lines(settings):
    from app.agent.tools.diff_parser import parse_diff

    diff = (
        "diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -3 +3 @@\n-"
        "    return None\n+    return record.name\n"
    )
    contents = {"a.py": "def f(record=None):\n    if record is not None:\n    return record.name\n"}
    # Valid full context includes the existing guard; standalone hunk is incomplete.
    contents["a.py"] = (
        "def f(record=None):\n    if record is not None:\n        return record.name\n"
    )
    diff = diff.replace("+    return record.name", "+        return record.name")
    analyzer = StaticAnalyzer(parse_diff(diff), Redactor(), 15, 200_000, contents)
    result = await analyzer.run("python")
    assert not result.findings and result.data["complete_files"] == 1


def test_related_context_is_explicit_and_secret_paths_remain_excluded():
    retriever = ContextRetriever(
        new_file("routes.py", "from policy import allowed"),
        Redactor(),
        contents={
            "policy.py": "def allowed(user):\n    return user.is_admin\n",
            ".env": "PASSWORD=private",
        },
    )
    result = retriever.retrieve(ContextRequest(file_path="policy.py", line_number=1))
    assert not result.partial and result.scope == ["def allowed(user):"]
    with pytest.raises(ValueError):
        retriever.retrieve(ContextRequest(file_path=".env", line_number=1))


async def test_verification_pass_can_remove_a_disproved_candidate(settings):
    settings.deterministic_preflight = False

    class Client:
        async def complete(self, *args):
            return LLMResponse(
                content=json.dumps({"summary": "Review", "findings": [finding()]}), token_usage=10
            )

        async def verify(self, messages, candidate, max_tokens):
            assert candidate.findings
            return LLMResponse(
                content='{"summary":"Candidate disproved by context","findings":[]}', token_usage=20
            )

    result = await ReviewAgent(Client(), settings).run(
        new_file("a.py", "eval(raw)"), {}, Redactor()
    )
    assert not result.findings and result.token_usage == 30 and result.complete


async def test_tool_cache_does_not_bypass_argument_validation(settings):
    registry = ToolRegistry(new_file("a.py", "x=1"), settings, Redactor())
    assert (await registry.execute("run_python_analysis", "{}")).status == "ok"
    assert (await registry.execute("run_python_analysis", '{"command":"bad"}')).status == "error"


async def test_sql_alias_dedup_uses_proven_construction_not_line_proximity(settings):
    files = new_file(
        "a.py",
        'def f(db, raw):\n    query = f"SELECT * FROM t WHERE x={raw}"\n'
        "    return db.execute(query)",
    )
    registry = ToolRegistry(files, settings, Redactor())
    await registry.execute("run_python_analysis", "{}")
    await registry.execute("run_bandit", "{}")
    assert len(registry.observed_findings) == 1
    assert registry.observed_findings[0].title.startswith("python:PY005")


def test_deletion_finding_requires_removed_and_surviving_evidence():
    from app.agent.tools.diff_parser import parse_diff
    from app.agent.validators import validate_findings
    from app.schemas.finding import AgentOutput

    diff = (
        "diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -1,4 +1,2 @@\n"
        ' def f(x):\n-    if x is None:\n-        return ""\n     return x.name\n'
    )
    files = parse_diff(diff)
    draft = FindingDraft(
        **{
            **finding(line=2),
            "evidence": "if x is None:\nreturn x.name",
            "is_deletion_related": True,
        }
    )
    assert validate_findings(AgentOutput(summary="Review", findings=[draft]), files, Redactor(), [])
    draft.evidence = "return x.name"
    with pytest.raises(ValueError, match="removed"):
        validate_findings(AgentOutput(summary="Review", findings=[draft]), files, Redactor(), [])


@pytest.mark.parametrize("mode", ["verified", "mismatched", "oversized"])
async def test_supplied_head_context_is_verified_bounded_and_avoids_redundant_reads(settings, mode):
    from app.agent.tools.diff_parser import parse_diff

    settings.deterministic_preflight = False
    settings.model_batch_bytes = 2000
    diff = (
        "diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n@@ -1,2 +1,2 @@\n"
        " def f(x):\n-    return x\n+    return x + 1\n"
    )
    source = "def f(x):\n    return x + 1\n"
    if mode == "mismatched":
        source = source.replace("+ 1", "- 1")
    elif mode == "oversized":
        source += "#" + "x" * 3000
    files = parse_diff(diff)
    registry = ToolRegistry(
        files, settings, Redactor(), ContextRetriever(files, Redactor(), contents={"a.py": source})
    )

    class Client:
        calls = 0

        async def complete(self, *args):
            self.calls += 1
            return (
                LLMResponse(
                    tool_calls=[ToolCall(id="metadata", name="get_changed_files", arguments="{}")]
                )
                if self.calls == 1
                else LLMResponse(content="REVIEW_READY")
            )

        async def finalize(self, messages, *args):
            bundles = [
                json.loads(message["content"]).get("bounded_head_context", {})
                for message in messages
                if message["role"] == "user"
            ]
            assert any("a.py" in bundle for bundle in bundles) == (mode == "verified")
            return LLMResponse(content='{"summary":"Review complete","findings":[]}')

    client = Client()
    result = await ReviewAgent(client, settings).run(files, {}, Redactor(), registry)
    assert result.complete and client.calls == (1 if mode == "verified" else 2)
