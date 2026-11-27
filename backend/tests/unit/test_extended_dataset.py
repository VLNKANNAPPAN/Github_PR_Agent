import ast
import hashlib
import json
from collections import defaultdict

import pytest
from app.agent.llm_client import LLMResponse
from app.agent.tools.diff_parser import parse_diff
from app.services.evaluation_service import DATASET_ROOT, load_dataset, run_evaluation
from evaluation.build_extended import build


def test_extended_corpus_is_balanced_distinct_and_group_split():
    cases, digest = load_dataset(DATASET_ROOT / "extended")
    assert len(cases) == 200 and len(digest) == 64
    assert sum(bool(case.expected) for case in cases) == 100
    assert {case.language for case in cases} == {"python", "javascript", "typescript"}
    assert len({case.family for case in cases}) >= 60
    scenarios, families = defaultdict(list), defaultdict(set)
    hashes = set()
    for case in cases:
        scenarios[case.scenario_id].append(case)
        families[case.family].add(case.split)
        assert case.witness
        path = DATASET_ROOT / "extended"
        raw = (path / "seeded_diffs" / case.diff_file).read_bytes()
        hashes.add(hashlib.sha256(raw).hexdigest())
        context = json.loads((path / "contexts" / case.context_file).read_text())
        for changed in parse_diff(raw.decode()):
            lines = context[changed.file_path].splitlines()
            assert all(lines[n - 1] == text for n, text in changed.new_lines().items())
        for filename, source in context.items():
            if filename.endswith(".py"):
                ast.parse(source)
    assert len(hashes) == 200
    assert len(scenarios) == 100
    assert all(
        len(pair) == 2 and sum(bool(case.expected) for case in pair) == 1
        for pair in scenarios.values()
    )
    assert all(len(splits) == 1 for splits in families.values())


def test_generator_reproduces_frozen_dataset_bytes(tmp_path):
    build(tmp_path)
    assert load_dataset(tmp_path)[1] == load_dataset(DATASET_ROOT / "extended")[1]
    assert load_dataset()[1] == "cfd35433c84b263f163cadb803339de8ce193d15df41ea67fd94bddb019091d0"


async def test_labels_witnesses_and_splits_are_not_forwarded_to_reviewer(settings):
    settings.deterministic_preflight = False

    class Client:
        uses_provider_tokens = False

        async def complete(self, messages, *args):
            for message in messages:
                if message["role"] == "user":
                    body = json.loads(message["content"])
                    assert (
                        not {"expected", "witness", "family", "split", "scenario_id"} & body.keys()
                    )
                    if "metadata" in body:
                        assert set(body["metadata"]) == {
                            "repository",
                            "case_id",
                            "batch",
                            "batch_count",
                        }
            return LLMResponse(content='{"summary":"Mock only","findings":[]}')

    report = await run_evaluation(
        settings, Client(), root=DATASET_ROOT / "extended", provider="mock"
    )
    assert report.summary.completed_cases == 200 and report.summary.false_negatives == 100


async def test_resume_preserves_incorrect_completed_predictions_without_rerunning(settings):
    settings.deterministic_preflight = False

    class Initial:
        async def complete(self, *args):
            return LLMResponse(content='{"summary":"Mock only","findings":[]}')

    original = await run_evaluation(settings, Initial(), provider="mock")

    class NoCalls:
        async def complete(self, *args):
            pytest.fail("Completed cases, including misses, must not be rerun")

    resumed = await run_evaluation(
        settings,
        NoCalls(),
        provider="mock",
        resume_cases={case.case_id: case for case in original.cases},
    )
    assert resumed.summary.resumed_cases == 15
    assert resumed.summary.false_negatives == original.summary.false_negatives == 14
    assert [case.evaluated_at for case in resumed.cases] == [
        case.evaluated_at for case in original.cases
    ]
