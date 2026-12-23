import asyncio
import logging
from time import perf_counter

from app.agent.evidence import EvidenceLedger
from app.agent.tools.context_retriever import ContextRequest, ContextRetriever
from app.agent.tools.diff_parser import ChangedFile
from app.agent.tools.security_scanner import SecretScanner
from app.agent.tools.static_analyzer import StaticAnalyzer, ToolResult
from app.core.config import Settings
from app.core.security import is_sensitive_path
from app.utils.redaction import Redactor
from pydantic import BaseModel, ConfigDict, ValidationError

logger = logging.getLogger(__name__)


class EmptyInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


def redact_tree(value, redactor: Redactor):
    if isinstance(value, str):
        return redactor.redact(value)
    if isinstance(value, list):
        return [redact_tree(item, redactor) for item in value]
    if isinstance(value, dict):
        return {key: redact_tree(item, redactor) for key, item in value.items()}
    return value


class ToolRegistry:
    def __init__(
        self,
        files: list[ChangedFile],
        settings: Settings,
        redactor: Redactor,
        context: ContextRetriever | None = None,
    ):
        self.files = files
        self.settings = settings
        self.redactor = redactor
        self.ledger = EvidenceLedger(redactor, settings.max_evidence_bytes)
        self.ledger.add_diff(files)
        self.context = context or ContextRetriever(
            files, redactor, max_file_bytes=settings.max_file_bytes
        )
        self.analyzer = StaticAnalyzer(
            files,
            redactor,
            settings.tool_timeout_seconds,
            settings.max_file_bytes,
            contents=self.context.contents,
        )
        self.scanner = SecretScanner(files, redactor, settings.tool_timeout_seconds)
        self.output_bytes = 0
        self.calls = 0
        self.observed_findings = []
        self.warnings: set[str] = set()
        self.cache: dict[str, ToolResult] = {}
        self.inputs = {
            "get_changed_files": (
                EmptyInput,
                "List changed files, added line ranges and statistics.",
            ),
            "retrieve_file_context": (
                ContextRequest,
                "Read bounded surrounding changed-file context.",
            ),
            "analyze_code_context": (
                ContextRequest,
                "Inspect bounded imports and function context.",
            ),
            "run_ruff": (EmptyInput, "Run isolated Ruff on eligible Python diff snapshots."),
            "run_bandit": (EmptyInput, "Run Bandit security checks on Python diff snapshots."),
            "run_python_analysis": (
                EmptyInput,
                "Run bounded Python AST/data-flow checks on complete file context.",
            ),
            "scan_secrets": (
                EmptyInput,
                "Scan additions for secrets; return redacted evidence only.",
            ),
        }

    def definitions(self) -> list[dict]:
        return [
            {
                "type": "function",
                "function": {
                    "name": name,
                    "description": description,
                    "strict": True,
                    "parameters": {
                        **model.model_json_schema(),
                        "required": list(model.model_fields),
                    },
                },
            }
            for name, (model, description) in self.inputs.items()
        ]

    async def execute(self, name: str, arguments: str) -> ToolResult:
        started = perf_counter()
        parsed = None
        if name in self.inputs:
            try:
                parsed = self.inputs[name][0].model_validate_json(arguments).model_dump()
            except ValueError:
                pass
        cached = name in self.cache
        try:
            result = await self._execute(name, arguments)
        except BaseException:
            self.ledger.record(
                "tool_call",
                tool=name[:100],
                arguments=parsed,
                status="interrupted_or_budget_exhausted",
            )
            raise
        artifact_id = f"tool:{self.calls}"
        if name in {"retrieve_file_context", "analyze_code_context"} and result.status == "ok":
            retained = self.ledger.add_context(
                result.data["file_path"],
                result.data["lines"],
                artifact_id=artifact_id,
                complete=False,
                reason="requested_context_excerpt",
            )
        else:
            retained = self.ledger.add(
                artifact_id,
                kind="tool_result",
                payload=result.model_dump(mode="json"),
                reason="cached_result" if cached else "tool_execution",
                locator=name[:100],
            )
        self.ledger.record(
            "tool_call",
            tool=name[:100],
            arguments=parsed,
            status=result.status,
            artifact_id=retained,
            cached=cached,
            duration_ms=int((perf_counter() - started) * 1000),
        )
        if retained:
            result.data["evidence_artifact_id"] = retained
        if self.ledger.truncated:
            self.warnings.add("Evidence ledger budget exhausted; missing evidence cannot be cited.")
        return result

    async def _execute(self, name: str, arguments: str) -> ToolResult:
        if self.calls >= self.settings.max_tool_calls:
            raise ValueError("Tool call budget exhausted")
        self.calls += 1
        start = perf_counter()
        if name not in self.inputs:
            self.warnings.add("Unknown tool rejected.")
            return ToolResult(status="error", warnings=["Unknown tool rejected."])
        try:
            parsed = self.inputs[name][0].model_validate_json(arguments)
            if name in self.cache:
                return self.cache[name].model_copy(deep=True)
            async with asyncio.timeout(self.settings.tool_timeout_seconds):
                if name == "get_changed_files":
                    result = ToolResult(
                        data={
                            "available_context_paths": sorted(self.context.contents),
                            "files": [
                                {
                                    "file_path": file.file_path,
                                    "old_path": file.old_path,
                                    "added_ranges": file.changed_ranges,
                                    "added": len(file.added_lines),
                                    "removed": sum(line.kind == "removed" for line in file.lines),
                                    "binary": file.binary,
                                    "deleted": file.deleted,
                                    "sensitive": is_sensitive_path(file.file_path),
                                }
                                for file in self.files
                            ],
                        }
                    )
                elif name in {"retrieve_file_context", "analyze_code_context"}:
                    context = await asyncio.to_thread(self.context.retrieve, parsed)
                    result = ToolResult(data=context.model_dump())
                elif name in {"run_ruff", "run_bandit", "run_python_analysis"}:
                    result = await self.analyzer.run(
                        "python" if name == "run_python_analysis" else name.removeprefix("run_")
                    )
                else:
                    result = await self.scanner.scan()
            result = ToolResult.model_validate(
                redact_tree(result.model_dump(mode="json"), self.redactor)
            )
            if name in {"run_ruff", "run_bandit", "run_python_analysis", "scan_secrets"}:
                identity = self.ledger.add(
                    f"analyzer:{name}",
                    kind="analyzer",
                    payload=result.model_dump(mode="json"),
                    reason="observed_diagnostic_not_confirmed_defect",
                    locator=name,
                )
                if identity:
                    for finding in result.findings:
                        self.ledger.observations.setdefault(finding.model_dump_json(), []).append(
                            identity
                        )
            if name == "run_bandit" and "run_python_analysis" in self.cache:
                proofs = self.cache["run_python_analysis"].data.get("sql_proofs", [])
                result.findings = [
                    finding
                    for finding in result.findings
                    if not (
                        finding.title.startswith("bandit:B608")
                        and {"file_path": finding.file_path, "line_number": finding.line_number}
                        in proofs
                    )
                ]
            size = len(result.model_dump_json().encode())
            if self.output_bytes + size > self.settings.max_context_bytes:
                result = ToolResult(status="error", warnings=["Tool context budget exhausted."])
            else:
                self.output_bytes += size
                self.observed_findings.extend(result.findings)
        except (
            ValueError,
            OSError,
            TimeoutError,
            KeyError,
            TypeError,
            AttributeError,
            ValidationError,
        ):
            result = ToolResult(
                status="error", warnings=["Tool failed or arguments were rejected."]
            )
        self.warnings.update(result.warnings)
        if name in {"run_ruff", "run_bandit", "run_python_analysis", "scan_secrets"}:
            self.cache[name] = result.model_copy(deep=True)
        logger.info(
            "tool_complete name=%s status=%s duration_ms=%d",
            name,
            result.status,
            int((perf_counter() - start) * 1000),
        )
        return result
