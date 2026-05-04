"""
Google Gemini "Nano Banana" image generation + editing.

Uses the unified `google-genai` SDK with the Gemini image-capable model
(default: gemini-2.5-flash-image). When reference images are supplied that
resolve to local files we already host, they are passed in as image inputs so
the model preserves product/style identity (this is what gpt-image-1 was
doing for us, but Nano Banana is much better at keeping references on-model).

Returns a relative URL like "/uploads/<name>.png" that the frontend renders
through the FastAPI static mount.
"""

from __future__ import annotations

import os
import sys
import time
from io import BytesIO
from pathlib import Path


def _uploads_dir() -> Path:
    d = Path(
        os.environ.get(
            "UPLOAD_STORAGE_DIR",
            str(Path(__file__).resolve().parent.parent / "var" / "uploads"),
        )
    )
    d.mkdir(parents=True, exist_ok=True)
    return d


def _resolve_local_upload(ref_url: str) -> Path | None:
    name = ref_url.rsplit("/uploads/", 1)[-1]
    if not name or name == ref_url:
        return None
    candidate = _uploads_dir() / name
    return candidate if candidate.exists() else None


def is_available() -> bool:
    """True when a Google API key is configured."""
    return bool(os.environ.get("GOOGLE_API_KEY") or os.environ.get("GEMINI_API_KEY"))


def nano_banana_to_uploads(
    visual_description: str,
    reference_image_urls: list[str] | None = None,
) -> str:
    """
    Generate an image with Gemini's image model. Save bytes under
    backend/var/uploads/ and return a relative `/uploads/<name>.png` URL.
    """
    api_key = os.environ.get("GOOGLE_API_KEY") or os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GOOGLE_API_KEY is required for Nano Banana / Gemini Image.")

    from google import genai
    from google.genai import types
    from PIL import Image

    client = genai.Client(api_key=api_key)
    model = os.environ.get("GEMINI_IMAGE_MODEL", "gemini-2.5-flash-image")

    contents: list = [visual_description.strip()]
    for u in reference_image_urls or []:
        p = _resolve_local_upload(u)
        if p is None:
            continue
        try:
            contents.append(Image.open(p))
        except Exception as e:  # bad / unreadable file; skip and keep going
            print(
                f"[nano-banana] skipping bad reference {p.name}: {e!s}",
                file=sys.stderr,
                flush=True,
            )
        if len(contents) >= 5:  # 1 prompt + up to 4 refs
            break

    response = client.models.generate_content(
        model=model,
        contents=contents,
        config=types.GenerateContentConfig(
            response_modalities=[types.Modality.IMAGE, types.Modality.TEXT]
        ),
    )

    out_dir = _uploads_dir()
    candidates = getattr(response, "candidates", None) or []
    for cand in candidates:
        content = getattr(cand, "content", None)
        if content is None:
            continue
        for part in getattr(content, "parts", []) or []:
            inline = getattr(part, "inline_data", None)
            if inline is None:
                continue
            data = getattr(inline, "data", None)
            if not data:
                continue
            try:
                img = Image.open(BytesIO(data))
            except Exception:
                # `data` is already raw bytes for an image; write directly.
                name = f"img_{int(time.time() * 1000)}.png"
                (out_dir / name).write_bytes(data)
                return f"/uploads/{name}"

            name = f"img_{int(time.time() * 1000)}.png"
            img.save(out_dir / name, format="PNG")
            return f"/uploads/{name}"

    raise RuntimeError(
        "Nano Banana returned no image. Try again or check the prompt for content-policy issues."
    )
