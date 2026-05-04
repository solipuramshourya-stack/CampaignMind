/**
 * App shell + step router.
 *
 * The CampaignProvider holds the global state (brief, audience, calendar,
 * scope, loading flags). The Shell reads the current `step` and swaps which
 * top-level screen is mounted. We also smooth-scroll to the top whenever the
 * step changes so the user doesn't land halfway down the new screen.
 */
import { useEffect } from "react";
import BriefForm from "./components/BriefForm";
import AudiencePanel from "./components/AudiencePanel";
import CalendarGrid from "./components/CalendarGrid";
import { CampaignProvider, useCampaign } from "./context/CampaignContext";

function Shell() {
  const { step } = useCampaign();

  // Reset scroll on every step change.
  useEffect(() => {
    window.scrollTo({ top: 0, behavior: "smooth" });
  }, [step]);

  return (
    <div className="min-h-screen pb-20">
      <header className="border-b border-stone-200 bg-white/90 backdrop-blur">
        <div className="mx-auto flex max-w-4xl flex-col gap-2 px-4 py-10 sm:px-6">
          <p className="text-xs font-bold uppercase tracking-[0.2em] text-brand">
            CampaignMind
          </p>
          <h1 className="text-4xl font-black tracking-tight text-stone-900">
            Plan, create, and ship a full campaign
          </h1>
          <p className="max-w-xl text-stone-500">
            Tell us about your brand. We'll build your audience, surface what's trending,
            plan a content calendar, and generate the reels for you.
          </p>
          <nav className="mt-4 flex gap-2 text-xs font-bold uppercase tracking-wide text-stone-400">
            <StepDot active={step === "brief"} label="Brand brief" />
            <span aria-hidden>→</span>
            <StepDot active={step === "audience"} label="Audience & trends" />
            <span aria-hidden>→</span>
            <StepDot active={step === "calendar"} label="Calendar & reels" />
          </nav>
        </div>
      </header>

      <main className="mx-auto max-w-4xl px-4 pt-10 sm:px-6">
        {step === "brief" && <BriefForm />}
        {step === "audience" && <AudiencePanel />}
        {step === "calendar" && <CalendarGrid />}
      </main>
    </div>
  );
}

function StepDot({ active, label }: { active: boolean; label: string }) {
  return (
    <span
      className={
        active
          ? "text-brand-dark"
          : "text-stone-300"
      }
    >
      {label}
    </span>
  );
}

export default function App() {
  return (
    <CampaignProvider>
      <Shell />
    </CampaignProvider>
  );
}
