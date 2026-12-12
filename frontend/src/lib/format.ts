export function errorMessage(err: unknown): string {
  if (err instanceof Error) return err.message;
  if (typeof err === "string") return err;
  return "Unexpected error";
}

export function progressPercent(progress: number): number {
  const pct = progress <= 1 ? progress * 100 : progress;
  return Math.max(0, Math.min(100, Number.isFinite(pct) ? pct : 0));
}

export function humanizeKey(key: string): string {
  return key
    .replace(/[_-]+/g, " ")
    .replace(/\b\w/g, (char) => char.toUpperCase());
}

export function shortRunId(id: string): string {
  return id.length > 16 ? `${id.slice(0, 8)}…${id.slice(-4)}` : id;
}

export function formatCount(value: unknown): string {
  if (typeof value === "number") return Number.isInteger(value) ? String(value) : value.toFixed(2);
  if (typeof value === "string") return value;
  if (value === null || value === undefined) return "–";
  return JSON.stringify(value);
}

// ------------------------------------------------------------ course colors ----

export interface CourseColor {
  bg: string;
  border: string;
  text: string;
}

/** Deterministic pastel color per course code, so a course keeps its color everywhere. */
export function courseColor(code: string): CourseColor {
  let hash = 0;
  for (let i = 0; i < code.length; i += 1) {
    hash = (hash * 31 + code.charCodeAt(i)) >>> 0;
  }
  const hue = hash % 360;
  return {
    bg: `hsl(${hue} 72% 94%)`,
    border: `hsl(${hue} 52% 68%)`,
    text: `hsl(${hue} 46% 26%)`,
  };
}

// ------------------------------------------------------------ entity lists ----

export interface EntityOption {
  id: string;
  name: string;
}

/**
 * Normalizes the polymorphic entity lists returned by the API (strings or
 * objects with id/name) and adds fallbacks derived from timetable entries.
 */
export function entityOptions(list: unknown[] | undefined, fallback: EntityOption[] = []): EntityOption[] {
  const map = new Map<string, EntityOption>();
  for (const item of list ?? []) {
    if (typeof item === "string") {
      map.set(item, { id: item, name: item });
      continue;
    }
    if (item && typeof item === "object") {
      const record = item as Record<string, unknown>;
      const id = typeof record.id === "string" ? record.id : typeof record.name === "string" ? record.name : null;
      if (id) {
        map.set(id, { id, name: typeof record.name === "string" ? record.name : id });
      }
    }
  }
  for (const item of fallback) {
    if (!map.has(item.id)) map.set(item.id, item);
  }
  return [...map.values()].sort((a, b) =>
    a.name.localeCompare(b.name, undefined, { numeric: true, sensitivity: "base" }),
  );
}
