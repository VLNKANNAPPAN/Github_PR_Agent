from contextvars import ContextVar
from typing import Literal

from pydantic import BaseModel, Field


class ModelUsage(BaseModel):
    model: str
    credential_slot: Literal["primary", "fallback"] = "primary"
    phase: Literal["tools", "output"]
    status: Literal["succeeded", "failed", "cancelled"]
    token_usage: int = Field(default=0, ge=0)
    cached_tokens: int = Field(default=0, ge=0)
    error_code: str | None = Field(default=None, pattern=r"^[a-z_]{1,60}$")


MODEL_USAGE: ContextVar[list[ModelUsage] | None] = ContextVar("model_usage", default=None)


def record_usage(event: ModelUsage) -> None:
    events = MODEL_USAGE.get()
    if events is not None:
        events.append(event)
