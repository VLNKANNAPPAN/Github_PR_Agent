"""Credential-free local review: python -m app.cli --diff tests/fixtures/security.diff."""

import argparse
import asyncio
import json
from pathlib import Path

from sqlalchemy.exc import SQLAlchemyError

from app.agent.llm_client import create_llm_client
from app.agent.tools.diff_parser import DiffError
from app.core.config import get_settings
from app.core.database import build_database
from app.core.quality import assert_production_quality
from app.schemas.review import AnalyzeRequest
from app.services.review_service import ReviewFailed, ReviewService


async def run(args) -> int:
    settings = get_settings()
    assert_production_quality(settings)
    with args.diff.open("rb") as stream:
        raw = stream.read(settings.max_diff_bytes + 1)
    if len(raw) > settings.max_diff_bytes:
        raise DiffError("Diff exceeds configured size limit")
    context = {}
    if args.context_json:
        with args.context_json.open("rb") as stream:
            context_raw = stream.read(settings.max_context_bytes + 1)
        if len(context_raw) > settings.max_context_bytes:
            raise ValueError("Context exceeds configured size limit")
        context = json.loads(context_raw)
    request = AnalyzeRequest(
        diff=raw.decode("utf-8"),
        repository=args.repository,
        pull_request_number=args.pr,
        commit_sha=args.sha,
        file_contents=context,
    )
    engine, factory = build_database(settings)
    try:
        with factory() as session:
            client = create_llm_client(settings)
            review = await ReviewService(settings, client, session).analyze(request)
            print(review.model_dump_json(indent=2))
    finally:
        engine.dispose()
    return int(review.status != "completed")


def main() -> int:
    parser = argparse.ArgumentParser(description="Analyze a saved unified Git diff")
    parser.add_argument("--diff", required=True, type=Path)
    parser.add_argument(
        "--context-json", type=Path, help="Optional path-to-source JSON map at head SHA"
    )
    parser.add_argument("--repository", default="offline/local")
    parser.add_argument("--pr", type=int, default=1)
    parser.add_argument("--sha", default="0" * 40)
    args = parser.parse_args()
    try:
        return asyncio.run(run(args))
    except ReviewFailed as exc:
        print(json.dumps({"error": "review_failed", "review_id": exc.review_id}))
    except (ValueError, OSError, SQLAlchemyError):
        print(
            json.dumps(
                {"error": "Invalid input or unavailable local database; run migrations first"}
            )
        )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
