from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

router = APIRouter()


@router.get("/health", tags=["health"])
def health(request: Request):
    connected = False
    try:
        with request.app.state.engine.connect() as connection:
            connection.execute(text("SELECT 1"))
            # A reachable database with unapplied migrations cannot serve reviews.
            connection.execute(text("SELECT id, model_usage, evidence_ledger FROM reviews LIMIT 0"))
            connection.execute(
                text(
                    "SELECT id, hypothesis, verification_label, structural_validated, "
                    "observation_ids, is_deletion_related FROM findings LIMIT 0"
                )
            )
            connection.execute(text("SELECT id FROM github_jobs LIMIT 0"))
        connected = True
    except SQLAlchemyError:
        pass
    return JSONResponse(
        status_code=200 if connected else 503,
        content={
            "status": "ok" if connected else "degraded",
            "database": "connected" if connected else "unavailable",
            "version": request.app.state.settings.app_version,
        },
    )
