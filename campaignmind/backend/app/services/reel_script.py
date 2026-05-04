"""
Reel script generator.

Given the audience profile (with creative_direction) and the per-post reel
brief, this returns a single JSON object the rest of the pipeline depends on:

  {
    "narration":          short English voiceover line for the reel
    "visual_description": prompt for the DALL-E 3 anchor frame
    "seedance_prompt":    prompt for the Atlas Cloud Seedance video model
  }

Uses Claude when ANTHROPIC_API_KEY is set (better at following the JSON
contract), otherwise OpenAI gpt-4o-mini.
"""

from __future__ import annotations

import json
import os
import re
from typing import Any

SCRIPT_SYSTEM = """You write short-form vertical (9:16) ad scripts for social media.
Return ONLY valid JSON (no markdown) with exactly these keys:
{
  "narration": "Full voiceover text in ENGLISH. About 20-45 words total, speakable in ~12-22 seconds. Punchy, clear, no stage directions, no foreign language phrases.",
  "visual_description": "One detailed prompt for a single 9:16 STILL PHOTO (anchor frame) for an image generator API. Photorealistic commercial / editorial advertising — describe setting, lighting, hero subject, product, and mood the way a creative director would. IMPORTANT: keep this safe for automated image APIs — avoid graphic medical or intimate body detail, no minors, no sexual content, no violence or injury. For beauty/cosmetics, describe the scene (vanity, hands holding product, bathroom shelf, soft daylight) rather than clinical skin or makeup-application close-ups. Single clear subject. No text in image. No logos.",
  "seedance_prompt": "Scene and motion for image-to-video. MUST begin with: 'Live-action photoreal cinematic footage shot on a real camera. Not animation, not cartoon, not 3D render, not stylized illustration. Real human skin, real fabric textures, real-world lighting and physics.' Then specify camera movement, lighting, subject action, and mood. Include the phrase 'English-language voiceover only, spoken in clear American English, no foreign language audio'. End with: Vertical 9:16. English audio only. No text overlays. No logos. Sync pacing to the voiceover."
}

TOPIC ADHERENCE — most important rule:
- The narration, visuals, and motion MUST be about the EXACT topic and caption_angle in the reel brief.
- If the brief is about styling, the video shows styling. If it is about a product demo, it shows the demo.
- DO NOT drift to adjacent ideas like manufacturing, factory floors, supply chain, brand history,
  sustainability, materials sourcing, or "how it's made" content unless the brief literally asks for that.
- DO NOT invent a backstory or origin sequence. Stay in the moment described by the brief.

Audio rules:
- The voiceover and any spoken/sung audio MUST be in English. Do not request other languages, accents,
  or non-English chants/lyrics.

Brand-safety rules:
- Match the brand tone and the reel brief.
- Do not introduce sustainability, eco-friendly, ethical, wellness, luxury, or social-impact themes
  unless those ideas appear in the supplied audience profile or reel brief."""


def _extract_json(text: str) -> dict[str, Any]:
    """Same markdown-fence-tolerant JSON parser used by other services here."""
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```\s*$", "", text)
    return json.loads(text)


def generate_reel_script_json(*, audience_json: dict[str, Any], reel_brief: str) -> dict[str, Any]:
    """
    Run the script LLM call and return the parsed {narration, visual_description,
    seedance_prompt} object. Raises RuntimeError if no LLM key is configured.
    """
    creative_direction = audience_json.get("creative_direction") or {}
    user = json.dumps(
        {
            "audience_profile": audience_json,
            "creative_direction": creative_direction,
            "reel_brief": reel_brief,
            "instruction": (
                "Use creative_direction (visual_style, typical_subjects, typical_settings, "
                "prop_palette, art_direction_notes) as the source of niche-appropriate visuals. "
                "The visual_description and seedance_prompt MUST be specifically grounded in this "
                "creative_direction — do not default to fashion, cafe, or street imagery if the "
                "brand's niche is something else."
            ),
        },
        indent=2,
    )
    if os.environ.get("ANTHROPIC_API_KEY"):
        from anthropic import Anthropic

        model = os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-4-20250514")
        client = Anthropic()
        msg = client.messages.create(
            model=model,
            max_tokens=4096,
            system=SCRIPT_SYSTEM,
            messages=[{"role": "user", "content": user}],
        )
        text = "".join(b.text for b in msg.content if getattr(b, "type", None) == "text")
        return _extract_json(text)

    if os.environ.get("OPENAI_API_KEY"):
        from openai import OpenAI

        client = OpenAI()
        chat = client.chat.completions.create(
            model=os.environ.get("OPENAI_SCRIPT_MODEL", "gpt-4o-mini"),
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": SCRIPT_SYSTEM},
                {"role": "user", "content": user},
            ],
        )
        text = chat.choices[0].message.content or "{}"
        return _extract_json(text)

    raise RuntimeError(
        "No LLM key for script generation. Set ANTHROPIC_API_KEY or OPENAI_API_KEY."
    )
