"""Build 200 distinct paired diffs from 100 authored semantic mutations."""

import ast
import difflib
import hashlib
import json
from collections import Counter
from pathlib import Path

from app.agent.tools.diff_parser import parse_diff

from evaluation.extended_catalog import SCENARIOS

ROOT = Path(__file__).resolve().parent / "extended"


def split_for(family: str) -> str:
    value = int(hashlib.sha256(("sentinel-v2:" + family).encode()).hexdigest()[:8], 16) % 10
    return "development" if value < 6 else "validation" if value < 8 else "holdout"


def build(root: Path = ROOT):
    cases = []
    seen_sources = set()
    for scenario in SCENARIOS:
        safe, unsafe = scenario.sources()
        if scenario.language == "python":
            ast.parse(safe)
            ast.parse(unsafe)
        signature = hashlib.sha256((safe + "\0" + unsafe).encode()).hexdigest()
        if signature in seen_sources:
            raise ValueError("Duplicate semantic scenario")
        seen_sources.add(signature)
        extension = {"python": "py", "javascript": "js", "typescript": "ts"}[scenario.language]
        path = f"app/service.{extension}"
        anchor = scenario.anchor or next(
            line.strip() for line in scenario.new.splitlines() if line.strip()
        )
        matches = [n for n, line in enumerate(unsafe.splitlines(), 1) if anchor in line.strip()]
        for variant, before, after, positive in (
            ("regression", "" if scenario.new_file else safe, unsafe, True),
            ("fix", unsafe, safe, False),
        ):
            identity = hashlib.sha256((scenario.name + ":" + variant).encode()).hexdigest()[:16]
            identifier = "sample_" + identity
            old_path = "/dev/null" if not before else "a/" + path
            mode = "new file mode 100644\n" if not before else ""
            diff = f"diff --git a/{path} b/{path}\n{mode}" + "".join(
                difflib.unified_diff(
                    before.splitlines(keepends=True),
                    after.splitlines(keepends=True),
                    fromfile=old_path,
                    tofile="b/" + path,
                    n=5,
                )
            )
            parsed = parse_diff(diff)[0]
            expected = []
            if positive:
                candidates = [line for line in matches if line in parsed.added_lines] or matches
                if len(candidates) != 1:
                    raise ValueError(f"Ambiguous bug anchor: {scenario.name}")
                expected = [
                    {
                        "file_path": path,
                        "line_number": candidates[0],
                        "category": scenario.category,
                        "severity": scenario.severity,
                        "is_deletion_related": candidates[0] not in parsed.added_lines,
                    }
                ]
            contents = {path: after, **scenario.related}
            for folder in ("seeded_diffs", "contexts"):
                (root / folder).mkdir(parents=True, exist_ok=True)
            (root / "seeded_diffs" / f"{identifier}.diff").write_bytes(diff.encode())
            (root / "contexts" / f"{identifier}.json").write_bytes(
                (json.dumps(contents, indent=2) + "\n").encode()
            )
            cases.append(
                {
                    "id": identifier,
                    "name": scenario.name + " " + variant,
                    "diff_file": f"{identifier}.diff",
                    "context_file": f"{identifier}.json",
                    "expected": expected,
                    "family": scenario.family,
                    "language": scenario.language,
                    "scenario_id": scenario.name,
                    "split": split_for(scenario.family),
                    "witness": scenario.witness,
                }
            )
    cases.sort(key=lambda case: case["id"])  # Opaque order; no vulnerable/fixed parity cue.
    (root / "ground_truth.json").write_bytes((json.dumps(cases, indent=2) + "\n").encode())
    manifest = {
        "kind": "authored synthetic regression suite, not independent production data",
        "scenarios": len(SCENARIOS),
        "cases": len(cases),
        "positive_cases": sum(bool(case["expected"]) for case in cases),
        "negative_cases": sum(not case["expected"] for case in cases),
        "languages": dict(Counter(case["language"] for case in cases)),
        "families": len({case["family"] for case in cases}),
        "splits": dict(Counter(case["split"] for case in cases)),
        "split_policy": (
            "Semantic families, including cross-language variants and bug/fix pairs, stay together."
        ),
    }
    (root / "manifest.json").write_bytes((json.dumps(manifest, indent=2) + "\n").encode())
    return cases


if __name__ == "__main__":
    build()
