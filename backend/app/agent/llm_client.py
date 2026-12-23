from __future__ import annotations

import asyncio
import json
import re
from time import monotonic
from typing import Protocol

import httpx
from app.core.config import Settings
from app.schemas.finding import AgentOutput
from app.schemas.provider import ModelUsage, record_usage
from pydantic import BaseModel, ConfigDict, Field, ValidationError


class ProviderError(RuntimeError):
    def __init__(self, message: str, code: str = "provider_error"):
        super().__init__(message)
        self.code = code


class ToolCall(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str = Field(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9_-]+$")
    name: str = Field(min_length=1, max_length=100)
    arguments: str = Field(max_length=10_000)


class LLMResponse(BaseModel):
    content: str | None = Field(default=None, max_length=100_000)
    tool_calls: list[ToolCall] = Field(default_factory=list, max_length=30)
    token_usage: int = Field(default=0, ge=0)
    cached_tokens: int = Field(default=0, ge=0)


def strict_schema(value):
    """Portable structural schema; application validation retains all tighter constraints."""
    if isinstance(value, list):
        return [strict_schema(item) for item in value]
    if not isinstance(value, dict):
        return value
    omitted = {
        "title",
        "default",
        "minimum",
        "maximum",
        "minLength",
        "maxLength",
        "minItems",
        "maxItems",
        "pattern",
    }
    result = {
        key: (
            {name: strict_schema(schema) for name, schema in item.items()}
            if key in {"properties", "$defs"}
            else strict_schema(item)
        )
        for key, item in value.items()
        if key not in omitted
    }
    if result.get("type") == "object":
        result["required"] = list(result.get("properties", {}))
        result["additionalProperties"] = False
    return result


def review_output_schema():
    # Stored historical findings may lack a hypothesis; new provider outputs may not.
    schema = strict_schema(AgentOutput.model_json_schema())
    schema["$defs"]["Source"]["enum"] = ["LLM"]
    schema["$defs"]["FindingDraft"]["properties"]["hypothesis"] = {
        "$ref": "#/$defs/RegressionHypothesis"
    }
    return schema


def duration_seconds(value: str) -> float:
    return sum(
        float(number) * {"ms": 0.001, "s": 1, "m": 60, "h": 3600}[unit]
        for number, unit in re.findall(r"(\d+(?:\.\d+)?)(ms|s|m|h)", value.lower())
    )


class GroqClient:
    """Separate native-tool and strict-output stages: Groq does not support both together."""

    uses_provider_tokens = True

    def __init__(
        self,
        settings: Settings,
        transport: httpx.AsyncBaseTransport | None = None,
        credential_slot: str = "primary",
    ):
        self.settings, self.transport = settings, transport
        self.credential_slot = credential_slot
        self.available_tokens: int | None = None
        self.token_reset_at = 0.0
        self.quota_reset_at = 0.0
        self.request_lock = asyncio.Lock()

    async def _request(self, payload: dict) -> LLMResponse:
        event = dict(
            model=self.settings.groq_model,
            credential_slot=self.credential_slot,
            phase="tools" if "tools" in payload else "output",
        )
        try:
            async with self.request_lock:
                result = await self._request_locked(payload)
            record_usage(
                ModelUsage(
                    **event,
                    status="succeeded",
                    token_usage=result.token_usage,
                    cached_tokens=result.cached_tokens,
                )
            )
            return result
        except ProviderError as exc:
            record_usage(ModelUsage(**event, status="failed", error_code=exc.code))
            raise
        except asyncio.CancelledError:
            record_usage(ModelUsage(**event, status="cancelled", error_code="cancelled"))
            raise

    async def _request_locked(self, payload: dict) -> LLMResponse:
        if self.quota_reset_at > monotonic():
            raise ProviderError("Groq daily quota is unavailable", "daily_quota_exhausted")
        async with httpx.AsyncClient(
            timeout=self.settings.provider_timeout_seconds,
            transport=self.transport,
            follow_redirects=False,
        ) as client:
            for attempt in range(3):
                try:
                    estimated = (
                        payload["max_completion_tokens"]
                        + len(json.dumps(payload).encode()) // 3
                        + 256
                    )
                    if (
                        self.transport is None
                        and self.available_tokens is not None
                        and estimated > self.available_tokens
                        and self.token_reset_at > monotonic()
                    ):
                        await asyncio.sleep(min(60, self.token_reset_at - monotonic()))
                    async with client.stream(
                        "POST",
                        "https://api.groq.com/openai/v1/chat/completions",
                        headers={
                            "Authorization": "Bearer "
                            + self.settings.groq_api_key.get_secret_value()
                        },
                        json=payload,
                    ) as response:
                        if self.transport is None:
                            remaining = response.headers.get("x-ratelimit-remaining-tokens")
                            reset = response.headers.get("x-ratelimit-reset-tokens", "")
                            if remaining and remaining.isdigit():
                                self.available_tokens = int(remaining)
                                seconds = duration_seconds(reset)
                                self.token_reset_at = monotonic() + seconds
                        if response.status_code >= 300:
                            code = (
                                "authentication"
                                if response.status_code in {401, 403}
                                else (
                                    "rate_limited"
                                    if response.status_code == 429
                                    else "request_rejected"
                                )
                            )
                            error_body = bytearray()
                            async for chunk in response.aiter_bytes():
                                error_body.extend(chunk)
                                if len(error_body) > 20_000:
                                    raise ProviderError(
                                        "Oversized provider error", "invalid_response"
                                    )
                            message = ""
                            try:
                                error = json.loads(error_body).get("error", {})
                                provider_code = error.get("code", "")
                                message = error.get("message", "")
                                if not isinstance(message, str):
                                    message = ""
                                if isinstance(provider_code, str) and re.fullmatch(
                                    r"[a-z_]{1,60}", provider_code
                                ):
                                    code = provider_code
                            except (ValueError, TypeError, AttributeError):
                                pass
                            if response.status_code == 429 and re.search(
                                r"\b(?:TPD|RPD)\b|(?:tokens|requests) per day", message, re.I
                            ):
                                wait = re.search(
                                    r"try again in\s+((?:\d+(?:\.\d+)?(?:ms|s|m|h)\s*)+)",
                                    message,
                                    re.I,
                                )
                                try:
                                    delay = float(response.headers.get("retry-after", ""))
                                except ValueError:
                                    delay = duration_seconds(wait[1]) if wait else 3600
                                self.quota_reset_at = monotonic() + max(60, min(delay, 86400))
                                raise ProviderError(
                                    "Groq daily quota is unavailable", "daily_quota_exhausted"
                                )
                            if (
                                response.status_code in {408, 429, 500, 502, 503, 504}
                                and attempt < 2
                            ):
                                try:
                                    delay = float(
                                        response.headers.get("retry-after", 0.5 * 2**attempt)
                                    )
                                except ValueError:
                                    delay = 0.5 * 2**attempt
                                await asyncio.sleep(max(0.1, min(delay, 60)))
                                continue
                            raise ProviderError("Groq request failed (" + code + ")", code)
                        raw = bytearray()
                        async for chunk in response.aiter_bytes():
                            raw.extend(chunk)
                            if len(raw) > 1_000_000:
                                raise ProviderError(
                                    "Groq response exceeded the size limit", "invalid_response"
                                )
                    data = json.loads(raw)
                    choice = data["choices"][0]
                    message = choice["message"]
                    if message.get("refusal") or choice.get("finish_reason") in {
                        "length",
                        "content_filter",
                    }:
                        raise ProviderError("Groq refused or truncated the review", "truncated")
                    return LLMResponse(
                        content=message.get("content"),
                        tool_calls=[
                            ToolCall(
                                id=call["id"],
                                name=call["function"]["name"],
                                arguments=call["function"]["arguments"],
                            )
                            for call in message.get("tool_calls", [])
                        ],
                        token_usage=data["usage"]["total_tokens"],
                        cached_tokens=data["usage"]
                        .get("prompt_tokens_details", {})
                        .get("cached_tokens", 0),
                    )
                except httpx.TransportError:
                    if attempt == 2:
                        raise ProviderError("Groq connection failed", "connection_failed") from None
                    await asyncio.sleep(0.5 * 2**attempt)
                except (ValueError, KeyError, IndexError, TypeError, AttributeError):
                    raise ProviderError(
                        "Groq returned an invalid response", "invalid_response"
                    ) from None
        raise ProviderError("Groq request failed")

    def _base_payload(self, messages: list[dict], max_tokens: int) -> dict:
        return {
            "model": self.settings.groq_model,
            "messages": messages,
            "max_completion_tokens": max_tokens,
            "temperature": 0,
            "reasoning_effort": self.settings.groq_reasoning_effort,
        }

    async def complete(
        self, messages: list[dict], tools: list[dict], max_output_tokens: int
    ) -> LLMResponse:
        first_turn = not any(message["role"] == "assistant" for message in messages)
        from app.agent.prompts import SYSTEM_PROMPT

        instruction = {
            "role": "system",
            "content": (
                SYSTEM_PROMPT
                + "\nCurrent phase: collect evidence, do not generate review JSON yet. "
                + (
                    "Call get_changed_files now, with empty JSON arguments. Do not answer in text. "
                    if first_turn
                    else "Use tools for additional context, or respond REVIEW_READY. "
                )
                + "A separate strict JSON stage follows."
            ),
        }
        # Baseline findings belong to final analysis, not to the tool-selection task. In
        # particular their final-output instruction must not compete with this phase.
        evidence_messages = []
        for message in messages:
            if message["role"] == "system":
                continue
            try:
                body = json.loads(message.get("content") or "null")
            except (ValueError, TypeError):
                body = None
            if isinstance(body, dict) and "untrusted_baseline_evidence" in body:
                continue
            evidence_messages.append(message)
        stage_task = {
            "role": "user",
            "content": (
                "Call get_changed_files with empty JSON arguments now."
                if first_turn
                else "Request any needed context, or respond REVIEW_READY."
            ),
        }
        payload = self._base_payload(
            [instruction, *evidence_messages, stage_task], min(1024, max_output_tokens)
        )
        payload["reasoning_effort"] = self.settings.groq_reasoning_effort
        payload["tools"] = [
            {
                "type": "function",
                "function": {
                    key: value for key, value in tool["function"].items() if key != "strict"
                },
            }
            for tool in tools
        ]
        payload["parallel_tool_calls"] = False
        payload["tool_choice"] = (
            {"type": "function", "function": {"name": "get_changed_files"}}
            if first_turn
            else "auto"
        )
        return await self._request(payload)

    async def finalize(
        self,
        messages: list[dict],
        max_output_tokens: int,
        review_task: str = "Return the final review JSON now.",
    ) -> LLMResponse:
        from app.agent.prompts import SYSTEM_PROMPT

        # Encode the trace as untrusted data; the strict-output request has no tool definitions.
        payload = self._base_payload(
            [
                {
                    "role": "system",
                    "content": SYSTEM_PROMPT + "\n" + review_task,
                },
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            "untrusted_evidence_trace": [
                                {"role": message["role"], "content": message.get("content")}
                                for message in messages
                                if message["role"] != "system"
                            ]
                        }
                    ),
                },
            ],
            max_output_tokens,
        )
        payload["response_format"] = {
            "type": "json_schema",
            "json_schema": {
                "name": "review_output",
                "strict": True,
                "schema": review_output_schema(),
            },
        }
        return await self._request(payload)

    async def verify(
        self, messages: list[dict], candidate: AgentOutput, max_output_tokens: int
    ) -> LLMResponse:
        return await self.finalize(
            [
                *messages,
                {
                    "role": "user",
                    "content": json.dumps({"candidate_review": candidate.model_dump(mode="json")}),
                },
            ],
            max_output_tokens,
            review_task=(
                "Perform a fresh verification pass against the source and context. First try to "
                "disprove each candidate using guards, sanitizers, caller contracts "
                "and middleware. "
                "Remove unsupported or duplicate candidates. Then inspect for missed data-flow, "
                "authorization, lifetime, boundary and business-contract defects. Do not invent "
                "missing requirements. Return the corrected complete set of additional "
                "LLM findings."
            ),
        )


class GroqRoutingClient(GroqClient):
    """Quota failover only; response quality never selects a model or credential."""

    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None):
        self.settings = settings
        self.routes = []
        seen = set()
        models = [settings.groq_model]
        if settings.groq_enable_model_fallback:
            models.append(settings.groq_fallback_model)
        for model in models:
            for slot, key in (
                ("primary", settings.groq_api_key),
                ("fallback", settings.groq_api_key_fallback),
            ):
                signature = (model, key.get_secret_value())
                if not signature[1] or signature in seen:
                    continue
                seen.add(signature)
                configured = settings.model_copy(update={"groq_model": model, "groq_api_key": key})
                self.routes.append(GroqClient(configured, transport, credential_slot=slot))
        self.routing_lock = asyncio.Lock()

    async def _dispatch(self, method, *args, **kwargs):
        async with self.routing_lock:
            last = None
            for route in self.routes:
                try:
                    return await getattr(route, method)(*args, **kwargs)
                except ProviderError as exc:
                    if exc.code not in {
                        "daily_quota_exhausted",
                        "rate_limited",
                        "rate_limit_exceeded",
                    }:
                        raise
                    last = exc
            raise last or ProviderError("No configured Groq route", "authentication")

    async def complete(self, messages, tools, max_output_tokens):
        return await self._dispatch("complete", messages, tools, max_output_tokens)

    async def finalize(
        self, messages, max_output_tokens, review_task="Return the final review JSON now."
    ):
        return await self._dispatch(
            "finalize", messages, max_output_tokens, review_task=review_task
        )


def create_llm_client(settings: Settings) -> LLMClient:
    if settings.review_mode == "static_only":
        return OfflineClient()
    if settings.llm_provider == "groq":
        return GroqRoutingClient(settings)
    return OfflineClient() if settings.llm_provider == "offline" else OpenAIClient(settings)


class LLMClient(Protocol):
    async def complete(
        self, messages: list[dict], tools: list[dict], max_output_tokens: int
    ) -> LLMResponse: ...


class OpenAIClient:
    """Native Chat Completions function calls + strict structured output, without a framework."""

    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None):
        self.settings = settings
        self.transport = transport

    async def complete(
        self, messages: list[dict], tools: list[dict], max_output_tokens: int
    ) -> LLMResponse:
        payload = {
            "model": self.settings.openai_model,
            "messages": messages,
            "tools": tools,
            "parallel_tool_calls": False,
            "max_completion_tokens": max_output_tokens,
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "review_output",
                    "strict": True,
                    "schema": review_output_schema(),
                },
            },
        }
        if not tools:
            payload.pop("tools")
            payload.pop("parallel_tool_calls")
        async with httpx.AsyncClient(
            timeout=self.settings.provider_timeout_seconds,
            transport=self.transport,
            follow_redirects=False,
        ) as client:
            for attempt in range(3):
                try:
                    response = await client.post(
                        self.settings.openai_base_url.rstrip("/") + "/chat/completions",
                        headers={
                            "Authorization": "Bearer "
                            + self.settings.openai_api_key.get_secret_value()
                        },
                        json=payload,
                    )
                    if response.status_code in {408, 409, 429, 500, 502, 503, 504}:
                        if attempt < 2:
                            await asyncio.sleep(0.25 * 2**attempt)
                            continue
                    response.raise_for_status()
                    data = response.json()
                    choice = data["choices"][0]
                    message = choice["message"]
                    if message.get("refusal") or choice.get("finish_reason") in {
                        "length",
                        "content_filter",
                    }:
                        raise ProviderError("Provider refused or truncated the review")
                    return LLMResponse(
                        content=message.get("content"),
                        tool_calls=[
                            ToolCall(
                                id=call["id"],
                                name=call["function"]["name"],
                                arguments=call["function"]["arguments"],
                            )
                            for call in message.get("tool_calls", [])
                        ],
                        token_usage=data["usage"]["total_tokens"],
                    )
                except httpx.TransportError:
                    if attempt == 2:
                        raise ProviderError("Provider connection failed") from None
                    await asyncio.sleep(0.25 * 2**attempt)
                except (
                    httpx.HTTPStatusError,
                    KeyError,
                    IndexError,
                    ValueError,
                    TypeError,
                    AttributeError,
                    ValidationError,
                ):
                    raise ProviderError(
                        "Provider returned an invalid or unsuccessful response"
                    ) from None
        raise ProviderError("Provider request failed")

    async def verify(
        self, messages: list[dict], candidate: AgentOutput, max_output_tokens: int
    ) -> LLMResponse:
        return await self.complete(
            [
                *messages,
                {
                    "role": "user",
                    "content": json.dumps(
                        {
                            "candidate_review": candidate.model_dump(mode="json"),
                            "verification_task": (
                                "Disprove unsupported candidates, then check for missed subst"
                                "antive defects. Return corrected JSON findings grounded in s"
                                "ource."
                            ),
                        }
                    ),
                },
            ],
            [],
            max_output_tokens,
        )


class OfflineClient:
    """Deterministic tool driver, explicitly NOT an AI review or an evaluation oracle."""

    uses_provider_tokens = False

    async def complete(
        self, messages: list[dict], tools: list[dict], max_output_tokens: int
    ) -> LLMResponse:
        outputs = [
            json.loads(message["content"]) for message in messages if message["role"] == "tool"
        ]
        if not outputs:
            return LLMResponse(
                tool_calls=[
                    ToolCall(id=f"offline_{index}", name=name, arguments="{}")
                    for index, name in enumerate(
                        [
                            "get_changed_files",
                            "run_python_analysis",
                            "run_ruff",
                            "run_bandit",
                            "scan_secrets",
                        ]
                    )
                ]
            )
        findings = [finding for output in outputs for finding in output.get("findings", [])]
        return LLMResponse(
            content=json.dumps(
                {
                    "summary": (
                        f"Offline scan produced {len(findings)} candidate finding(s). "
                        "No LLM analysis was performed. Review partial-snapshot and tool warnings."
                    ),
                    "findings": findings,
                }
            )
        )
