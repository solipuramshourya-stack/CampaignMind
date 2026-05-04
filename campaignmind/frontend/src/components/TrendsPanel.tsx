/**
 * TrendsPanel — niche trend analysis card on the audience screen.
 *
 * Fires a single POST /api/trends when the brief identity changes (brand or
 * niche), then renders four sections: trending topics, formats audiences love,
 * hashtag clusters, and what people are saying. Has a Refresh button for
 * re-running the LLM call without changing the brief.
 */
import { useEffect, useState } from "react";
import { postTrends } from "../api";
import type { AudienceRequest, TrendReport } from "../types";

type Props = {
  brief: AudienceRequest | null;
};

export default function TrendsPanel({ brief }: Props) {
  const [report, setReport] = useState<TrendReport | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function load() {
    if (!brief) return;
    setLoading(true);
    setError(null);
    try {
      const r = await postTrends({
        brand_name: brief.brand_name,
        niche: brief.niche,
        platforms: brief.platforms,
        competitors: brief.competitors,
      });
      setReport(r);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (brief && !report) void load();
    // intentionally only when the brief identity changes
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [brief?.brand_name, brief?.niche]);

  if (!brief) return null;

  return (
    <section className="rounded-2xl border border-stone-200 bg-white p-8 shadow-sm">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h3 className="text-lg font-bold text-brand-dark">What's trending in your niche</h3>
          <p className="mt-1 text-sm text-stone-500">
            Topics, formats, and conversations that audiences in {brief.niche} are engaging with.
          </p>
        </div>
        <button
          type="button"
          disabled={loading}
          onClick={() => void load()}
          className="rounded-lg border border-stone-200 px-3 py-1.5 text-xs font-semibold text-stone-700 hover:bg-stone-50 disabled:opacity-60"
        >
          {loading ? "Refreshing…" : "Refresh"}
        </button>
      </div>

      {error && (
        <div className="mt-4 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">
          {error}
        </div>
      )}

      {!report && loading && (
        <p className="mt-6 text-sm text-stone-500">Looking at trends in your niche…</p>
      )}

      {report && (
        <div className="mt-6 grid gap-6 md:grid-cols-2">
          <div>
            <h4 className="text-xs font-bold uppercase tracking-widest text-stone-400">
              Trending topics
            </h4>
            <ul className="mt-3 space-y-2">
              {report.trending_topics.map((t, i) => (
                <li
                  key={`${t.title}-${i}`}
                  className="rounded-xl border border-stone-100 bg-stone-50/80 px-3 py-2"
                >
                  <p className="text-sm font-bold text-stone-800">{t.title}</p>
                  <p className="text-xs text-stone-600">{t.why}</p>
                  {t.platforms.length > 0 && (
                    <p className="mt-1 text-[11px] font-semibold uppercase tracking-wide text-brand">
                      {t.platforms.join(" · ")}
                    </p>
                  )}
                </li>
              ))}
            </ul>
          </div>

          <div>
            <h4 className="text-xs font-bold uppercase tracking-widest text-stone-400">
              Formats audiences love
            </h4>
            <ul className="mt-3 space-y-2">
              {report.trending_formats.map((f, i) => (
                <li
                  key={`${f.name}-${i}`}
                  className="rounded-xl border border-stone-100 bg-stone-50/80 px-3 py-2"
                >
                  <p className="text-sm font-bold text-stone-800">{f.name}</p>
                  <p className="text-xs text-stone-600">{f.why}</p>
                </li>
              ))}
            </ul>
          </div>

          <div>
            <h4 className="text-xs font-bold uppercase tracking-widest text-stone-400">
              Hashtag clusters
            </h4>
            <ul className="mt-3 space-y-2">
              {report.hashtag_clusters.map((c, i) => (
                <li
                  key={`${c.theme}-${i}`}
                  className="rounded-xl border border-stone-100 bg-stone-50/80 px-3 py-2"
                >
                  <p className="text-sm font-bold text-stone-800">{c.theme}</p>
                  <p className="mt-1 font-mono text-xs text-stone-600">
                    {c.tags.join(" ")}
                  </p>
                </li>
              ))}
            </ul>
          </div>

          <div>
            <h4 className="text-xs font-bold uppercase tracking-widest text-stone-400">
              What people are saying
            </h4>
            <ul className="mt-3 space-y-2 text-sm text-stone-700">
              {report.audience_conversations.map((c, i) => (
                <li key={i} className="rounded-lg bg-stone-50 px-3 py-2">
                  {c}
                </li>
              ))}
            </ul>
          </div>
        </div>
      )}
    </section>
  );
}
