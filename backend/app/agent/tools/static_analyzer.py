import asyncio
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Literal

from app.agent.tools.diff_parser import ChangedFile
from app.core.security import is_sensitive_path
from app.schemas.finding import FindingDraft
from app.utils.redaction import Redactor
from pydantic import BaseModel, Field


class ToolResult(BaseModel):
    status: Literal["ok", "partial", "unavailable", "error"] = "ok"
    data: dict = Field(default_factory=dict)
    findings: list[FindingDraft] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


async def run_command(arguments: list[str], cwd: Path, timeout: float) -> tuple[int, str]:
    """Only callers' fixed executables/flags reach here. No shell or model-generated commands."""
    environment = {
        key: value
        for key, value in os.environ.items()
        if key.upper() in {"PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "HOME"}
    }
    with tempfile.TemporaryFile() as output:
        process = await asyncio.create_subprocess_exec(
            *arguments,
            cwd=cwd,
            env=environment,
            stdout=output,
            stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            await asyncio.wait_for(process.wait(), timeout)
        except BaseException:
            if process.returncode is None:
                process.kill()
            await process.wait()
            raise
        output.seek(0)
        raw = output.read(1_000_001)
        if len(raw) > 1_000_000:
            raise ValueError("Analyzer output exceeded limit")
        return process.returncode, raw.decode("utf-8")


def snapshot(file: ChangedFile, redactor: Redactor, max_bytes: int) -> str | None:
    if file.binary or file.deleted or is_sensitive_path(file.file_path):
        return None
    lines = file.new_lines()
    if not lines or not file.file_path.endswith(".py"):
        return None
    if max(lines) > max_bytes:
        return None
    text = "\n".join(redactor.redact(lines.get(n, "")) for n in range(1, max(lines) + 1)) + "\n"
    return text if len(text.encode()) <= max_bytes else None


class StaticAnalyzer:
    def __init__(
        self,
        files: list[ChangedFile],
        redactor: Redactor,
        timeout: float,
        max_file_bytes: int,
        contents: dict[str, str] | None = None,
    ):
        self.files = files
        self.redactor = redactor
        self.timeout = timeout
        self.max_file_bytes = max_file_bytes
        self.contents = contents or {}

    async def run(self, tool: Literal["ruff", "bandit", "python"]) -> ToolResult:
        findings: list[FindingDraft] = []
        warnings = []
        with tempfile.TemporaryDirectory(prefix="sentinel-") as directory:
            root = Path(directory)
            mapping: dict[str, ChangedFile] = {}
            manifest = {}
            for index, file in enumerate(self.files):
                text = snapshot(file, self.redactor, self.max_file_bytes)
                full = self.contents.get(file.file_path)
                if (
                    text is not None
                    and full is not None
                    and len(full.encode()) <= self.max_file_bytes
                ):
                    full_lines = full.splitlines()
                    if all(
                        n <= len(full_lines) and full_lines[n - 1] == self.redactor.redact(line)
                        for n, line in file.new_lines().items()
                    ):
                        text = self.redactor.redact(full)
                    else:
                        full = None
                if text is None:
                    continue
                # Flat synthetic names avoid traversal/config discovery and preserve a path map.
                name = f"file_{index}.py"
                (root / name).write_text(text, encoding="utf-8")
                mapping[name] = file
                manifest[name] = {
                    "source": text,
                    "complete": file.old_path is None or full is not None,
                }
            if not mapping:
                return ToolResult(
                    data={"scanned_files": 0},
                    warnings=["No eligible Python text snapshots to scan."],
                )
            if tool == "python":
                input_path = root / "manifest.json"
                input_path.write_text(json.dumps(manifest), encoding="utf-8")
                arguments = [
                    sys.executable,
                    "-I",
                    str(Path(__file__).with_name("python_checks.py")),
                    str(input_path),
                ]
            elif tool == "ruff":
                arguments = [
                    sys.executable,
                    "-I",
                    "-m",
                    "ruff",
                    "check",
                    "--isolated",
                    "--no-cache",
                    "--ignore-noqa",
                    "--output-format",
                    "json",
                    "--select",
                    "E9,F63,F7",
                    ".",
                ]
            else:
                arguments = [
                    sys.executable,
                    "-I",
                    "-m",
                    "bandit",
                    "-r",
                    ".",
                    "-f",
                    "json",
                    "--ignore-nosec",
                    "-q",
                ]
            code, raw = await run_command(arguments, root, self.timeout)
            if code not in {0, 1}:
                return ToolResult(status="error", warnings=[f"{tool} could not complete its scan."])
            payload = json.loads(raw)
            if tool == "python":
                warnings.extend(payload["warnings"])
                sql_proofs = []
                for issue in payload["issues"]:
                    file = mapping.get(issue["filename"])
                    if file is None or issue["line"] not in file.added_lines:
                        continue
                    if issue["rule"] == "PY005":
                        sql_proofs.extend(
                            {"file_path": file.file_path, "line_number": line}
                            for line in [issue["line"], *issue.get("related_lines", [])]
                        )
                    findings.append(
                        FindingDraft(
                            file_path=file.file_path,
                            line_number=issue["line"],
                            severity=issue["severity"],
                            category=issue["category"],
                            title=f"python:{issue['rule']} {issue['title']}",
                            description=issue["description"],
                            evidence=self.redactor.redact(file.new_lines()[issue["line"]]).strip(),
                            suggested_fix=issue["fix"],
                            confidence=issue["confidence"],
                            source="STATIC_ANALYSIS",
                        )
                    )
                return ToolResult(
                    status="partial" if warnings else "ok",
                    findings=findings,
                    warnings=warnings,
                    data={
                        "scanned_files": len(mapping),
                        "complete_files": sum(value["complete"] for value in manifest.values()),
                        "sql_proofs": sql_proofs,
                    },
                )
            issues = payload if tool == "ruff" else payload.get("results", [])
            if tool == "bandit" and payload.get("errors"):
                warnings.append("Bandit could not parse some partial file snapshots.")
            for issue in issues:
                file = mapping.get(Path(issue["filename"]).name)
                if file is None:
                    continue
                line = issue["location"]["row"] if tool == "ruff" else issue["line_number"]
                if line not in file.added_lines:
                    continue
                rule = issue["code"] if tool == "ruff" else issue["test_id"]
                if tool == "bandit" and rule in {
                    "B403",
                    "B404",
                    "B405",
                    "B406",
                    "B407",
                    "B408",
                    "B409",
                    "B410",
                    "B411",
                    "B412",
                    "B413",
                    "B415",
                }:
                    continue  # Import presence alone is not an actionable vulnerability.
                if rule == "invalid-syntax":
                    warnings.append("Ruff could not parse a partial file snapshot.")
                    continue
                message = issue["message"] if tool == "ruff" else issue["issue_text"]
                severity = "MEDIUM" if tool == "ruff" else issue["issue_severity"]
                confidence = (
                    0.95
                    if tool == "ruff"
                    else {
                        "HIGH": 0.95,
                        "MEDIUM": 0.75,
                        "LOW": 0.5,
                    }.get(issue["issue_confidence"], 0.5)
                )
                findings.append(
                    FindingDraft(
                        file_path=file.file_path,
                        line_number=line,
                        severity=severity,
                        category="BUG" if tool == "ruff" else "SECURITY",
                        title=f"{tool}:{rule} {message}"[:200],
                        description=message,
                        evidence=self.redactor.redact(file.new_lines()[line])
                        or "[empty changed line]",
                        suggested_fix=f"Resolve {rule}; verify the behavior with surrounding code.",
                        confidence=confidence,
                        source="STATIC_ANALYSIS",
                    )
                )
        return ToolResult(
            status="partial" if warnings else "ok",
            findings=findings,
            data={"scanned_files": len(mapping), "snapshot_only": True},
            warnings=sorted(set(warnings)),
        )
