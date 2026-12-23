from datetime import datetime
from typing import Annotated
from uuid import UUID

from app.agent.llm_client import LLMClient
from app.agent.tools.diff_parser import DiffError
from app.api.dependencies import get_session, review_slot
from app.core.security import require_api_key
from app.models import FindingRecord, ReviewRecord
from app.schemas.finding import Severity
from app.schemas.review import AnalyzeRequest, GitHubReviewRequest, Review, ReviewPage
from app.services.github_service import GitHubClient, GitHubError, GitHubReviewService
from app.services.review_service import ReviewFailed, ReviewService, serialize_review
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session, defer

router = APIRouter(prefix="/reviews", tags=["reviews"], dependencies=[Depends(require_api_key)])
DB = Annotated[Session, Depends(get_session)]


def get_llm_client(request: Request):
    return request.app.state.llm_client


def get_github_client(request: Request):
    settings = request.app.state.settings
    if not settings.api_key.get_secret_value():
        raise HTTPException(
            status_code=503, detail="Configure API_KEY before enabling GitHub reviews"
        )
    token = request.headers.get("x-github-token") or settings.github_token.get_secret_value()
    if not token:
        raise HTTPException(status_code=503, detail="A GitHub token is required")
    return GitHubClient(token, settings)


@router.post(
    "/github",
    response_model=Review,
    responses={409: {}, 502: {}, 503: {}},
    dependencies=[Depends(review_slot)],
)
async def review_github(
    body: GitHubReviewRequest,
    request: Request,
    session: DB,
    client: Annotated[GitHubClient, Depends(get_github_client)],
    llm: Annotated[LLMClient, Depends(get_llm_client)],
):
    try:
        return await GitHubReviewService(request.app.state.settings, client, llm, session).run(body)
    except GitHubError as exc:
        # Upstream auth/rate/validation errors are integration failures, not caller auth failures.
        code = 409 if exc.status_code == 409 else 502
        raise HTTPException(status_code=code, detail=str(exc)) from None
    except DiffError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None


@router.post(
    "/analyze",
    response_model=Review,
    responses={422: {}, 502: {}},
    dependencies=[Depends(review_slot)],
)
async def analyze(
    body: AnalyzeRequest,
    request: Request,
    session: DB,
    client: Annotated[LLMClient, Depends(get_llm_client)],
):
    service = ReviewService(request.app.state.settings, client, session)
    try:
        return await service.analyze(body)
    except DiffError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except ReviewFailed as exc:
        return JSONResponse(
            status_code=502,
            content={
                "error": {
                    "code": "review_failed",
                    "message": "Review failed; see stored review for status",
                    "review_id": exc.review_id,
                }
            },
        )


@router.get("", response_model=ReviewPage)
def list_reviews(
    session: DB,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    repository: str | None = Query(None, max_length=200),
    severity: Severity | None = None,
    since: datetime | None = None,
    until: datetime | None = None,
):
    if since and until and since.timestamp() > until.timestamp():
        raise HTTPException(status_code=422, detail="since must precede until")
    query = select(ReviewRecord).options(defer(ReviewRecord.evidence_ledger))
    if repository:
        query = query.where(ReviewRecord.repository == repository)
    if severity:
        query = query.where(ReviewRecord.findings.any(FindingRecord.severity == severity.value))
    if since:
        query = query.where(ReviewRecord.created_at >= since)
    if until:
        query = query.where(ReviewRecord.created_at <= until)
    total = session.scalar(select(func.count()).select_from(query.subquery()))
    records = session.scalars(
        query.order_by(ReviewRecord.created_at.desc(), ReviewRecord.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return ReviewPage(
        items=[serialize_review(record, include_evidence=False) for record in records],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/statistics")
def statistics(session: DB):
    completed = ReviewRecord.status == "completed"
    by_severity = dict(
        session.execute(
            select(FindingRecord.severity, func.count()).group_by(FindingRecord.severity)
        ).all()
    )
    by_category = dict(
        session.execute(
            select(FindingRecord.category, func.count()).group_by(FindingRecord.category)
        ).all()
    )
    activity = session.execute(
        select(func.date(ReviewRecord.created_at), func.count())
        .where(completed)
        .group_by(func.date(ReviewRecord.created_at))
        .order_by(func.date(ReviewRecord.created_at))
    ).all()
    averages = session.execute(
        select(func.avg(ReviewRecord.execution_time_ms), func.avg(ReviewRecord.token_usage)).where(
            completed
        )
    ).one()
    return {
        "total_reviews": session.scalar(select(func.count()).select_from(ReviewRecord)),
        "completed_reviews": session.scalar(
            select(func.count()).select_from(ReviewRecord).where(completed)
        ),
        "total_pull_requests": session.scalar(
            select(func.count()).select_from(
                select(ReviewRecord.repository, ReviewRecord.pull_request_number)
                .where(completed)
                .distinct()
                .subquery()
            )
        ),
        "total_findings": sum(by_severity.values()),
        "findings_by_severity": {
            level.value: by_severity.get(level.value, 0) for level in Severity
        },
        "findings_by_category": by_category,
        "reviews_over_time": [{"date": str(day), "count": count} for day, count in activity],
        "average_execution_time_ms": float(averages[0] or 0),
        "average_token_usage": float(averages[1] or 0),
    }


@router.get("/{review_id}", response_model=Review)
def get_review(review_id: UUID, session: DB):
    record = session.get(ReviewRecord, str(review_id))
    if record is None:
        raise HTTPException(status_code=404, detail="Review not found")
    return serialize_review(record)
