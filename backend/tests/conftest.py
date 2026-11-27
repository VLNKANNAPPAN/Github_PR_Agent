import pytest
from app.core.config import Settings
from app.core.database import Base
from app.main import create_app
from app.models import FindingRecord, ReviewRecord  # noqa: F401
from httpx import ASGITransport, AsyncClient


@pytest.fixture
def settings(tmp_path):
    return Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'test.db'}",
        llm_provider="offline",
        api_key="",
    )


@pytest.fixture
def app(settings):
    application = create_app(settings)
    Base.metadata.create_all(application.state.engine)
    yield application
    application.state.engine.dispose()


@pytest.fixture
async def client(app):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client
