"""
ReelForge HTTP layer — three endpoints:

  POST /api/reel                    Server-Sent Events stream of the pipeline
  GET  /api/reel/{id}/preview       inline mp4 (browser <video src>)
  GET  /api/reel/{id}/download      attachment download

The actual orchestration lives in services/reel_pipeline.py. This module is
just the HTTP plumbing + URL helpers.
"""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, StreamingResponse

from app.schemas import ReelRequest
from app.services import reel_storage
from app.services.reel_pipeline import run_reel_pipeline

router = APIRouter(prefix="/api", tags=["reel"])


def _public_base() -> str:
    """
    Optional absolute base URL for SSE-emitted video links. When empty (the
    default in dev) the pipeline emits relative URLs that the Vite proxy
    forwards to this backend.
    """
    return os.environ.get("PUBLIC_API_BASE", "").rstrip("/")


@router.post("/reel")
def post_reel(body: ReelRequest):
    """
    Stream the reel pipeline as Server-Sent Events. The frontend's
    `streamReel()` parser maps these onto the visual progress bar.

    Events emitted: script_ready, image_ready, audio_ready, video_ready
    (with status=generating_*, cached, complete, dry_run, fallback_text_to_video),
    plus error.

    Note the `X-Accel-Buffering: no` header — without it some reverse proxies
    buffer the entire response and the UI sees no progress.
    """

    def gen():
        for chunk in run_reel_pipeline(
            post_id=body.post_id,
            reel_brief=body.reel_brief,
            audience=body.audience_profile,
            public_base=_public_base(),
            render_mode=body.render_mode,
            duration_seconds=body.duration_seconds,
        ):
            yield chunk

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


def _final_path(post_id: str) -> Path:
    """Validate the post_id and return the on-disk final.mp4 path, or raise 404."""
    try:
        reel_storage.safe_post_id(post_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    p = reel_storage.final_video_path(post_id)
    if not p.exists():
        raise HTTPException(status_code=404, detail="Reel not found. Generate it first.")
    return p


@router.get("/reel/{post_id}/preview")
def preview_reel(post_id: str):
    """Stream the finished mp4 inline so a browser <video> element can play it."""
    path = _final_path(post_id)
    return FileResponse(
        path,
        media_type="video/mp4",
        filename="campaignmind_reel.mp4",
        content_disposition_type="inline",
    )


@router.get("/reel/{post_id}/download")
def download_reel(post_id: str):
    """Same mp4, served with an attachment disposition so browsers download it."""
    path = _final_path(post_id)
    return FileResponse(
        path,
        media_type="application/octet-stream",
        filename="campaignmind_reel.mp4",
        content_disposition_type="attachment",
    )
