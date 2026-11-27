import asyncio
from collections.abc import Generator

from fastapi import HTTPException, Request
from sqlalchemy.orm import Session


def get_session(request: Request) -> Generator[Session]:
    with request.app.state.session_factory() as session:
        yield session


async def review_slot(request: Request):
    slots = request.app.state.review_slots
    try:
        await asyncio.wait_for(
            slots.acquire(), request.app.state.settings.review_queue_timeout_seconds
        )
    except TimeoutError:
        raise HTTPException(
            status_code=429,
            detail="Review capacity is busy; retry shortly",
            headers={"Retry-After": "2"},
        ) from None
    try:
        yield
    finally:
        slots.release()
