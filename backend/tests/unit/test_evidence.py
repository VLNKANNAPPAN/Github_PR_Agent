import copy
import json

import pytest
from app.agent.evidence import EvidenceLedger
from app.agent.llm_client import LLMResponse, review_output_schema
from app.agent.orchestrator import ReviewAgent
from app.agent.tool_registry import ToolRegistry
from app.agent.validators import parse_findings_independently, validate_findings
from app.schemas.finding import AgentOutput, EvidenceReference, FindingDraft
from app.utils.redaction import Redactor

from backend.tests.unit.test_agent import draft
from backend.tests.unit.test_tools import new_file


def setup_evidence():
    files = new_file("code.py", "eval(user_input)")
    ledger = EvidenceLedger(Redactor())
    ledger.add_diff(files)
    return files, ledger


def test_provider_output_schema_requires_hypotheses_and_forbids_verification_claims():
    schema = review_output_schema()
    properties = schema["$defs"]["FindingDraft"]["properties"]
    assert properties["hypothesis"] == {"$ref": "#/$defs/RegressionHypothesis"}
    assert "verification_label" not in properties and "structural_validated" not in properties
    assert schema["$defs"]["Source"]["enum"] == ["LLM"]


def test_context_must_be_acquired_before_a_candidate_can_cite_it():
    _, ledger = setup_evidence()
    ref = EvidenceReference(
        artifact_id="tool:1", side="head", start_line=1, end_line=1, quote="None input returns zero"
    )
    with pytest.raises(ValueError, match="acquired source"):
        ledger.validate_reference(ref)
    ledger.add_context(
        "tests/test_contract.py",
        [{"number": 1, "content": "# None input returns zero"}],
        artifact_id="tool:1",
        reason="requested_test_contract",
    )
    assert ledger.validate_reference(ref)["path"] == "tests/test_contract.py"


@pytest.mark.parametrize("mutation", ["missing", "unknown_id", "range", "quote", "side", "witness"])
def test_forged_or_missing_evidence_withheld_without_losing_valid_candidate(mutation):
    files, ledger = setup_evidence()
    good = draft()
    bad = copy.deepcopy(good)
    if mutation == "missing":
        bad.pop("hypothesis")
    elif mutation == "witness":
        bad["verification_label"] = "reproduced_regression"
    else:
        ref = bad["hypothesis"]["contract_provenance"][0]
        if mutation == "unknown_id":
            ref["artifact_id"] = "witness:invented"
        elif mutation == "range":
            ref["end_line"] = 100
        elif mutation == "quote":
            ref["quote"] = "not in acquired source"
        else:
            ref["side"] = "base"
    parsed, rejected = parse_findings_independently(
        json.dumps({"summary": "Review", "findings": [bad, good]}), files, Redactor(), [], ledger
    )
    assert rejected == 1 and len(parsed.findings) == 1
    findings = validate_findings(parsed, files, Redactor(), [], ledger)
    assert findings[0].verification_label == "source_backed"
    assert findings[0].structural_validated
    assert any(e["kind"] == "validation" and e["outcome"] == "withheld" for e in ledger.events)


def test_false_division_probe_is_only_structurally_valid_without_semantic_evidence():
    files = new_file("code.py", "value = 3 / 1")
    probe = FindingDraft(
        **draft(evidence="value = 3 / 1", title="Division by zero", category="BUG", hypothesis=None)
    )
    found = validate_findings(
        AgentOutput(summary="Structural probe", findings=[probe]), files, Redactor(), []
    )
    assert found[0].structural_validated and found[0].verification_label == "unverified"
    assert found[0].hypothesis is None and not found[0].observation_ids
    ledger = EvidenceLedger(Redactor())
    ledger.add_diff(files)
    with pytest.raises(ValueError, match="structured regression"):
        validate_findings(
            AgentOutput(summary="Runtime", findings=[probe]), files, Redactor(), [], ledger
        )


def test_root_consolidation_uses_symbol_trigger_mechanism_and_preserves_distinct_triggers():
    files, ledger = setup_evidence()
    same = draft(title="Different symptom title")
    distinct = draft(title="Other triggering input")
    distinct["hypothesis"]["trigger"] = "A different interleaving reaches the statement."
    result = validate_findings(
        AgentOutput(
            summary="Review",
            findings=[FindingDraft(**draft()), FindingDraft(**same), FindingDraft(**distinct)],
        ),
        files,
        Redactor(),
        [],
        ledger,
    )
    assert len(result) == 2
    assert all(f.observation_ids == ["diff:code.py"] for f in result)


def test_description_rendered_from_structured_fields_preserves_qualifiers():
    files, ledger = setup_evidence()
    candidate = draft(description="UNSUPPORTED CLAIM: independently reproduced")
    candidate["hypothesis"]["impact"] = (
        "May execute an expression if the caller accepts external input."
    )
    result = validate_findings(
        AgentOutput(summary="Review", findings=[FindingDraft(**candidate)]),
        files,
        Redactor(),
        [],
        ledger,
    )[0]
    assert "UNSUPPORTED CLAIM" not in result.description
    assert "May execute" in result.description and "Trigger:" in result.description
    assert "Introduced by change:" in result.description


async def test_tool_ledger_records_validated_arguments_cache_failures_and_context(settings):
    registry = ToolRegistry(new_file("code.py", "eval(user_input)"), settings, Redactor())
    await registry.execute("run_python_analysis", "{}")
    await registry.execute("run_python_analysis", "{}")
    await registry.execute("retrieve_file_context", '{"file_path":"code.py","line_number":1}')
    await registry.execute("retrieve_file_context", '{"file_path":"../.env","line_number":1}')
    events = [e for e in registry.ledger.events if e["kind"] == "tool_call"]
    assert len(events) == 4 and events[1]["cached"]
    assert events[2]["arguments"] == {"file_path": "code.py", "line_number": 1}
    assert events[3]["arguments"] is None and events[3]["status"] == "error"
    assert registry.ledger.artifacts[events[2]["artifact_id"]]["kind"] == "context"
    assert all(len(a["sha256"]) == 64 for a in registry.ledger.artifacts.values())


async def test_raw_analyzer_observations_survive_publication_deduplication(settings):
    files = new_file(
        "code.py",
        'def f(db, raw):\n    query = f"SELECT * FROM t WHERE x={raw}"\n'
        "    return db.execute(query)",
    )
    registry = ToolRegistry(files, settings, Redactor())
    await registry.execute("run_python_analysis", "{}")
    await registry.execute("run_bandit", "{}")
    raw = registry.ledger.artifacts["analyzer:run_bandit"]["payload"]["findings"]
    assert any(f["title"].startswith("bandit:B608") for f in raw)
    assert not any(f.title.startswith("bandit:B608") for f in registry.observed_findings)


async def test_nested_secrets_and_sensitive_exclusions_are_safe_in_the_ledger(settings):
    secret = "sk-" + "q" * 32
    redactor = Redactor(secret)
    ledger = EvidenceLedger(redactor)
    ledger.add_diff(new_file(".env", f"PASSWORD={secret}"))
    ledger.record("hypothesis", candidate={"nested": [{"contract": secret}]})
    assert secret not in json.dumps(ledger.snapshot())
    assert not ledger.artifacts and ledger.events[0]["kind"] == "exclusion"


async def test_ledger_budget_exhaustion_is_partial_and_references_cannot_be_invented(settings):
    settings.review_mode = "static_only"
    settings.max_evidence_bytes = 10_000
    agent = ReviewAgent(object(), settings)
    result = await agent.run(new_file("code.py", "# " + "x" * 12000), {}, Redactor())
    assert not result.complete and agent.evidence_ledger["truncated"]
    assert len(json.dumps(agent.evidence_ledger).encode()) < settings.max_evidence_bytes
    assert any("Evidence ledger" in warning for warning in result.warnings)


async def test_hypothesis_revisions_and_model_verification_remain_distinct_from_reproduction(
    settings,
):
    settings.deterministic_preflight = False

    class Client:
        async def complete(self, *args):
            return LLMResponse(content=json.dumps({"summary": "Review", "findings": [draft()]}))

        async def verify(self, messages, candidate, limit):
            return LLMResponse(content='{"summary":"Candidate withdrawn","findings":[]}')

    agent = ReviewAgent(Client(), settings)
    result = await agent.run(new_file("code.py", "eval(user_input)"), {}, Redactor())
    assert not result.findings and result.complete
    assert any(e["kind"] == "hypothesis" for e in agent.evidence_ledger["events"])
    assert agent.evidence_ledger["events"][-1]["reproduction"] == "not_performed"
