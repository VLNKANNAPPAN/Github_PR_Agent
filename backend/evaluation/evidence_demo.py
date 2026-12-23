"""Scripted P-02 contract demonstration; no model calls or witness execution."""

import argparse
import asyncio
import copy
import json
from pathlib import Path

from app.agent.llm_client import LLMResponse
from app.agent.orchestrator import ReviewAgent
from app.agent.tools.diff_parser import parse_diff
from app.core.config import Settings
from app.utils.redaction import Redactor

DIFF = (
    "diff --git a/average.py b/average.py\n--- a/average.py\n+++ b/average.py\n"
    "@@ -1,5 +1,3 @@\n # Contract: empty input returns zero.\n def average(values):\n"
    "-    if not values:\n-        return 0\n     return sum(values) / len(values)\n"
)


def reference(side, start, end, quote):
    return dict(
        artifact_id="diff:average.py", side=side, start_line=start, end_line=end, quote=quote
    )


async def demonstration():
    candidate = dict(
        file_path="average.py",
        line_number=3,
        severity="MEDIUM",
        category="BUG",
        title="Removed empty-input guard",
        description="Free-form text is not the final narrative.",
        evidence="if not values:\nreturn sum(values) / len(values)",
        suggested_fix="Restore the documented empty-input behavior.",
        confidence=0.9,
        source="LLM",
        is_deletion_related=True,
        hypothesis=dict(
            contract="Empty input must return zero.",
            contract_provenance=[reference("head", 1, 1, "# Contract: empty input returns zero.")],
            trigger="Call average([]).",
            impact="The zero denominator would raise ZeroDivisionError.",
            introduced_by_change="Removing the guard makes the division reachable for empty input.",
            changed_statement=reference("head", 3, 3, "return sum(values) / len(values)"),
            supporting_evidence=[reference("base", 3, 4, "    if not values:\n        return 0")],
            symbol="average",
            causal_mechanism="Deleted guard permits division by an empty length.",
            alternatives_considered=["The supplied comment still states the empty-input contract."],
        ),
    )
    forged = copy.deepcopy(candidate)
    forged["verification_label"] = "reproduced_regression"

    class ScriptedClient:
        uses_provider_tokens = False

        async def complete(self, *args):
            return LLMResponse(
                content=json.dumps(
                    {
                        "summary": "Scripted source checks; forged verification claim withheld.",
                        "findings": [candidate, forged],
                    }
                )
            )

    settings = Settings(
        _env_file=None,
        llm_provider="offline",
        deterministic_preflight=False,
        verification_pass=False,
    )
    agent = ReviewAgent(ScriptedClient(), settings)
    result = await agent.run(parse_diff(DIFF), {}, Redactor(DIFF))
    return {
        "kind": "scripted_contract_demo_not_model_performance",
        "limitations": [
            "No provider calls, independent adjudication or witness execution.",
            "Source checks do not establish the narrative's semantic correctness.",
        ],
        "complete": result.complete,
        "summary": result.summary,
        "warnings": result.warnings,
        "findings": [finding.model_dump(mode="json") for finding in result.findings],
        "evidence_ledger": agent.evidence_ledger,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = asyncio.run(demonstration())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"Saved scripted evidence demonstration to {args.output}; no provider or runner used.")


if __name__ == "__main__":
    main()
