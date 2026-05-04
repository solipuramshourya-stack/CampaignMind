"""
Generate niche-specific creative direction for the brand.

This is a dedicated, always-made call so we never rely on the (less reliable)
larger audience-profile JSON to include it. Output is plugged into
AudienceProfile.creative_direction and read by every downstream prompt
(slide planner, image prompts, reel script).
"""

from __future__ import annotations

import json
import os
import re
from typing import Any

from app.schemas import AudienceRequest

CREATIVE_DIRECTION_SYSTEM = """You are a senior brand creative director.
Read the brand brief carefully — brand, niche, goal, tone, competitors, content samples —
and produce ONLY valid JSON in this exact shape (no markdown):

{
  "visual_style": "1-2 sentences describing the photographic/video aesthetic for THIS brand and niche.",
  "typical_subjects": ["3-6 short concrete items naming exactly what the camera frames in this niche. Use the niche's real vocabulary."],
  "typical_settings": ["3-6 short concrete locations or backdrops common in this niche."],
  "prop_palette": ["3-6 short concrete props, surfaces, or materials that read as on-brand."],
  "art_direction_notes": "2-3 sentences guiding an image/video prompt for this brand: what to emphasize, what to avoid."
}

Hard rules:
- The output MUST be specific to the niche. Never default to fashion / cafe / street imagery
  if the brand isn't fashion or food.
- Be concrete. Name actual props, surfaces, locations, and types of subjects. Do not say
  generic things like "products" or "items".
- Stay grounded in what real brands in this niche actually shoot. Think how a creative agency
  would brief a photographer for this exact brand.
- Do not introduce sustainability, eco-friendly, ethical, wellness, luxury, or social-impact
  cues unless those ideas already appear in the brief or competitors imply them.
- Do not invent product features that the brief does not state.
- Plain English. No markdown. JSON only."""


def _extract_json(text: str) -> dict[str, Any]:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```\s*$", "", text)
    return json.loads(text)


def _fallback() -> dict[str, Any]:
    return {
        "visual_style": "",
        "typical_subjects": [],
        "typical_settings": [],
        "prop_palette": [],
        "art_direction_notes": "",
    }


def generate_creative_direction(req: AudienceRequest) -> dict[str, Any]:
    user = json.dumps(
        {
            "brand_name": req.brand_name,
            "niche": req.niche,
            "platforms": req.platforms,
            "goal": req.goal,
            "tone": req.tone,
            "competitors": req.competitors,
            "content_samples": req.content_samples or "",
        },
        indent=2,
    )

    raw: dict[str, Any] | None = None

    if os.environ.get("ANTHROPIC_API_KEY"):
        try:
            from anthropic import Anthropic

            model = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-4-20250514")
            client = Anthropic()
            msg = client.messages.create(
                model=model,
                max_tokens=2048,
                system=CREATIVE_DIRECTION_SYSTEM,
                messages=[{"role": "user", "content": user}],
            )
            text = "".join(b.text for b in msg.content if getattr(b, "type", None) == "text")
            raw = _extract_json(text)
        except Exception:
            raw = None

    if raw is None and os.environ.get("OPENAI_API_KEY"):
        try:
            from openai import OpenAI

            client = OpenAI()
            chat = client.chat.completions.create(
                model=os.environ.get("OPENAI_JSON_MODEL", "gpt-4o-mini"),
                response_format={"type": "json_object"},
                messages=[
                    {"role": "system", "content": CREATIVE_DIRECTION_SYSTEM},
                    {"role": "user", "content": user},
                ],
            )
            text = chat.choices[0].message.content or "{}"
            raw = _extract_json(text)
        except Exception:
            raw = None

    if not isinstance(raw, dict):
        return _fallback()

    out = _fallback()
    if isinstance(raw.get("visual_style"), str):
        out["visual_style"] = raw["visual_style"].strip()
    for key in ("typical_subjects", "typical_settings", "prop_palette"):
        v = raw.get(key)
        if isinstance(v, list):
            out[key] = [str(x).strip() for x in v if str(x).strip()][:6]
    if isinstance(raw.get("art_direction_notes"), str):
        out["art_direction_notes"] = raw["art_direction_notes"].strip()
    return out
