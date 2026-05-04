"""
For a carousel post, ask the LLM for distinct per-slide art direction so the
sequence reads as a deliberate series rather than near-duplicates.

This module is niche-agnostic. All niche-specific knowledge (what's in shot,
what props belong, what setting the brand lives in) flows in via the
AudienceProfile.creative_direction object, which is itself produced from the
brand brief in the audience step. There are no fashion/beauty/tech examples
hardcoded here.

The planner decides two things from the topic:

1.  slide_strategy:
      "same_hero_product" — every slide features the exact same hero product
        in different ways.
      "varied_subjects"   — each slide features a *different* example/subject
        (lists, rankings, comparisons, trend round-ups).

2.  slide count: derived from the topic when it implies a number ("Top 5..."
    => 5). Otherwise pick a reasonable 3-5.
"""

from __future__ import annotations

import json
import os
import re
from typing import Any

from app.schemas import AudienceProfile, CalendarPost

SLIDE_PLANNER_SYSTEM = """You are art-directing a multi-slide social media carousel.
The brand niche is supplied by the user along with creative_direction (an art-direction brief
that already describes the brand's visual style, typical subjects, settings, and props).
Read creative_direction carefully and follow it. Do not impose a different aesthetic.

Return ONLY valid JSON in this shape:
{
  "slide_strategy": "same_hero_product" | "varied_subjects",
  "slides": [
    {
      "focus": "<2-5 word slide label>",
      "scene": "<setting / location / time of day / lighting in 1 sentence, drawn from creative_direction.typical_settings when appropriate>",
      "subject_styling": "<what the camera sees in 1-2 sentences. Describe the subject in concrete detail using vocabulary from creative_direction.typical_subjects and prop_palette. If the strategy is 'varied_subjects', describe a DIFFERENT product or example for THIS slide (different shade, formula, flavor, model, color, silhouette, etc.) than the other slides>",
      "moment": "<what is happening in this beat in 1 sentence>"
    }
  ]
}

Decide slide_strategy by reading the topic and caption_angle:
- "same_hero_product" — the post is about ONE specific product shown different ways.
  Action: every slide MUST keep the hero product visually identical; vary scene, application,
  pose, mood, supporting context.
- "varied_subjects" — the post is a list, ranking, comparison, trend round-up, or "X to know".
  Action: each slide MUST feature a DIFFERENT example, product, or look. Items are visibly
  distinct on every slide. Do NOT keep the same product on every slide.

Decide slide count from the topic:
- If the topic explicitly states a number ("Top 5", "3 ways", "10 brands"), use that exact number.
- Otherwise return 3 to 5 slides — whatever is most natural for the topic.

Hard rules either way:
- Every slide is visually distinct (subject, location, pose, framing, time of day, mood).
- Settings should feel like different real places, not the same studio with a swapped backdrop.
- Stay within the brand's creative_direction. Do not invent unrelated aesthetics.
- Plain English. No markdown. No commentary. JSON only.
- Do not introduce sustainability, eco-friendly, ethical, wellness, luxury, or social-impact themes
  unless those ideas already appear in the post, audience profile, or creative_direction."""


def _extract_json(text: str) -> dict[str, Any]:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```\s*$", "", text)
    return json.loads(text)


def _infer_count_from_topic(topic: str) -> int | None:
    """If the topic literally says 'Top 5' or '3 ways…', honor that number."""
    m = re.search(r"\b(?:top\s+)?(\d{1,2})\b", topic.lower())
    if not m:
        return None
    n = int(m.group(1))
    return n if 2 <= n <= 10 else None


def plan_carousel_slides(
    *,
    post: CalendarPost,
    audience: AudienceProfile,
    suggested_slide_count: int = 3,
) -> dict[str, Any]:
    """
    Returns:
      {
        "slide_strategy": "same_hero_product" | "varied_subjects",
        "slides": [<slide dict>, ...],
      }
    Slide count is decided by the planner based on the topic; the suggestion is just a hint.
    """
    inferred = _infer_count_from_topic(post.topic) or _infer_count_from_topic(
        post.caption_angle or ""
    )
    target = inferred if inferred is not None else max(3, min(suggested_slide_count, 5))

    user = json.dumps(
        {
            "suggested_slide_count": target,
            "post": {
                "topic": post.topic,
                "caption_angle": post.caption_angle,
                "platform": post.platform,
                "post_type": post.post_type,
            },
            "audience": {
                "primary_audience": audience.primary_audience.model_dump(),
                "tone_guide": audience.tone_guide,
            },
            "creative_direction": audience.creative_direction.model_dump(),
        },
        indent=2,
    )

    raw: dict[str, Any] | None = None
    if os.environ.get("ANTHROPIC_API_KEY"):
        from anthropic import Anthropic

        model = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-4-20250514")
        client = Anthropic()
        msg = client.messages.create(
            model=model,
            max_tokens=2048,
            system=SLIDE_PLANNER_SYSTEM,
            messages=[{"role": "user", "content": user}],
        )
        text = "".join(b.text for b in msg.content if getattr(b, "type", None) == "text")
        raw = _extract_json(text)
    elif os.environ.get("OPENAI_API_KEY"):
        from openai import OpenAI

        client = OpenAI()
        chat = client.chat.completions.create(
            model=os.environ.get("OPENAI_JSON_MODEL", "gpt-4o-mini"),
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": SLIDE_PLANNER_SYSTEM},
                {"role": "user", "content": user},
            ],
        )
        text = chat.choices[0].message.content or "{}"
        raw = _extract_json(text)

    if not raw:
        return {"slide_strategy": "same_hero_product", "slides": []}

    strategy = str(raw.get("slide_strategy") or "same_hero_product").strip()
    if strategy not in {"same_hero_product", "varied_subjects"}:
        strategy = "same_hero_product"

    slides_raw = raw.get("slides") or []
    slides: list[dict[str, str]] = []
    for s in slides_raw:
        if not isinstance(s, dict):
            continue
        slides.append(
            {
                "focus": str(s.get("focus", "")).strip(),
                "scene": str(s.get("scene", "")).strip(),
                "subject_styling": str(s.get("subject_styling", "")).strip(),
                "moment": str(s.get("moment", "")).strip(),
            }
        )

    return {"slide_strategy": strategy, "slides": slides[:10]}
