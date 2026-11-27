import json
import shutil
import tempfile
from pathlib import Path

from app.agent.tools.diff_parser import ChangedFile
from app.agent.tools.static_analyzer import ToolResult, run_command
from app.core.security import is_sensitive_path
from app.schemas.finding import FindingDraft
from app.utils.redaction import Redactor, find_secrets

# A controlled config prevents a repository from weakening scanner rules.
GITLEAKS_CONFIG = (
    """title = "PR Sentinel"
[[rules]]
id = "api-token"
description = "Potential API token"
regex = """
    + "'''"
    + r"(sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|AKIA[A-Z0-9]{16})"
    + "'''"
    + """
[[rules]]
id = "credential-assignment"
description = "Potential credential assignment"
regex = """
    + "'''"
    + r"""(?i)(api[_-]?key|password|secret|access[_-]?token)[ \t]*[:=][ \t]*["'][^"'\r\n]{4,}["']"""
    + "'''"
    + "\n"
)


def secret_finding(file: ChangedFile, line: int, evidence: str) -> FindingDraft:
    return FindingDraft(
        file_path=file.file_path,
        line_number=line,
        severity="HIGH",
        category="SECURITY",
        title="Potential exposed credential",
        description="A changed line contains a potential secret.",
        evidence=evidence or "[REDACTED]",
        suggested_fix=(
            "Remove the credential, load it from a secret store, and rotate it if it was real."
        ),
        confidence=0.85,
        source="STATIC_ANALYSIS",
    )


class SecretScanner:
    def __init__(self, files: list[ChangedFile], redactor: Redactor, timeout: float):
        self.files = files
        self.redactor = redactor
        self.timeout = timeout

    async def scan(self) -> ToolResult:
        findings: dict[tuple[str, int], FindingDraft] = {}
        for file in self.files:
            for line in file.lines:
                if line.kind == "added" and (
                    find_secrets(line.content)
                    or ("-----BEGIN" in line.content and "PRIVATE KEY-----" in line.content)
                ):
                    evidence = (
                        "[Excluded sensitive file]"
                        if is_sensitive_path(file.file_path)
                        else (self.redactor.redact(line.content))
                    )
                    findings[file.file_path, line.new_line] = secret_finding(
                        file,
                        line.new_line,
                        evidence,
                    )
        executable = shutil.which("gitleaks")
        warnings = []
        if not executable:
            warnings.append("Gitleaks unavailable; built-in credential patterns were used.")
        else:
            with tempfile.TemporaryDirectory(prefix="sentinel-secrets-") as directory:
                root = Path(directory)
                source = root / "source"
                source.mkdir()
                mapping = {}
                for index, file in enumerate(self.files):
                    if file.binary or file.deleted or is_sensitive_path(file.file_path):
                        continue
                    name = f"file_{index}.txt"
                    additions = [line for line in file.lines if line.kind == "added"]
                    mapping[name] = (file, additions)
                    (source / name).write_text(
                        "\n".join(line.content for line in additions), encoding="utf-8"
                    )
                config = root / "rules.toml"
                config.write_text(GITLEAKS_CONFIG, encoding="utf-8")
                report = root / "report.json"
                code, _ = await run_command(
                    [
                        executable,
                        "dir",
                        str(source),
                        "--config",
                        str(config),
                        "--redact=100",
                        "--report-format",
                        "json",
                        "--report-path",
                        str(report),
                        "--no-banner",
                    ],
                    root,
                    self.timeout,
                )
                if code not in {0, 1} or not report.exists() or report.stat().st_size > 1_000_000:
                    warnings.append("Gitleaks failed; built-in credential patterns were used.")
                else:
                    for issue in json.loads(report.read_text(encoding="utf-8")):
                        entry = mapping.get(Path(issue["File"]).name)
                        if not entry:
                            continue
                        file, additions = entry
                        index = issue["StartLine"] - 1
                        if 0 <= index < len(additions):
                            number = additions[index].new_line
                            # Never include a scanner's raw match, even with --redact enabled.
                            findings[file.file_path, number] = secret_finding(
                                file,
                                number,
                                "[REDACTED by secret scanner]",
                            )
        return ToolResult(
            status="partial" if warnings else "ok",
            findings=list(findings.values()),
            warnings=warnings,
            data={"gitleaks_available": bool(executable)},
        )
