import json
from pathlib import Path

from alembic import command
from alembic.config import Config
from app.agent.llm_client import LLMResponse
from app.api.routes.reviews import get_llm_client
from app.core.config import get_settings
from app.models import ReviewRecord
from sqlalchemy import create_engine, inspect, select, text

from backend.tests.integration.test_reviews import payload
from backend.tests.unit.test_agent import draft


async def test_hypothesis_assessment_and_ledger_survive_database_api_roundtrip(client, app):
    class Client:
        async def complete(self, *args):
            return LLMResponse(
                content=json.dumps(
                    {
                        "summary": "Scripted structural fixture, no semantic validation",
                        "findings": [draft(description="Unaccepted free-form claim")],
                    }
                )
            )

    app.dependency_overrides[get_llm_client] = lambda: Client()
    diff = (
        "diff --git a/code.py b/code.py\nnew file mode 100644\n--- /dev/null\n"
        "+++ b/code.py\n@@ -0,0 +1 @@\n+eval(user_input)\n"
    )
    response = await client.post("/api/v1/reviews/analyze", json=payload(diff))
    assert response.status_code == 200, response.text
    review = response.json()
    model = next(f for f in review["findings"] if f["source"] == "LLM")
    assert model["verification_label"] == "source_backed" and model["structural_validated"]
    assert model["hypothesis"]["trigger"] and model["observation_ids"] == ["diff:code.py"]
    assert "Unaccepted free-form" not in model["description"]
    assert all(
        f["verification_label"] == "analyzer_reported"
        for f in review["findings"]
        if f["source"] == "STATIC_ANALYSIS"
    )
    assert review["evidence_ledger"]["head_revision"] == "a" * 40
    assert review["evidence_ledger"]["base_revision"] is None
    assert any(e["kind"] == "hypothesis" for e in review["evidence_ledger"]["events"])
    detail = await client.get("/api/v1/reviews/" + review["id"])
    assert detail.json() == review
    history = (await client.get("/api/v1/reviews")).json()
    assert history["items"][0]["evidence_ledger"] == {}
    with app.state.session_factory() as session:
        record = session.scalar(select(ReviewRecord))
        assert record.evidence_ledger == review["evidence_ledger"]
        assert (
            next(f for f in record.findings if f.source == "LLM").hypothesis == model["hypothesis"]
        )


def test_migration_preserves_legacy_unknowns_and_is_reversible(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'migration.db'}"
    monkeypatch.setenv("DATABASE_URL", url)
    get_settings.cache_clear()
    config = Config(str(Path("backend/alembic.ini").resolve()))
    engine = create_engine(url)
    try:
        command.upgrade(config, "0004")
        with engine.begin() as connection:
            connection.execute(
                text(
                    "INSERT INTO reviews (id, repository, pull_request_number, commit_sha, status, "
                    "publication_status, analysis_mode, summary, warnings, model_usage, "
                    "execution_time_ms, "
                    "token_usage, created_at) VALUES ('old', 'example/repo', 1, :sha, 'completed', "
                    "'not_requested', 'offline', 'Historical', '[]', '[]', 0, 0, CURRENT_TIMESTAMP)"
                ),
                {"sha": "a" * 40},
            )
            connection.execute(
                text(
                    "INSERT INTO findings (id, review_id, file_path, line_number, severity, "
                    "category, "
                    "title, description, evidence, suggested_fix, confidence, source, "
                    "is_deletion_related) "
                    "VALUES ('old-finding', 'old', 'code.py', 1, 'MEDIUM', 'BUG', 'Historical', "
                    "'Description', 'value = 1', 'Inspect', 0.9, 'LLM', false)"
                )
            )
        command.upgrade(config, "head")
        with engine.connect() as connection:
            row = connection.execute(
                text(
                    "SELECT hypothesis, verification_label, structural_validated, observation_ids "
                    "FROM findings WHERE id = 'old-finding'"
                )
            ).one()
            assert row.hypothesis is None and row.verification_label == "unverified"
            assert not row.structural_validated and json.loads(row.observation_ids) == []
            assert connection.scalar(text("SELECT evidence_ledger FROM reviews")) == "{}"
        command.check(config)
        command.downgrade(config, "0004")
        assert "hypothesis" not in {c["name"] for c in inspect(engine).get_columns("findings")}
        command.upgrade(config, "head")
        command.check(config)
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT COUNT(*) FROM findings")) == 1
    finally:
        engine.dispose()
        get_settings.cache_clear()
