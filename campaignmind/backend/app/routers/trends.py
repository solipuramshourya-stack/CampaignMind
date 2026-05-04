"""
GET-style trend report for a brand/niche.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.trends import generate_trend_report

router = APIRouter(prefix="/api", tags=["trends"])


class TrendRequest(BaseModel):
    brand_name: str = Field(..., min_length=1)
    niche: str = Field(..., min_length=1)
    platforms: list[str] = Field(default_factory=list)
    competitors: list[str] = Field(default_factory=list)


@router.post("/trends")
def post_trends(body: TrendRequest) -> dict[str, object]:
    try:
        report = generate_trend_report(
            brand_name=body.brand_name,
            niche=body.niche,
            platforms=body.platforms,
            competitors=body.competitors,
        )
        return report
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(
            status_code=502,
            detail=f"Trend analysis failed: {e!s}",
        ) from e
