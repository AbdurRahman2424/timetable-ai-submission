import type { Solver } from "../types";

export interface RecentRun {
  run_id: string;
  solver?: Solver | "repair";
  dataset?: string;
  label?: string;
  created_at: number;
  best_hard?: number | null;
  best_soft?: number | null;
}

const STORAGE_KEY = "timetable-ai.recent-runs";
const MAX_RUNS = 12;

/** Fired in the same tab whenever the recent-runs list changes. */
export const RECENT_RUNS_EVENT = "timetable-ai:recent-runs";

export function loadRecentRuns(): RecentRun[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed.filter(
      (item): item is RecentRun =>
        !!item && typeof item === "object" && typeof (item as RecentRun).run_id === "string",
    );
  } catch {
    return [];
  }
}

export function rememberRun(run: Omit<RecentRun, "created_at"> & { created_at?: number }): RecentRun[] {
  const entry: RecentRun = { ...run, created_at: run.created_at ?? Date.now() };
  const next = [entry, ...loadRecentRuns().filter((r) => r.run_id !== entry.run_id)].slice(0, MAX_RUNS);
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
  } catch {
    // Storage may be unavailable (private mode / quota) - the app still works in-memory.
  }
  window.dispatchEvent(new Event(RECENT_RUNS_EVENT));
  return next;
}
