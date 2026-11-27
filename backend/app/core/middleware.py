from collections import deque
from time import monotonic

from starlette.responses import JSONResponse


class RequestGuard:
    """Bound actual streamed body bytes and per-process client request rates."""

    def __init__(self, app, max_bytes: int, rate: int):
        self.app = app
        self.max_bytes = max_bytes
        self.rate = rate
        self.clients: dict[str, deque[float]] = {}

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].startswith(
            ("/api/v1/reviews", "/api/v1/evaluations")
        ):
            return await self.app(scope, receive, send)
        now = monotonic()
        self.clients = {
            key: times for key, times in self.clients.items() if times and times[-1] > now - 60
        }
        client = (scope.get("client") or ("unknown", 0))[0]
        if client not in self.clients and len(self.clients) >= 10_000:
            return await self.reject(scope, receive, send, 429, "Rate limit capacity reached")
        times = self.clients.setdefault(client, deque())
        while times and times[0] <= now - 60:
            times.popleft()
        if len(times) >= self.rate:
            return await self.reject(scope, receive, send, 429, "Rate limit exceeded")
        times.append(now)
        headers = dict(scope["headers"])
        try:
            length = int(headers.get(b"content-length", b"0"))
        except ValueError:
            return await self.reject(scope, receive, send, 400, "Invalid content length")
        if length > self.max_bytes:
            return await self.reject(scope, receive, send, 413, "Request body too large")
        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body.extend(message.get("body", b""))
            if len(body) > self.max_bytes:
                return await self.reject(scope, receive, send, 413, "Request body too large")
            if not message.get("more_body", False):
                break
        sent = False

        async def replay():
            nonlocal sent
            if sent:
                return await receive()
            sent = True
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        await self.app(scope, replay, send)

    @staticmethod
    async def reject(scope, receive, send, status: int, message: str):
        response = JSONResponse(
            status_code=status,
            content={
                "error": {
                    "code": f"http_{status}",
                    "message": message,
                }
            },
            headers={"Retry-After": "60"} if status == 429 else None,
        )
        await response(scope, receive, send)
