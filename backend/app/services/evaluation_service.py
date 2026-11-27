import hashlib
import json
import tempfile
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from statistics import median
from time import perf_counter

from app.agent.llm_client import LLMClient, ProviderError
from app.agent.orchestrator import AgentError, ReviewAgent
from app.agent.tool_registry import ToolRegistry
from app.agent.tools.context_retriever import ContextRetriever
from app.agent.tools.diff_parser import parse_diff
from app.core.config import Settings
from app.schemas.evaluation import (
    CaseResult,
    EvaluationCase,
    EvaluationReport,
    EvaluationSummary,
    ExpectedFinding,
    Metrics,
)
from app.schemas.finding import Finding, Severity
from app.utils.redaction import Redactor

DATASET_ROOT = Path(__file__).resolve().parents[2] / "evaluation"


def configuration_fingerprint(settings: Settings) -> str:
    fields = (
        "llm_provider",
        "provider_model",
        "groq_reasoning_effort",
        "max_tool_iterations",
        "max_tool_calls",
        "max_token_budget",
        "max_output_tokens",
        "deterministic_preflight",
        "verification_pass",
        "model_batch_bytes",
        "max_file_bytes",
        "max_context_bytes",
        "review_timeout_seconds",
        "provider_timeout_seconds",
        "tool_timeout_seconds",
    )
    payload = {field: getattr(settings, field) for field in fields}
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def pipeline_fingerprint() -> str:
    root = Path(__file__).resolve().parents[1]
    digest = hashlib.sha256()
    paths = [
        *root.joinpath("agent").rglob("*.py"),
        root / "utils/redaction.py",
        root / "schemas/finding.py",
        root / "core/config.py",
    ]
    for path in sorted(paths):
        digest.update(path.relative_to(root).as_posix().encode())
        digest.update(path.read_bytes())
    for package in ("ruff", "bandit", "pydantic"):
        digest.update(f"{package}={version(package)}".encode())
    return digest.hexdigest()


def metrics(tp: int, fp: int, fn: int) -> Metrics:
    precision = tp / (tp + fp) if tp + fp else 0
    recall = tp / (tp + fn) if tp + fn else 0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0
    return Metrics(
        true_positives=tp,
        false_positives=fp,
        false_negatives=fn,
        precision=precision,
        recall=recall,
        f1=f1,
    )


def match_findings(
    expected: list[ExpectedFinding],
    predictions: list[Finding],
    tolerance: int = 2,
    *,
    require_severity: bool = True,
):
    """Maximum-cardinality bipartite matching; no prediction or expected label counts twice."""
    candidates = {
        index: [
            other
            for other, finding in enumerate(predictions)
            if finding.category == truth.category
            and finding.file_path == truth.file_path
            and (not require_severity or finding.severity == truth.severity)
            and abs(finding.line_number - truth.line_number) <= tolerance
        ]
        for index, truth in enumerate(expected)
    }
    owners: dict[int, int] = {}

    def augment(index: int, seen: set[int]) -> bool:
        for other in sorted(
            candidates[index],
            key=lambda j: abs(predictions[j].line_number - expected[index].line_number),
        ):
            if other in seen:
                continue
            seen.add(other)
            if other not in owners or augment(owners[other], seen):
                owners[other] = index
                return True
        return False

    for index in range(len(expected)):
        augment(index, set())
    return set(owners.values()), set(owners)


def load_dataset(root: Path = DATASET_ROOT) -> tuple[list[EvaluationCase], str]:
    raw = (root / "ground_truth.json").read_bytes()
    cases = [EvaluationCase.model_validate(value) for value in json.loads(raw)]
    if not cases or len({case.id for case in cases}) != len(cases):
        raise ValueError("Evaluation case identifiers must be unique")
    digest = hashlib.sha256(raw)
    for case in cases:
        diff = (root / "seeded_diffs" / case.diff_file).read_bytes()
        files = {file.file_path: file for file in parse_diff(diff.decode())}
        for finding in case.expected:
            if finding.file_path not in files or (
                finding.line_number not in files[finding.file_path].added_lines
                and not (
                    finding.is_deletion_related
                    and finding.line_number in files[finding.file_path].new_lines()
                )
            ):
                raise ValueError("Ground truth must reference an added diff line")
        digest.update(case.diff_file.encode())
        digest.update(diff)
        if case.context_file:
            digest.update((root / "contexts" / case.context_file).read_bytes())
    return cases, digest.hexdigest()


async def run_evaluation(
    settings: Settings,
    client: LLMClient,
    *,
    root: Path = DATASET_ROOT,
    provider: str | None = None,
    tolerance: int = 2,
    progress=None,
) -> EvaluationReport:
    cases, digest = load_dataset(root)
    pipeline_digest = pipeline_fingerprint()
    configuration_digest = configuration_fingerprint(settings)
    results = []
    by_severity = {level: [0, 0, 0] for level in Severity}
    totals = [0, 0, 0]
    harmless_fp = 0
    detection_totals = [0, 0, 0]
    severity_correct = detection_matches = 0
    negative_with_findings = 0
    for index, case in enumerate(cases, 1):
        diff = (root / "seeded_diffs" / case.diff_file).read_text(encoding="utf-8")
        agent = ReviewAgent(client, settings)
        started = perf_counter()
        predictions: list[Finding] = []
        warnings = []
        status = "completed"
        try:
            parsed = parse_diff(diff, settings.max_files)
            redactor = Redactor(diff)
            context = (
                json.loads((root / "contexts" / case.context_file).read_text(encoding="utf-8"))
                if case.context_file
                else {}
            )
            result = await agent.run(
                parsed,
                {"repository": "evaluation/seeded", "case_id": f"case-{index:02d}"},
                redactor,
                registry=ToolRegistry(
                    parsed,
                    settings,
                    redactor,
                    ContextRetriever(
                        parsed, redactor, max_file_bytes=settings.max_file_bytes, contents=context
                    ),
                ),
            )
            predictions, warnings = result.findings, result.warnings
            if not result.complete:
                status = "failed"
        except AgentError as exc:
            status = "failed"
            code = (
                exc.__cause__.code
                if isinstance(exc.__cause__, ProviderError)
                else "validation_or_budget"
            )
            warnings = [f"Evaluation case stopped: {code}. Coverage is incomplete."]
        expected_indices, prediction_indices = match_findings(case.expected, predictions, tolerance)
        detection_expected, detection_predictions = match_findings(
            case.expected, predictions, tolerance, require_severity=False
        )
        detected = len(detection_expected)
        detection_totals = [
            detection_totals[0] + detected,
            detection_totals[1] + len(predictions) - detected,
            detection_totals[2] + len(case.expected) - detected,
        ]
        # A second maximum matching restricted to exact severities measures agreement separately.
        severity_correct += len(expected_indices)
        detection_matches += detected
        tp, fp, fn = (
            len(expected_indices),
            len(predictions) - len(prediction_indices),
            len(case.expected) - len(expected_indices),
        )
        totals = [totals[0] + tp, totals[1] + fp, totals[2] + fn]
        if not case.expected:
            harmless_fp += fp
            negative_with_findings += bool(predictions)
        for level in Severity:
            count = by_severity[level]
            count[0] += sum(case.expected[index].severity == level for index in expected_indices)
            count[1] += sum(
                finding.severity == level
                for index, finding in enumerate(predictions)
                if index not in prediction_indices
            )
            count[2] += sum(
                finding.severity == level
                for index, finding in enumerate(case.expected)
                if index not in expected_indices
            )
        results.append(
            CaseResult(
                case_id=case.id,
                status=status,
                metrics=metrics(tp, fp, fn),
                finding_count=len(predictions),
                findings=predictions,
                expected=case.expected,
                matched_expected_indices=sorted(expected_indices),
                matched_prediction_indices=sorted(prediction_indices),
                execution_time_ms=int((perf_counter() - started) * 1000),
                token_usage=agent.token_usage,
                warnings=warnings,
            )
        )
        if progress is not None:
            progress(results[-1])
    if (
        pipeline_fingerprint() != pipeline_digest
        or configuration_fingerprint(settings) != configuration_digest
        or load_dataset(root)[1] != digest
    ):
        for result in results:
            result.status = "failed"
            result.warnings.append(
                "Evaluation invalidated: code, configuration or dataset changed during the run."
            )
    return EvaluationReport(
        summary=EvaluationSummary(
            **metrics(*totals).model_dump(),
            total_cases=len(cases),
            completed_cases=sum(result.status == "completed" for result in results),
            failed_cases=sum(result.status == "failed" for result in results),
            provider=provider or settings.llm_provider,
            model=settings.provider_model if provider != "mock" else None,
            generated_at=datetime.now(UTC),
            dataset_sha256=digest,
            line_tolerance=tolerance,
            severity_performance={level: metrics(*counts) for level, counts in by_severity.items()},
            harmless_change_false_positives=harmless_fp,
            detection_metrics=metrics(*detection_totals),
            severity_agreement=severity_correct / detection_matches if detection_matches else None,
            exact_case_accuracy=sum(
                case.status == "completed"
                and case.metrics.false_positives == 0
                and case.metrics.false_negatives == 0
                for case in results
            )
            / len(cases),
            negative_cases=sum(not case.expected for case in cases),
            negative_cases_with_findings=negative_with_findings,
            pipeline_sha256=pipeline_digest,
            configuration_sha256=configuration_digest,
        ),
        cases=results,
    )


def save_report(report: EvaluationReport, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, prefix=path.name, suffix=".tmp", delete=False
    ) as stream:
        temporary = Path(stream.name)
        stream.write(report.model_dump_json(indent=2))
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
    summary = report.summary
    times = sorted(case.execution_time_ms for case in report.cases)
    latency = (
        f"Median case latency: {median(times) / 1000:.2f}s; "
        f"p95: {times[max(0, (len(times) * 95 + 99) // 100 - 1)] / 1000:.2f}s.\n\n"
        if times
        else ""
    )
    diagnostics = (
        f"Detection F1 without severity: {summary.detection_metrics.f1:.4f}. "
        if summary.detection_metrics
        else ""
    )
    if summary.exact_case_accuracy is not None:
        diagnostics += f"Fully correct cases: {summary.exact_case_accuracy:.4f}. "
    diagnostics += (
        f"Safe cases with findings: {summary.negative_cases_with_findings}/"
        f"{summary.negative_cases}.\n\n"
    )
    rows = "\n".join(
        f"| {case.case_id} | {case.status} | {case.metrics.true_positives} | "
        f"{case.metrics.false_positives} | {case.metrics.false_negatives} | {case.token_usage} |"
        for case in report.cases
    )
    path.with_suffix(".md").write_text(
        f"# PR Sentinel evaluation\n\nProvider: {summary.provider}; "
        f"model: {summary.model or 'none'}\n\n"
        f"Cases: {summary.completed_cases}/{summary.total_cases} completed; "
        f"{summary.failed_cases} failed.\n\nTP: {summary.true_positives}; "
        f"FP: {summary.false_positives}; FN: {summary.false_negatives}.\n\n"
        f"Precision: {summary.precision:.4f}; recall: {summary.recall:.4f}; "
        f"F1: {summary.f1:.4f}.\n\n"
        f"Harmless-change false positives: {summary.harmless_change_false_positives}.\n\n"
        + diagnostics
        + latency
        + f"Observed provider tokens: {sum(case.token_usage for case in report.cases)}. "
        "Failed transport attempts may consume additional unreported tokens.\n\n"
        "Category/path/exact severity must match; changed lines may differ by "
        f"{summary.line_tolerance}. Matching is one-to-one.\n\n"
        "Authored regressions do not establish real-world accuracy. Offline runs measure "
        "deterministic tools only.\n\n"
        "| Case | Status | TP | FP | FN | Tokens |\n"
        "| --- | --- | ---: | ---: | ---: | ---: |\n" + rows + "\n",
        encoding="utf-8",
    )
