"""
ReelForge — the end-to-end reel generation pipeline.

Flow (yielded as SSE events the React UI subscribes to):

    1. script        Claude/OpenAI -> {narration, visual_description, seedance_prompt}
    2. image         DALL-E 3 -> public URL (also persisted to /uploads/ so it
                     never expires for the UI)
    3. video         one of three modes:
                       - preview   : free local ffmpeg zoom-pan over the image
                       - dry_run   : echo the Atlas payloads, no money spent
                       - ai_video  : paid Atlas Cloud Seedance image-to-video
    4. final         the chosen mp4 is copied to var/reels/<id>/final.mp4 and
                     the SSE emits its /api/reel/<id>/preview URL

A small disk-backed cache keys on (audience JSON + reel brief). Re-running the
same post replays the script and image from disk; only the chosen render mode
is re-run (and only if its mp4 isn't already cached).
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import time
from collections.abc import Iterator
from pathlib import Path

from app.schemas import AudienceProfile
from app.services import reel_storage
from app.services.reel_media import (
    build_atlas_seedance_payload,
    create_ffmpeg_preview_video,
    dalle3_vertical_png_url,
    download_file,
    run_atlas_seedance_video,
)
from app.services.reel_script import generate_reel_script_json


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _uploads_dir() -> Path:
    """
    Resolve the static uploads folder (mounted at /uploads). Same path that
    services/reel_media.py and routers/uploads.py use, so anything dropped in
    here is browser-reachable.
    """
    d = Path(
        os.environ.get(
            "UPLOAD_STORAGE_DIR",
            str(Path(__file__).resolve().parent.parent / "var" / "uploads"),
        )
    )
    d.mkdir(parents=True, exist_ok=True)
    return d


def _persist_reel_image(remote_url: str) -> str:
    """
    DALL-E signed URLs expire in ~2h. Mirror the bytes into /uploads/ so the
    "View visual" link in the UI keeps working long after the original URL
    has died. Returns the public-facing URL we should hand to the browser.

    Falls back to the original URL if the download fails — better stale-link
    UX than a hard error mid-pipeline.
    """
    try:
        name = f"reel_{int(time.time() * 1000)}.png"
        dest = _uploads_dir() / name
        download_file(remote_url, dest)
        return f"/uploads/{name}"
    except Exception:
        return remote_url


def _resolve_local_upload(uploads_url: str) -> Path | None:
    """
    Map a /uploads/<name> URL back to the local file on disk. Used by the
    preview renderer so ffmpeg can read the persisted png directly instead of
    re-fetching it over HTTP.
    """
    name = uploads_url.rsplit("/uploads/", 1)[-1]
    if not name or name == uploads_url:
        return None
    candidate = _uploads_dir() / name
    return candidate if candidate.exists() else None


def _sse(event: str, data: dict) -> str:
    """Serialize one Server-Sent Event line. Two trailing \\n required by the spec."""
    return f"event: {event}\ndata: {json.dumps(data)}\n\n"


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------


def run_reel_pipeline(
    *,
    post_id: str,
    reel_brief: str,
    audience: AudienceProfile,
    public_base: str,
    render_mode: str = "preview",
    duration_seconds: int = 8,
) -> Iterator[str]:
    """
    Generator that runs the full reel pipeline and yields SSE-formatted strings.

    Args:
        post_id: stable id used for the on-disk artifact folder.
        reel_brief: short text the LLM turns into a script.
        audience: full AudienceProfile (for tone + creative_direction).
        public_base: '' to emit relative URLs (default), or an absolute base
            like 'http://127.0.0.1:8000' if you ever want absolute ones.
        render_mode: "preview" | "dry_run" | "ai_video" — see ReelRequest.
        duration_seconds: clamped to [4, 12] for cost predictability.

    Errors are emitted as `event: error` rather than raised so the SSE stream
    closes cleanly and the UI can show a friendly message.
    """
    # 1. Validate post_id early so a bad value surfaces as an SSE error, not a 500.
    try:
        pid = reel_storage.safe_post_id(post_id)
    except ValueError as e:
        yield _sse("error", {"message": str(e)})
        return

    # 2. Set up paths + cache key. Cache invalidates whenever the brief or the
    #    audience profile changes — same brief replays the on-disk artifacts.
    job = reel_storage.job_dir(pid)
    audience_json = audience.model_dump(mode="json")
    duration_seconds = max(4, min(duration_seconds, 12))
    cache_key = hashlib.sha256(
        json.dumps(
            {"audience": audience_json, "reel_brief": reel_brief},
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()
    manifest_path = job / "manifest.json"
    cache_valid = False
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        cache_valid = manifest.get("cache_key") == cache_key
    render_cache_valid = cache_valid

    try:
        # --- 3. Script (LLM) ---------------------------------------------
        script_path = job / "script.json"
        if cache_valid and script_path.exists():
            script = json.loads(script_path.read_text(encoding="utf-8"))
            yield _sse("script_ready", {"status": "cached"})
        else:
            yield _sse("script_ready", {"status": "generating"})
            script = generate_reel_script_json(
                audience_json=audience_json,
                reel_brief=reel_brief,
            )
            script_path.write_text(json.dumps(script, indent=2), encoding="utf-8")

        narration = str(script.get("narration", "")).strip()
        visual = str(script.get("visual_description", "")).strip()
        seedance_prompt = str(script.get("seedance_prompt", "")).strip()
        if not narration or not visual or not seedance_prompt:
            raise ValueError("Script JSON missing narration, visual_description, or seedance_prompt")

        yield _sse(
            "script_ready",
            {"narration": narration[:400], "seedance_prompt_preview": seedance_prompt[:300]},
        )

        # --- 4. Anchor image (DALL-E 3) ----------------------------------
        # Two URLs are kept on disk:
        #   image_url       : the original DALL-E URL Atlas can fetch (~2h TTL)
        #   image_display_url : a /uploads/ mirror the UI can show forever
        image_url_path = job / "image_url.txt"
        display_url_path = job / "image_display_url.txt"
        if cache_valid and image_url_path.exists():
            yield _sse("image_ready", {"status": "cached"})
            image_url = image_url_path.read_text(encoding="utf-8").strip()
            display_url = (
                display_url_path.read_text(encoding="utf-8").strip()
                if display_url_path.exists()
                else image_url
            )
        else:
            yield _sse("image_ready", {"status": "generating"})
            image_url = dalle3_vertical_png_url(visual)
            display_url = _persist_reel_image(image_url)
            image_url_path.write_text(image_url, encoding="utf-8")
            display_url_path.write_text(display_url, encoding="utf-8")
            manifest_path.write_text(
                json.dumps({"cache_key": cache_key, "render_mode": render_mode}, indent=2),
                encoding="utf-8",
            )
        yield _sse("image_ready", {"image_url": display_url})

        # --- 5a. dry_run: echo Atlas payloads, no money spent ------------
        if render_mode == "dry_run":
            i2v_payload = build_atlas_seedance_payload(
                image_url=image_url,
                prompt=seedance_prompt,
                duration_sec=duration_seconds,
            )
            t2v_payload = build_atlas_seedance_payload(
                prompt=seedance_prompt,
                duration_sec=duration_seconds,
            )
            yield _sse(
                "video_ready",
                {
                    "status": "dry_run",
                    "message": "Atlas request validated locally; no paid video job was submitted.",
                    "render_mode": render_mode,
                    "segment_seconds": duration_seconds,
                    "estimated_seedance_cost_usd": round(duration_seconds * 0.127, 3),
                    "estimated_t2v_fallback_cost_usd": round(duration_seconds * 0.127, 3),
                    "atlas_i2v_payload": i2v_payload,
                    "atlas_t2v_fallback_payload": t2v_payload,
                },
            )
            return

        # Both preview and ai_video paths emit the same final URL shape, so
        # build it once up front.
        base = public_base.rstrip("/")
        rel_preview = f"/api/reel/{pid}/preview"
        rel_dl = f"/api/reel/{pid}/download"

        # --- 5b. preview: free local ffmpeg zoom-pan ---------------------
        if render_mode == "preview":
            yield _sse("audio_ready", {"status": "skipped", "message": "Preview render is silent."})
            preview = reel_storage.preview_video_path(pid)
            final = reel_storage.final_video_path(pid)
            if render_cache_valid and preview.exists():
                yield _sse(
                    "video_ready",
                    {"status": "cached", "render_mode": render_mode, "segment_seconds": duration_seconds},
                )
            else:
                yield _sse(
                    "video_ready",
                    {
                        "status": "generating_preview",
                        "render_mode": render_mode,
                        "segment_seconds": duration_seconds,
                    },
                )
                create_ffmpeg_preview_video(
                    image_url=image_url,
                    duration_sec=duration_seconds,
                    out_mp4=preview,
                    local_image_path=_resolve_local_upload(display_url),
                )
            shutil.copyfile(preview, final)
            yield _sse(
                "video_ready",
                {
                    "status": "complete",
                    "render_mode": render_mode,
                    "video_url": f"{base}{rel_preview}" if base else rel_preview,
                    "download_url": f"{base}{rel_dl}" if base else rel_dl,
                },
            )
            return

        # --- 5c. ai_video: paid Atlas Cloud Seedance render --------------
        if render_mode != "ai_video":
            raise ValueError(f"Unknown render_mode: {render_mode}")

        # Seedance 2.0 generates audio in the same pass, so no separate TTS step.
        yield _sse("audio_ready", {"status": "native", "message": "Seedance will generate native audio."})
        ai_video = reel_storage.ai_video_path(pid)
        if render_cache_valid and ai_video.exists():
            yield _sse(
                "video_ready",
                {"status": "cached", "render_mode": render_mode, "segment_seconds": duration_seconds},
            )
        else:
            yield _sse(
                "video_ready",
                {
                    "status": "generating_ai_video",
                    "provider": "Atlas Cloud",
                    "model": "bytedance/seedance-2.0/image-to-video",
                    "render_mode": render_mode,
                    "segment_seconds": duration_seconds,
                    "estimated_seedance_cost_usd": round(duration_seconds * 0.127, 3),
                },
            )
            try:
                # Primary path: image-to-video (uses our DALL-E anchor frame).
                run_atlas_seedance_video(
                    image_url=image_url,
                    prompt=seedance_prompt,
                    duration_sec=duration_seconds,
                    out_mp4=ai_video,
                )
            except Exception as i2v_error:
                # Fallback: text-to-video using just the seedance_prompt.
                # Common reasons i2v fails: image moderation flag, expired URL,
                # transient Atlas error.
                yield _sse(
                    "video_ready",
                    {
                        "status": "fallback_text_to_video",
                        "message": f"Image-to-video failed; trying text-to-video fallback. {i2v_error!s}",
                        "render_mode": render_mode,
                    },
                )
                run_atlas_seedance_video(
                    prompt=seedance_prompt,
                    duration_sec=duration_seconds,
                    out_mp4=ai_video,
                )

        final = reel_storage.final_video_path(pid)
        shutil.copyfile(ai_video, final)
        yield _sse(
            "video_ready",
            {
                "status": "complete",
                "render_mode": render_mode,
                "video_url": f"{base}{rel_preview}" if base else rel_preview,
                "download_url": f"{base}{rel_dl}" if base else rel_dl,
            },
        )
    except Exception as e:
        yield _sse("error", {"message": str(e)})
