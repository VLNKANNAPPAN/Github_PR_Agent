import logging
from datetime import UTC
from time import perf_counter

from app.agent.llm_client import LLMClient, ProviderError
from app.agent.orchestrator import AgentError, ReviewAgent
from app.agent.tool_registry import ToolRegistry
from app.agent.tools.context_retriever import ContextRetriever
from app.agent.tools.diff_parser import DiffError, parse_diff
from app.core.config import Settings
from app.models import FindingRecord, ReviewRecord
from app.schemas.finding import Finding
from app.schemas.review import AnalyzeRequest, Review
from app.utils.redaction import Redactor
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)


class ReviewFailed(RuntimeError):
    def __init__(self, review_id: str):
        self.review_id = review_id


def serialize_review(record: ReviewRecord, *, include_evidence: bool = True) -> Review:
    findings = [
        Finding(**{name: getattr(finding, name) for name in Finding.model_fields})
        for finding in record.findings
    ]
    return Review(
        id=record.id,
        repository=record.repository,
        pull_request_number=record.pull_request_number,
        commit_sha=record.commit_sha,
        status=record.status,
        publication_status=record.publication_status,
        analysis_mode=record.analysis_mode,
        summary=record.summary,
        findings=findings,
        warnings=record.warnings,
        model_usage=record.model_usage or [],
        evidence_ledger=(record.evidence_ledger or {}) if include_evidence else {},
        execution_time_ms=record.execution_time_ms,
        token_usage=record.token_usage,
        created_at=record.created_at.replace(tzinfo=UTC)
        if record.created_at.tzinfo is None
        else record.created_at,
    )


class ReviewService:
    def __init__(self, settings: Settings, client: LLMClient, session: Session):
        self.settings = settings
        self.client = client
        self.session = session

    async def analyze(
        self,
        request: AnalyzeRequest,
        *,
        contents: dict[str, str] | None = None,
        record: ReviewRecord | None = None,
    ) -> Review:
        if len(request.diff.encode()) > self.settings.max_diff_bytes:
            raise DiffError("Diff exceeds configured size limit")
        files = parse_diff(request.diff, self.settings.max_files)
        contents = {**request.file_contents, **(contents or {})}
        if sum(
            len(value.encode()) for value in contents.values()
        ) > self.settings.max_context_bytes or any(
            len(value.encode()) > self.settings.max_file_bytes for value in contents.values()
        ):
            raise DiffError("Provided file context exceeds configured size limits")
        redactor = Redactor(request.diff)
        agent = ReviewAgent(self.client, self.settings)
        start = perf_counter()
        record = record or ReviewRecord(
            repository=redactor.redact(request.repository),
            pull_request_number=request.pull_request_number,
            commit_sha=request.commit_sha,
            status="failed",
            publication_status="not_requested",
            analysis_mode=self.settings.llm_provider,
            warnings=[],
            summary="Review could not complete.",
            execution_time_ms=0,
            token_usage=0,
        )
        failed = False
        try:
            result = await agent.run(
                files,
                {
                    "repository": record.repository,
                    "pull_request_number": request.pull_request_number,
                    "commit_sha": request.commit_sha,
                },
                redactor,
                registry=ToolRegistry(
                    files,
                    self.settings,
                    redactor,
                    ContextRetriever(
                        files,
                        redactor,
                        max_file_bytes=self.settings.max_file_bytes,
                        contents=contents,
                    ),
                ),
            )
            record.status = "completed" if result.complete else "partial"
            record.summary = result.summary
            record.warnings = result.warnings
            record.findings = [
                FindingRecord(**finding.model_dump(mode="json")) for finding in result.findings
            ]
        except AgentError as exc:
            failed = True
            record.warnings = ["Review stopped: provider, validation, timeout or budget limit."]
            if isinstance(exc.__cause__, ProviderError):
                record.warnings.append(f"Provider failure: {exc.__cause__.code}.")
        record.execution_time_ms = int((perf_counter() - start) * 1000)
        record.token_usage = agent.token_usage
        record.model_usage = [event.model_dump(mode="json") for event in agent.model_usage]
        record.evidence_ledger = agent.evidence_ledger
        self.session.add(record)
        self.session.commit()
        logger.info(
            "review_complete id=%s status=%s duration_ms=%d tokens=%d",
            record.id,
            record.status,
            record.execution_time_ms,
            record.token_usage,
        )
        if failed:
            raise ReviewFailed(record.id)
        return serialize_review(record)
