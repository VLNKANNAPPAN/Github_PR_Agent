import argparse
import asyncio
from pathlib import Path

from app.agent.llm_client import create_llm_client
from app.core.config import Settings
from app.schemas.evaluation import EvaluationCheckpoint
from app.services.evaluation_service import (
    DATASET_ROOT,
    configuration_fingerprint,
    load_dataset,
    pipeline_fingerprint,
    run_evaluation,
    save_report,
)
from pydantic import ValidationError


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate PR Sentinel on labelled saved diffs")
    parser.add_argument("--provider", choices=["offline", "openai", "groq"], default="groq")
    parser.add_argument("--dataset", type=Path, default=DATASET_ROOT / "extended")
    parser.add_argument("--output", type=Path)
    parser.add_argument(
        "--mode",
        choices=["static_only", "single_pass", "agent", "agent_with_verifier"],
        help="Explicit comparison mode; offline defaults to static_only",
    )
    parser.add_argument(
        "--resume", action="store_true", help="Reuse all completed cases from a matching checkpoint"
    )
    parser.add_argument("--groq-model")
    parser.add_argument("--max-output-tokens", type=int)
    parser.add_argument("--reasoning-effort", choices=["low", "medium", "high"])
    args = parser.parse_args()
    try:
        overrides = {"llm_provider": args.provider}
        if args.mode is not None:
            overrides["review_mode"] = args.mode
        elif args.provider == "offline":
            overrides["review_mode"] = "static_only"
        for argument, setting in (
            ("groq_model", "groq_model"),
            ("max_output_tokens", "max_output_tokens"),
            ("reasoning_effort", "groq_reasoning_effort"),
        ):
            if getattr(args, argument) is not None:
                overrides[setting] = getattr(args, argument)
        settings = Settings(**overrides)
    except ValidationError:
        parser.error(
            "Check mode/provider compatibility and configure the selected provider's API key"
        )
    client = create_llm_client(settings)
    path = args.output or Path(settings.evaluation_results_path)
    checkpoint = path.with_suffix(".checkpoint.json")
    cases, digest = load_dataset(args.dataset)
    identity = {
        "provider": args.provider,
        "dataset_sha256": digest,
        "pipeline_sha256": pipeline_fingerprint(),
        "configuration_sha256": configuration_fingerprint(settings),
    }
    completed = {}
    if args.resume:
        if not checkpoint.exists() or checkpoint.stat().st_size > 5_000_000:
            parser.error("A bounded checkpoint is required for --resume")
        try:
            saved = EvaluationCheckpoint.model_validate_json(checkpoint.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            parser.error("Invalid checkpoint contents")
        if any(getattr(saved, key) != value for key, value in identity.items()):
            parser.error("Checkpoint provider, dataset, code or configuration does not match")
        completed = {case.case_id: case for case in saved.cases}
    print(
        f"Evaluating {len(cases)} cases with {args.provider}/{settings.effective_review_mode}; "
        "resuming "
        f"{sum(case.status == 'completed' for case in completed.values())} completed cases.",
        flush=True,
    )

    def progress(result):
        models = sorted(
            {event.model for event in result.model_usage if event.status == "succeeded"}
        )
        print(
            f"{result.case_id}: {result.status}, {result.token_usage} tokens, "
            f"{','.join(models) or 'no model'}",
            flush=True,
        )
        completed[result.case_id] = result
        checkpoint.parent.mkdir(parents=True, exist_ok=True)
        temporary = checkpoint.with_suffix(".tmp")
        temporary.write_text(
            EvaluationCheckpoint(**identity, cases=list(completed.values())).model_dump_json(
                indent=2
            ),
            encoding="utf-8",
        )
        temporary.replace(checkpoint)

    report = asyncio.run(
        run_evaluation(
            settings,
            client,
            progress=progress,
            root=args.dataset,
            resume_cases=dict(completed),
        )
    )
    save_report(report, path)
    if not report.summary.failed_cases:
        checkpoint.unlink(missing_ok=True)
    print(report.summary.model_dump_json(indent=2))
    print(f"Saved results to {path} and {path.with_suffix('.md')}")
    return 1 if report.summary.failed_cases else 0


if __name__ == "__main__":
    raise SystemExit(main())
