from pathlib import Path

from app.core.security import require_api_key
from app.schemas.evaluation import EvaluationReport, EvaluationStatus
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import ValidationError

router = APIRouter(
    prefix="/evaluations", tags=["evaluations"], dependencies=[Depends(require_api_key)]
)


@router.get("/summary", response_model=EvaluationStatus)
def evaluation_summary(request: Request):
    path = Path(request.app.state.settings.evaluation_results_path)
    if not path.is_file():
        return EvaluationStatus(available=False, result=None)
    try:
        if path.stat().st_size > 2_000_000:
            raise ValueError("Oversized report")
        report = EvaluationReport.model_validate_json(path.read_text(encoding="utf-8"))
        return EvaluationStatus(available=True, result=report.summary)
    except (OSError, ValueError, ValidationError):
        raise HTTPException(
            status_code=503, detail="Evaluation report is unavailable or invalid"
        ) from None
