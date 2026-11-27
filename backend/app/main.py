import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.agent.llm_client import create_llm_client
from app.api.routes.evaluations import router as evaluations_router
from app.api.routes.health import router as health_router
from app.api.routes.reviews import router as reviews_router
from app.core.config import Settings, get_settings
from app.core.database import build_database
from app.core.logging import configure_logging
from app.core.middleware import RequestGuard
from app.core.quality import assert_production_quality


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    engine, session_factory = build_database(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        configure_logging(settings.log_level)
        assert_production_quality(settings)
        yield
        engine.dispose()

    app = FastAPI(title="PR Sentinel", version=settings.app_version, lifespan=lifespan)
    app.state.settings = settings
    app.state.llm_client = create_llm_client(settings)
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.review_slots = asyncio.Semaphore(settings.max_concurrent_reviews)
    app.add_middleware(
        RequestGuard, max_bytes=settings.max_request_bytes, rate=settings.rate_limit_per_minute
    )
    app.include_router(health_router, prefix="/api/v1")
    app.include_router(reviews_router, prefix="/api/v1")
    app.include_router(evaluations_router, prefix="/api/v1")

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        # Pydantic's default response includes raw input, which may contain secrets.
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "validation_error",
                    "message": "Invalid request",
                    "details": [
                        {"location": list(e["loc"]), "type": e["type"]} for e in exc.errors()
                    ],
                }
            },
        )

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": f"http_{exc.status_code}",
                    "message": str(exc.detail),
                }
            },
            headers=exc.headers,
        )

    @app.exception_handler(Exception)
    async def unexpected_error(request: Request, exc: Exception):
        return JSONResponse(
            status_code=500,
            content={
                "error": {
                    "code": "internal_error",
                    "message": "The request could not be completed",
                }
            },
        )

    return app


app = create_app()
