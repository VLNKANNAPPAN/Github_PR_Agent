from datetime import UTC, datetime, timedelta
from pathlib import Path

from app.core.config import Settings
from app.schemas.evaluation import EvaluationReport
from app.services.evaluation_service import (
    DATASET_ROOT,
    configuration_fingerprint,
    load_dataset,
    match_findings,
    metrics,
    pipeline_fingerprint,
)


def release_errors(
    report: EvaluationReport, settings: Settings, dataset_root: Path = DATASET_ROOT / "extended"
) -> list[str]:
    summary = report.summary
    errors = []
    cases, digest = load_dataset(dataset_root)
    expected = {case.id: case.expected for case in cases}
    if len(report.cases) != len(cases) or {case.case_id for case in report.cases} != set(expected):
        errors.append("Report case identifiers must exactly match the frozen dataset.")
    totals = [0, 0, 0]
    negative_with_findings = 0
    for result in report.cases:
        truth = expected.get(result.case_id, [])
        matched, predictions = match_findings(truth, result.findings, summary.line_tolerance)
        counts = [len(matched), len(result.findings) - len(predictions), len(truth) - len(matched)]
        totals = [a + b for a, b in zip(totals, counts, strict=True)]
        if (
            result.expected != truth
            or result.metrics != metrics(*counts)
            or result.finding_count != len(result.findings)
        ):
            errors.append("Case metrics or labels do not match independently recomputed results.")
        negative_with_findings += not truth and bool(result.findings)
    measured = metrics(*totals)
    if any(getattr(summary, key) != value for key, value in measured.model_dump().items()):
        errors.append("Summary metrics do not match independently recomputed results.")
    if summary.line_tolerance > 2:
        errors.append("Release evaluations require line tolerance no greater than two.")
    if (
        summary.negative_cases != sum(not case.expected for case in cases)
        or summary.negative_cases_with_findings != negative_with_findings
        or summary.completed_cases != sum(case.status == "completed" for case in report.cases)
    ):
        errors.append("Summary coverage or negative-case counts are inconsistent.")
    if summary.provider not in {"groq", "openai"} or summary.provider != settings.llm_provider:
        errors.append("A live evaluation from the configured provider is required.")
    if settings.llm_provider == "groq":
        allowed = {settings.groq_model}
        if settings.groq_enable_model_fallback:
            allowed.add(settings.groq_fallback_model)
        observed = {
            event.model
            for case in report.cases
            for event in case.model_usage
            if event.status == "succeeded"
        }
        expected_model = next(iter(observed)) if len(observed) == 1 else "mixed"
        if (
            not observed
            or set(summary.models_used) != observed
            or not observed <= allowed
            or summary.model != expected_model
        ):
            errors.append("Model provenance does not match the configured routing policy.")
        if any(
            case.status == "completed"
            and not any(
                event.status == "succeeded" and event.phase == "output"
                for event in case.model_usage
            )
            for case in report.cases
        ):
            errors.append("Completed Groq cases require actual output-stage model provenance.")
    elif summary.model != settings.provider_model:
        errors.append("The evaluated model does not match the configured model.")
    if summary.dataset_sha256 != digest or summary.total_cases != len(cases):
        errors.append("The evaluation does not match the required regression dataset.")
    if summary.pipeline_sha256 != pipeline_fingerprint():
        errors.append("The evaluation is stale relative to the analysis code or dependencies.")
    if summary.configuration_sha256 != configuration_fingerprint(settings):
        errors.append("The evaluation configuration differs from the deployed analysis settings.")
    if summary.failed_cases or summary.completed_cases != summary.total_cases:
        errors.append("All evaluation cases must complete successfully.")
    if summary.precision < 0.9:
        errors.append("Strict precision must be at least 0.90.")
    if summary.recall < 0.8:
        errors.append("Strict recall must be at least 0.80.")
    if summary.negative_cases < 100 or summary.total_cases - summary.negative_cases < 100:
        errors.append("At least 100 positive and 100 negative cases are required.")
    if (
        summary.negative_cases
        and summary.negative_cases_with_findings / summary.negative_cases > 0.05
    ):
        errors.append("Negative-case false-positive rate must not exceed 0.05.")
    now = datetime.now(UTC)
    if any(
        case.evaluated_at is None
        or case.evaluated_at.tzinfo is None
        or now - case.evaluated_at > timedelta(days=7)
        or case.evaluated_at > now + timedelta(minutes=5)
        for case in report.cases
    ):
        errors.append(
            "Individual case timestamps must be timezone-aware and less than seven days old."
        )
    created = summary.generated_at
    if (
        created.tzinfo is None
        or created > now + timedelta(minutes=5)
        or now - created > timedelta(days=7)
    ):
        errors.append("The live report must be timezone-aware and less than seven days old.")
    return list(dict.fromkeys(errors))


def assert_production_quality(settings: Settings) -> None:
    if settings.environment != "production":
        return
    try:
        path = Path(settings.production_evaluation_report)
        if path.stat().st_size > 2_000_000:
            raise ValueError("Oversized report")
        report = EvaluationReport.model_validate_json(path.read_text(encoding="utf-8"))
        errors = release_errors(report, settings)
    except (OSError, ValueError):
        raise RuntimeError("Production requires a valid live evaluation report") from None
    if errors:
        raise RuntimeError("Production quality gate failed: " + " ".join(errors))
