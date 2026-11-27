import json
from pathlib import Path
from uuid import uuid4

from app.agent.llm_client import ProviderError
from app.api.routes.reviews import get_llm_client
from app.models import ReviewRecord
from sqlalchemy import select


def payload(diff=None):
    return {
        "diff": diff or Path("backend/tests/fixtures/security.diff").read_text(),
        "repository": "example/repo",
        "pull_request_number": 1,
        "commit_sha": "a" * 40,
    }


async def test_complete_offline_flow_persistence_filters_and_statistics(client, app):
    response = await client.post("/api/v1/reviews/analyze", json=payload())
    assert response.status_code == 200, response.text
    review = response.json()
    assert review["status"] == "completed" and review["publication_status"] == "not_requested"
    assert review["analysis_mode"] == "offline" and review["total_findings"] >= 1
    assert review["token_usage"] == 0
    detail = await client.get("/api/v1/reviews/" + review["id"])
    assert detail.json() == review
    page = (await client.get("/api/v1/reviews?repository=example/repo&severity=MEDIUM")).json()
    assert page["total"] == 1
    assert (await client.get("/api/v1/reviews?repository=other/repo")).json()["total"] == 0
    stats = (await client.get("/api/v1/reviews/statistics")).json()
    assert stats["total_reviews"] == stats["completed_reviews"] == 1
    assert stats["total_findings"] == review["total_findings"]
    with app.state.session_factory() as session:
        assert session.scalar(select(ReviewRecord)).summary == review["summary"]


async def test_invalid_requests_do_not_echo_secrets(client):
    body = payload()
    body["commit_sha"] = "secret-input-never-echo"
    response = await client.post("/api/v1/reviews/analyze", json=body)
    assert response.status_code == 422 and "secret-input-never-echo" not in response.text
    assert (
        await client.post("/api/v1/reviews/analyze", json=payload("bad diff"))
    ).status_code == 422
    assert (await client.get("/api/v1/reviews/" + str(uuid4()))).status_code == 404
    assert (await client.get("/api/v1/reviews?page_size=999")).status_code == 422


async def test_authentication_and_request_limits(client, app):
    from pydantic import SecretStr

    app.state.settings.api_key = SecretStr("test-only-key")
    assert (await client.get("/api/v1/reviews")).status_code == 401
    assert (
        await client.get("/api/v1/reviews", headers={"X-API-Key": "test-only-key"})
    ).status_code == 200
    response = await client.post("/api/v1/reviews/analyze", content=b"x" * 300_001)
    assert response.status_code == 413


async def test_chunked_body_limit(client):
    async def chunks():
        for _ in range(4):
            yield b"x" * 100_000

    response = await client.post("/api/v1/reviews/analyze", content=chunks())
    assert response.status_code == 413


async def test_failed_review_is_persisted(client, app):
    class FailingClient:
        async def complete(self, *args):
            raise ProviderError("provider secret data")

    app.dependency_overrides[get_llm_client] = lambda: FailingClient()
    response = await client.post("/api/v1/reviews/analyze", json=payload())
    assert response.status_code == 200 and "provider secret data" not in response.text
    review = (await client.get("/api/v1/reviews/" + response.json()["id"])).json()
    assert review["status"] == "partial" and review["findings"]
    assert any("incomplete" in warning for warning in review["warnings"])


async def test_rate_limit(client):
    for _ in range(30):
        assert (await client.get("/api/v1/reviews")).status_code == 200
    response = await client.get("/api/v1/reviews")
    assert response.status_code == 429 and response.headers["retry-after"] == "60"


async def test_secret_not_stored_or_returned(client, app):
    secret = "sk-" + "x" * 32
    diff = (
        "diff --git a/a.py b/a.py\n--- /dev/null\n+++ b/a.py\n"
        '@@ -0,0 +1 @@\n+api_key="' + secret + '"\n'
    )
    response = await client.post("/api/v1/reviews/analyze", json=payload(diff))
    assert response.status_code == 200 and secret not in response.text
    assert any("credential" in finding["title"] for finding in response.json()["findings"])
    with app.state.session_factory() as session:
        record = session.scalar(select(ReviewRecord))
        assert secret not in json.dumps([f.evidence for f in record.findings])


async def test_diff_trailing_context_whitespace_preserved(client):
    diff = (
        "diff --git a/a.py b/a.py\n--- a/a.py\n+++ b/a.py\n"
        "@@ -1,2 +1,2 @@\n-before = 1\n+after = 2\n \n"
    )
    response = await client.post("/api/v1/reviews/analyze", json=payload(diff))
    assert response.status_code == 200, response.text


async def test_busy_review_capacity_returns_retryable_response(client, app):
    app.state.settings.review_queue_timeout_seconds = 0.01
    slots = app.state.review_slots
    for _ in range(app.state.settings.max_concurrent_reviews):
        await slots.acquire()
    try:
        response = await client.post(
            "/api/v1/reviews/analyze",
            json={
                "repository": "example/repo",
                "pull_request_number": 1,
                "commit_sha": "a" * 40,
                "diff": (
                    "diff --git a/a.py b/a.py\n--- /dev/null\n+++ b/a.py\n@@ -0,0 +1 @@\n+x=1\n"
                ),
            },
        )
        assert response.status_code == 429 and response.headers["retry-after"] == "2"
    finally:
        for _ in range(app.state.settings.max_concurrent_reviews):
            slots.release()
