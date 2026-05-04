"""
POST /api/calendar — turn an audience profile + cadence params into a list of posts.

Each post is typed as reel | carousel | story by the LLM, following the
post-type rules embedded in CALENDAR_SYSTEM (see services/claude.py). The
backend then patches up missing IDs and clears reel_brief on non-reel posts.
"""

from fastapi import APIRouter, HTTPException

from app.schemas import CalendarPost, CalendarRequest, CalendarResponse
from app.services.claude import (
    CALENDAR_SYSTEM,
    build_calendar_user_payload,
    complete_json,
    ensure_post_ids,
    normalize_calendar_posts,
)

router = APIRouter(prefix="/api", tags=["calendar"])


@router.post("/calendar", response_model=CalendarResponse)
def post_calendar(body: CalendarRequest) -> CalendarResponse:
    """Generate a calendar of posts. Errors map 503 (no LLM key) / 502 (anything else)."""
    try:
        audience_dict = body.audience_profile.model_dump(mode="json")
        user = build_calendar_user_payload(
            audience_dict,
            body.duration_weeks,
            body.posts_per_week,
            body.num_reels,
        )
        raw = complete_json(CALENDAR_SYSTEM, user)
        if not isinstance(raw, dict) or "posts" not in raw:
            raise ValueError("Expected JSON object with posts array")
        posts_raw = raw["posts"]
        if not isinstance(posts_raw, list):
            raise ValueError("posts must be an array")
        ensure_post_ids(posts_raw)
        normalize_calendar_posts(posts_raw)
        posts = [CalendarPost.model_validate(p) for p in posts_raw]
        return CalendarResponse(posts=posts)
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(
            status_code=502,
            detail=f"Calendar generation failed: {e!s}",
        ) from e
