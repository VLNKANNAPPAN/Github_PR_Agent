import json
import re

from app.agent.tools.diff_parser import ChangedFile
from app.core.security import is_sensitive_path
from app.schemas.finding import AgentOutput, Finding, FindingDraft, Source
from app.utils.redaction import Redactor


def validate_findings(
    output: AgentOutput, files: list[ChangedFile], redactor: Redactor, observed: list[FindingDraft]
) -> list[Finding]:
    changed = {file.file_path: file for file in files}
    static_proofs = {finding.model_dump_json() for finding in observed}
    result = []
    seen = set()
    # Retain verified tool results even if a provider omits them in its final response.
    for draft in [*observed, *output.findings]:
        if draft.title.startswith("bandit:B608") and any(
            value.file_path == draft.file_path
            and value.line_number == draft.line_number
            and value.title.startswith("python:PY005")
            for value in observed
        ):
            continue  # Prefer a proved executed-input SQL flow over its generic string warning.
        file = changed.get(draft.file_path)
        if file is None or file.deleted or file.binary:
            raise ValueError("Finding does not reference an added changed-file line")
        removed = [
            line.content.strip()
            for line in file.lines
            if line.kind == "removed" and line.content.strip()
        ]
        deletion_anchor = (
            draft.is_deletion_related and removed and draft.line_number in file.new_lines()
        )
        if draft.line_number not in file.added_lines and not deletion_anchor:
            raise ValueError("Finding does not reference an added changed-file line")
        if draft.is_deletion_related and not any(
            redactor.redact(line) in redactor.redact(draft.evidence) for line in removed
        ):
            raise ValueError("Deletion-related evidence must also quote removed code")
        if draft.source == Source.STATIC_ANALYSIS:
            if draft.model_dump_json() not in static_proofs:
                raise ValueError("Unverified static analysis claim")
        else:
            if is_sensitive_path(draft.file_path):
                raise ValueError("Sensitive-file content cannot support LLM findings")
            line = redactor.redact(file.new_lines()[draft.line_number]).strip()
            if not line or line not in redactor.redact(draft.evidence):
                raise ValueError("Finding evidence does not contain its changed line")
        data = draft.model_dump(mode="json")
        for key, value in data.items():
            if isinstance(value, str):
                data[key] = redactor.redact(value)
        finding = Finding(**data)
        signature = (
            finding.file_path,
            finding.line_number,
            finding.category,
            re.sub(r"\W+", "", finding.title.lower()),
        )
        if signature not in seen:
            result.append(finding)
            seen.add(signature)
    return result


def parse_findings_independently(
    content: str, files: list[ChangedFile], redactor: Redactor, observed: list[FindingDraft]
) -> tuple[AgentOutput, int]:
    payload = json.loads(content)
    if (
        not isinstance(payload, dict)
        or set(payload) != {"summary", "findings"}
        or not isinstance(payload["findings"], list)
        or len(payload["findings"]) > 200
    ):
        raise ValueError("Invalid final review envelope")
    envelope = AgentOutput(summary=payload["summary"], findings=[])
    accepted = []
    rejected = 0
    for candidate in payload["findings"]:
        try:
            draft = FindingDraft.model_validate(candidate)
            validate_findings(
                AgentOutput(summary=envelope.summary, findings=[draft]), files, redactor, observed
            )
            accepted.append(draft)
        except ValueError:
            rejected += 1
    if rejected and not accepted:
        raise ValueError("All model findings failed validation")
    return AgentOutput(summary=envelope.summary, findings=accepted), rejected
