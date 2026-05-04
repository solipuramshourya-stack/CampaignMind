"""
Pydantic request/response models for the CampaignMind API.

These mirror the JSON shapes the React frontend sends and receives, and they
double as validation + auto-documented schemas in /docs.

Sections:
  - Audience     (POST /api/audience)
  - Calendar     (POST /api/calendar)
  - CampaignScope (POST /api/scope)
  - Creative assets (POST /api/creative-image)
  - Reel         (POST /api/reel — SSE)
"""

from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator


# ---------------------------------------------------------------------------
# Audience
# ---------------------------------------------------------------------------


class AudienceRequest(BaseModel):
    """Brief form payload. The starting point for every campaign."""

    brand_name: str = Field(..., min_length=1)
    niche: str = Field(..., min_length=1)
    platforms: list[str] = Field(..., min_length=1)
    goal: str = Field(..., min_length=1)
    tone: str = Field(..., min_length=1)
    competitors: list[str] = Field(default_factory=list)
    content_samples: str | None = Field(
        default=None,
        description="Optional pasted samples or notes about existing content",
    )
    reference_image_urls: list[str] = Field(
        default_factory=list,
        description="Optional URLs of uploaded product or moodboard images",
    )


class PrimaryAudience(BaseModel):
    """The main demographic the brand should target."""

    age: str = ""
    gender: str = ""
    interests: list[str] = Field(default_factory=list)
    pain_points: list[str] = Field(default_factory=list)


class SecondaryAudience(BaseModel):
    """A secondary segment the brand can tap into without diluting the primary."""

    description: str = ""
    notes: str = ""


class PlatformRec(BaseModel):
    """One platform recommendation with rationale and a 1-100 fit score."""

    platform: str
    rationale: str = ""
    fit_score: int | None = Field(default=None, ge=1, le=100)


class CreativeDirection(BaseModel):
    """
    Niche-aware art direction inferred from the brand brief. Every downstream
    step (slide planner, image prompts, reel script) reads this so the system
    auto-tunes to the niche instead of relying on hardcoded examples.
    """

    visual_style: str = Field(
        default="",
        description=(
            "1-2 sentences describing the photographic / video aesthetic "
            "for this brand (e.g. 'soft editorial beauty product shots with "
            "candid lifestyle moments')."
        ),
    )
    typical_subjects: list[str] = Field(
        default_factory=list,
        description=(
            "What the camera typically frames for this niche. 3-6 short items, "
            "e.g. for beauty: 'product on vanity', 'tint applied to lips', "
            "'cheek swatch close-up'; for tech: 'device on desk', 'hands using "
            "interface', 'screen close-up'."
        ),
    )
    typical_settings: list[str] = Field(
        default_factory=list,
        description=(
            "Locations or backdrops common in this niche. 3-6 short items."
        ),
    )
    prop_palette: list[str] = Field(
        default_factory=list,
        description="Props/textures/materials that read as on-brand for this niche.",
    )
    art_direction_notes: str = Field(
        default="",
        description=(
            "2-3 sentences of niche-specific guidance for an image prompt: "
            "what to emphasize, what to avoid, what an on-brand frame looks like."
        ),
    )


class AudienceProfile(BaseModel):
    """
    Full audience profile returned by POST /api/audience.

    `creative_direction` is what makes the system niche-aware: every downstream
    prompt (slide planner, image, reel script) reads it instead of carrying
    hardcoded examples. See `services/creative_direction.py`.

    `extra = "allow"` so the LLM can add helpful side fields without breaking us.
    """

    primary_audience: PrimaryAudience
    secondary_audience: SecondaryAudience | str = Field(default_factory=SecondaryAudience)
    recommended_platforms: list[PlatformRec] = Field(default_factory=list)
    content_format_mix: dict[str, Any] = Field(
        default_factory=dict,
        description="e.g. reels/carousels/stories percentages or counts",
    )
    tone_guide: str = ""
    tone_rationale: str = ""
    posting_frequency: str = ""
    posting_frequency_rationale: str = ""
    competitor_gaps: list[str] = Field(default_factory=list)
    creative_direction: CreativeDirection = Field(default_factory=CreativeDirection)

    class Config:
        extra = "allow"

    @model_validator(mode="before")
    @classmethod
    def normalize_secondary_audience(cls, data: Any) -> Any:
        # Some LLM responses return secondary_audience as a single string instead
        # of the structured object. Normalize so downstream code can rely on the
        # SecondaryAudience shape.
        if isinstance(data, dict):
            sec = data.get("secondary_audience")
            if isinstance(sec, str):
                return {**data, "secondary_audience": {"description": sec, "notes": ""}}
        return data


# ---------------------------------------------------------------------------
# Calendar
# ---------------------------------------------------------------------------


class CalendarRequest(BaseModel):
    """User-supplied calendar parameters. Limits keep generation cost bounded."""

    audience_profile: AudienceProfile
    duration_weeks: int = Field(..., ge=1, le=4)
    posts_per_week: int = Field(..., ge=1, le=14)
    num_reels: int = Field(..., ge=1, le=5)

    @model_validator(mode="after")
    def reels_must_fit(self) -> "CalendarRequest":
        # Sanity check: you can't ask for more reels than total posts in the calendar.
        total = self.duration_weeks * self.posts_per_week
        if self.num_reels > total:
            raise ValueError(
                f"num_reels ({self.num_reels}) cannot exceed total posts ({total})"
            )
        return self


class CalendarPost(BaseModel):
    """One post in the generated calendar. `reel_brief` is set only for reels."""

    id: str
    week: int = Field(..., ge=1)
    day: str
    platform: str
    post_type: str  # reel | carousel | story
    topic: str
    caption_angle: str
    hashtags: list[str] = Field(default_factory=list)
    optimal_time: str = ""
    reel_brief: str | None = None


class CalendarResponse(BaseModel):
    """Wrapper around the list of posts, kept as an object for forward-compat."""

    posts: list[CalendarPost]


# ---------------------------------------------------------------------------
# CampaignScope (forecast)
# ---------------------------------------------------------------------------


class ScopeRequest(BaseModel):
    """Inputs for the campaign-level forecast LLM call."""

    audience_profile: AudienceProfile
    posts: list[CalendarPost]
    duration_weeks: int = Field(..., ge=1, le=4)
    posts_per_week: int = Field(..., ge=1, le=14)
    num_reels: int = Field(..., ge=1, le=5)


class PlatformForecast(BaseModel):
    """Per-platform projected metrics with a rationale."""

    platform: str
    estimated_reach: str
    engagement_rate: str
    follower_growth: str
    rationale: str = ""


class PostForecast(BaseModel):
    """Per-post performance call (High/Medium/Low) and an optimization tip."""

    post_id: str
    topic: str
    expected_performance: str
    reason: str
    optimization_tip: str = ""


class ScopeResponse(BaseModel):
    """Aggregated campaign forecast plus per-post and per-platform rollups."""

    campaign_score: int = Field(..., ge=1, le=100)
    estimated_reach: str
    estimated_engagement_rate: str
    estimated_follower_growth: str
    best_post_types: list[str] = Field(default_factory=list)
    platform_forecasts: list[PlatformForecast] = Field(default_factory=list)
    post_forecasts: list[PostForecast] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    recommended_next_steps: list[str] = Field(default_factory=list)
    top_opportunities: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    rationale: str = ""


# ---------------------------------------------------------------------------
# Creative assets (story + carousel images)
# ---------------------------------------------------------------------------


class CreativeImageRequest(BaseModel):
    """
    Trigger image generation for a single post (story = 1 image, carousel = N).
    `num_images` is a hint; the slide planner may choose a different N for
    carousels based on the topic (e.g. "Top 5 …" returns 5 slides).
    """

    post: CalendarPost
    audience_profile: AudienceProfile
    num_images: int = Field(default=1, ge=1, le=8)
    reference_image_urls: list[str] = Field(
        default_factory=list,
        description="Optional URLs (e.g. /uploads/<name>) to use as visual references",
    )


class GeneratedImage(BaseModel):
    """Single generated image with its prompt and a label for the UI."""

    label: str
    prompt: str
    image_url: str


class CreativeImageResponse(BaseModel):
    """Wrapper for all images produced for a single post."""

    images: list[GeneratedImage]


# ---------------------------------------------------------------------------
# Reel (image-to-video pipeline)
# ---------------------------------------------------------------------------


class ReelRequest(BaseModel):
    """
    Reel generation request. `render_mode` controls the cost/quality dial:
      - "preview"  cheap local ffmpeg zoom-pan over the anchor image (no Atlas call)
      - "dry_run"  echo the Atlas payloads back without spending money
      - "ai_video" full paid Seedance image-to-video on Atlas Cloud
    """

    post_id: str = Field(..., min_length=1)
    reel_brief: str = Field(..., min_length=1)
    audience_profile: AudienceProfile
    render_mode: Literal["preview", "dry_run", "ai_video"] = "preview"
    duration_seconds: int = Field(default=8, ge=4, le=12)
