"""
On-disk layout for reel artifacts.

For each post_id we keep a single folder under backend/var/reels/<post_id>/
that holds the script, image URLs, the rendered preview, the paid AI video,
the final muxed mp4, and a small manifest used for cache invalidation.

Layout (all written by services/reel_pipeline.py):
  manifest.json            cache key {brief, audience} -> hash
  script.json              LLM-generated narration + visual + seedance prompts
  image_url.txt            original DALL-E URL (Atlas-fetchable, expires ~2h)
  image_display_url.txt    /uploads/reel_*.png (persistent, what the UI shows)
  preview.mp4              cheap ffmpeg zoom-pan preview
  ai_video.mp4             paid Atlas Seedance render
  final.mp4                whichever of the above was last requested
"""

from __future__ import annotations

import os
import re
from pathlib import Path

# Root for all reel artifacts. Override with REEL_STORAGE_DIR if you want it
# outside the repo (e.g. for a Docker volume).
_REELS_ROOT = Path(
    os.environ.get(
        "REEL_STORAGE_DIR",
        str(Path(__file__).resolve().parent.parent / "var" / "reels"),
    )
)


def safe_post_id(post_id: str) -> str:
    """
    Whitelist post_id to avoid path traversal. Anything that isn't a short
    alphanumeric+dash+underscore string is rejected.
    """
    cleaned = post_id.strip()
    if not re.match(r"^[a-zA-Z0-9_-]{1,128}$", cleaned):
        raise ValueError("Invalid post_id")
    return cleaned


def job_dir(post_id: str) -> Path:
    """Per-post folder, created on demand."""
    d = _REELS_ROOT / safe_post_id(post_id)
    d.mkdir(parents=True, exist_ok=True)
    return d


def final_video_path(post_id: str) -> Path:
    """The mp4 the GET endpoints serve. Always the most recent successful render."""
    return job_dir(post_id) / "final.mp4"


def preview_video_path(post_id: str) -> Path:
    """ffmpeg zoom-pan preview (silent, fast, free)."""
    return job_dir(post_id) / "preview.mp4"


def ai_video_path(post_id: str) -> Path:
    """Atlas Cloud Seedance render with native audio."""
    return job_dir(post_id) / "ai_video.mp4"
