from datetime import datetime
from typing import Literal
from uuid import UUID

from app.core.security import validate_file_path
from app.schemas.finding import Finding, Severity
from app.schemas.provider import ModelUsage
from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator


class AnalyzeRequest(BaseModel):
    # Unified diffs can end with a whitespace-only context line; preserve their bytes.
    model_config = ConfigDict(extra="forbid")
    diff: str = Field(min_length=1, max_length=1_000_000)
    repository: str = Field(pattern=r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$", max_length=200)
    pull_request_number: int = Field(ge=1, strict=True)
    commit_sha: str = Field(pattern=r"^[a-fA-F0-9]{40}$")
    file_contents: dict[str, str] = Field(default_factory=dict, max_length=100)

    @field_validator("file_contents")
    @classmethod
    def safe_context_paths(cls, value):
        for path in value:
            validate_file_path(path)
        return value

    @field_validator("commit_sha")
    @classmethod
    def normalize_sha(cls, value: str) -> str:
        return value.lower()


class GitHubReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    repository: str = Field(pattern=r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$", max_length=200)
    pull_request_number: int = Field(ge=1, strict=True)
    commit_sha: str = Field(pattern=r"^[a-fA-F0-9]{40}$")

    @field_validator("repository", "commit_sha")
    @classmethod
    def normalize(cls, value: str) -> str:
        if value in {".", ".."} or any(part in {".", ".."} for part in value.split("/")):
            raise ValueError("Invalid repository path")
        return value.lower()


class Review(BaseModel):
    id: UUID
    repository: str
    pull_request_number: int
    commit_sha: str
    status: Literal["completed", "failed", "partial"]
    publication_status: Literal["not_requested", "pending", "published", "failed", "uncertain"]
    analysis_mode: Literal["offline", "openai", "groq"]
    summary: str
    findings: list[Finding]
    warnings: list[str]
    model_usage: list[ModelUsage] = Field(default_factory=list)
    evidence_ledger: dict = Field(default_factory=dict)
    execution_time_ms: int
    token_usage: int
    created_at: datetime

    @computed_field
    @property
    def total_findings(self) -> int:
        return len(self.findings)

    @computed_field
    @property
    def critical_count(self) -> int:
        return sum(f.severity == Severity.CRITICAL for f in self.findings)

    @computed_field
    @property
    def high_count(self) -> int:
        return sum(f.severity == Severity.HIGH for f in self.findings)

    @computed_field
    @property
    def medium_count(self) -> int:
        return sum(f.severity == Severity.MEDIUM for f in self.findings)

    @computed_field
    @property
    def low_count(self) -> int:
        return sum(f.severity == Severity.LOW for f in self.findings)


class ReviewPage(BaseModel):
    items: list[Review]
    total: int
    page: int
    page_size: int
