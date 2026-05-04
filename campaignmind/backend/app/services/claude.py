"""
Shared LLM JSON helper plus the system prompts and payload builders for:

  - the AudienceIQ flow (POST /api/audience)
  - the ContentCalendar flow (POST /api/calendar)

`complete_json()` is the one call site that decides which provider to use
(Claude when ANTHROPIC_API_KEY is set, otherwise OpenAI gpt-4o-mini), and
returns parsed JSON. The other services in this folder reuse this helper.
"""

from __future__ import annotations

import json
import os
import re
import uuid
from typing import Any

from app.schemas import AudienceRequest

# Default Anthropic model. Override with ANTHROPIC_MODEL in .env if needed.
MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-4-20250514")


def _extract_json_block(text: str) -> dict[str, Any]:
    """Strip ```json fences (some models wrap JSON in markdown) then parse."""
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```\s*$", "", text)
    return json.loads(text)


def complete_json(system: str, user: str, max_tokens: int = 8192) -> dict[str, Any]:
    """
    Send a (system, user) pair to the configured LLM and return parsed JSON.

    Anthropic Claude is preferred because it follows complex JSON schemas more
    reliably. OpenAI gpt-4o-mini with `response_format=json_object` is used as
    a fallback so the app still works with only an OPENAI_API_KEY set.

    Raises RuntimeError when neither key is configured (mapped to a 503 by the
    routers).
    """
    if os.environ.get("ANTHROPIC_API_KEY"):
        from anthropic import Anthropic

        client = Anthropic()
        msg = client.messages.create(
            model=MODEL,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        # Concatenate all text blocks (Claude can return multiple in one message).
        text = ""
        for block in msg.content:
            if block.type == "text":
                text += block.text
        return _extract_json_block(text)

    if os.environ.get("OPENAI_API_KEY"):
        from openai import OpenAI

        oai = OpenAI()
        chat = oai.chat.completions.create(
            model=os.environ.get("OPENAI_JSON_MODEL", "gpt-4o-mini"),
            max_tokens=min(max_tokens, 16384),
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        )
        text = chat.choices[0].message.content or "{}"
        return _extract_json_block(text)

    raise RuntimeError(
        "Set ANTHROPIC_API_KEY or OPENAI_API_KEY for AudienceIQ / ContentCalendar JSON generation."
    )


AUDIENCE_SYSTEM = """You are an expert social media strategist. Respond with ONLY valid JSON (no markdown outside the JSON) matching this shape:
{
  "primary_audience": {
    "age": "string",
    "gender": "string",
    "interests": ["string", ...],
    "pain_points": ["string", ...]
  },
  "secondary_audience": { "description": "string", "notes": "string" },
  "recommended_platforms": [
    { "platform": "Instagram|TikTok|YouTube Shorts|LinkedIn|...", "rationale": "string", "fit_score": 1-100 }
  ],
  "content_format_mix": { "reels": "%", "carousels": "%", "stories": "%" } or similar keys summing to ~100,
  "tone_guide": "3-4 sentences describing brand voice for creators",
  "tone_rationale": "1-2 sentences explaining why this tone fits the audience, goal, and niche",
  "posting_frequency": "e.g. 5 posts/week with rationale",
  "posting_frequency_rationale": "1-2 sentences explaining why this cadence is realistic and strategically appropriate",
  "competitor_gaps": ["2-3 bullet opportunities the brand could own", ...],
  "creative_direction": {
    "visual_style": "1-2 sentences describing the photographic/video aesthetic that fits THIS brand and niche.",
    "typical_subjects": ["3-6 short items: what the camera typically frames for this niche. Be concrete to the niche."],
    "typical_settings": ["3-6 short items: locations or backdrops common in this niche."],
    "prop_palette": ["3-6 short items: props, textures, or materials that read as on-brand."],
    "art_direction_notes": "2-3 sentences of niche-specific guidance for image and video prompts: what to emphasize, what to avoid, what an on-brand frame looks like."
  }
}

Grounding rules:
- Use only the user's brand, niche, goal, tone preference, competitors, and content samples.
- Do not invent a sustainability, eco-friendly, ethical, wellness, luxury, or social-impact angle
  unless the user explicitly mentions it.
- If the brief is sparse, ask the strategy to stay broadly useful rather than adding unsupported brand values.

Creative direction rules — VERY IMPORTANT:
- creative_direction must be specifically inferred from the brand's niche and audience.
  For a fashion brand it should look fashion-y. For a beauty brand it should look beauty-y.
  For an electronics brand it should look tech-y. Never default to fashion examples.
- Be concrete: name actual props, surfaces, locations, and types of subjects. Avoid generic words
  like "products" or "items" — say what the product is and where it lives in real life.
- This creative_direction will be the SOLE source of niche-aware art direction for downstream
  image and video generation. Treat it as a brief you are handing to a photographer.

Use realistic, niche-specific detail. recommended_platforms must prioritize the user's selected platforms when sensible."""


def build_audience_user_payload(req: AudienceRequest) -> str:
    """Render the brief as a plain-text user message for the audience LLM call."""
    parts = [
        f"Brand name: {req.brand_name}",
        f"Niche: {req.niche}",
        f"Target platforms (user selected): {', '.join(req.platforms)}",
        f"Campaign goal: {req.goal}",
        f"Tone preference: {req.tone}",
    ]
    if req.competitors:
        parts.append(f"Competitors or reference handles: {', '.join(req.competitors)}")
    if req.content_samples:
        parts.append(f"Existing content / samples notes:\n{req.content_samples}")
    parts.append(
        "Do not add sustainability/eco/ethical positioning unless those words or ideas are "
        "explicitly present in the brand brief, niche, competitors, or content samples."
    )
    parts.append("Generate the JSON object now.")
    return "\n".join(parts)


def normalize_audience_raw(raw: dict[str, Any]) -> dict[str, Any]:
    """
    Massage the raw audience JSON into a shape the AudienceProfile model can
    accept without crashing. LLMs sometimes return strings where dicts are
    expected, omit rationale fields, etc. — this is the cheap clean-up layer
    before Pydantic validation.
    """
    # recommended_platforms: accept either ["Instagram", ...] or
    # [{"platform": ..., "rationale": ..., "fit_score": ...}, ...].
    rp = raw.get("recommended_platforms") or []
    fixed: list[dict[str, Any]] = []
    for x in rp:
        if isinstance(x, str):
            fixed.append({"platform": x, "rationale": "", "fit_score": None})
        elif isinstance(x, dict):
            fixed.append(
                {
                    "platform": str(x.get("platform", x.get("name", "Unknown"))),
                    "rationale": str(x.get("rationale", x.get("reason", ""))),
                    "fit_score": x.get("fit_score"),
                }
            )
    raw["recommended_platforms"] = fixed

    # Backfill rationale text so the UI always has *something* to show.
    if not raw.get("tone_rationale"):
        tone = str(raw.get("tone_guide") or "").strip()
        raw["tone_rationale"] = (
            f"This tone was selected to match the audience's needs and campaign goal. {tone}"
            if tone
            else "This tone was selected to match the audience's needs, niche, and campaign goal."
        )
    if not raw.get("posting_frequency_rationale"):
        freq = str(raw.get("posting_frequency") or "").strip()
        raw["posting_frequency_rationale"] = (
            f"This cadence balances consistency with production capacity. Recommended cadence: {freq}"
            if freq
            else "This cadence balances consistency with production capacity for a short campaign."
        )

    # creative_direction is critical for downstream art direction. Coerce
    # missing or wrong-typed fields into safe defaults; a separate router
    # check decides whether to regenerate it via the dedicated service.
    cd = raw.get("creative_direction")
    if not isinstance(cd, dict):
        raw["creative_direction"] = {}
    else:
        for key in ("typical_subjects", "typical_settings", "prop_palette"):
            if not isinstance(cd.get(key), list):
                cd[key] = []
        for key in ("visual_style", "art_direction_notes"):
            if not isinstance(cd.get(key), str):
                cd[key] = ""
    return raw


CALENDAR_SYSTEM = """You are an expert social media content strategist. Respond with ONLY valid JSON (no markdown outside the JSON):
{
  "posts": [
    {
      "id": "unique string id",
      "week": 1,
      "day": "Monday|Tuesday|...",
      "platform": "string",
      "post_type": "reel|carousel|story",
      "topic": "string",
      "caption_angle": "hook and key message",
      "hashtags": ["15-20 relevant tags"],
      "optimal_time": "e.g. Tue 6:30pm EST",
      "reel_brief": "For reel posts: 2-3 sentences — visual style, scenes, voiceover tone. For non-reels: null"
    }
  ]
}

POST TYPE RULES — match the topic to the right format:

- "reel" = motion-driven hook, transformation, demo, BTS, day-in-the-life, trending audio sync.
  Best for: product in motion, before/after, lifestyle scenarios, hook-driven storytelling, ASMR, outfit transitions.
  NOT for: static comparisons, written tutorials, photo galleries.

- "carousel" = a *sequence* of related images that the user swipes through.
  Best for: step-by-step tutorials, multi-look styling guides, product variations, comparison posts,
  numbered tips ("3 ways to style…"), look books, "swipe for more" reveals.
  Anything that says "ways to", "how to style", "tips", "guide", "swipe", "1/3, 2/3, 3/3" is a carousel.
  NOT for: a single hero shot.

- "story" = ONE ephemeral moment, casual and immediate.
  Best for: behind-the-scenes peeks, polls, countdowns, single quote cards, restock alerts,
  "this just dropped", question stickers, takeover intros.
  Stories show ONE image only. So the topic must work as a single, instantly readable visual.
  Tutorials, listicles, and styling guides are NOT stories.

Process:
- For each topic you generate, ask "what does the audience need to *see*?". Then pick the format
  whose mechanics actually deliver that. Do not pick "story" for content that needs multiple slides
  or motion. Do not pick "reel" for content that is fundamentally a list or comparison.

Other rules:
- Cover exactly total_posts entries (given below), spread across duration_weeks weeks.
- Exactly num_reels posts must have post_type "reel" and a non-empty reel_brief; distribute across weeks.
- Remaining posts: mix carousel and story using the rules above. Default to carousel for tutorials,
  guides, lookbooks, lists, comparisons. Default to story only for single-moment content.
- Align topics and tone with the audience profile and platform mix.
- Do not introduce sustainability, eco-friendly, ethical, wellness, luxury, or social-impact themes
  unless they are explicitly present in the audience profile or brand brief.
- hashtags: 15-20 items where applicable (fewer for story if needed).
- The reel_brief must directly describe the SAME topic as the post — do not drift into adjacent
  ideas like manufacturing, factory tours, brand history, or sustainability if the topic is about
  styling, demo, or lifestyle."""


def build_calendar_user_payload(
    audience_dict: dict[str, Any],
    duration_weeks: int,
    posts_per_week: int,
    num_reels: int,
) -> str:
    """Compact JSON payload for the calendar LLM call."""
    total_posts = duration_weeks * posts_per_week
    return json.dumps(
        {
            "audience_profile": audience_dict,
            "duration_weeks": duration_weeks,
            "posts_per_week": posts_per_week,
            "total_posts": total_posts,
            "num_reels": num_reels,
            "instruction": f"Generate exactly {total_posts} posts. Exactly {num_reels} must be reels with reel_brief filled.",
        },
        indent=2,
    )


def ensure_post_ids(posts: list[dict[str, Any]]) -> None:
    """
    Make sure every post has a unique non-empty id (the React grid keys on it
    and the reel pipeline writes artifacts under var/reels/<id>/).
    """
    seen: set[str] = set()
    for p in posts:
        pid = p.get("id")
        if not pid or pid in seen:
            p["id"] = str(uuid.uuid4())
        seen.add(str(p["id"]))


def normalize_calendar_posts(raw_posts: list[dict[str, Any]]) -> None:
    """
    Two cleanups:
      1. Empty-string reel_brief -> None so the UI doesn't render a blank box.
      2. Clear reel_brief on any non-reel post (the model occasionally bleeds it
         into stories or carousels even though the schema says reel-only).
    """
    for p in raw_posts:
        rb = p.get("reel_brief")
        if rb is not None and isinstance(rb, str) and rb.strip() == "":
            p["reel_brief"] = None
        if p.get("post_type") and str(p["post_type"]).lower() != "reel":
            p["reel_brief"] = None
