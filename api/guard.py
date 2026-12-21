"""Runs around every request to the API: refuses big uploads and adds security headers.

It is plain ASGI, not FastAPI's middleware helper, so that streamed replies pass through piece by piece.
"""
import json

MAX_BYTES = 64_000  # far more than any real request: a chat message is at most 1,000 characters
OWN_LIMIT = "/api/voice"  # recordings are bigger. agent/voice.py checks their size after it has checked the login
HEADERS = {
    "Strict-Transport-Security": "max-age=63072000; includeSubDomains",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), geolocation=(), microphone=()",
}
# The API only returns data, so a browser should load nothing from it. FastAPI's own /docs page needs its scripts.
DATA_ONLY = {"Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'"}
DOCS = ("/docs", "/redoc")


class Guard:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        extra = HEADERS if scope["path"].startswith(DOCS) else HEADERS | DATA_ONLY
        extra = [(name.lower().encode(), value.encode()) for name, value in extra.items()]

        async def send_with_headers(message):
            if message["type"] == "http.response.start":
                message = message | {"headers": [*message.get("headers", []), *extra]}
            await send(message)

        if scope["path"] == OWN_LIMIT:
            return await self.app(scope, receive, send_with_headers)

        # Read the body before anything else runs. Its stated length is not trusted, so the bytes are counted.
        body, more = b"", True
        while more:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body += message.get("body", b"")
            more = message.get("more_body", False)
            if len(body) > MAX_BYTES:
                answer = json.dumps({"code": "TOO_LARGE", "message": "That request is too large."}).encode()
                await send_with_headers({"type": "http.response.start", "status": 413, "headers": [(b"content-type", b"application/json"), (b"connection", b"close")]})
                return await send_with_headers({"type": "http.response.body", "body": answer})

        waiting = [{"type": "http.request", "body": body, "more_body": False}]

        async def replay():
            return waiting.pop() if waiting else await receive()
        await self.app(scope, replay, send_with_headers)
