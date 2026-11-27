import base64
import json
from pathlib import Path

import httpx
import pytest
from app.agent.llm_client import OfflineClient
from app.agent.tools.diff_parser import parse_diff
from app.api.routes.reviews import get_github_client
from app.models import GitHubJob, ReviewRecord
from app.schemas.review import GitHubReviewRequest
from app.services.github_service import (
    GitHubClient,
    GitHubError,
    GitHubReviewService,
    PublicationUncertain,
    review_marker,
    review_payload,
)
from app.services.review_service import serialize_review
from pydantic import SecretStr
from sqlalchemy import select

REQUEST = GitHubReviewRequest(repository="example/repo", pull_request_number=1, commit_sha="a" * 40)
DIFF = Path("backend/tests/fixtures/security.diff").read_text()
SOURCE = "import pickle\ndef load_record(raw):\n    return pickle.loads(raw)\n"


async def test_related_context_uses_pinned_regular_blobs_and_excludes_symlinks(settings):
    reads = []

    def handle(request):
        reads.append(str(request.url))
        if "/git/trees/" in request.url.path:
            assert REQUEST.commit_sha in request.url.path
            return httpx.Response(
                200,
                json={
                    "tree": [
                        {
                            "path": "app/policy.py",
                            "type": "blob",
                            "mode": "100644",
                            "sha": "c" * 40,
                        },
                        {
                            "path": "app/secret.py",
                            "type": "blob",
                            "mode": "120000",
                            "sha": "d" * 40,
                        },
                    ]
                },
            )
        assert request.url.path.endswith("c" * 40)
        source = b"def allowed(user):\n    return user.is_admin\n"
        return httpx.Response(
            200, json={"encoding": "base64", "content": base64.b64encode(source).decode()}
        )

    client = GitHubClient("test-token", settings, httpx.MockTransport(handle))
    contents = {"app/routes.py": "from app.policy import allowed\nfrom app.secret import hidden\n"}
    await client.related_context(REQUEST, contents, 0)
    assert "app/policy.py" in contents and "app/secret.py" not in contents
    assert len(reads) == 2


class FakeGitHub:
    def __init__(self, *, publish_status=200, existing=False):
        self.posts = []
        self.blob_reads = 0
        self.publish_status = publish_status
        self.existing = existing

    def handle(self, request):
        path = request.url.path
        if request.method == "POST":
            self.posts.append(json.loads(request.content))
            if self.publish_status == 0:
                raise httpx.ReadTimeout("lost response")
            return httpx.Response(self.publish_status, json={"id": 99})
        if path.endswith("/reviews"):
            return httpx.Response(
                200,
                json=[
                    {
                        "body": review_marker(REQUEST),
                        "commit_id": REQUEST.commit_sha,
                        "user": {"id": 1, "login": "github-actions[bot]", "type": "Bot"},
                    }
                ]
                if self.existing
                else [],
            )
        if path == "/user":
            return httpx.Response(403, json={})
        if path.endswith("/files"):
            return httpx.Response(
                200,
                json=[
                    {
                        "filename": "demo.py",
                        "sha": "b" * 40,
                        "status": "added",
                        "patch": "@@ -0,0 +1,3 @@",
                    }
                ],
            )
        if "/git/blobs/" in path:
            self.blob_reads += 1
            return httpx.Response(
                200,
                json={
                    "encoding": "base64",
                    "size": len(SOURCE),
                    "content": base64.b64encode(SOURCE.encode()).decode(),
                },
            )
        if request.headers.get("accept") == "application/vnd.github.diff":
            return httpx.Response(200, text=DIFF)
        return httpx.Response(200, json={"state": "open", "head": {"sha": REQUEST.commit_sha}})


def github(settings, fake):
    return GitHubClient("test-only-token", settings, httpx.MockTransport(fake.handle))


async def test_github_flow_publishes_valid_comments_and_retries_idempotently(client, app):
    app.state.settings.api_key = SecretStr("test-key")
    fake = FakeGitHub()
    app.dependency_overrides[get_github_client] = lambda: github(app.state.settings, fake)
    response = await client.post(
        "/api/v1/reviews/github", json=REQUEST.model_dump(), headers={"X-API-Key": "test-key"}
    )
    assert response.status_code == 200, response.text
    review = response.json()
    assert review["publication_status"] == "published"
    assert fake.blob_reads == 1 and len(fake.posts) == 1
    assert all(
        comment["side"] == "RIGHT" and comment["line"] in {1, 2, 3}
        for comment in fake.posts[0]["comments"]
    )
    retry = await client.post(
        "/api/v1/reviews/github", json=REQUEST.model_dump(), headers={"X-API-Key": "test-key"}
    )
    assert retry.json()["id"] == review["id"] and len(fake.posts) == 1


async def test_publication_failure_preserves_analysis(app):
    fake = FakeGitHub(publish_status=403)
    with app.state.session_factory() as session:
        service = GitHubReviewService(
            app.state.settings, github(app.state.settings, fake), OfflineClient(), session
        )
        with pytest.raises(GitHubError):
            await service.run(REQUEST)
        record = session.scalar(select(ReviewRecord))
        assert record.status == "completed" and record.findings
        assert record.publication_status == "failed"
        fake.publish_status = 200
        result = await service.run(REQUEST)
        assert str(result.id) == record.id and result.publication_status == "published"


async def test_ambiguous_post_never_blindly_repeated_and_reconciles(app):
    fake = FakeGitHub(publish_status=0)
    with app.state.session_factory() as session:
        service = GitHubReviewService(
            app.state.settings, github(app.state.settings, fake), OfflineClient(), session
        )
        with pytest.raises(PublicationUncertain):
            await service.run(REQUEST)
        assert len(fake.posts) == 1
        with pytest.raises(GitHubError, match="reconciled"):
            await service.run(REQUEST)
        assert len(fake.posts) == 1
        fake.existing = True
        result = await service.run(REQUEST)
        assert result.publication_status == "published" and len(fake.posts) == 1


async def test_invalid_inline_positions_fall_back_to_summary(app):
    fake = FakeGitHub()
    with app.state.session_factory() as session:
        await GitHubReviewService(
            app.state.settings, github(app.state.settings, fake), OfflineClient(), session
        ).run(REQUEST)
        review = serialize_review(session.scalar(select(ReviewRecord)))
        payload = review_payload(review, parse_diff(DIFF), [], review_marker(REQUEST))
        assert not payload["comments"] and "demo.py:3" in payload["body"]


async def test_deletion_related_finding_never_becomes_inline_comment(app):
    fake = FakeGitHub()
    with app.state.session_factory() as session:
        await GitHubReviewService(
            app.state.settings, github(app.state.settings, fake), OfflineClient(), session
        ).run(REQUEST)
        review = serialize_review(session.scalar(select(ReviewRecord)))
        review.findings[0].is_deletion_related = True
        payload = review_payload(
            review,
            parse_diff(DIFF),
            [{"filename": "demo.py", "patch": "present"}],
            review_marker(REQUEST),
        )
        assert not payload["comments"] and review.findings[0].title in payload["body"]


async def test_partial_analysis_is_retained_without_publication(app):
    from app.agent.llm_client import ProviderError

    class FailedProvider:
        async def complete(self, *args):
            raise ProviderError("simulated")

    fake = FakeGitHub()
    with app.state.session_factory() as session:
        with pytest.raises(GitHubError, match="Incomplete"):
            await GitHubReviewService(
                app.state.settings, github(app.state.settings, fake), FailedProvider(), session
            ).run(REQUEST)
        review = serialize_review(session.scalar(select(ReviewRecord)))
        assert review.status == "partial" and review.findings and not fake.posts


def test_claim_is_unique_across_sessions_and_expired_lease_recovers(app):
    with app.state.session_factory() as first, app.state.session_factory() as second:
        one = GitHubReviewService(app.state.settings, None, OfflineClient(), first)
        two = GitHubReviewService(app.state.settings, None, OfflineClient(), second)
        job = one.claim(REQUEST)
        with pytest.raises(GitHubError, match="already running"):
            two.claim(REQUEST)
        first.refresh(job)
        job.lease_expires = 0
        first.commit()
        second.expire_all()
        assert two.claim(REQUEST).id == job.id
        assert len(first.scalars(select(GitHubJob)).all()) == 1


async def test_github_requires_configured_auth(client):
    response = await client.post("/api/v1/reviews/github", json=REQUEST.model_dump())
    assert response.status_code == 503


async def test_head_mismatch_prevents_review(settings):
    api = GitHubClient(
        "mock",
        settings,
        httpx.MockTransport(
            lambda _: httpx.Response(200, json={"state": "open", "head": {"sha": "c" * 40}})
        ),
    )
    with pytest.raises(GitHubError, match="head changed"):
        await api.fetch(REQUEST)


async def test_response_size_and_pagination_limits(settings):
    api = GitHubClient(
        "mock", settings, httpx.MockTransport(lambda _: httpx.Response(200, text="x" * 100))
    )
    with pytest.raises(GitHubError, match="limit"):
        await api.request("GET", "/test", limit=10)
    api = GitHubClient(
        "mock", settings, httpx.MockTransport(lambda _: httpx.Response(200, json=[{}] * 100))
    )
    with pytest.raises(GitHubError, match="pagination"):
        await api.paginated("/test", 100)


async def test_422_retries_as_summary_only_once(app):
    fake = FakeGitHub(publish_status=422)
    original = fake.handle

    def handler(request):
        if request.method == "POST" and fake.posts:
            fake.publish_status = 200
        return original(request)

    api = GitHubClient("mock", app.state.settings, httpx.MockTransport(handler))
    with app.state.session_factory() as session:
        review = await GitHubReviewService(app.state.settings, api, OfflineClient(), session).run(
            REQUEST
        )
        assert review.publication_status == "published" and len(fake.posts) == 2
        assert fake.posts[0]["comments"] and not fake.posts[1]["comments"]
        assert "demo.py:3" in fake.posts[1]["body"]


async def test_malformed_diff_releases_claim(app):
    from app.agent.tools.diff_parser import DiffError

    fake = FakeGitHub()
    original = fake.handle

    def handler(request):
        if request.headers.get("accept") == "application/vnd.github.diff":
            return httpx.Response(200, text="bad diff")
        return original(request)

    api = GitHubClient("mock", app.state.settings, httpx.MockTransport(handler))
    with app.state.session_factory() as session:
        with pytest.raises(DiffError):
            await GitHubReviewService(app.state.settings, api, OfflineClient(), session).run(
                REQUEST
            )
        job = session.scalar(select(GitHubJob))
        assert job.state == "failed" and job.lease_expires == 0


@pytest.mark.parametrize("repository", ["../repo", "owner/..", "./repo"])
def test_repository_traversal_rejected(repository):
    with pytest.raises(ValueError):
        GitHubReviewRequest(repository=repository, pull_request_number=1, commit_sha="a" * 40)
