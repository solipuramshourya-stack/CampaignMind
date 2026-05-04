"""
CampaignScope — directional forecast (reach, engagement, follower growth) for
the generated content calendar.

Pure LLM call routed through `complete_json` (Claude when available, OpenAI
otherwise). Output is ALWAYS labeled as directional in the prompt; this is not
a real platform-data prediction.
"""

from __future__ import annotations

import json
from typing import Any

from app.services.claude import complete_json

SCOPE_SYSTEM = """You are CampaignScope, a social media campaign forecasting analyst.
Respond with ONLY valid JSON (no markdown outside the JSON) matching this shape:
{
  "campaign_score": 1-100,
  "estimated_reach": "range string, e.g. 8k-14k impressions",
  "estimated_engagement_rate": "range string, e.g. 3.5%-5.0%",
  "estimated_follower_growth": "range string, e.g. +120-240 followers",
  "best_post_types": ["2-4 post types or themes likely to perform best"],
  "platform_forecasts": [
    {
      "platform": "Instagram|TikTok|LinkedIn|...",
      "estimated_reach": "range string",
      "engagement_rate": "range string",
      "follower_growth": "range string",
      "rationale": "why this platform is forecast this way"
    }
  ],
  "post_forecasts": [
    {
      "post_id": "matching calendar post id",
      "topic": "matching calendar topic",
      "expected_performance": "High|Medium|Low with a brief range or qualitative estimate",
      "reason": "specific reason this post should perform this way",
      "optimization_tip": "specific edit to improve hook, timing, format, or CTA"
    }
  ],
  "assumptions": ["3-5 concrete assumptions used for the forecast"],
  "recommended_next_steps": ["3-5 concrete actions the team should take before publishing"],
  "top_opportunities": ["3 concise opportunities"],
  "risks": ["2-3 concise risks or assumptions"],
  "rationale": "3-5 sentences explaining the forecast logic, based only on the supplied audience and calendar"
}
Rules:
- Make the forecast specific to the provided posts, platforms, cadence, audience interests, pain points, and campaign goal.
- Include one post_forecasts entry for every supplied calendar post when possible.
- Use concrete ranges and explain why each metric is plausible.
- Do not introduce sustainability, eco-friendly, ethical, wellness, luxury, or social-impact themes unless they are explicitly present in the supplied audience profile or calendar.
- Be transparent that this is a directional forecast, not a guaranteed performance prediction."""


def build_scope_user_payload(
    *,
    audience_dict: dict[str, Any],
    posts: list[dict[str, Any]],
    duration_weeks: int,
    posts_per_week: int,
    num_reels: int,
) -> str:
    """Pack the forecast inputs into the JSON user message for the LLM call."""
    return json.dumps(
        {
            "audience_profile": audience_dict,
            "calendar_posts": posts,
            "duration_weeks": duration_weeks,
            "posts_per_week": posts_per_week,
            "total_posts": duration_weeks * posts_per_week,
            "num_reels": num_reels,
            "instruction": (
                "Estimate campaign reach, engagement, and follower growth using the "
                "audience profile, platform mix, content types, cadence, and reel count. "
                "Be specific: call out post-level performance drivers, assumptions, risks, "
                "and concrete next steps. Do not add unsupported sustainability or social-impact angles."
            ),
        },
        indent=2,
    )


def normalize_scope_raw(raw: dict[str, Any]) -> dict[str, Any]:
    """
    Coerce missing or wrong-typed fields in the LLM response into safe defaults
    so the ScopeResponse Pydantic model always validates.
    """
    raw["campaign_score"] = int(raw.get("campaign_score") or 70)
    raw["estimated_reach"] = str(raw.get("estimated_reach") or "Directional estimate unavailable")
    raw["estimated_engagement_rate"] = str(
        raw.get("estimated_engagement_rate") or "Directional estimate unavailable"
    )
    raw["estimated_follower_growth"] = str(
        raw.get("estimated_follower_growth") or "Directional estimate unavailable"
    )
    for key in ("best_post_types", "top_opportunities", "risks", "assumptions", "recommended_next_steps"):
        value = raw.get(key)
        if not isinstance(value, list):
            raw[key] = []
        else:
            raw[key] = [str(item) for item in value]
    forecasts = raw.get("platform_forecasts")
    raw["platform_forecasts"] = forecasts if isinstance(forecasts, list) else []
    post_forecasts = raw.get("post_forecasts")
    raw["post_forecasts"] = post_forecasts if isinstance(post_forecasts, list) else []
    raw["rationale"] = str(raw.get("rationale") or "")
    return raw


def complete_scope_json(user_payload: str) -> dict[str, Any]:
    """One-shot LLM call + normalization for the forecast endpoint."""
    raw = complete_json(SCOPE_SYSTEM, user_payload, max_tokens=4096)
    if not isinstance(raw, dict):
        raise ValueError("Model returned non-object JSON")
    return normalize_scope_raw(raw)
