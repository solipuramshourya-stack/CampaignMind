"""
Lightweight brand/niche trend analysis.

Asks the configured LLM (Anthropic or OpenAI) for the topics, formats, hashtags,
and conversations that are commonly trending for the given brand and niche.
Output is intentionally conservative (training-data view) so the UI can present
it as "what people in this niche are talking about" rather than guaranteed
real-time signals.
"""

from __future__ import annotations

import json
import os
import re
from typing import Any

TREND_SYSTEM = """You are a social media strategist.
Given a brand name, niche, and platforms, return ONLY valid JSON with this shape:
{
  "trending_topics": [
    {"title": "<short trend name>", "why": "<1 sentence why it matters now for this niche>", "platforms": ["Instagram", "TikTok"]}
  ],
  "trending_formats": [
    {"name": "<short format name e.g. Get Ready With Me, B-roll voiceover>", "why": "<why audiences engage>"}
  ],
  "hashtag_clusters": [
    {"theme": "<short theme>", "tags": ["#tag1", "#tag2", "#tag3"]}
  ],
  "audience_conversations": [
    "<short bullet of a recurring conversation, opinion, or unmet need in this niche>"
  ]
}
Rules:
- 4-6 items per array.
- No real news headlines, no real influencer names, no fabricated statistics.
- Keep titles short (max 6 words).
- Use plain English. Do not include markdown.
- Stay specific to the brand niche. Do not introduce sustainability or social-impact themes
  unless the brand brief itself implies them."""


def _extract_json(text: str) -> dict[str, Any]:
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*```\s*$", "", text)
    return json.loads(text)


def generate_trend_report(
    *,
    brand_name: str,
    niche: str,
    platforms: list[str],
    competitors: list[str] | None = None,
) -> dict[str, Any]:
    user = json.dumps(
        {
            "brand_name": brand_name,
            "niche": niche,
            "platforms": platforms,
            "competitors": competitors or [],
        },
        indent=2,
    )

    if os.environ.get("ANTHROPIC_API_KEY"):
        from anthropic import Anthropic

        model = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-4-20250514")
        client = Anthropic()
        msg = client.messages.create(
            model=model,
            max_tokens=2048,
            system=TREND_SYSTEM,
            messages=[{"role": "user", "content": user}],
        )
        text = "".join(b.text for b in msg.content if getattr(b, "type", None) == "text")
        return _extract_json(text)

    if os.environ.get("OPENAI_API_KEY"):
        from openai import OpenAI

        client = OpenAI()
        chat = client.chat.completions.create(
            model=os.environ.get("OPENAI_JSON_MODEL", "gpt-4o-mini"),
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": TREND_SYSTEM},
                {"role": "user", "content": user},
            ],
        )
        text = chat.choices[0].message.content or "{}"
        return _extract_json(text)

    raise RuntimeError(
        "No LLM key for trend analysis. Set ANTHROPIC_API_KEY or OPENAI_API_KEY."
    )
