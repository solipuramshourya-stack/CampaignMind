/**
 * AudiencePanel — step 2 of the wizard.
 *
 * Renders the AudienceProfile in editable form, drops in the TrendsPanel
 * (which fires its own /api/trends call), and exposes the calendar parameter
 * controls (duration, posts/week, reels). Hitting "Build content calendar"
 * advances to step 3 via `runCalendar`.
 */
import { useCampaign } from "../context/CampaignContext";
import type { AudienceProfile, PrimaryAudience, SecondaryAudience } from "../types";
import TagInput from "./TagInput";
import TrendsPanel from "./TrendsPanel";

/** The LLM occasionally returns secondary_audience as a single string; render either shape. */
function SecondaryBlock({ s }: { s: SecondaryAudience | string }) {
  if (typeof s === "string") {
    return <p className="text-sm text-stone-600">{s}</p>;
  }
  return (
    <div className="space-y-1 text-sm text-stone-600">
      <p>{s.description}</p>
      {s.notes ? <p className="text-stone-500">{s.notes}</p> : null}
    </div>
  );
}

function EditablePrimary({
  pa,
  onChange,
}: {
  pa: PrimaryAudience;
  onChange: (next: PrimaryAudience) => void;
}) {
  return (
    <div className="grid gap-3 sm:grid-cols-2">
      <label className="text-sm">
        <span className="font-medium text-stone-700">Age</span>
        <input
          className="mt-1 w-full rounded border border-stone-200 px-2 py-1.5"
          value={pa.age}
          onChange={(e) => onChange({ ...pa, age: e.target.value })}
        />
      </label>
      <label className="text-sm">
        <span className="font-medium text-stone-700">Gender</span>
        <input
          className="mt-1 w-full rounded border border-stone-200 px-2 py-1.5"
          value={pa.gender}
          onChange={(e) => onChange({ ...pa, gender: e.target.value })}
        />
      </label>
      <div className="col-span-full text-sm">
        <span className="font-medium text-stone-700">Interests</span>
        <TagInput
          values={pa.interests}
          onChange={(next) => onChange({ ...pa, interests: next })}
          placeholder="Type an interest and press Enter"
          ariaLabel="Add interest"
        />
      </div>
      <div className="col-span-full text-sm">
        <span className="font-medium text-stone-700">Pain points</span>
        <TagInput
          values={pa.pain_points}
          onChange={(next) => onChange({ ...pa, pain_points: next })}
          placeholder="Type a pain point and press Enter"
          ariaLabel="Add pain point"
        />
      </div>
    </div>
  );
}

function patchAudience(
  base: AudienceProfile,
  patch: Partial<AudienceProfile>
): AudienceProfile {
  return { ...base, ...patch };
}

export default function AudiencePanel() {
  const {
    audience,
    setAudience,
    brief,
    runCalendar,
    loading,
    error,
    clearError,
    setStep,
    durationWeeks,
    setDurationWeeks,
    postsPerWeek,
    setPostsPerWeek,
    numReels,
    setNumReels,
  } = useCampaign();

  if (!audience) return null;

  function update(fn: (a: AudienceProfile) => AudienceProfile) {
    setAudience((prev) => (prev ? fn(prev) : prev));
  }

  return (
    <div className="mx-auto max-w-4xl space-y-8">
      <div className="rounded-2xl border border-stone-200 bg-white p-8 shadow-sm">
        <h2 className="text-lg font-bold text-brand-dark">Your audience</h2>
        <p className="mt-1 text-sm text-stone-500">
          Edit anything that doesn't quite fit, then choose your calendar settings below.
        </p>

        <div className="mt-6 space-y-8">
          <section>
            <h3 className="text-sm font-bold uppercase tracking-wide text-stone-400">
              Primary audience
            </h3>
            <div className="mt-3">
              <EditablePrimary
                pa={audience.primary_audience}
                onChange={(pa) => update((a) => patchAudience(a, { primary_audience: pa }))}
              />
            </div>
          </section>

          <section>
            <h3 className="text-sm font-bold uppercase tracking-wide text-stone-400">
              Secondary audience
            </h3>
            <div className="mt-2">
              <SecondaryBlock s={audience.secondary_audience} />
            </div>
          </section>

          <section>
            <h3 className="text-sm font-bold uppercase tracking-wide text-stone-400">
              Recommended platforms
            </h3>
            <ul className="mt-3 space-y-3">
              {audience.recommended_platforms.map((r, i) => (
                <li
                  key={`${r.platform}-${i}`}
                  className="rounded-xl border border-stone-100 bg-stone-50/80 px-4 py-3"
                >
                  <div className="flex flex-wrap items-baseline justify-between gap-2">
                    <span className="font-bold text-stone-800">{r.platform}</span>
                    {r.fit_score != null && (
                      <span className="text-xs font-semibold text-brand">
                        Fit {r.fit_score}
                      </span>
                    )}
                  </div>
                  <p className="mt-1 text-sm text-stone-600">{r.rationale}</p>
                </li>
              ))}
            </ul>
          </section>

          <section>
            <h3 className="text-sm font-bold uppercase tracking-wide text-stone-400">
              Content format mix
            </h3>
            <pre className="mt-2 overflow-x-auto rounded-lg bg-stone-900 p-4 text-xs text-emerald-100">
              {JSON.stringify(audience.content_format_mix, null, 2)}
            </pre>
          </section>

          <label className="block">
            <span className="text-sm font-bold text-stone-700">Tone guide</span>
            <textarea
              rows={5}
              className="mt-2 w-full rounded-lg border border-stone-200 px-3 py-2 text-sm"
              value={audience.tone_guide}
              onChange={(e) =>
                update((a) => patchAudience(a, { tone_guide: e.target.value }))
              }
            />
            <p className="mt-2 rounded-lg bg-stone-50 px-3 py-2 text-xs leading-relaxed text-stone-600">
              <span className="font-semibold text-stone-700">Why this tone: </span>
              {audience.tone_rationale ||
                "This tone is chosen to match the campaign goal, audience expectations, and niche context."}
            </p>
          </label>

          <label className="block">
            <span className="text-sm font-bold text-stone-700">Posting frequency</span>
            <input
              className="mt-2 w-full rounded-lg border border-stone-200 px-3 py-2 text-sm"
              value={audience.posting_frequency}
              onChange={(e) =>
                update((a) => patchAudience(a, { posting_frequency: e.target.value }))
              }
            />
            <p className="mt-2 rounded-lg bg-stone-50 px-3 py-2 text-xs leading-relaxed text-stone-600">
              <span className="font-semibold text-stone-700">Why this cadence: </span>
              {audience.posting_frequency_rationale ||
                "This cadence balances consistent reach with the effort required to produce quality posts."}
            </p>
          </label>

          <section>
            <h3 className="text-sm font-bold text-stone-700">Competitor gaps</h3>
            <p className="mt-1 text-xs text-stone-500">
              Where competitors are weak so your campaign can stand out.
            </p>
            <div className="mt-2">
              <TagInput
                values={audience.competitor_gaps}
                onChange={(next) =>
                  update((a) => patchAudience(a, { competitor_gaps: next }))
                }
                placeholder="Type a gap and press Enter"
                ariaLabel="Add competitor gap"
              />
            </div>
          </section>
        </div>
      </div>

      <TrendsPanel brief={brief} />

      <div className="rounded-2xl border border-stone-200 bg-white p-8 shadow-sm">
        <h3 className="text-lg font-bold text-brand-dark">Content calendar settings</h3>
        <p className="mt-1 text-sm text-stone-500">
          Choose how long the campaign runs, how often you'll post, and how many reels to include.
        </p>
        <div className="mt-6 grid gap-4 sm:grid-cols-3">
          <label className="text-sm">
            <span className="font-medium text-stone-700">Duration (weeks)</span>
            <input
              type="number"
              min={1}
              max={4}
              className="mt-1 w-full rounded-lg border border-stone-200 px-3 py-2"
              value={durationWeeks}
              onChange={(e) => setDurationWeeks(Number(e.target.value))}
            />
          </label>
          <label className="text-sm">
            <span className="font-medium text-stone-700">Posts per week</span>
            <input
              type="number"
              min={1}
              max={14}
              className="mt-1 w-full rounded-lg border border-stone-200 px-3 py-2"
              value={postsPerWeek}
              onChange={(e) => setPostsPerWeek(Number(e.target.value))}
            />
          </label>
          <label className="text-sm">
            <span className="font-medium text-stone-700">Reels in campaign</span>
            <input
              type="number"
              min={1}
              max={5}
              className="mt-1 w-full rounded-lg border border-stone-200 px-3 py-2"
              value={numReels}
              onChange={(e) => setNumReels(Number(e.target.value))}
            />
          </label>
        </div>

        <p className="mt-4 rounded-lg bg-stone-50 px-3 py-2 text-xs leading-relaxed text-stone-600">
          <span className="font-semibold text-stone-700">Why this number of posts: </span>
          {durationWeeks} week{durationWeeks === 1 ? "" : "s"} × {postsPerWeek} post
          {postsPerWeek === 1 ? "" : "s"} per week = {durationWeeks * postsPerWeek} total
          posts. That gives the campaign enough repetition to learn what works while keeping
          production realistic; {numReels} reel{numReels === 1 ? "" : "s"} focus the most
          expensive video effort on high-impact posts.
        </p>

        {error && (
          <div className="mt-4 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">
            {error}
          </div>
        )}

        <div className="mt-6 flex flex-wrap gap-3">
          <button
            type="button"
            className="rounded-xl border border-stone-200 px-5 py-2.5 font-semibold text-stone-700 hover:bg-stone-50"
            onClick={() => {
              clearError();
              setStep("brief");
            }}
          >
            ← Edit brief
          </button>
          <button
            type="button"
            disabled={loading}
            onClick={() => {
              clearError();
              void runCalendar();
            }}
            className="rounded-xl bg-brand px-6 py-2.5 font-bold text-white shadow hover:bg-brand-dark disabled:opacity-60"
          >
            {loading ? "Building calendar…" : "Build content calendar"}
          </button>
        </div>
      </div>
    </div>
  );
}
