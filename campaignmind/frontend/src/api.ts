/**
 * Thin fetch wrappers for the FastAPI backend.
 *
 * All endpoints live under /api and the Vite dev server proxies them to the
 * Python backend (see vite.config.ts). The streamReel() helper at the bottom
 * is the only non-trivial one — it parses the Server-Sent Events stream the
 * reel pipeline emits.
 */
import type {
  AudienceProfile,
  AudienceRequest,
  CalendarPost,
  CalendarRequest,
  CreativeImageRequest,
  CreativeImageResponse,
  ScopeForecast,
  ScopeRequest,
  TrendReport,
  UploadResult,
} from "./types";

/** Pull a useful error message out of a FastAPI/Pydantic 4xx/5xx response. */
async function parseError(res: Response): Promise<string> {
  try {
    const j = (await res.json()) as { detail?: unknown };
    const d = j.detail;
    if (typeof d === "string") return d;
    if (Array.isArray(d)) {
      return d
        .map((x: { msg?: string }) => x?.msg || JSON.stringify(x))
        .join("; ");
    }
    return JSON.stringify(j);
  } catch {
    return await res.text();
  }
}

/** Build an audience profile (with creative_direction) from the brand brief. */
export async function postAudience(body: AudienceRequest): Promise<AudienceProfile> {
  const res = await fetch("/api/audience", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

/** Generate the content calendar from the (possibly edited) audience profile. */
export async function postCalendar(body: CalendarRequest): Promise<CalendarPost[]> {
  const res = await fetch("/api/calendar", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(await parseError(res));
  const data = await res.json();
  return data.posts as CalendarPost[];
}

/** Directional reach/engagement/growth forecast for the generated calendar. */
export async function postScope(body: ScopeRequest): Promise<ScopeForecast> {
  const res = await fetch("/api/scope", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

/** Generate the still images (story = 1, carousel = N) for one calendar post. */
export async function postCreativeImage(
  body: CreativeImageRequest
): Promise<CreativeImageResponse> {
  const res = await fetch("/api/creative-image", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

/** Upload a product / moodboard reference image and get back a /uploads URL. */
export async function uploadReferenceImage(file: File): Promise<UploadResult> {
  const form = new FormData();
  form.append("file", file);
  const res = await fetch("/api/uploads", { method: "POST", body: form });
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

/** Niche trend report: trending topics, formats, hashtag clusters, conversations. */
export async function postTrends(body: {
  brand_name: string;
  niche: string;
  platforms: string[];
  competitors: string[];
}): Promise<TrendReport> {
  const res = await fetch("/api/trends", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

export interface ReelStreamPayload {
  post_id: string;
  reel_brief: string;
  audience_profile: AudienceProfile;
  render_mode?: "preview" | "dry_run" | "ai_video";
  duration_seconds?: number;
}

/**
 * POST /api/reel — Server-Sent Events stream of the reel pipeline.
 *
 * Calls `onEvent(event, data)` once per parsed SSE block. The pipeline emits:
 *
 *   script_ready  ({status: "generating"|"cached"} then {narration, ...})
 *   image_ready   ({status: ...} then {image_url})
 *   audio_ready   ({status: "skipped"|"native"|"voiceover", message?})
 *   video_ready   ({status: "generating_*"|"cached"|"complete"|"dry_run"|...})
 *   error         ({message})
 *
 * Implementation notes:
 *   - Browsers' built-in EventSource only supports GET, so we hand-roll SSE
 *     parsing on top of fetch + ReadableStream.
 *   - SSE blocks are separated by "\n\n". After the loop ends we flush any
 *     trailing buffer in case the server didn't send a final blank line.
 */
export async function streamReel(
  body: ReelStreamPayload,
  onEvent: (event: string, data: Record<string, unknown>) => void
): Promise<void> {
  const res = await fetch("/api/reel", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(await parseError(res));
  if (!res.body) throw new Error("No response body");
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";

  // Parse one SSE block ("event: ...\ndata: ...") and dispatch to the caller.
  // If the data isn't valid JSON, surface the raw text so the UI can still react.
  function flush(block: string) {
    let ev = "message";
    let dataRaw = "";
    for (const line of block.split("\n")) {
      if (line.startsWith("event:")) ev = line.slice(6).trim();
      else if (line.startsWith("data:")) dataRaw = line.slice(5).trim();
    }
    if (!dataRaw) return;
    try {
      onEvent(ev, JSON.parse(dataRaw) as Record<string, unknown>);
    } catch {
      onEvent(ev, { raw: dataRaw });
    }
  }

  // Stream-decode chunks, split on "\n\n", keep the partial trailing chunk
  // in `buffer` for the next iteration.
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    const chunks = buffer.split("\n\n");
    buffer = chunks.pop() ?? "";
    for (const block of chunks) flush(block);
  }
  // Defensive flush: process any leftover (rare; happens if the server didn't
  // terminate the last event with the spec-mandated blank line).
  buffer += decoder.decode();
  if (buffer.trim()) flush(buffer);
}
