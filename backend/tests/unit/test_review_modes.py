import json

import pytest
from app.agent.llm_client import LLMResponse, ToolCall
from app.agent.orchestrator import ReviewAgent
from app.agent.tool_registry import ToolRegistry
from app.agent.tools.context_retriever import ContextRetriever
from app.core.config import Settings
from app.schemas.evaluation import EvaluationReport
from app.services.evaluation_service import configuration_fingerprint, source_metrics
from app.utils.redaction import Redactor

from backend.tests.unit.test_agent import draft
from backend.tests.unit.test_evaluation import prediction, truth
from backend.tests.unit.test_tools import new_file


class Client:
    def __init__(self, request_tools=False):
        self.phases = []
        self.request_tools = request_tools
        self.bundles = []

    async def complete(self, messages, tools, max_output_tokens):
        self.phases.append("investigate")
        if self.request_tools:
            return LLMResponse(
                tool_calls=[ToolCall(id="read", name="get_changed_files", arguments="{}")]
            )
        return LLMResponse(content='{"summary":"Review","findings":[]}', token_usage=10)

    async def finalize(self, messages, max_output_tokens):
        self.phases.append("output")
        self.bundles = [
            json.loads(m["content"])
            for m in messages
            if m["role"] == "user" and m["content"].startswith("{")
        ]
        return LLMResponse(content='{"summary":"Review","findings":[]}', token_usage=20)

    async def verify(self, messages, output, max_output_tokens):
        self.phases.append("verify")
        return LLMResponse(content='{"summary":"Review","findings":[]}', token_usage=30)


@pytest.mark.parametrize(
    "mode,phases,tokens",
    [
        ("static_only", [], 0),
        ("single_pass", ["output"], 20),
        ("agent", ["investigate", "output"], 30),
        ("agent_with_verifier", ["investigate", "output", "verify"], 60),
    ],
)
async def test_modes_enforce_provider_phases(settings, mode, phases, tokens):
    settings.review_mode = mode
    # Explicit modes override the legacy flags consistently.
    settings.verification_pass = mode != "agent_with_verifier"
    settings.deterministic_preflight = False
    client = Client()
    agent = ReviewAgent(client, settings)
    result = await agent.run(new_file("code.py", "value = 1"), {}, Redactor())
    assert result.complete and agent.tool_calls == 4
    assert client.phases == phases and result.token_usage == tokens


async def test_single_pass_receives_same_related_context_as_agent(settings):
    bundles = []
    files = new_file("code.py", "from policy import allowed")
    for mode in ("single_pass", "agent"):
        settings.review_mode = mode
        client = Client()
        registry = ToolRegistry(
            files,
            settings,
            Redactor(),
            ContextRetriever(
                files, Redactor(), contents={"policy.py": "def allowed():\n    return True\n"}
            ),
        )
        result = await ReviewAgent(client, settings).run(files, {}, Redactor(), registry)
        assert result.complete
        bundles.append(
            [b["bounded_head_context"] for b in client.bundles if "bounded_head_context" in b]
        )
    assert bundles[0] == bundles[1] and "policy.py" in bundles[0][0]


async def test_single_pass_does_not_execute_unoffered_tools_or_retry(settings):
    settings.review_mode = "single_pass"

    class ToolRequester:
        calls = 0

        async def complete(self, messages, tools, max_output_tokens):
            assert tools == []
            self.calls += 1
            return LLMResponse(
                tool_calls=[ToolCall(id="bad", name="get_changed_files", arguments="{}")]
            )

    client = ToolRequester()
    agent = ReviewAgent(client, settings)
    # A real static finding also proves useful evidence survives a model protocol failure.
    result = await agent.run(new_file("code.py", "eval(user_input)"), {}, Redactor())
    assert not result.complete and result.findings
    assert client.calls == 1 and agent.tool_calls == 4


def test_mode_identity_and_invalid_offline_model_configuration(settings):
    fingerprints = set()
    for mode in ("static_only", "single_pass", "agent", "agent_with_verifier"):
        settings.review_mode = mode
        fingerprints.add(configuration_fingerprint(settings))
    assert len(fingerprints) == 4
    with pytest.raises(ValueError, match="live provider"):
        Settings(_env_file=None, llm_provider="offline", review_mode="single_pass")


def test_source_breakdown_retains_false_comments_and_static_model_overlap():
    static = prediction()
    static.source = "STATIC_ANALYSIS"
    model = prediction(line=20)
    values = source_metrics([truth(), truth(line=20)], [static, model, prediction(line=99)])
    assert values["static"].true_positives == 1
    assert values["additional_model"].true_positives == 1
    assert values["additional_model"].false_positives == 1
    assert values["union"].true_positives == 2
    assert values["union"].false_positives == 1


async def test_failed_cases_keep_origin_metrics_and_tokens(settings, tmp_path):
    from app.services.evaluation_service import run_evaluation, save_report

    settings.review_mode = "single_pass"
    root = tmp_path / "corpus"
    (root / "seeded_diffs").mkdir(parents=True)
    (root / "seeded_diffs" / "probe.diff").write_text(
        "diff --git a/code.py b/code.py\nnew file mode 100644\n--- /dev/null\n"
        "+++ b/code.py\n@@ -0,0 +1 @@\n+eval(user_input)\n",
        encoding="utf-8",
    )
    (root / "ground_truth.json").write_text(
        json.dumps([{"id": "probe", "name": "Probe", "diff_file": "probe.diff", "expected": []}]),
        encoding="utf-8",
    )

    class InvalidClient:
        async def complete(self, messages, tools, max_output_tokens):
            return LLMResponse(
                content=json.dumps({"summary": "Review", "findings": [draft(line_number=999)]}),
                token_usage=17,
            )

    report = await run_evaluation(settings, InvalidClient(), root=root, provider="mock")
    assert report.summary.total_cases == report.summary.failed_cases == 1
    assert report.summary.source_metrics["static"].false_positives > 0
    assert report.cases[0].token_usage == 17 and report.cases[0].tool_calls == 4
    output = tmp_path / "report.json"
    save_report(report, output)
    restored = EvaluationReport.model_validate_json(output.read_text())
    assert restored.summary.review_mode == "single_pass"
    assert restored.cases[0].source_metrics == report.cases[0].source_metrics
