import asyncio
import base64
import hashlib
import json
import re
from pathlib import PurePosixPath
from time import time
from urllib.parse import quote
from uuid import uuid4

import httpx
from app.agent.llm_client import LLMClient
from app.agent.tools.diff_parser import ChangedFile, DiffError, parse_diff
from app.core.config import Settings
from app.core.security import is_sensitive_path, validate_file_path
from app.models import GitHubJob, ReviewRecord
from app.schemas.review import AnalyzeRequest, GitHubReviewRequest, Review
from app.services.review_service import ReviewFailed, ReviewService, serialize_review
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session


class GitHubError(RuntimeError):
    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.status_code = status_code


class PublicationUncertain(GitHubError):
    pass


class GitHubClient:
    """Fixed GitHub origin, bounded reads; never follow repository-provided URLs."""

    def __init__(
        self, token: str, settings: Settings, transport: httpx.AsyncBaseTransport | None = None
    ):
        self.token = token
        self.settings = settings
        self.transport = transport

    async def request(
        self,
        method: str,
        path: str,
        *,
        accept="application/vnd.github+json",
        limit=2_000_000,
        payload: dict | None = None,
    ):
        async with httpx.AsyncClient(
            transport=self.transport,
            follow_redirects=False,
            timeout=self.settings.github_timeout_seconds,
        ) as client:
            for attempt in range(3 if method == "GET" else 1):
                try:
                    async with client.stream(
                        method,
                        "https://api.github.com" + path,
                        headers={
                            "Authorization": f"Bearer {self.token}",
                            "Accept": accept,
                            "X-GitHub-Api-Version": "2022-11-28",
                        },
                        json=payload,
                    ) as response:
                        if method == "GET" and response.status_code in {429, 500, 502, 503, 504}:
                            if attempt < 2:
                                await asyncio.sleep(0.25 * 2**attempt)
                                continue
                        if method == "POST" and response.status_code >= 500:
                            raise PublicationUncertain("GitHub publication outcome is uncertain")
                        if response.status_code >= 400:
                            raise GitHubError("GitHub rejected the request", response.status_code)
                        if response.status_code >= 300:
                            raise GitHubError("Unexpected GitHub redirect")
                        raw = bytearray()
                        async for chunk in response.aiter_bytes():
                            raw.extend(chunk)
                            if len(raw) > limit:
                                raise GitHubError("GitHub response exceeded configured limit")
                        return raw.decode("utf-8") if accept.endswith(".diff") else json.loads(raw)
                except httpx.TransportError:
                    if method == "POST":
                        raise PublicationUncertain(
                            "GitHub publication outcome is uncertain"
                        ) from None
                    if attempt == 2:
                        raise GitHubError("GitHub connection failed") from None
                    await asyncio.sleep(0.25 * 2**attempt)
                except (ValueError, UnicodeError):
                    raise GitHubError("GitHub returned malformed data") from None
        raise GitHubError("GitHub request failed")

    @staticmethod
    def prefix(request: GitHubReviewRequest) -> str:
        return f"/repos/{request.repository}/pulls/{request.pull_request_number}"

    async def assert_head(self, request: GitHubReviewRequest):
        data = await self.request("GET", self.prefix(request))
        head = data.get("head") if isinstance(data, dict) else None
        if not isinstance(head, dict) or head.get("sha") != request.commit_sha:
            raise GitHubError(
                "Pull request head changed; trigger a review for the current commit", 409
            )
        if data.get("state") != "open":
            raise GitHubError("Pull request must be open", 409)
        return data

    async def paginated(self, path: str, max_items: int) -> list[dict]:
        results = []
        for page in range(1, (max_items // 100) + 2):
            batch = await self.request("GET", f"{path}?per_page=100&page={page}")
            if not isinstance(batch, list) or any(not isinstance(item, dict) for item in batch):
                raise GitHubError("GitHub returned malformed list data")
            results.extend(batch)
            if len(results) > max_items:
                raise GitHubError("GitHub pagination limit exceeded")
            if len(batch) < 100:
                return results
        raise GitHubError("GitHub pagination limit exceeded")

    async def fetch(self, request: GitHubReviewRequest):
        await self.assert_head(request)
        diff = await self.request(
            "GET",
            self.prefix(request),
            accept="application/vnd.github.diff",
            limit=self.settings.max_diff_bytes,
        )
        metadata = await self.paginated(self.prefix(request) + "/files", self.settings.max_files)
        files = parse_diff(diff, self.settings.max_files)
        by_path = {file.file_path: file for file in files}
        contents = {}
        total_bytes = 0
        for item in metadata:
            path = item.get("filename", "")
            if not isinstance(path, str):
                continue
            try:
                validate_file_path(path)
            except ValueError:
                continue
            file = by_path.get(path)
            if (
                file is None
                or file.deleted
                or file.binary
                or is_sensitive_path(path)
                or len(contents) >= self.settings.github_context_files
            ):
                continue
            sha = item.get("sha", "")
            if not isinstance(sha, str) or not re.fullmatch(r"[a-fA-F0-9]{40}", sha):
                continue
            # Git blobs do not dereference symlinks or follow download_url URLs.
            try:
                blob = await self.request(
                    "GET",
                    f"/repos/{request.repository}/git/blobs/{quote(sha)}",
                    limit=self.settings.max_file_bytes * 2 + 5000,
                )
                if (
                    not isinstance(blob, dict)
                    or blob.get("encoding") != "base64"
                    or not isinstance(blob.get("size"), int)
                    or blob["size"] > self.settings.max_file_bytes
                ):
                    continue
                raw = base64.b64decode(blob["content"].replace("\n", ""), validate=True)
                if (
                    len(raw) > self.settings.max_file_bytes
                    or b"\0" in raw
                    or total_bytes + len(raw) > self.settings.max_context_bytes
                ):
                    continue
                text = raw.decode("utf-8")
                lines = text.splitlines()
                if any(
                    n > len(lines) or lines[n - 1] != line for n, line in file.new_lines().items()
                ):
                    continue
                contents[path] = text
                total_bytes += len(raw)
            except (GitHubError, ValueError, KeyError, TypeError):
                continue  # Diff context remains available if full context is unavailable.
        await self.assert_head(request)
        await self.related_context(request, contents, total_bytes)
        return diff, files, metadata, contents

    async def related_context(self, request, contents, total_bytes):
        candidates = set()
        for path, source in list(contents.items()):
            if not path.endswith(".py"):
                continue
            for line in source.splitlines():
                match = re.match(r"\s*(?:from\s+([\w.]+)\s+import\b|import\s+([\w.]+))", line)
                if not match:
                    continue
                module = match[1] or match[2]
                if len(module) > 200:
                    continue
                level = len(module) - len(module.lstrip("."))
                module = module.lstrip(".").replace(".", "/")
                if level:
                    parents = PurePosixPath(path).parent.parts
                    if level > len(parents):
                        continue
                    module = "/".join([*parents[: len(parents) - level + 1], module]).rstrip("/")
                for prefix in ("", "src/") if not level else ("",):
                    candidates.update({prefix + module + ".py", prefix + module + "/__init__.py"})
        candidates = {
            path for path in candidates if path not in contents and not is_sensitive_path(path)
        }
        if not candidates or len(contents) >= self.settings.github_context_files:
            return
        try:
            tree = await self.request(
                "GET", f"/repos/{request.repository}/git/trees/{request.commit_sha}?recursive=1"
            )
            if (
                not isinstance(tree, dict)
                or tree.get("truncated")
                or not isinstance(tree.get("tree"), list)
            ):
                return
            entries = {
                item.get("path"): item
                for item in tree["tree"]
                if isinstance(item, dict)
                and item.get("type") == "blob"
                and item.get("mode") in {"100644", "100755"}
            }
            for path in sorted(candidates):
                if len(contents) >= self.settings.github_context_files:
                    break
                item = entries.get(path)
                if (
                    not item
                    or not isinstance(item.get("sha"), str)
                    or not re.fullmatch(r"[a-f0-9]{40}", item["sha"])
                ):
                    continue
                validate_file_path(path)
                blob = await self.request(
                    "GET",
                    f"/repos/{request.repository}/git/blobs/{item['sha']}",
                    limit=self.settings.max_file_bytes * 2 + 5000,
                )
                if not isinstance(blob, dict) or blob.get("encoding") != "base64":
                    continue
                raw = base64.b64decode(blob["content"].replace("\n", ""), validate=True)
                if (
                    b"\0" in raw
                    or len(raw) > self.settings.max_file_bytes
                    or total_bytes + len(raw) > self.settings.max_context_bytes
                ):
                    continue
                contents[path] = raw.decode("utf-8")
                total_bytes += len(raw)
        except (GitHubError, ValueError, KeyError, TypeError):
            return  # Related context is best effort; missing context must not imply a clean review.

    async def find_review(self, request: GitHubReviewRequest, marker: str) -> bool:
        reviews = await self.paginated(self.prefix(request) + "/reviews", 2000)
        candidates = [
            review
            for review in reviews
            if marker in (review.get("body") or "")
            and review.get("commit_id") == request.commit_sha
        ]
        if not candidates:
            return False
        # User tokens have /user; GITHUB_TOKEN is an installation token and does not.
        try:
            identity = await self.request("GET", "/user")
            return any(
                review.get("user", {}).get("id") == identity.get("id") for review in candidates
            )
        except GitHubError as exc:
            if exc.status_code != 403:
                raise
            return any(
                review.get("user", {}).get("login") == "github-actions[bot]"
                and review.get("user", {}).get("type") == "Bot"
                for review in candidates
            )

    async def publish(self, request: GitHubReviewRequest, payload: dict):
        return await self.request("POST", self.prefix(request) + "/reviews", payload=payload)


def review_marker(request: GitHubReviewRequest) -> str:
    key = f"{request.repository}:{request.pull_request_number}:{request.commit_sha}"
    return "<!-- pr-sentinel:" + hashlib.sha256(key.encode()).hexdigest() + " -->"


def review_payload(review: Review, files: list[ChangedFile], metadata: list[dict], marker: str):
    changed = {
        file.file_path: file.added_lines for file in files if not file.deleted and not file.binary
    }
    supported = {item["filename"] for item in metadata if item.get("patch")}
    comments = []
    fallback = []
    for finding in review.findings:
        text = (
            f"**{finding.severity} · {finding.title}**\n\n{finding.description}\n\n"
            f"Evidence:\n```text\n{finding.evidence}\n```\n\n"
            f"Suggested fix: {finding.suggested_fix}\n\n"
            f"{finding.verification_label} · Structural checks: "
            f"{'passed' if finding.structural_validated else 'not recorded'}. "
            "Semantic correctness unverified; not reproduced.\n\n"
            f"{'Model self-assessment' if finding.source == 'LLM' else 'Analyzer confidence'}: "
            f"{finding.confidence:.0%} · {finding.source}"
        )
        if (
            not finding.is_deletion_related
            and finding.file_path in supported
            and finding.line_number in changed.get(finding.file_path, set())
            and len(comments) < 50
        ):
            comments.append(
                {
                    "path": finding.file_path,
                    "line": finding.line_number,
                    "side": "RIGHT",
                    "body": text,
                }
            )
        else:
            fallback.append(f"### {finding.file_path}:{finding.line_number}\n{text}")
    body = (
        f"## PR Sentinel\n\n{review.summary}\n\n"
        f"{review.total_findings} finding(s) · {review.analysis_mode} mode\n\n"
        + "\n\n".join(fallback)
    )
    if review.warnings:
        body += "\n\nLimitations:\n" + "\n".join("- " + value for value in review.warnings)
    # Leave space for the durable marker even if the summary must be truncated.
    body = body[:60_000] + "\n\n" + marker
    return {"commit_id": review.commit_sha, "event": "COMMENT", "body": body, "comments": comments}


class GitHubReviewService:
    def __init__(self, settings: Settings, client: GitHubClient, llm: LLMClient, session: Session):
        self.settings, self.client, self.llm, self.session = settings, client, llm, session

    def claim(self, request: GitHubReviewRequest) -> GitHubJob:
        token = str(uuid4())
        duration = self.settings.review_timeout_seconds + 180
        job = GitHubJob(
            id=str(uuid4()),
            **request.model_dump(),
            state="running",
            lease_token=token,
            lease_expires=time() + duration,
        )
        try:
            self.session.add(job)
            self.session.commit()
            return job
        except IntegrityError:
            self.session.rollback()
        existing = self.session.scalar(
            select(GitHubJob).where(
                GitHubJob.repository == request.repository,
                GitHubJob.pull_request_number == request.pull_request_number,
                GitHubJob.commit_sha == request.commit_sha,
            )
        )
        if existing.state == "published":
            return existing
        if existing.lease_expires > time() and existing.state == "running":
            raise GitHubError("A review for this commit is already running", 409)
        previous = existing.lease_token
        result = self.session.execute(
            update(GitHubJob)
            .where(
                GitHubJob.id == existing.id,
                GitHubJob.lease_token == previous,
            )
            .values(state="running", lease_token=token, lease_expires=time() + duration)
        )
        self.session.commit()
        if result.rowcount != 1:
            raise GitHubError("A review for this commit is already running", 409)
        self.session.refresh(existing)
        return existing

    async def run(self, request: GitHubReviewRequest) -> Review:
        job = self.claim(request)
        if job.state == "published":
            return serialize_review(self.session.get(ReviewRecord, job.review_id))
        record = self.session.get(ReviewRecord, job.review_id) if job.review_id else None
        try:
            async with asyncio.timeout(self.settings.review_timeout_seconds + 120):
                diff, files, metadata, contents = await self.client.fetch(request)
                if record is None or record.status != "completed":
                    # Persist the link before the agent runs so a crash never orphans its attempt.
                    record = ReviewRecord(
                        **request.model_dump(),
                        status="failed",
                        publication_status="pending",
                        analysis_mode=self.settings.llm_provider,
                        summary="Review interrupted before completion.",
                        warnings=[],
                        execution_time_ms=0,
                        token_usage=0,
                    )
                    self.session.add(record)
                    self.session.flush()
                    job.review_id = record.id
                    self.session.commit()
                    await ReviewService(self.settings, self.llm, self.session).analyze(
                        AnalyzeRequest(diff=diff, **request.model_dump()),
                        contents=contents,
                        record=record,
                    )
                marker = review_marker(request)
                if record.status != "completed":
                    raise GitHubError(
                        "Incomplete analysis was preserved but will not be published", 409
                    )
                if await self.client.find_review(request, marker):
                    record.publication_status = "published"
                elif record.publication_status == "uncertain":
                    raise GitHubError(
                        "Publication could not be reconciled; verify GitHub before retrying", 409
                    )
                else:
                    await self.client.assert_head(request)
                    # Commit intent BEFORE the network write. A crash or lost response requires
                    # reconciliation, never a blind second POST.
                    record.publication_status = "uncertain"
                    self.session.commit()
                    payload = review_payload(serialize_review(record), files, metadata, marker)
                    try:
                        await self.client.publish(request, payload)
                    except GitHubError as exc:
                        if exc.status_code == 422 and payload["comments"]:
                            payload["body"] = (
                                (
                                    payload["body"][:30_000] + "\n\nInline comments were "
                                    "not accepted. Findings:\n"
                                    + "\n\n".join(
                                        f"{item['path']}:{item['line']}\n{item['body']}"
                                        for item in payload["comments"]
                                    )
                                )[:60_000]
                                + "\n"
                                + marker
                            )
                            payload["comments"] = []
                            await self.client.publish(request, payload)
                        else:
                            raise
                    record.publication_status = "published"
                job.state = "published"
                self.session.commit()
                return serialize_review(record)
        except (GitHubError, ReviewFailed, TimeoutError, DiffError) as exc:
            if record and record.publication_status != "uncertain":
                record.publication_status = "failed"
            if (
                record
                and isinstance(exc, GitHubError)
                and not isinstance(exc, PublicationUncertain)
                and exc.status_code not in {409, 502}
            ):
                record.publication_status = "failed"
            job.state = "failed"
            job.lease_expires = 0
            self.session.commit()
            if isinstance(exc, (GitHubError, DiffError)):
                raise
            raise GitHubError("GitHub review failed; the analysis attempt was preserved") from None
