from pathlib import Path

from app.core.report_io import read_report_bytes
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
        report = EvaluationReport.model_validate_json(read_report_bytes(path))
        return EvaluationStatus(available=True, result=report.summary)
    except (OSError, ValueError, ValidationError):
        raise HTTPException(
            status_code=503, detail="Evaluation report is unavailable or invalid"
        ) from None
