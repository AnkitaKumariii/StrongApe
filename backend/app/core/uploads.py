"""Helpers for safely reading user-uploaded images."""
from __future__ import annotations

from fastapi import UploadFile

from app.core.errors import AppException, BadRequestException

MAX_IMAGE_BYTES = 5 * 1024 * 1024  # 5 MB
_CHUNK = 64 * 1024


def sniff_image_type(data: bytes) -> str | None:
    """Return the real MIME type of an image from its first bytes, or None if unknown."""
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return None


async def read_image_upload(
    file: UploadFile,
    allowed_types: set[str],
    max_bytes: int = MAX_IMAGE_BYTES,
) -> tuple[bytes, str]:
    """
    Read an uploaded image with a hard size cap and check its real type from its bytes.
    Returns (content, mime_type). The client-sent Content-Type and filename are not trusted.
    """
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(_CHUNK)
        if not chunk:
            break
        total += len(chunk)
        if total > max_bytes:
            raise AppException(413, f"Image is too large (max {max_bytes // (1024 * 1024)} MB).")
        chunks.append(chunk)
    content = b"".join(chunks)
    if not content:
        raise BadRequestException("The uploaded file is empty.")
    mime = sniff_image_type(content)
    if mime is None or mime not in allowed_types:
        raise BadRequestException("Unsupported image format.")
    return content, mime
