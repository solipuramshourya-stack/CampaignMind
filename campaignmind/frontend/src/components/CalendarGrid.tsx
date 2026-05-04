/**
 * CalendarGrid — step 3 of the wizard.
 *
 * Renders the generated calendar week-by-week as expandable PostCards. Each
 * card lets the user generate the post's static images (story or carousel)
 * via /api/creative-image, and for reel posts kick off the SSE-driven reel
 * pipeline via /api/reel.
 *
 * Below the grid, the CampaignScopePanel triggers the campaign forecast.
 */
import { useMemo, useState } from "react";
import { postCreativeImage, streamReel } from "../api";
import { useCampaign } from "../context/CampaignContext";
import type { AudienceProfile, CalendarPost, GeneratedImage, ScopeForecast } from "../types";

// Pill colors for the post-type badge at the top of each card.
const typeStyles: Record<string, string> = {
  reel: "bg-violet-100 text-violet-800 border-violet-200",
  carousel: "bg-amber-50 text-amber-900 border-amber-200",
  story: "bg-sky-50 text-sky-900 border-sky-200",
};

/**
 * Three render modes the reel pipeline supports. The UI currently only
 * exposes "ai_video" via the Generate button; "preview" and "dry_run" remain
 * wired up in the API for testing without spending Atlas credits.
 */
type ReelMode = "preview" | "dry_run" | "ai_video";

/** Lifecycle stages the SSE stream walks through. */
type ReelStage =
  | "queued"
  | "script"
  | "image"
  | "audio"
  | "video"
  | "done"
  | "error";

// Used to draw the progress chips. STAGE_ORDER drives positional progress;
// STAGE_LABELS is the human-readable text rendered in each chip.
const STAGE_ORDER: ReelStage[] = ["queued", "script", "image", "audio", "video", "done"];
const STAGE_LABELS: Record<ReelStage, string> = {
  queued: "Getting started",
  script: "Writing script",
  image: "Designing visual",
  audio: "Preparing audio",
  video: "Generating video",
  done: "Ready",
  error: "Something went wrong",
};

/** Per-card reel state. Fed by SSE events from the backend pipeline. */
type ReelUi = {
  phase: string;
  stage: ReelStage;
  mode: ReelMode;
  videoUrl?: string;
  downloadUrl?: string;
  imageUrl?: string;
  dryRunPayload?: Record<string, unknown>;
  error?: string;
};

/** Per-card creative-image state. Used for story (1) or carousel (N) renders. */
type ImageUi = {
  images: GeneratedImage[];
  error?: string;
};

function ReelProgressBlock({ reel }: { reel: ReelUi }) {
  const isError = reel.stage === "error";
  const isDone = reel.stage === "done";
  const stageIndex = STAGE_ORDER.indexOf(reel.stage === "error" ? "queued" : reel.stage);
  const visibleStages: ReelStage[] =
    reel.mode === "dry_run"
      ? ["queued", "script", "image", "done"]
      : reel.mode === "preview"
        ? ["queued", "script", "image", "video", "done"]
        : STAGE_ORDER;
  const currentVisibleIndex = visibleStages.indexOf(reel.stage);
  const totalVisible = visibleStages.length;
  const fillPct = isError
    ? 0
    : Math.max(0, Math.min(100, Math.round(((currentVisibleIndex + 1) / totalVisible) * 100)));

  const eta =
    reel.mode === "ai_video" && !isDone && !isError
      ? "This usually takes 1–3 minutes."
      : reel.mode === "preview" && !isDone && !isError
        ? "This usually takes 30–60 seconds."
        : null;

  return (
    <div className="mt-3 space-y-3 rounded-lg border border-stone-100 bg-stone-50 p-3 text-xs">
      {isError ? (
        <p className="text-red-700 font-medium">Something went wrong: {reel.error}</p>
      ) : (
        <>
          <div className="flex items-center justify-between gap-3">
            <p className="font-semibold text-stone-700">{reel.phase}</p>
            {eta && <p className="text-[11px] text-stone-500">{eta}</p>}
          </div>
          <div className="h-1.5 w-full overflow-hidden rounded-full bg-stone-200">
            <div
              className="h-full rounded-full bg-brand transition-all duration-500"
              style={{ width: `${fillPct}%` }}
            />
          </div>
          <ol className="grid grid-cols-2 gap-1 sm:grid-cols-5">
            {visibleStages.map((s, i) => {
              const reached = i <= stageIndex;
              const active = s === reel.stage && !isDone;
              return (
                <li
                  key={s}
                  className={`rounded-md px-2 py-1 text-center text-[10px] font-bold uppercase tracking-wide ${
                    reached
                      ? active
                        ? "bg-brand/10 text-brand-dark"
                        : "bg-emerald-50 text-brand-dark"
                      : "bg-stone-100 text-stone-400"
                  }`}
                >
                  {STAGE_LABELS[s]}
                </li>
              );
            })}
          </ol>
        </>
      )}

      {reel.imageUrl && (
        <a
          className="inline-block font-semibold text-brand hover:underline"
          href={reel.imageUrl}
          target="_blank"
          rel="noreferrer"
        >
          View visual
        </a>
      )}
      {reel.dryRunPayload && (
        <div className="rounded-lg bg-white p-2 text-stone-700">
          <p className="text-[11px] font-semibold uppercase tracking-wide text-stone-500">
            Scene direction
          </p>
          <p className="mt-1 text-xs">
            {String((reel.dryRunPayload as { prompt?: string }).prompt ?? "")}
          </p>
          <p className="mt-2 text-[11px] text-stone-500">
            Length:{" "}
            {String((reel.dryRunPayload as { duration?: number }).duration ?? "")} seconds
          </p>
        </div>
      )}
      {reel.videoUrl && (
        <video
          className="mx-auto mt-2 max-h-[420px] w-full max-w-[240px] rounded-xl border border-stone-200 bg-black object-contain"
          src={reel.videoUrl}
          controls
          playsInline
        />
      )}
      {reel.downloadUrl && (
        <a
          className="inline-block font-semibold text-brand hover:underline"
          href={reel.downloadUrl}
          download
        >
          Download video
        </a>
      )}
    </div>
  );
}

function PostCard({
  post,
  audience,
  referenceImageUrls,
}: {
  post: CalendarPost;
  audience: AudienceProfile;
  referenceImageUrls: string[];
}) {
  const [open, setOpen] = useState(false);
  const [reel, setReel] = useState<ReelUi | null>(null);
  const [creativeImages, setCreativeImages] = useState<ImageUi | null>(null);
  const [busy, setBusy] = useState(false);
  const [imageBusy, setImageBusy] = useState(false);
  const pt = post.post_type.toLowerCase();
  const badgeClass = typeStyles[pt] ?? "bg-stone-100 text-stone-800 border-stone-200";
  const canGenerateImages = pt === "story" || pt === "carousel";
  const imageCount = pt === "carousel" ? 5 : 1;

  async function onGenerateReel(renderMode: ReelMode) {
    if (!post.reel_brief?.trim()) return;
    setBusy(true);
    const merge = (patch: Partial<ReelUi>) =>
      setReel((prev) => ({
        phase: prev?.phase ?? "Starting…",
        stage: prev?.stage ?? "queued",
        mode: prev?.mode ?? renderMode,
        ...prev,
        ...patch,
      }));

    setReel({
      stage: "queued",
      mode: renderMode,
      phase:
        renderMode === "preview"
          ? "Starting preview…"
          : renderMode === "dry_run"
            ? "Reviewing your video plan…"
            : "Starting your video…",
    });
    try {
      await streamReel(
        {
          post_id: post.id,
          reel_brief: post.reel_brief,
          audience_profile: audience,
          render_mode: renderMode,
          duration_seconds: 8,
        },
        (event, data) => {
          if (event === "error") {
            merge({
              phase: "error",
              stage: "error",
              error: String(data.message ?? data),
            });
            return;
          }
          if (event === "script_ready") {
            merge({ phase: "Script ready", stage: "script" });
          }
          if (event === "image_ready" && data.image_url) {
            merge({
              phase: "Visual ready",
              stage: "image",
              imageUrl: String(data.image_url),
            });
          }
          if (event === "audio_ready") {
            merge({
              stage: "audio",
              phase:
                data.status === "native"
                  ? "Adding sound…"
                  : data.status === "skipped"
                    ? "Preparing visuals…"
                    : "Voiceover ready",
            });
          }
          if (event === "video_ready") {
            const st = String(data.status ?? "");
            if (st === "complete" && data.video_url && data.download_url) {
              merge({
                stage: "done",
                phase: data.render_mode === "preview" ? "Preview ready" : "Video ready",
                videoUrl: String(data.video_url),
                downloadUrl: String(data.download_url),
              });
            } else if (st === "dry_run") {
              merge({
                stage: "done",
                phase: "Video plan ready",
                dryRunPayload: data.atlas_i2v_payload as Record<string, unknown>,
              });
            } else {
              merge({
                stage: "video",
                phase:
                  st === "generating_preview"
                    ? "Rendering preview…"
                    : st === "generating_ai_video"
                      ? "Generating your video…"
                      : st === "fallback_text_to_video"
                        ? "Refining the video…"
                        : st === "cached"
                          ? "Loading saved version…"
                          : "Working…",
              });
            }
          }
        }
      );
    } catch (e) {
      merge({
        phase: "error",
        stage: "error",
        error: e instanceof Error ? e.message : String(e),
      });
    } finally {
      setBusy(false);
    }
  }

  async function onGenerateImages() {
    setImageBusy(true);
    setCreativeImages(null);
    try {
      const data = await postCreativeImage({
        post,
        audience_profile: audience,
        num_images: imageCount,
        reference_image_urls: referenceImageUrls,
      });
      setCreativeImages({ images: data.images });
    } catch (e) {
      setCreativeImages({
        images: [],
        error: e instanceof Error ? e.message : String(e),
      });
    } finally {
      setImageBusy(false);
    }
  }

  return (
    <article className="rounded-xl border border-stone-200 bg-white p-4 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <span
            className={`inline-block rounded-full border px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide ${badgeClass}`}
          >
            {post.post_type}
          </span>
          <h4 className="mt-2 font-bold text-stone-900">{post.topic}</h4>
          <p className="text-xs text-stone-500">
            {post.day} · {post.platform} · {post.optimal_time}
          </p>
        </div>
        <button
          type="button"
          className="text-xs font-semibold text-brand hover:underline"
          onClick={() => setOpen(!open)}
        >
          {open ? "Less" : "Details"}
        </button>
      </div>
      {open && (
        <div className="mt-4 space-y-3 border-t border-stone-100 pt-4 text-sm text-stone-600">
          <div>
            <span className="font-semibold text-stone-800">Caption angle</span>
            <p className="mt-1">{post.caption_angle}</p>
          </div>
          {post.hashtags.length > 0 && (
            <div>
            <span className="font-semibold text-stone-800">Hashtags</span>
            <p className="mt-1 font-mono text-xs leading-relaxed text-stone-500">
              {post.hashtags.join(" ")}
            </p>
            </div>
          )}
          {canGenerateImages && (
            <div>
              <span className="font-semibold text-stone-800">
                {pt === "carousel" ? "Carousel images" : "Story image"}
              </span>
              <p className="mt-1 text-stone-600">
                Generate visual assets for this {post.post_type.toLowerCase()} using the post topic,
                caption angle, and audience profile.
              </p>
              <button
                type="button"
                disabled={imageBusy}
                onClick={() => void onGenerateImages()}
                className="mt-2 rounded-lg bg-brand px-3 py-1.5 text-xs font-semibold text-white hover:bg-brand-dark disabled:opacity-50"
              >
                {imageBusy
                  ? "Generating…"
                  : pt === "carousel"
                    ? "Generate carousel images"
                    : "Generate story image"}
              </button>
              {creativeImages && (
                <div className="mt-3 rounded-lg border border-stone-100 bg-stone-50 p-3">
                  {creativeImages.error && (
                    <p className="text-xs font-medium text-red-700">
                      Error: {creativeImages.error}
                    </p>
                  )}
                  {creativeImages.images.length > 0 && (
                    <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-3">
                      {creativeImages.images.map((img) => (
                        <a
                          key={img.image_url}
                          href={img.image_url}
                          target="_blank"
                          rel="noreferrer"
                          className="block"
                        >
                          <img
                            src={img.image_url}
                            alt={`${post.topic} ${img.label}`}
                            className="aspect-[9/16] w-full rounded-lg border border-stone-200 object-cover"
                          />
                          <span className="mt-1 block text-xs font-semibold text-brand">
                            Open {img.label}
                          </span>
                        </a>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>
          )}
          {post.reel_brief && (
            <div>
              <span className="font-semibold text-stone-800">Reel brief</span>
              <p className="mt-1 rounded-lg bg-emerald-50/80 p-3 text-stone-700">
                {post.reel_brief}
              </p>
              <div className="mt-2">
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void onGenerateReel("ai_video")}
                  className="rounded-lg bg-brand px-3 py-1.5 text-xs font-semibold text-white hover:bg-brand-dark disabled:opacity-50"
                >
                  {busy ? "Working…" : "Generate video"}
                </button>
              </div>
              {reel && <ReelProgressBlock reel={reel} />}
            </div>
          )}
        </div>
      )}
    </article>
  );
}

function CampaignScopePanel({
  forecast,
  loading,
  error,
  onGenerate,
}: {
  forecast: ScopeForecast | null;
  loading: boolean;
  error: string | null;
  onGenerate: () => void;
}) {
  return (
    <section className="rounded-2xl border border-stone-200 bg-white p-6 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h2 className="text-lg font-bold text-brand-dark">CampaignScope forecast</h2>
          <p className="mt-1 max-w-2xl text-sm text-stone-500">
            Directional reach, engagement, and growth estimates based on the audience profile,
            calendar mix, platform choices, and posting cadence.
          </p>
        </div>
        <button
          type="button"
          disabled={loading}
          onClick={onGenerate}
          className="rounded-xl bg-brand px-4 py-2 text-sm font-bold text-white shadow hover:bg-brand-dark disabled:opacity-60"
        >
          {loading ? "Forecasting…" : forecast ? "Refresh forecast" : "Generate forecast"}
        </button>
      </div>

      {error && (
        <div className="mt-4 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">
          {error}
        </div>
      )}

      {forecast && (
        <div className="mt-6 space-y-6">
          <div className="grid gap-3 sm:grid-cols-4">
            <Metric label="Score" value={`${forecast.campaign_score}/100`} />
            <Metric label="Reach" value={forecast.estimated_reach} />
            <Metric label="Engagement" value={forecast.estimated_engagement_rate} />
            <Metric label="Follower growth" value={forecast.estimated_follower_growth} />
          </div>

          {forecast.rationale && (
            <p className="rounded-xl bg-stone-50 p-4 text-sm leading-relaxed text-stone-600">
              {forecast.rationale}
            </p>
          )}

          <div className="grid gap-4 md:grid-cols-2">
            <ListBlock title="Top opportunities" items={forecast.top_opportunities} />
            <ListBlock title="Risks / assumptions" items={forecast.risks} />
          </div>

          <div className="grid gap-4 md:grid-cols-2">
            <ListBlock title="Forecast assumptions" items={forecast.assumptions} />
            <ListBlock title="Recommended next steps" items={forecast.recommended_next_steps} />
          </div>

          {forecast.post_forecasts.length > 0 && (
            <div>
              <h3 className="text-sm font-bold uppercase tracking-widest text-stone-400">
                Post-level forecast
              </h3>
              <div className="mt-3 grid gap-3 md:grid-cols-2">
                {forecast.post_forecasts.map((p) => (
                  <article
                    key={`${p.post_id}-${p.topic}`}
                    className="rounded-xl border border-stone-100 bg-stone-50/80 p-4"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <h4 className="font-bold text-stone-900">{p.topic}</h4>
                      <span className="rounded-full bg-white px-2 py-0.5 text-[10px] font-bold uppercase tracking-wide text-brand">
                        {p.expected_performance}
                      </span>
                    </div>
                    <p className="mt-2 text-sm text-stone-600">{p.reason}</p>
                    {p.optimization_tip && (
                      <p className="mt-2 rounded-lg bg-white px-3 py-2 text-xs text-stone-600">
                        <span className="font-semibold text-stone-800">Optimization: </span>
                        {p.optimization_tip}
                      </p>
                    )}
                  </article>
                ))}
              </div>
            </div>
          )}

          {forecast.platform_forecasts.length > 0 && (
            <div>
              <h3 className="text-sm font-bold uppercase tracking-widest text-stone-400">
                Platform forecast
              </h3>
              <div className="mt-3 grid gap-3 md:grid-cols-2">
                {forecast.platform_forecasts.map((p) => (
                  <article
                    key={p.platform}
                    className="rounded-xl border border-stone-100 bg-stone-50/80 p-4"
                  >
                    <h4 className="font-bold text-stone-900">{p.platform}</h4>
                    <p className="mt-1 text-xs text-stone-500">
                      Reach {p.estimated_reach} · Engagement {p.engagement_rate} · Growth{" "}
                      {p.follower_growth}
                    </p>
                    <p className="mt-2 text-sm text-stone-600">{p.rationale}</p>
                  </article>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </section>
  );
}

function Metric({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-xl border border-stone-100 bg-stone-50 p-4">
      <p className="text-xs font-bold uppercase tracking-wide text-stone-400">{label}</p>
      <p className="mt-1 text-lg font-black text-stone-900">{value}</p>
    </div>
  );
}

function ListBlock({ title, items }: { title: string; items: string[] }) {
  if (!items.length) return null;
  return (
    <div>
      <h3 className="text-sm font-bold uppercase tracking-widest text-stone-400">{title}</h3>
      <ul className="mt-3 space-y-2 text-sm text-stone-600">
        {items.map((item) => (
          <li key={item} className="rounded-lg bg-stone-50 px-3 py-2">
            {item}
          </li>
        ))}
      </ul>
    </div>
  );
}

export default function CalendarGrid() {
  const {
    calendarPosts,
    setStep,
    audience,
    brief,
    scopeForecast,
    runScope,
    loading,
    error,
    clearError,
  } = useCampaign();
  const referenceImageUrls = brief?.reference_image_urls ?? [];

  const byWeek = useMemo(() => {
    if (!calendarPosts) return new Map<number, CalendarPost[]>();
    const m = new Map<number, CalendarPost[]>();
    for (const p of calendarPosts) {
      const w = p.week;
      if (!m.has(w)) m.set(w, []);
      m.get(w)!.push(p);
    }
    for (const arr of m.values()) {
      arr.sort((a, b) => a.day.localeCompare(b.day));
    }
    return m;
  }, [calendarPosts]);

  if (!calendarPosts?.length) return null;

  if (!audience) {
    return (
      <p className="text-center text-stone-500">
        Audience profile missing. Go back and generate the audience first.
      </p>
    );
  }

  const weeks = [...byWeek.keys()].sort((a, b) => a - b);

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-lg font-bold text-brand-dark">Content calendar</h2>
          <p className="text-sm text-stone-500">
            {calendarPosts.length} posts · open a reel post to generate a video
          </p>
        </div>
        <button
          type="button"
          className="rounded-xl border border-stone-200 px-4 py-2 text-sm font-semibold text-stone-700 hover:bg-stone-50"
          onClick={() => setStep("audience")}
        >
          ← Back to audience
        </button>
      </div>

      {weeks.map((w) => (
        <section key={w} className="rounded-2xl border border-stone-200 bg-white p-6 shadow-sm">
          <h3 className="mb-4 text-sm font-bold uppercase tracking-widest text-stone-400">
            Week {w}
          </h3>
          <div className="grid gap-4 md:grid-cols-2">
            {(byWeek.get(w) ?? []).map((post) => (
              <PostCard
                key={post.id}
                post={post}
                audience={audience}
                referenceImageUrls={referenceImageUrls}
              />
            ))}
          </div>
        </section>
      ))}

      <CampaignScopePanel
        forecast={scopeForecast}
        loading={loading}
        error={error}
        onGenerate={() => {
          clearError();
          void runScope();
        }}
      />
    </div>
  );
}
