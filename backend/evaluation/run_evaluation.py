import argparse
import asyncio
import json
from pathlib import Path

from app.agent.llm_client import create_llm_client
from app.core.config import Settings
from app.services.evaluation_service import run_evaluation, save_report
from pydantic import ValidationError


def main() -> int:
    parser = argparse.ArgumentParser(description="Evaluate PR Sentinel on labelled saved diffs")
    parser.add_argument("--provider", choices=["offline", "openai", "groq"], default="groq")
    parser.add_argument("--dataset", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    try:
        settings = Settings(llm_provider=args.provider)
    except ValidationError:
        parser.error("Configure the selected provider's API key, or pass --provider offline")
    client = create_llm_client(settings)
    path = args.output or Path(settings.evaluation_results_path)
    checkpoint = path.with_suffix(".checkpoint.json")
    completed = []

    def progress(result):
        print(f"{result.case_id}: {result.status}, {result.token_usage} tokens", flush=True)
        completed.append(result.model_dump(mode="json"))
        checkpoint.parent.mkdir(parents=True, exist_ok=True)
        temporary = checkpoint.with_suffix(".tmp")
        temporary.write_text(json.dumps(completed, indent=2), encoding="utf-8")
        temporary.replace(checkpoint)

    report = asyncio.run(
        run_evaluation(
            settings,
            client,
            progress=progress,
            **({"root": args.dataset} if args.dataset else {}),
        )
    )
    save_report(report, path)
    checkpoint.unlink(missing_ok=True)
    print(report.summary.model_dump_json(indent=2))
    print(f"Saved results to {path} and {path.with_suffix('.md')}")
    return 1 if report.summary.failed_cases else 0


if __name__ == "__main__":
    raise SystemExit(main())
