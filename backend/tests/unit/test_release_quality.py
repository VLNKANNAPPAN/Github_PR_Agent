from datetime import UTC, datetime, timedelta

import pytest
from app.core.quality import release_errors
from app.schemas.evaluation import CaseResult, EvaluationReport, EvaluationSummary
from app.schemas.finding import Finding
from app.schemas.provider import ModelUsage
from app.services.evaluation_service import (
    DATASET_ROOT,
    configuration_fingerprint,
    load_dataset,
    metrics,
    pipeline_fingerprint,
)


def perfect_report(settings):
    # Fabricated predictions test gate integrity only; never a measured evaluation artifact.
    settings.llm_provider = "groq"
    cases, digest = load_dataset(DATASET_ROOT / "extended")
    results = []
    for case in cases:
        findings = [
            Finding(
                **truth.model_dump(),
                title="Test finding",
                description="Test description",
                evidence="Test evidence",
                suggested_fix="Test fix",
                confidence=0.9,
                source="LLM",
            )
            for truth in case.expected
        ]
        results.append(
            CaseResult(
                case_id=case.id,
                status="completed",
                metrics=metrics(len(findings), 0, 0),
                finding_count=len(findings),
                findings=findings,
                expected=case.expected,
                matched_expected_indices=list(range(len(findings))),
                matched_prediction_indices=list(range(len(findings))),
                execution_time_ms=0,
                token_usage=0,
                warnings=[],
                evaluated_at=datetime.now(UTC),
                model_usage=[
                    ModelUsage(model=settings.groq_model, phase="output", status="succeeded")
                ],
            )
        )
    return EvaluationReport(
        summary=EvaluationSummary(
            **metrics(sum(len(case.expected) for case in cases), 0, 0).model_dump(),
            total_cases=len(cases),
            completed_cases=len(cases),
            failed_cases=0,
            provider="groq",
            model=settings.provider_model,
            generated_at=datetime.now(UTC),
            dataset_sha256=digest,
            line_tolerance=2,
            severity_performance={},
            harmless_change_false_positives=0,
            negative_cases=sum(not case.expected for case in cases),
            negative_cases_with_findings=0,
            pipeline_sha256=pipeline_fingerprint(),
            configuration_sha256=configuration_fingerprint(settings),
            models_used=[settings.groq_model],
        ),
        cases=results,
    )


def test_gate_recomputes_metrics_and_accepts_consistent_report(settings):
    report = perfect_report(settings)
    assert release_errors(report, settings) == []
    next(case for case in report.cases if case.expected).findings = []
    assert any("recomputed" in error for error in release_errors(report, settings))


@pytest.mark.parametrize("change", ["stale", "model", "coverage", "dataset", "config", "duplicate"])
def test_gate_rejects_stale_or_inconsistent_reports(settings, change):
    report = perfect_report(settings)
    if change == "stale":
        report.summary.generated_at -= timedelta(days=8)
    elif change == "model":
        report.summary.model = "another-model"
    elif change == "coverage":
        report.cases[0].status = "failed"
    elif change == "dataset":
        report.summary.dataset_sha256 = "wrong"
    elif change == "config":
        settings.verification_pass = False
    else:
        report.cases[0] = report.cases[1]
    assert release_errors(report, settings)
