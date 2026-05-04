/**
 * Frontend mirrors of the FastAPI Pydantic schemas. Keep in sync with
 * `campaignmind/backend/app/schemas.py` — the wire format is plain JSON so
 * any drift will surface as a runtime error in the React state.
 */

// ---------------------------------------------------------------------------
// Audience
// ---------------------------------------------------------------------------

export interface PrimaryAudience {
  age: string;
  gender: string;
  interests: string[];
  pain_points: string[];
}

export interface SecondaryAudience {
  description: string;
  notes: string;
}

export interface PlatformRec {
  platform: string;
  rationale: string;
  fit_score: number | null;
}

/**
 * Niche-aware art direction generated from the brief. Read by the slide
 * planner, image prompts, and reel script so the system auto-tunes to the
 * brand's niche instead of using hardcoded examples.
 */
export interface CreativeDirection {
  visual_style: string;
  typical_subjects: string[];
  typical_settings: string[];
  prop_palette: string[];
  art_direction_notes: string;
}

export interface AudienceProfile {
  primary_audience: PrimaryAudience;
  secondary_audience: SecondaryAudience | string;
  recommended_platforms: PlatformRec[];
  content_format_mix: Record<string, unknown>;
  tone_guide: string;
  tone_rationale?: string;
  posting_frequency: string;
  posting_frequency_rationale?: string;
  competitor_gaps: string[];
  creative_direction?: CreativeDirection;
}

export interface AudienceRequest {
  brand_name: string;
  niche: string;
  platforms: string[];
  goal: string;
  tone: string;
  competitors: string[];
  content_samples?: string | null;
  reference_image_urls?: string[];
}

// ---------------------------------------------------------------------------
// Uploads
// ---------------------------------------------------------------------------

export interface UploadResult {
  url: string;
  filename?: string;
  size_bytes?: number;
  content_type?: string;
}

// ---------------------------------------------------------------------------
// Trends
// ---------------------------------------------------------------------------

export interface TrendingTopic {
  title: string;
  why: string;
  platforms: string[];
}

export interface TrendingFormat {
  name: string;
  why: string;
}

export interface HashtagCluster {
  theme: string;
  tags: string[];
}

export interface TrendReport {
  trending_topics: TrendingTopic[];
  trending_formats: TrendingFormat[];
  hashtag_clusters: HashtagCluster[];
  audience_conversations: string[];
}

// ---------------------------------------------------------------------------
// Calendar
// ---------------------------------------------------------------------------

export interface CalendarPost {
  id: string;
  week: number;
  day: string;
  platform: string;
  post_type: string;
  topic: string;
  caption_angle: string;
  hashtags: string[];
  optimal_time: string;
  reel_brief: string | null;
}

export interface CalendarRequest {
  audience_profile: AudienceProfile;
  duration_weeks: number;
  posts_per_week: number;
  num_reels: number;
}

// ---------------------------------------------------------------------------
// CampaignScope (forecast)
// ---------------------------------------------------------------------------

export interface PlatformForecast {
  platform: string;
  estimated_reach: string;
  engagement_rate: string;
  follower_growth: string;
  rationale: string;
}

export interface PostForecast {
  post_id: string;
  topic: string;
  expected_performance: string;
  reason: string;
  optimization_tip: string;
}

export interface ScopeForecast {
  campaign_score: number;
  estimated_reach: string;
  estimated_engagement_rate: string;
  estimated_follower_growth: string;
  best_post_types: string[];
  platform_forecasts: PlatformForecast[];
  post_forecasts: PostForecast[];
  assumptions: string[];
  recommended_next_steps: string[];
  top_opportunities: string[];
  risks: string[];
  rationale: string;
}

export interface ScopeRequest {
  audience_profile: AudienceProfile;
  posts: CalendarPost[];
  duration_weeks: number;
  posts_per_week: number;
  num_reels: number;
}

// ---------------------------------------------------------------------------
// Creative assets (story + carousel images)
// ---------------------------------------------------------------------------

export interface GeneratedImage {
  label: string;
  prompt: string;
  image_url: string;
}

export interface CreativeImageRequest {
  post: CalendarPost;
  audience_profile: AudienceProfile;
  num_images: number;
  reference_image_urls?: string[];
}

export interface CreativeImageResponse {
  images: GeneratedImage[];
}
