from datetime import datetime
from typing import Literal

from app.schemas.finding import Category, Finding, Severity
from pydantic import BaseModel, ConfigDict, Field


class ExpectedFinding(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category: Category
    file_path: str
    line_number: int = Field(ge=1)
    severity: Severity
    is_deletion_related: bool = False


class EvaluationCase(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^[a-z0-9_-]+$")
    name: str
    diff_file: str = Field(pattern=r"^[a-z0-9_-]+\.diff$")
    expected: list[ExpectedFinding]
    context_file: str | None = Field(default=None, pattern=r"^[a-z0-9_-]+\.json$")


class Metrics(BaseModel):
    true_positives: int = Field(ge=0)
    false_positives: int = Field(ge=0)
    false_negatives: int = Field(ge=0)
    precision: float = Field(ge=0, le=1)
    recall: float = Field(ge=0, le=1)
    f1: float = Field(ge=0, le=1)


class EvaluationSummary(Metrics):
    total_cases: int = Field(ge=0)
    completed_cases: int = Field(ge=0)
    failed_cases: int = Field(ge=0)
    provider: Literal["offline", "openai", "groq", "mock"]
    model: str | None
    generated_at: datetime
    dataset_sha256: str
    line_tolerance: int = Field(ge=0, le=10)
    severity_performance: dict[Severity, Metrics]
    harmless_change_false_positives: int = Field(ge=0)
    detection_metrics: Metrics | None = None
    severity_agreement: float | None = Field(default=None, ge=0, le=1)
    exact_case_accuracy: float | None = Field(default=None, ge=0, le=1)
    negative_cases: int = Field(default=0, ge=0)
    negative_cases_with_findings: int = Field(default=0, ge=0)
    pipeline_sha256: str = ""
    configuration_sha256: str = ""


class CaseResult(BaseModel):
    case_id: str
    status: Literal["completed", "failed"]
    metrics: Metrics
    finding_count: int
    findings: list[Finding]
    expected: list[ExpectedFinding]
    matched_expected_indices: list[int]
    matched_prediction_indices: list[int]
    execution_time_ms: int
    token_usage: int
    warnings: list[str]


class EvaluationReport(BaseModel):
    schema_version: Literal[1] = 1
    summary: EvaluationSummary
    cases: list[CaseResult]


class EvaluationStatus(BaseModel):
    available: bool
    result: EvaluationSummary | None
