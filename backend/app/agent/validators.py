import json
import re

from app.agent.evidence import EvidenceLedger
from app.agent.tools.diff_parser import ChangedFile
from app.core.security import is_sensitive_path
from app.schemas.finding import AgentOutput, Finding, FindingDraft, Source
from app.utils.redaction import Redactor


def validate_findings(
    output: AgentOutput,
    files: list[ChangedFile],
    redactor: Redactor,
    observed: list[FindingDraft],
    ledger: EvidenceLedger | None = None,
) -> list[Finding]:
    changed = {file.file_path: file for file in files}
    static_proofs = {finding.model_dump_json() for finding in observed}
    result = []
    seen = {}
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
            if ledger is not None:
                hypothesis = draft.hypothesis
                if hypothesis is None:
                    raise ValueError("A structured regression hypothesis is required")
                refs = [
                    *hypothesis.contract_provenance,
                    hypothesis.changed_statement,
                    *hypothesis.supporting_evidence,
                ]
                for ref in refs:
                    ledger.validate_reference(ref)
                changed_ref = hypothesis.changed_statement
                if (
                    changed_ref.artifact_id != f"diff:{draft.file_path}"
                    or changed_ref.side != "head"
                    or not changed_ref.start_line <= draft.line_number <= changed_ref.end_line
                    or line not in redactor.redact(changed_ref.quote)
                ):
                    raise ValueError("Changed statement must cite the reviewed diff anchor")
        data = draft.model_dump(mode="json")
        if ledger is not None:
            data = ledger.clean(data)
        else:
            # Nested hypotheses can also contain secret-looking source excerpts.
            def clean(value):
                if isinstance(value, str):
                    return redactor.redact(value)
                if isinstance(value, list):
                    return [clean(v) for v in value]
                if isinstance(value, dict):
                    return {k: clean(v) for k, v in value.items()}
                return value

            data = clean(data)
        finding = Finding(**data)
        finding.structural_validated = True
        if ledger is not None:
            if draft.source == Source.STATIC_ANALYSIS:
                finding.observation_ids = ledger.observations.get(draft.model_dump_json(), [])
                finding.verification_label = (
                    "analyzer_reported" if finding.observation_ids else "unverified"
                )
            else:
                finding.verification_label = "source_backed"
                finding.description = finding.hypothesis.render()
                finding.observation_ids = sorted({ref.artifact_id for ref in refs})
        signature = (
            finding.file_path,
            finding.line_number,
            finding.category,
            re.sub(r"\W+", "", finding.title.lower()),
        )
        if finding.hypothesis is not None and finding.source == Source.LLM:
            h = finding.hypothesis
            signature = (
                finding.file_path,
                h.symbol.strip(),
                *(re.sub(r"\s+", " ", v).strip().lower() for v in (h.trigger, h.causal_mechanism)),
            )
        if signature not in seen:
            seen[signature] = finding
            result.append(finding)
        else:
            retained = seen[signature]
            retained.observation_ids = sorted(
                set(retained.observation_ids + finding.observation_ids)
            )[:100]
    return result


def parse_findings_independently(
    content: str,
    files: list[ChangedFile],
    redactor: Redactor,
    observed: list[FindingDraft],
    ledger: EvidenceLedger | None = None,
    phase: str = "proposal",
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
            if ledger is not None:
                ledger.record("hypothesis", phase=phase, candidate=draft.model_dump(mode="json"))
            validate_findings(
                AgentOutput(summary=envelope.summary, findings=[draft]),
                files,
                redactor,
                observed,
                ledger,
            )
            accepted.append(draft)
        except ValueError:
            rejected += 1
            if ledger is not None:
                ledger.record(
                    "validation",
                    phase=phase,
                    outcome="withheld",
                    reason="invalid_structure_location_or_unacquired_evidence",
                )
    if rejected and not accepted and ledger is None:
        raise ValueError("All model findings failed validation")
    if ledger is not None:
        ledger.record(
            "candidate_assessment",
            phase=phase,
            accepted=len(accepted),
            withheld=rejected,
            semantic_correctness="not_established",
            reproduction="not_performed",
        )
    return AgentOutput(summary=envelope.summary, findings=accepted), rejected
