"""
POST /api/scope — directional reach / engagement / growth forecast for the
generated calendar. Pure LLM call; not based on real platform data.
"""

from fastapi import APIRouter, HTTPException

from app.schemas import ScopeRequest, ScopeResponse
from app.services.scope import build_scope_user_payload, complete_scope_json

router = APIRouter(prefix="/api", tags=["scope"])


@router.post("/scope", response_model=ScopeResponse)
def post_scope(body: ScopeRequest) -> ScopeResponse:
    """Forecast campaign performance from the audience + calendar. 503/502 on errors."""
    try:
        user = build_scope_user_payload(
            audience_dict=body.audience_profile.model_dump(mode="json"),
            posts=[p.model_dump(mode="json") for p in body.posts],
            duration_weeks=body.duration_weeks,
            posts_per_week=body.posts_per_week,
            num_reels=body.num_reels,
        )
        raw = complete_scope_json(user)
        return ScopeResponse.model_validate(raw)
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(
            status_code=502,
            detail=f"CampaignScope forecast failed: {e!s}",
        ) from e
