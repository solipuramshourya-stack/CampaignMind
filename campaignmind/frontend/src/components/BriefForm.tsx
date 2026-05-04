/**
 * BriefForm — step 1 of the wizard.
 *
 * Collects brand brief inputs (name, niche, platforms, goal, tone, competitors,
 * sample notes, optional product/moodboard images) and submits them to
 * /api/audience via the context's `runAudience` action.
 *
 * Uploads stream through `/api/uploads` first; the resulting `/uploads/<name>`
 * URLs ride along with the brief so the image generators can use them as
 * visual references later in the pipeline.
 */
import { ChangeEvent, FormEvent, useState } from "react";
import { uploadReferenceImage } from "../api";
import { useCampaign } from "../context/CampaignContext";
import TagInput from "./TagInput";

const PLATFORMS = [
  "Instagram",
  "TikTok",
  "YouTube Shorts",
  "LinkedIn",
] as const;

/** A reference image after a successful upload (URL + original filename). */
type UploadedRef = { url: string; filename?: string };

export default function BriefForm() {
  const { runAudience, loading, error, clearError } = useCampaign();
  const [brandName, setBrandName] = useState("");
  const [niche, setNiche] = useState("");
  const [goal, setGoal] = useState("");
  const [tone, setTone] = useState("");
  const [competitors, setCompetitors] = useState<string[]>([]);
  const [samples, setSamples] = useState("");
  const [selected, setSelected] = useState<string[]>(["Instagram", "TikTok"]);
  const [refs, setRefs] = useState<UploadedRef[]>([]);
  const [uploadBusy, setUploadBusy] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);

  function togglePlatform(p: string) {
    setSelected((prev) =>
      prev.includes(p) ? prev.filter((x) => x !== p) : [...prev, p]
    );
  }

  async function onUpload(e: ChangeEvent<HTMLInputElement>) {
    const files = Array.from(e.target.files ?? []);
    e.target.value = "";
    if (!files.length) return;
    setUploadBusy(true);
    setUploadError(null);
    try {
      const results: UploadedRef[] = [];
      for (const file of files) {
        const r = await uploadReferenceImage(file);
        results.push({ url: r.url, filename: r.filename ?? file.name });
      }
      setRefs((prev) => [...prev, ...results]);
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : String(err));
    } finally {
      setUploadBusy(false);
    }
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    clearError();
    await runAudience({
      brand_name: brandName.trim(),
      niche: niche.trim(),
      platforms: selected.length ? selected : ["Instagram"],
      goal: goal.trim(),
      tone: tone.trim(),
      competitors,
      content_samples: samples.trim() || undefined,
      reference_image_urls: refs.map((r) => r.url),
    });
  }

  return (
    <form
      onSubmit={onSubmit}
      className="mx-auto max-w-2xl space-y-6 rounded-2xl border border-stone-200 bg-white p-8 shadow-sm"
    >
      <div>
        <h2 className="text-lg font-bold text-brand-dark">Brand brief</h2>
        <p className="mt-1 text-sm text-stone-500">
          Tell us about your brand and we'll build an audience profile, content calendar,
          and reels for your campaign.
        </p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <label className="block sm:col-span-2">
          <span className="text-xs font-semibold uppercase tracking-wide text-stone-500">
            Brand name
          </span>
          <input
            required
            className="mt-1 w-full rounded-lg border border-stone-200 px-3 py-2 text-stone-800 outline-none ring-brand/30 focus:ring-2"
            value={brandName}
            onChange={(e) => setBrandName(e.target.value)}
            placeholder="e.g. Verde Kicks"
          />
        </label>
        <label className="block sm:col-span-2">
          <span className="text-xs font-semibold uppercase tracking-wide text-stone-500">
            Niche
          </span>
          <input
            required
            className="mt-1 w-full rounded-lg border border-stone-200 px-3 py-2 outline-none ring-brand/30 focus:ring-2"
            value={niche}
            onChange={(e) => setNiche(e.target.value)}
            placeholder="e.g. sustainable sneakers"
          />
        </label>
      </div>

      <fieldset>
        <legend className="text-xs font-semibold uppercase tracking-wide text-stone-500">
          Platforms
        </legend>
        <div className="mt-2 flex flex-wrap gap-2">
          {PLATFORMS.map((p) => (
            <label
              key={p}
              className={`cursor-pointer rounded-full border px-3 py-1.5 text-sm font-medium transition-colors ${
                selected.includes(p)
                  ? "border-brand bg-emerald-50 text-brand-dark"
                  : "border-stone-200 bg-white text-stone-600 hover:border-stone-300"
              }`}
            >
              <input
                type="checkbox"
                className="sr-only"
                checked={selected.includes(p)}
                onChange={() => togglePlatform(p)}
              />
              {p}
            </label>
          ))}
        </div>
      </fieldset>

      <label className="block">
        <span className="text-xs font-semibold uppercase tracking-wide text-stone-500">
          Campaign goal
        </span>
        <input
          required
          className="mt-1 w-full rounded-lg border border-stone-200 px-3 py-2 outline-none ring-brand/30 focus:ring-2"
          value={goal}
          onChange={(e) => setGoal(e.target.value)}
          placeholder="e.g. awareness for spring launch"
        />
      </label>

      <label className="block">
        <span className="text-xs font-semibold uppercase tracking-wide text-stone-500">
          Tone
        </span>
        <input
          required
          className="mt-1 w-full rounded-lg border border-stone-200 px-3 py-2 outline-none ring-brand/30 focus:ring-2"
          value={tone}
          onChange={(e) => setTone(e.target.value)}
          placeholder="e.g. playful, premium, educational"
        />
      </label>

      <div>
        <span className="text-xs font-semibold uppercase tracking-wide text-stone-500">
          Competitors (optional)
        </span>
        <TagInput
          values={competitors}
          onChange={setCompetitors}
          placeholder="Type a brand and press Enter"
          ariaLabel="Add competitor"
        />
        <p className="mt-1 text-xs text-stone-500">
          Press Enter or comma to add. Backspace removes the last one.
        </p>
      </div>

      <fieldset className="space-y-3">
        <legend className="text-xs font-semibold uppercase tracking-wide text-stone-500">
          Existing content & references (optional)
        </legend>
        <textarea
          rows={3}
          className="w-full rounded-lg border border-stone-200 px-3 py-2 text-sm outline-none ring-brand/30 focus:ring-2"
          value={samples}
          onChange={(e) => setSamples(e.target.value)}
          placeholder="Paste any caption styles, links, or notes that describe how you usually post."
        />
        <div className="rounded-lg border border-dashed border-stone-300 bg-stone-50/60 p-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <p className="text-sm font-semibold text-stone-700">
                Upload product or moodboard images
              </p>
              <p className="text-xs text-stone-500">
                We'll use these as visual references when generating creatives.
              </p>
            </div>
            <label className="cursor-pointer rounded-lg bg-stone-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-black">
              {uploadBusy ? "Uploading…" : "Add images"}
              <input
                type="file"
                accept="image/*"
                multiple
                className="sr-only"
                onChange={(e) => void onUpload(e)}
                disabled={uploadBusy}
              />
            </label>
          </div>
          {uploadError && (
            <p className="mt-2 text-xs font-medium text-red-700">{uploadError}</p>
          )}
          {refs.length > 0 && (
            <ul className="mt-3 grid grid-cols-3 gap-2 sm:grid-cols-4">
              {refs.map((r, i) => (
                <li key={`${r.url}-${i}`} className="relative">
                  <img
                    src={r.url}
                    alt={r.filename ?? `Reference ${i + 1}`}
                    className="aspect-square w-full rounded-lg border border-stone-200 object-cover"
                  />
                  <button
                    type="button"
                    aria-label="Remove image"
                    className="absolute right-1 top-1 rounded-full bg-black/60 px-1.5 text-xs text-white"
                    onClick={() =>
                      setRefs((prev) => prev.filter((_, idx) => idx !== i))
                    }
                  >
                    ×
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      </fieldset>

      {error && (
        <div className="rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">
          {error}
        </div>
      )}

      <button
        type="submit"
        disabled={loading}
        className="w-full rounded-xl bg-brand py-3 font-bold text-white shadow hover:bg-brand-dark disabled:opacity-60"
      >
        {loading ? "Building your audience profile…" : "Build audience profile"}
      </button>
    </form>
  );
}
