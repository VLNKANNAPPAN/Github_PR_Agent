"""Record immutable historical artifacts from Git without changing the original reports."""

import argparse
import hashlib
import json
import platform
import subprocess
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path

from app.services.evaluation_service import DATASET_ROOT, load_dataset, pipeline_fingerprint

REPOSITORY = Path(__file__).resolve().parents[2]


def git(*arguments: str) -> bytes:
    return subprocess.check_output(["git", *arguments], cwd=REPOSITORY)


def build_manifest(revision: str) -> dict:
    # Resolve before reading so an ambiguous name cannot identify a different tree mid-run.
    commit = git("rev-parse", "--verify", f"{revision}^{{commit}}").decode().strip()
    paths = git("ls-tree", "-r", "--name-only", commit, "docs/evaluation").decode().splitlines()
    artifacts = []
    for path in paths:
        if not path.endswith((".json", ".md")):
            continue
        content = git("show", f"{commit}:{path}")
        artifact = {
            "path": path,
            "sha256": hashlib.sha256(content).hexdigest(),
            "bytes": len(content),
        }
        if path.endswith(".json"):
            value = json.loads(content)
            if isinstance(value, dict) and "summary" in value:
                summary = value["summary"]
                artifact["reported_identity"] = {
                    field: summary.get(field)
                    for field in (
                        "provider",
                        "model",
                        "total_cases",
                        "completed_cases",
                        "failed_cases",
                        "dataset_sha256",
                        "pipeline_sha256",
                        "configuration_sha256",
                    )
                }
        artifacts.append(artifact)
    datasets = []
    for name, root in (
        ("original", DATASET_ROOT),
        *((name, DATASET_ROOT / name) for name in ("challenge", "realistic", "extended")),
    ):
        cases, digest = load_dataset(root)
        datasets.append(
            {
                "name": name,
                "sha256": digest,
                "cases": len(cases),
                "positive_cases": sum(bool(c.expected) for c in cases),
                "negative_cases": sum(not c.expected for c in cases),
                "splits": {
                    split: sum(c.split == split for c in cases)
                    for split in sorted({c.split for c in cases})
                },
            }
        )
    return {
        "schema_version": 1,
        "generated_at": datetime.now(UTC).isoformat(),
        "historical_revision": commit,
        "historical_artifacts": artifacts,
        "current_pipeline_sha256": pipeline_fingerprint(),
        "current_datasets": datasets,
        "environment": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            "packages": {
                p: version(p)
                for p in ("pytest", "pytest-asyncio", "ruff", "bandit", "pydantic", "fastapi")
            },
            "lockfiles": {
                path: hashlib.sha256((REPOSITORY / path).read_bytes()).hexdigest()
                for path in ("backend/requirements.lock.txt", "backend/requirements-dev.lock.txt")
            },
        },
        "limitations": [
            "Historical hashes identify committed artifacts, not newly reproduced live runs.",
            "Offline runs use real analyzers; mocks do not prove live integration.",
            "Current pipeline identity may include uncommitted implementation changes.",
            "No provider calls or GitHub review publication are performed by this command.",
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--revision", default="28ba56a3a55c97a443fe6a8d1c670d19e10e3a82")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    manifest = build_manifest(args.revision)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Preserved identities of {len(manifest['historical_artifacts'])} historical artifacts.")


if __name__ == "__main__":
    main()
