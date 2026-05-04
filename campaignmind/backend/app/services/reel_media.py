"""
Low-level media helpers used by the reel pipeline and by image generation.

Image generation:
  - dalle3_vertical_png_url   primary anchor frame for reels (returns a public
                              HTTPS URL Atlas can fetch directly).
  - gpt_image_to_uploads      higher-fidelity OpenAI gpt-image-1, with optional
                              reference-image inputs. Saves to /uploads/ and
                              returns a relative URL the browser can render.
                              Used by carousel/story images.

Video generation:
  - build_atlas_seedance_payload  build the JSON body for Atlas Cloud Seedance.
  - run_atlas_seedance_video      submit + poll + download.
  - create_ffmpeg_preview_video   free local zoom-pan over the anchor image
                                  (the "preview" render_mode).

Audio (kept for completeness; Seedance 2.0 generates audio natively, so the
default reel pipeline does NOT call ElevenLabs):
  - pick_elevenlabs_voice_id
  - elevenlabs_tts_to_mp3
  - mux_video_with_audio

Legacy Replicate Seedance helper (run_seedance_i2v) is also kept as an
alternative provider; not wired into the default pipeline.

Tunables (env):
  OPENAI_IMAGE_MODEL            default "gpt-image-1"
  ATLASCLOUD_API_KEY            required for ai_video render mode
  ATLASCLOUD_API_BASE           default "https://api.atlascloud.ai"
  ATLAS_SEEDANCE_I2V_MODEL      default "bytedance/seedance-2.0/image-to-video"
  ATLAS_SEEDANCE_T2V_MODEL      default "bytedance/seedance-2.0/text-to-video"
  ELEVENLABS_API_KEY / VOICE_*  only needed if you re-enable the TTS path
  REPLICATE_API_TOKEN           only needed for the legacy Replicate path
"""

from __future__ import annotations

import os
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any

import httpx


# Prepended to DALL·E / gpt-image prompts. Kept short and "advertising safe" — long
# anatomical checklists (fingers, lips, skin detail) + beauty/cosmetic briefs often
# trip OpenAI image content filters on reel anchor frames.
IMAGE_QUALITY_GUARDRAIL = (
    "Photorealistic commercial advertising still, vertical 9:16. "
    "Natural lighting, clean composition, brand-appropriate. "
    "People and products look natural with believable proportions. "
    "No overlaid text, watermarks, logos, captions, or UI in the frame."
)

# Lighter guardrail used when the first DALL·E request hits a content-policy block.
_DALLE_POLICY_RETRY_GUARDRAIL = (
    "Professional brand advertising photograph, vertical 9:16, well lit, social-media safe. "
    "No text, logos, or watermarks in the image."
)


def _is_openai_image_content_policy_error(exc: BaseException) -> bool:
    """True when OpenAI Images returns a content / moderation block (400)."""
    if getattr(exc, "code", None) == "content_policy_violation":
        return True
    low = str(exc).lower()
    if "content_policy" in low or "content filter" in low or "blocked by our content filters" in low:
        return True
    body = getattr(exc, "body", None)
    if isinstance(body, dict):
        err = body.get("error") or {}
        if err.get("code") == "content_policy_violation":
            return True
        if err.get("type") == "image_generation_user_error":
            return True
    return False


def _dalle3_prompt_attempts(visual_description: str) -> list[str]:
    """
    Build a few decreasingly heavy prompts. Reels often fail on attempt #1 when the
    script model packs clinical/beauty language; shorter retries usually pass.
    """
    v = (visual_description or "").strip()
    if not v:
        v = "A simple product-focused vertical photograph with neutral background."

    primary = f"{IMAGE_QUALITY_GUARDRAIL}\n\n{v}"[:4000]
    lighter = f"{_DALLE_POLICY_RETRY_GUARDRAIL}\n\n{v}"[:4000]
    truncated = f"{_DALLE_POLICY_RETRY_GUARDRAIL}\n\n{v[:700]}"[:4000]
    # Last resort: one short director-style line (first sentence + topic gist).
    head = v.split(".")[0][:320].strip() or v[:320]
    minimal = (
        f"{_DALLE_POLICY_RETRY_GUARDRAIL}\n\n"
        f"Single hero shot for a social ad: {head}"
    )[:4000]

    out: list[str] = []
    seen: set[str] = set()
    for p in (primary, lighter, truncated, minimal):
        if p not in seen:
            seen.add(p)
            out.append(p)
    return out


def dalle3_vertical_png_url(visual_description: str) -> str:
    """DALL-E 3 vertical image. Returns a public HTTPS URL usable by Atlas Cloud."""
    from openai import OpenAI

    if not os.environ.get("OPENAI_API_KEY"):
        raise RuntimeError("OPENAI_API_KEY is required for image generation.")

    client = OpenAI()
    last: Exception | None = None
    for prompt in _dalle3_prompt_attempts(visual_description):
        try:
            out = client.images.generate(
                model="dall-e-3",
                prompt=prompt,
                size="1024x1792",
                quality="hd",
                n=1,
            )
            url = out.data[0].url
            if not url:
                raise RuntimeError("Image generation returned no URL")
            return url
        except Exception as e:
            last = e
            if _is_openai_image_content_policy_error(e):
                continue
            raise

    raise RuntimeError(
        "The reel still frame was blocked by the image generator's safety rules. "
        "Try shortening or rephrasing the reel brief (avoid clinical or sensitive wording), then generate again."
    ) from last


def _uploads_dir() -> Path:
    d = Path(
        os.environ.get(
            "UPLOAD_STORAGE_DIR",
            str(Path(__file__).resolve().parent.parent / "var" / "uploads"),
        )
    )
    d.mkdir(parents=True, exist_ok=True)
    return d


def _resolve_local_upload(ref_url: str) -> Path | None:
    """Map '/uploads/<name>' (or full http URL pointing to it) to a local file path."""
    name = ref_url.rsplit("/uploads/", 1)[-1]
    if not name or name == ref_url:
        return None
    candidate = _uploads_dir() / name
    return candidate if candidate.exists() else None


def gpt_image_to_uploads(
    visual_description: str,
    reference_image_urls: list[str] | None = None,
) -> str:
    """
    Generate a higher-fidelity image with gpt-image-1 and save it under
    /uploads/<name>.png so the browser can render it. When reference URLs are
    supplied (and resolve to files we already host), use the OpenAI image-edit
    endpoint so the output keeps brand/product consistency.

    Falls back to DALL-E 3 if gpt-image-1 is not enabled on the account.
    """
    import base64
    import sys

    from openai import OpenAI

    if not os.environ.get("OPENAI_API_KEY"):
        raise RuntimeError("OPENAI_API_KEY is required for image generation.")

    prompt = f"{IMAGE_QUALITY_GUARDRAIL}\n\n{visual_description.strip()}"[:3900]
    client = OpenAI()
    out_dir = _uploads_dir()
    model = os.environ.get("OPENAI_IMAGE_MODEL", "gpt-image-1")

    refs: list[Path] = []
    for u in reference_image_urls or []:
        p = _resolve_local_upload(u)
        if p is not None:
            refs.append(p)
        if len(refs) >= 4:
            break

    try:
        if refs:
            handles = [open(p, "rb") for p in refs]
            try:
                out = client.images.edit(
                    model=model,
                    image=handles if len(handles) > 1 else handles[0],
                    prompt=prompt,
                    size="1024x1536",
                    n=1,
                )
            finally:
                for h in handles:
                    h.close()
        else:
            out = client.images.generate(
                model=model,
                prompt=prompt,
                size="1024x1536",
                n=1,
            )

        first = out.data[0]
        b64 = getattr(first, "b64_json", None)
        if not b64:
            url = getattr(first, "url", None)
            if url:
                return url
            raise RuntimeError("Image API returned neither b64_json nor url")
        name = f"img_{int(time.time() * 1000)}.png"
        (out_dir / name).write_bytes(base64.b64decode(b64))
        return f"/uploads/{name}"
    except Exception as e:
        print(
            f"[creative-images] gpt-image-1 failed ({e!s}); falling back to DALL-E 3",
            file=sys.stderr,
            flush=True,
        )
        return dalle3_vertical_png_url(visual_description)


def download_file(url: str, dest: Path) -> None:
    """
    Download a remote file to disk via httpx. Used to mirror DALL-E images
    into /uploads/ and to grab finished mp4s from Atlas/Replicate.
    """
    dest.parent.mkdir(parents=True, exist_ok=True)
    with httpx.Client(timeout=120.0) as client:
        r = client.get(url)
        r.raise_for_status()
        dest.write_bytes(r.content)


# ---------------------------------------------------------------------------
# Audio (ElevenLabs) — kept for completeness; not used in the default pipeline
# because Seedance 2.0 generates native audio in the same pass.
# ---------------------------------------------------------------------------


def pick_elevenlabs_voice_id(tone_guide: str) -> str:
    """Map tone_guide text to a voice id (env overrides per PRD-style buckets)."""
    t = (tone_guide or "").lower()
    default = os.environ.get("ELEVENLABS_VOICE_ID")
    if not default:
        raise RuntimeError(
            "Set ELEVENLABS_VOICE_ID in .env (ElevenLabs voice id for narration)."
        )
    if any(k in t for k in ("playful", "gen z", "gen-z")):
        return os.environ.get("ELEVENLABS_VOICE_PLAYFUL", default)
    if any(k in t for k in ("luxury", "premium", "authoritative")):
        return os.environ.get("ELEVENLABS_VOICE_PREMIUM", default)
    if any(k in t for k in ("education", "b2b", "professional")):
        return os.environ.get("ELEVENLABS_VOICE_EDU", default)
    if any(k in t for k in ("wellness", "lifestyle", "soft", "calm")):
        return os.environ.get("ELEVENLABS_VOICE_LIFESTYLE", default)
    return default


def elevenlabs_tts_to_mp3(text: str, voice_id: str, out_mp3: Path) -> None:
    """Render `text` as an mp3 using ElevenLabs. Voice is selected upstream."""
    if not os.environ.get("ELEVENLABS_API_KEY"):
        raise RuntimeError("ELEVENLABS_API_KEY is not set.")
    model = os.environ.get("ELEVENLABS_MODEL_ID", "eleven_multilingual_v2")
    out_mp3.parent.mkdir(parents=True, exist_ok=True)
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
    with httpx.Client(timeout=120.0) as client:
        r = client.post(
            url,
            headers={
                "xi-api-key": os.environ["ELEVENLABS_API_KEY"],
                "Accept": "audio/mpeg",
                "Content-Type": "application/json",
            },
            json={"text": text, "model_id": model},
        )
        r.raise_for_status()
        out_mp3.write_bytes(r.content)


def ffprobe_duration_seconds(path: Path) -> float:
    """Return the duration of an audio/video file in seconds via ffprobe."""
    try:
        out = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(path),
            ],
            check=True,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError as e:
        raise RuntimeError(
            "ffprobe/ffmpeg not found. Install ffmpeg (e.g. brew install ffmpeg)."
        ) from e
    return float(out.stdout.strip() or 0.0)


def mux_video_with_audio(video_mp4: Path, audio_mp3: Path, out_mp4: Path) -> None:
    """Replace mux: video stream from first input, audio from narration MP3."""
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    try:
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(video_mp4),
                "-i",
                str(audio_mp3),
                "-map",
                "0:v:0",
                "-map",
                "1:a:0",
                "-c:v",
                "copy",
                "-c:a",
                "aac",
                "-shortest",
                str(out_mp4),
            ],
            check=True,
            capture_output=True,
        )
    except subprocess.CalledProcessError as e:
        err = (e.stderr or b"").decode("utf-8", errors="replace")[:800]
        raise RuntimeError(f"ffmpeg mux failed: {err}") from e


# ---------------------------------------------------------------------------
# Atlas Cloud Seedance (image-to-video and text-to-video)
# ---------------------------------------------------------------------------


# Prepended to every Atlas Seedance prompt. This is the single biggest knob for
# avoiding the "looks animated/cartoon" failure mode that plagued earlier
# versions of the pipeline.
_VIDEO_STYLE_GUARD = (
    "Live-action photoreal cinematic footage shot on a real camera (35mm or 50mm lens, "
    "natural depth of field). Realistic real-world surfaces: human skin, hair, fabric, glass, "
    "metal, plastic, ceramic, liquid, food, makeup textures — whatever the scene calls for. "
    "Real-world lighting and physics. Realistic real-world scale and proportions: "
    "props, products, and people are sized as they would be in real life. "
    "No surreal staging, no oversized props, no objects floating, no people standing on top of "
    "boxes/products, no impossible compositions. The set should look like a real photograph of a "
    "real moment, not an art installation. "
    "NOT animation, NOT cartoon, NOT anime, NOT 3D render, NOT stylized illustration, NOT motion graphics, "
    "NOT video-game-style, NOT CGI-looking. Realistic micro-motion only (subtle hand movement, "
    "facial expression, breath, eye blinks, product motion). No exaggerated camera moves, "
    "no animated camera arcs, no warping. "
    "English-language voiceover only, spoken in clear American English. "
    "All vocals, lyrics, and ambient speech must be in English. "
    "No foreign-language audio, no non-English chants, no other-language background music with lyrics. "
)
# Backwards-compatible alias for any legacy imports.
_ENGLISH_AUDIO_GUARD = _VIDEO_STYLE_GUARD


def build_atlas_seedance_payload(
    *,
    prompt: str,
    duration_sec: int,
    image_url: str | None = None,
    model: str | None = None,
) -> dict[str, Any]:
    """
    Build the JSON body for Atlas Cloud /api/v1/model/generateVideo. Picks the
    image-to-video model when `image_url` is given, text-to-video otherwise.

    The prompt is wrapped in `_VIDEO_STYLE_GUARD` to force live-action photoreal
    output and English-only audio. Duration is clamped to [4, 12] seconds.
    """
    duration_sec = max(4, min(duration_sec, 12))
    enriched_prompt = (_VIDEO_STYLE_GUARD + prompt.strip())[:5000]
    payload: dict[str, Any] = {
        "model": model
        or (
            os.environ.get("ATLAS_SEEDANCE_I2V_MODEL")
            if image_url
            else os.environ.get("ATLAS_SEEDANCE_T2V_MODEL")
        )
        or (
            "bytedance/seedance-2.0/image-to-video"
            if image_url
            else "bytedance/seedance-2.0/text-to-video"
        ),
        "prompt": enriched_prompt,
        "duration": duration_sec,
        "fps": 24,
        "width": 720,
        "height": 1280,
    }
    if image_url:
        payload["image"] = image_url
    return payload


def run_atlas_seedance_video(
    *,
    prompt: str,
    duration_sec: int,
    out_mp4: Path,
    image_url: str | None = None,
    model: str | None = None,
) -> None:
    """
    Paid Atlas Cloud Seedance call. Submits a generation job, polls the
    prediction endpoint until it succeeds/fails, then downloads the resulting
    mp4 to `out_mp4`. Keep this gated behind the explicit ai_video render mode.

    Raises RuntimeError on missing key, HTTP error, timeout (15 min), or any
    non-success terminal status.
    """
    if not os.environ.get("ATLASCLOUD_API_KEY"):
        raise RuntimeError("ATLASCLOUD_API_KEY is not set (Atlas Cloud API).")

    token = os.environ["ATLASCLOUD_API_KEY"]
    payload = build_atlas_seedance_payload(
        prompt=prompt,
        duration_sec=duration_sec,
        image_url=image_url,
        model=model,
    )
    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }
    base = os.environ.get("ATLASCLOUD_API_BASE", "https://api.atlascloud.ai").rstrip("/")
    generate_url = f"{base}/api/v1/model/generateVideo"

    with httpx.Client(timeout=120.0) as client:
        r = client.post(generate_url, headers=headers, json=payload)
        try:
            r.raise_for_status()
        except httpx.HTTPStatusError as e:
            raise RuntimeError(f"Atlas Cloud generation failed: {r.text[:800]}") from e

        response = r.json()
        prediction = response.get("data") if isinstance(response.get("data"), dict) else response
        prediction_id = prediction.get("id")
        if not prediction_id:
            raise RuntimeError(f"Atlas Cloud did not return a prediction id: {response!r}")

        poll_url = f"{base}/api/v1/model/prediction/{prediction_id}"
        deadline = time.monotonic() + 900

        while prediction.get("status") not in {"completed", "succeeded", "failed", "canceled"}:
            if time.monotonic() > deadline:
                raise RuntimeError("Atlas Cloud prediction timed out.")
            time.sleep(3)
            r = client.get(poll_url, headers={"Authorization": f"Bearer {token}"})
            try:
                r.raise_for_status()
            except httpx.HTTPStatusError as e:
                raise RuntimeError(f"Atlas Cloud polling failed: {r.text[:800]}") from e
            response = r.json()
            prediction = response.get("data") if isinstance(response.get("data"), dict) else response

    status = prediction.get("status")
    if status not in {"completed", "succeeded"}:
        raise RuntimeError(
            f"Atlas Cloud prediction {status or 'did not succeed'}: "
            f"{prediction.get('error') or prediction}"
        )

    outputs = prediction.get("outputs") or []
    url = outputs[0] if outputs else prediction.get("output")
    if not isinstance(url, str) or not url.startswith("http"):
        raise RuntimeError(f"Unexpected Atlas Cloud output: {prediction!r}")

    download_file(url, out_mp4)


# ---------------------------------------------------------------------------
# Local ffmpeg preview (free, silent, used in render_mode="preview")
# ---------------------------------------------------------------------------


def create_ffmpeg_preview_video(
    *,
    image_url: str,
    duration_sec: int,
    out_mp4: Path,
    local_image_path: Path | None = None,
) -> None:
    """
    Cheap local preview: a static anchor image rendered as a vertical 9:16 mp4
    with a subtle ken-burns-style zoom-pan via ffmpeg's `zoompan` filter.

    Prefers `local_image_path` when supplied (avoids a network fetch and stays
    valid even if the original DALL-E URL has expired). Falls back to
    `download_file(image_url, ...)` otherwise.
    """
    duration_sec = max(4, min(duration_sec, 12))
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        image_path = Path(tmp) / "frame.png"
        if local_image_path is not None and local_image_path.exists():
            image_path.write_bytes(local_image_path.read_bytes())
        else:
            download_file(image_url, image_path)
        vf = (
            "scale=1080:1920:force_original_aspect_ratio=increase,"
            "crop=1080:1920,"
            f"zoompan=z='min(zoom+0.0015,1.08)':d={duration_sec * 30}:"
            "s=1080x1920:fps=30,"
            "format=yuv420p"
        )
        try:
            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-loop",
                    "1",
                    "-i",
                    str(image_path),
                    "-t",
                    str(duration_sec),
                    "-vf",
                    vf,
                    "-an",
                    "-movflags",
                    "+faststart",
                    str(out_mp4),
                ],
                check=True,
                capture_output=True,
            )
        except FileNotFoundError as e:
            raise RuntimeError(
                "ffmpeg not found. Install ffmpeg (e.g. brew install ffmpeg)."
            ) from e
        except subprocess.CalledProcessError as e:
            err = (e.stderr or b"").decode("utf-8", errors="replace")[:800]
            raise RuntimeError(f"ffmpeg preview render failed: {err}") from e


# ---------------------------------------------------------------------------
# Legacy Replicate Seedance path — kept as an alternative provider.
# Not wired into the default pipeline (Atlas Cloud is the active provider).
# ---------------------------------------------------------------------------


def run_seedance_i2v(
    *,
    image_url: str,
    prompt: str,
    duration_sec: int,
    out_mp4: Path,
) -> None:
    """
    Image-to-video via Replicate Seedance 2.0.
    Model + input schema can vary; override with REPLICATE_SEEDANCE_MODEL.

    Kept as an option in case Atlas is unavailable; the default reel pipeline
    calls `run_atlas_seedance_video` instead.
    """
    if not os.environ.get("REPLICATE_API_TOKEN"):
        raise RuntimeError("REPLICATE_API_TOKEN is not set (Replicate API).")

    model = os.environ.get("REPLICATE_SEEDANCE_MODEL", "bytedance/seedance-2.0")
    duration_sec = max(3, min(duration_sec, 12))

    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    # Replicate accepts image URL; duration/aspect vary by model version.
    inp: dict = {
        "prompt": prompt[:5000],
        "image": image_url,
        "duration": duration_sec,
        "aspect_ratio": "9:16",
    }

    token = os.environ["REPLICATE_API_TOKEN"]
    try:
        owner, model_name = model.split("/", 1)
    except ValueError as e:
        raise RuntimeError(
            "REPLICATE_SEEDANCE_MODEL must look like 'owner/model', "
            f"got {model!r}."
        ) from e

    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Prefer": "wait=60",
    }
    create_url = f"https://api.replicate.com/v1/models/{owner}/{model_name}/predictions"

    with httpx.Client(timeout=120.0) as client:
        r = client.post(create_url, headers=headers, json={"input": inp})
        try:
            r.raise_for_status()
        except httpx.HTTPStatusError as e:
            raise RuntimeError(f"Replicate prediction failed: {r.text[:800]}") from e

        prediction = r.json()
        get_url = prediction.get("urls", {}).get("get")
        deadline = time.monotonic() + 900

        while prediction.get("status") not in {"succeeded", "failed", "canceled"}:
            if not get_url:
                raise RuntimeError(f"Replicate did not return a polling URL: {prediction!r}")
            if time.monotonic() > deadline:
                raise RuntimeError("Replicate prediction timed out.")
            time.sleep(5)
            r = client.get(get_url, headers={"Authorization": f"Bearer {token}"})
            try:
                r.raise_for_status()
            except httpx.HTTPStatusError as e:
                raise RuntimeError(f"Replicate polling failed: {r.text[:800]}") from e
            prediction = r.json()

    status = prediction.get("status")
    if status != "succeeded":
        raise RuntimeError(
            f"Replicate prediction {status or 'did not succeed'}: "
            f"{prediction.get('error') or prediction}"
        )

    raw = prediction.get("output")

    url: str | None = None
    if isinstance(raw, str) and raw.startswith("http"):
        url = raw
    elif isinstance(raw, (list, tuple)) and raw:
        last = raw[-1]
        url = str(last) if isinstance(last, str) else getattr(last, "url", None) or str(last)
    elif isinstance(raw, dict) and raw.get("url"):
        url = str(raw["url"])
    else:
        try:
            parts = list(raw)
            if parts:
                last = parts[-1]
                url = str(last) if isinstance(last, str) else str(last)
        except TypeError:
            url = None

    if not url or not url.startswith("http"):
        raise RuntimeError(
            f"Unexpected Replicate output for {model}. "
            f"Check REPLICATE_SEEDANCE_MODEL and API. Raw: {type(raw)!r}"
        )

    download_file(url, out_mp4)
