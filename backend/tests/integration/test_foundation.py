from sqlalchemy import inspect, text


async def test_health_and_schema(client, app):
    response = await client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["database"] == "connected"
    assert set(inspect(app.state.engine).get_table_names()) == {
        "reviews",
        "findings",
        "github_jobs",
    }


async def test_openapi(client):
    response = await client.get("/openapi.json")
    assert response.status_code == 200
    assert response.json()["info"]["title"] == "PR Sentinel"


async def test_health_rejects_unmigrated_schema(client, app):
    with app.state.engine.begin() as connection:
        connection.execute(text("DROP TABLE findings"))
    response = await client.get("/api/v1/health")
    assert response.status_code == 503 and response.json()["status"] == "degraded"
