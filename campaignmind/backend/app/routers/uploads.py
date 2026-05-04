"""
Upload reference assets (e.g., product images) for use as visual anchors.
Files are stored under backend/var/uploads/ and served via /uploads/{name}.
"""

from __future__ import annotations

import mimetypes
import os
import secrets
from pathlib import Path

from fastapi import APIRouter, HTTPException, UploadFile

router = APIRouter(prefix="/api", tags=["uploads"])

_UPLOADS_DIR = Path(
    os.environ.get(
        "UPLOAD_STORAGE_DIR",
        str(Path(__file__).resolve().parent.parent / "var" / "uploads"),
    )
)
_UPLOADS_DIR.mkdir(parents=True, exist_ok=True)

_ALLOWED_MIME_PREFIXES = ("image/",)
_MAX_BYTES = 10 * 1024 * 1024  # 10 MB cap; references should be small.


def _safe_extension(filename: str | None, content_type: str | None) -> str:
    """
    Pick a clean lowercase file extension. Tries the original filename first,
    then guesses from MIME type. Falls back to .bin so we never write a
    pathological filename to disk.
    """
    if filename:
        ext = Path(filename).suffix.lower()
        if ext and len(ext) <= 6:
            return ext
    if content_type:
        guessed = mimetypes.guess_extension(content_type) or ""
        if guessed:
            return guessed.lower()
    return ".bin"


@router.post("/uploads")
async def post_upload(file: UploadFile) -> dict[str, object]:
    """
    Save an uploaded image to var/uploads/ and return a /uploads/<name> URL.
    Used by the brief form (product / moodboard references) and indirectly by
    the image generators (gpt-image-1, Nano Banana) which save outputs the same way.

    Errors: 415 (non-image upload), 413 (>10 MB).
    """
    if not file.content_type or not file.content_type.startswith(_ALLOWED_MIME_PREFIXES):
        raise HTTPException(status_code=415, detail="Only image uploads are supported.")
    body = await file.read()
    if len(body) > _MAX_BYTES:
        raise HTTPException(status_code=413, detail="Image is too large (max 10 MB).")

    # Random name avoids collisions and keeps the original filename out of the URL
    # (privacy + portability). The original is still returned in the response body.
    name = f"{secrets.token_hex(8)}{_safe_extension(file.filename, file.content_type)}"
    dest = _UPLOADS_DIR / name
    dest.write_bytes(body)

    return {
        "url": f"/uploads/{name}",
        "filename": file.filename,
        "size_bytes": len(body),
        "content_type": file.content_type,
    }
