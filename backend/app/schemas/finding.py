from enum import StrEnum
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

    _path = field_validator("file_path")(validate_file_path)


class Finding(FindingDraft):
    id: UUID = Field(default_factory=uuid4)


class AgentOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    summary: str = Field(min_length=1, max_length=8000)
    findings: list[FindingDraft] = Field(max_length=200)
