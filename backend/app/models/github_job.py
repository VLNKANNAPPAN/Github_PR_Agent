from sqlalchemy import Float, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class GitHubJob(Base):
    __tablename__ = "github_jobs"
    __table_args__ = (
        UniqueConstraint(
            "repository", "pull_request_number", "commit_sha", name="uq_github_job_commit"
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    repository: Mapped[str] = mapped_column(String(200))
    pull_request_number: Mapped[int]
    commit_sha: Mapped[str] = mapped_column(String(40))
    review_id: Mapped[str | None] = mapped_column(ForeignKey("reviews.id"), index=True)
    state: Mapped[str] = mapped_column(String(20))
    lease_token: Mapped[str] = mapped_column(String(36))
    lease_expires: Mapped[float] = mapped_column(Float)
