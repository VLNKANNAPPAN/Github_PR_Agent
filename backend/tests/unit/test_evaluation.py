import json

import pytest
from app.agent.llm_client import LLMResponse, ProviderError
from app.schemas.evaluation import ExpectedFinding
from app.schemas.finding import Finding
from app.services.evaluation_service import (
    load_dataset,
    match_findings,
    metrics,
    run_evaluation,
    save_report,
)


def truth(line=5, severity="HIGH", category="SECURITY", path="a.py"):
    return ExpectedFinding(file_path=path, line_number=line, severity=severity, category=category)


def prediction(line=5, severity="HIGH", category="SECURITY", path="a.py"):
    return Finding(
        file_path=path,
        line_number=line,
        severity=severity,
        category=category,
        title="Issue",
        description="Issue details",
        evidence="x",
        suggested_fix="Fix",
        confidence=0.9,
        source="LLM",
    )


def test_metric_math_and_zero_denominators():
    result = metrics(3, 1, 2)
    assert result.precision == 0.75 and result.recall == 0.6
    assert result.f1 == pytest.approx(2 * 0.75 * 0.6 / 1.35)
    assert metrics(0, 0, 0).model_dump() == dict(
        true_positives=0, false_positives=0, false_negatives=0, precision=0, recall=0, f1=0
    )


def test_matching_is_one_to_one_and_maximal():
    expected, predicted = match_findings([truth(5), truth(8)], [prediction(6), prediction(3)], 2)
    assert expected == predicted == {0, 1}
    expected, predicted = match_findings([truth(5), truth(5)], [prediction(5)], 2)
    assert len(expected) == len(predicted) == 1


@pytest.mark.parametrize(
    "finding",
    [
        prediction(8),
        prediction(severity="LOW"),
        prediction(category="BUG"),
        prediction(path="other.py"),
    ],
)
def test_matching_constraints(finding):
    assert match_findings([truth()], [finding], 2) == (set(), set())


def test_dataset_has_fifteen_valid_cases_and_harmless_control():
    cases, digest = load_dataset()
    assert len(cases) == 15 and len(digest) == 64
    assert sum(not case.expected for case in cases) == 1


async def test_injected_mock_run_counts_failures_and_persists(settings, tmp_path):
    settings.deterministic_preflight = False

    class MockClient:
        async def complete(self, messages, tools, max_output_tokens):
            metadata = json.loads(messages[1]["content"])["metadata"]
            if metadata["case_id"] == "case-01":
                raise ProviderError("simulated")
            return LLMResponse(content='{"summary":"Mock response","findings":[]}')

    report = await run_evaluation(settings, MockClient(), provider="mock")
    assert report.summary.completed_cases == 14 and report.summary.failed_cases == 1
    assert report.summary.false_negatives == 14 and report.summary.true_positives == 0
    assert report.summary.harmless_change_false_positives == 0
    output = tmp_path / "report.json"
    save_report(report, output)
    assert json.loads(output.read_text())["summary"]["provider"] == "mock"
    assert output.with_suffix(".md").is_file()


async def test_evaluation_invalidates_results_if_pipeline_changes(settings, monkeypatch):
    settings.deterministic_preflight = False
    fingerprints = iter(["before", "after"])
    monkeypatch.setattr(
        "app.services.evaluation_service.pipeline_fingerprint", lambda: next(fingerprints)
    )

    class Client:
        async def complete(self, *args):
            return LLMResponse(content='{"summary":"Review","findings":[]}')

    report = await run_evaluation(settings, Client(), provider="mock")
    assert report.summary.failed_cases == 15 and report.summary.exact_case_accuracy == 0
    assert all("invalidated" in case.warnings[-1] for case in report.cases)
