"""
Request body limits, applied before FastAPI reads the body.

FastAPI parses a multipart upload in full (spooling it to disk) before route
dependencies such as login or rate limits run, so the size cap inside the upload
handler came too late. This middleware rejects oversized bodies as they arrive and
refuses upload requests without a valid token before any of the body is read.
"""
from __future__ import annotations

import json

from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.security import decode_token_payload
from app.core.uploads import MAX_IMAGE_BYTES

# Paths that take an image upload: the image cap plus room for multipart framing.
UPLOAD_PATHS = ("/api/posts/attach-media", "/api/food-scanner")
UPLOAD_BODY_LIMIT = MAX_IMAGE_BYTES + 256 * 1024
# Everything else is small JSON.
DEFAULT_BODY_LIMIT = 1024 * 1024


class BodyTooLarge(StarletteHTTPException):
    def __init__(self) -> None:
        super().__init__(413, "Request body is too large.")


def _is_upload_path(path: str) -> bool:
    path = path.rstrip("/")
    return path in UPLOAD_PATHS


def _bearer_token(headers: dict[bytes, bytes]) -> str | None:
    value = headers.get(b"authorization", b"").decode("latin1")
    scheme, _, token = value.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        return None
    return token.strip()


async def _send_error(send, status: int, message: str) -> None:
    body = json.dumps(
        {"success": False, "error": {"code": status, "message": message, "details": None}}
    ).encode()
    await send({
        "type": "http.response.start",
        "status": status,
        "headers": [
            (b"content-type", b"application/json"),
            (b"content-length", str(len(body)).encode()),
            (b"connection", b"close"),
        ],
    })
    await send({"type": "http.response.body", "body": body})


class BodySizeLimitMiddleware:
    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope.get("method") in ("GET", "HEAD", "OPTIONS"):
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers") or [])
        upload = _is_upload_path(scope.get("path", ""))
        limit = UPLOAD_BODY_LIMIT if upload else DEFAULT_BODY_LIMIT

        if upload and decode_token_payload(_bearer_token(headers) or "") is None:
            # Full checks (user exists, token version) still run in the route.
            await _send_error(send, 401, "Could not validate credentials")
            return

        declared = headers.get(b"content-length")
        if declared is not None:
            try:
                if int(declared) > limit:
                    await _send_error(send, 413, "Request body is too large.")
                    return
            except ValueError:
                await _send_error(send, 400, "Bad request")
                return

        received = 0

        async def limited_receive():
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > limit:
                    raise BodyTooLarge()
            return message

        await self.app(scope, limited_receive, send)
