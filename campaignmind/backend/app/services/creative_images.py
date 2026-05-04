"""
Story + carousel image generation, end-to-end.

Workflow:
  - Story posts: build_story_prompt -> _generate_one (one image)
  - Carousel posts: slide_planner returns N briefs (and a strategy), then we
    build a per-slide prompt for each and call _generate_one N times.

The slide planner picks ONE of two strategies per carousel:
  - "same_hero_product"  (e.g. "3 ways to style THESE kicks") — the hero
    product is locked across slides, so we PASS the user's reference images
    to the image model.
  - "varied_subjects"    (e.g. "Top 5 sneaker trends") — each slide should be
    a different product/look, so we DROP the references to avoid locking.

Image provider preference:
  1. Nano Banana (Google Gemini Image) when GOOGLE_API_KEY is set — best for
     keeping a referenced product looking exactly like itself.
  2. Otherwise gpt-image-1 via /uploads (which itself falls back to DALL-E 3).
"""

from __future__ import annotations

import sys

from app.schemas import AudienceProfile, CalendarPost
from app.services.nano_banana import is_available as nano_banana_available
from app.services.nano_banana import nano_banana_to_uploads
from app.services.reel_media import gpt_image_to_uploads
from app.services.slide_planner import plan_carousel_slides


def _audience_hint_for_images(audience: AudienceProfile) -> str:
    """
    Compact audience line for *image* models only.

    We intentionally omit `pain_points`: words like health conditions or insecurities
    are useful for copy strategy but often trigger OpenAI image content filters when
    pasted into image prompts.
    """
    interests = ", ".join(audience.primary_audience.interests[:5])
    return (
        f"Target audience: {audience.primary_audience.age}, "
        f"{audience.primary_audience.gender}. "
        f"Interests: {interests or 'not specified'}. "
        f"Brand tone: {audience.tone_guide or 'brand-appropriate'}."
    )


def _creative_direction_hint(audience: AudienceProfile) -> str:
    """
    Render the niche-aware AudienceProfile.creative_direction object into a
    paragraph the image model can read. Skips empty fields so prompts stay
    tight when the LLM didn't fill everything in.
    """
    cd = audience.creative_direction
    parts: list[str] = []
    if cd.visual_style:
        parts.append(f"Visual style: {cd.visual_style}")
    if cd.typical_subjects:
        parts.append("Typical subjects in shot: " + ", ".join(cd.typical_subjects[:6]) + ".")
    if cd.typical_settings:
        parts.append("On-brand settings: " + ", ".join(cd.typical_settings[:6]) + ".")
    if cd.prop_palette:
        parts.append("On-brand props/textures: " + ", ".join(cd.prop_palette[:6]) + ".")
    if cd.art_direction_notes:
        parts.append(f"Art direction: {cd.art_direction_notes}")
    if not parts:
        return ""
    return " ".join(parts)


# Prepended to every story/carousel prompt. Sister of IMAGE_QUALITY_GUARDRAIL
# in reel_media.py — kept separate so the carousel/story rules can evolve
# independently of the reel anchor frame.
_BASE_GUARDRAIL = (
    "You are art-directing a professional brand campaign photo. "
    "Vertical 9:16 composition. Photorealistic editorial product photography. "
    "People must look natural with realistic proportions; no distorted anatomy. "
    "Render the product accurately: shape, color, texture; packaging as clean surfaces without tiny fake text. "
    "No text, captions, watermarks, logos, or UI overlays. "
    "Do not introduce sustainability, eco-friendly, ethical, wellness, luxury, or social-impact "
    "cues unless those ideas already appear in the post or audience profile."
)


def build_story_prompt(post: CalendarPost, audience: AudienceProfile) -> str:
    """Single-image hero prompt for a story post."""
    cd_hint = _creative_direction_hint(audience)
    return (
        f"{_BASE_GUARDRAIL} "
        "ONE clear hero subject. Treat it like a high-end editorial product photograph: "
        "intentional negative space and a confident composition that reads instantly on a phone screen. "
        f"{cd_hint} "
        f"Platform: {post.platform}. Post type: {post.post_type}. "
        f"Topic: {post.topic}. Caption angle: {post.caption_angle}. "
        f"{_audience_hint_for_images(audience)}"
    )


def build_carousel_slide_prompt(
    post: CalendarPost,
    audience: AudienceProfile,
    slide: dict[str, str],
    index: int,
    total: int,
    strategy: str,
) -> str:
    """Per-slide prompt that respects the carousel strategy chosen by the planner."""
    if strategy == "varied_subjects":
        consistency_rule = (
            "This is a list/round-up carousel. THIS slide MUST feature a DIFFERENT product or "
            "subject than the other slides — different silhouette, different colorway, different "
            "material, different style category. Do NOT show the same product as previous slides. "
            "Treat the reference images (if any) only as a guide to brand aesthetic and lighting, "
            "NOT as the literal product to recreate."
        )
    else:
        consistency_rule = (
            "The hero product MUST appear identical to the reference images. Vary EVERYTHING ELSE "
            "(outfit, setting, pose, mood, time of day) so the slides feel like a real sequence. "
            "Do not repeat the previous outfit or location."
        )
    cd_hint = _creative_direction_hint(audience)
    return (
        f"{_BASE_GUARDRAIL} "
        f"This is slide {index} of a {total}-slide carousel. "
        f"{consistency_rule} "
        f"Slide focus: {slide.get('focus', '')}. "
        f"Scene: {slide.get('scene', '')}. "
        f"Subject styling: {slide.get('subject_styling', '')}. "
        f"What's happening: {slide.get('moment', '')}. "
        f"{cd_hint} "
        f"Platform: {post.platform}. Post type: {post.post_type}. "
        f"Topic: {post.topic}. Caption angle: {post.caption_angle}. "
        f"{_audience_hint_for_images(audience)}"
    )


def build_image_prompt(
    post: CalendarPost,
    audience: AudienceProfile,
    index: int,
    total: int,
) -> str:
    """Backwards-compatible single-image fallback (used when slide planning fails)."""
    if total > 1:
        return (
            f"{_BASE_GUARDRAIL} "
            f"This is slide {index} of a {total}-slide carousel. "
            "The hero product MUST stay identical across slides; vary everything else "
            "(outfit, setting, pose, mood) so the slides feel like a real sequence. "
            f"Platform: {post.platform}. Post type: {post.post_type}. "
            f"Topic: {post.topic}. Caption angle: {post.caption_angle}. "
            f"{_audience_hint_for_images(audience)}"
        )
    return build_story_prompt(post, audience)


def _generate_one(prompt: str, reference_image_urls: list[str]) -> str:
    """
    Prefer Nano Banana / Gemini Image when GOOGLE_API_KEY is configured;
    otherwise use gpt-image-1 (which itself falls back to DALL-E 3).
    """
    if nano_banana_available():
        try:
            return nano_banana_to_uploads(prompt, reference_image_urls)
        except Exception as e:
            print(
                f"[creative-images] Nano Banana failed ({e!s}); falling back to gpt-image-1",
                file=sys.stderr,
                flush=True,
            )
    return gpt_image_to_uploads(prompt, reference_image_urls)


def generate_post_images(
    *,
    post: CalendarPost,
    audience: AudienceProfile,
    num_images: int,
    reference_image_urls: list[str] | None = None,
) -> list[dict[str, str]]:
    refs = reference_image_urls or []
    images: list[dict[str, str]] = []
    suggested = max(1, min(num_images, 8))

    pt = (post.post_type or "").lower()
    is_carousel = pt == "carousel"

    if not is_carousel:
        prompt = build_story_prompt(post, audience)
        images.append(
            {
                "label": "Image",
                "prompt": prompt,
                "image_url": _generate_one(prompt, refs),
            }
        )
        return images

    plan: dict = {"slide_strategy": "same_hero_product", "slides": []}
    try:
        plan = plan_carousel_slides(
            post=post,
            audience=audience,
            suggested_slide_count=suggested,
        )
    except Exception as e:
        print(
            f"[creative-images] slide planner failed ({e!s}); falling back to generic carousel prompts",
            file=sys.stderr,
            flush=True,
        )

    strategy: str = str(plan.get("slide_strategy", "same_hero_product"))
    slide_briefs: list[dict[str, str]] = list(plan.get("slides", []))
    if not slide_briefs:
        slide_briefs = [{} for _ in range(suggested)]
    total = len(slide_briefs)

    # For list/round-up carousels we WANT each slide to feel like a different
    # product, so we deliberately drop the reference images that would lock
    # the model into recreating the same hero item.
    image_refs = refs if strategy == "same_hero_product" else []

    for i in range(1, total + 1):
        slide = slide_briefs[i - 1]
        if slide:
            prompt = build_carousel_slide_prompt(post, audience, slide, i, total, strategy)
            label = (slide.get("focus") or f"Image {i}").strip() or f"Image {i}"
        else:
            prompt = build_image_prompt(post, audience, i, total)
            label = f"Image {i}"
        images.append(
            {
                "label": label,
                "prompt": prompt,
                "image_url": _generate_one(prompt, image_refs),
            }
        )
    return images
