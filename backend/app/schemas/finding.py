from enum import StrEnum
from typing import Literal
from uuid import UUID, uuid4

from app.core.security import validate_file_path
from pydantic import BaseModel, ConfigDict, Field, field_validator


class Severity(StrEnum):
    CRITICAL = "CRITICAL"
    HIGH = "HIGH"
    MEDIUM = "MEDIUM"
    LOW = "LOW"


class Category(StrEnum):
    BUG = "BUG"
    SECURITY = "SECURITY"
    PERFORMANCE = "PERFORMANCE"
    CODE_QUALITY = "CODE_QUALITY"


class Source(StrEnum):
    LLM = "LLM"
    STATIC_ANALYSIS = "STATIC_ANALYSIS"


class EvidenceReference(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    artifact_id: str = Field(min_length=1, max_length=600)
    side: Literal["head", "base"]
    start_line: int = Field(ge=1, strict=True)
    end_line: int = Field(ge=1, strict=True)
    quote: str = Field(min_length=1, max_length=4000)


class RegressionHypothesis(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    contract: str = Field(min_length=1, max_length=900)
    contract_provenance: list[EvidenceReference] = Field(min_length=1, max_length=8)
    trigger: str = Field(min_length=1, max_length=900)
    impact: str = Field(min_length=1, max_length=900)
    introduced_by_change: str = Field(min_length=1, max_length=900)
    changed_statement: EvidenceReference
    supporting_evidence: list[EvidenceReference] = Field(max_length=12)
    symbol: str = Field(min_length=1, max_length=200)
    causal_mechanism: str = Field(min_length=1, max_length=1000)
    alternatives_considered: list[str] = Field(max_length=8)

    def render(self) -> str:
        return (
            f"Contract: {self.contract}\nTrigger: {self.trigger}\nImpact: {self.impact}\n"
            f"Introduced by change: {self.introduced_by_change}"
        )


class FindingDraft(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    file_path: str
    line_number: int = Field(ge=1, strict=True)
    severity: Severity
    category: Category
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1, max_length=4000)
    evidence: str = Field(min_length=1, max_length=4000)
    suggested_fix: str = Field(min_length=1, max_length=4000)
    confidence: float = Field(ge=0, le=1, allow_inf_nan=False)
    source: Source
    is_deletion_related: bool = False
    # Optional for historical reports/static diagnostics. New model proposals require this
    # at the runtime evidence boundary; schema validity alone is never a defect verdict.
    hypothesis: RegressionHypothesis | None = None

    _path = field_validator("file_path")(validate_file_path)


class Finding(FindingDraft):
    id: UUID = Field(default_factory=uuid4)
    verification_label: Literal["unverified", "source_backed", "analyzer_reported"] = "unverified"
    structural_validated: bool = False
    observation_ids: list[str] = Field(default_factory=list, max_length=100)


class AgentOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    summary: str = Field(min_length=1, max_length=8000)
    findings: list[FindingDraft] = Field(max_length=200)
