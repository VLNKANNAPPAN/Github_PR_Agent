from datetime import UTC, datetime

from app.schemas.evaluation import EvaluationReport, EvaluationSummary
from app.schemas.finding import Severity
from app.services.evaluation_service import metrics, save_report


async def test_summary_reports_absence_without_fabricated_numbers(client, app, tmp_path):
    path = tmp_path / "results.json"
    app.state.settings.evaluation_results_path = str(path)
    assert (await client.get("/api/v1/evaluations/summary")).json() == {
        "available": False,
        "result": None,
    }
    summary = EvaluationSummary(
        **metrics(0, 0, 0).model_dump(),
        total_cases=0,
        completed_cases=0,
        failed_cases=0,
        provider="mock",
        model=None,
        generated_at=datetime.now(UTC),
        dataset_sha256="a" * 64,
        line_tolerance=2,
        severity_performance={level: metrics(0, 0, 0) for level in Severity},
        harmless_change_false_positives=0,
    )
    save_report(EvaluationReport(summary=summary, cases=[]), path)
    response = await client.get("/api/v1/evaluations/summary")
    assert response.status_code == 200 and response.json()["result"]["provider"] == "mock"
    path.write_text("invalid report")
    assert (await client.get("/api/v1/evaluations/summary")).status_code == 503
