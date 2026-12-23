from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import JSON, DateTime, Index, Integer, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class ReviewRecord(Base):
    __tablename__ = "reviews"
    __table_args__ = (
        Index("ix_reviews_repository_pr_sha", "repository", "pull_request_number", "commit_sha"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    repository: Mapped[str] = mapped_column(String(200), index=True)
    pull_request_number: Mapped[int] = mapped_column(Integer)
    commit_sha: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(20))
    publication_status: Mapped[str] = mapped_column(String(20), default="not_requested")
    analysis_mode: Mapped[str] = mapped_column(String(20))
    summary: Mapped[str] = mapped_column(Text)
    warnings: Mapped[list[str]] = mapped_column(JSON, default=list)
    model_usage: Mapped[list] = mapped_column(JSON, default=list, server_default=text("'[]'"))
    evidence_ledger: Mapped[dict] = mapped_column(JSON, default=dict, server_default=text("'{}'"))
    execution_time_ms: Mapped[int] = mapped_column(Integer)
    token_usage: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(UTC), index=True
    )
    findings: Mapped[list["FindingRecord"]] = relationship(  # noqa: F821
        back_populates="review", cascade="all, delete-orphan", lazy="selectin"
    )
