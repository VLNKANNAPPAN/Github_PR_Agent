import argparse
import json
from pathlib import Path

from app.core.config import Settings
from app.core.quality import release_errors
from app.schemas.evaluation import EvaluationReport


def main():
    parser = argparse.ArgumentParser(
        description="Check whether a live regression report meets release gates"
    )
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    try:
        settings = Settings()
        report = EvaluationReport.model_validate_json(args.report.read_text(encoding="utf-8"))
        errors = release_errors(report, settings)
    except (OSError, ValueError):
        errors = ["Invalid report or provider configuration."]
    print(json.dumps({"passed": not errors, "errors": errors}, indent=2))
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
