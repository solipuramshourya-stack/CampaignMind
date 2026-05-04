/**
 * CampaignContext — single source of truth for the React UI.
 *
 * Holds the brief, the generated audience profile, the calendar posts, the
 * forecast, and the current step in the wizard. Exposes three async actions
 * (`runAudience`, `runCalendar`, `runScope`) that talk to the backend and
 * update the appropriate slice of state.
 *
 * Per-post artifacts (carousel images, reel videos) are owned by the
 * individual PostCard components; this context only holds the shared state.
 */
import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useState,
  type Dispatch,
  type ReactNode,
  type SetStateAction,
} from "react";
import { postAudience, postCalendar, postScope } from "../api";
import type {
  AudienceProfile,
  AudienceRequest,
  CalendarPost,
  ScopeForecast,
} from "../types";

/** Which screen is currently rendered. Drives the top-level <Shell> router. */
export type Step = "brief" | "audience" | "calendar";

type Ctx = {
  step: Step;
  setStep: (s: Step) => void;
  brief: AudienceRequest | null;
  setBrief: (b: AudienceRequest) => void;
  audience: AudienceProfile | null;
  setAudience: Dispatch<SetStateAction<AudienceProfile | null>>;
  calendarPosts: CalendarPost[] | null;
  setCalendarPosts: (p: CalendarPost[] | null) => void;
  scopeForecast: ScopeForecast | null;
  setScopeForecast: (f: ScopeForecast | null) => void;
  durationWeeks: number;
  setDurationWeeks: (n: number) => void;
  postsPerWeek: number;
  setPostsPerWeek: (n: number) => void;
  numReels: number;
  setNumReels: (n: number) => void;
  loading: boolean;
  error: string | null;
  clearError: () => void;
  runAudience: (b: AudienceRequest) => Promise<void>;
  runCalendar: () => Promise<void>;
  runScope: () => Promise<void>;
};

const CampaignContext = createContext<Ctx | null>(null);

export function CampaignProvider({ children }: { children: ReactNode }) {
  const [step, setStep] = useState<Step>("brief");
  const [brief, setBrief] = useState<AudienceRequest | null>(null);
  const [audience, setAudience] = useState<AudienceProfile | null>(null);
  const [calendarPosts, setCalendarPosts] = useState<CalendarPost[] | null>(null);
  const [scopeForecast, setScopeForecast] = useState<ScopeForecast | null>(null);
  const [durationWeeks, setDurationWeeks] = useState(4);
  const [postsPerWeek, setPostsPerWeek] = useState(3);
  const [numReels, setNumReels] = useState(3);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const clearError = useCallback(() => setError(null), []);

  /**
   * Submit the brief, store the audience profile, and advance to the audience
   * screen. Clears any previously generated calendar/scope so they don't
   * leak across brand briefs.
   */
  const runAudience = useCallback(async (b: AudienceRequest) => {
    setLoading(true);
    setError(null);
    try {
      const profile = await postAudience(b);
      setBrief(b);
      setAudience(profile);
      setCalendarPosts(null);
      setScopeForecast(null);
      setStep("audience");
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }, []);

  /** Build the calendar from the current audience + cadence params. */
  const runCalendar = useCallback(async () => {
    if (!audience) return;
    setLoading(true);
    setError(null);
    try {
      const posts = await postCalendar({
        audience_profile: audience,
        duration_weeks: durationWeeks,
        posts_per_week: postsPerWeek,
        num_reels: numReels,
      });
      setCalendarPosts(posts);
      setScopeForecast(null);
      setStep("calendar");
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }, [audience, durationWeeks, postsPerWeek, numReels]);

  /** Generate the campaign-level forecast for the existing calendar. */
  const runScope = useCallback(async () => {
    if (!audience || !calendarPosts?.length) return;
    setLoading(true);
    setError(null);
    try {
      const forecast = await postScope({
        audience_profile: audience,
        posts: calendarPosts,
        duration_weeks: durationWeeks,
        posts_per_week: postsPerWeek,
        num_reels: numReels,
      });
      setScopeForecast(forecast);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }, [audience, calendarPosts, durationWeeks, postsPerWeek, numReels]);

  const value = useMemo(
    () => ({
      step,
      setStep,
      brief,
      setBrief,
      audience,
      setAudience,
      calendarPosts,
      setCalendarPosts,
      scopeForecast,
      setScopeForecast,
      durationWeeks,
      setDurationWeeks,
      postsPerWeek,
      setPostsPerWeek,
      numReels,
      setNumReels,
      loading,
      error,
      clearError,
      runAudience,
      runCalendar,
      runScope,
    }),
    [
      step,
      brief,
      audience,
      calendarPosts,
      scopeForecast,
      durationWeeks,
      postsPerWeek,
      numReels,
      loading,
      error,
      clearError,
      runAudience,
      runCalendar,
      runScope,
    ]
  );

  return (
    <CampaignContext.Provider value={value}>{children}</CampaignContext.Provider>
  );
}

export function useCampaign() {
  const ctx = useContext(CampaignContext);
  if (!ctx) throw new Error("useCampaign outside CampaignProvider");
  return ctx;
}
