// Canonical time grid for the BSCS dataset (see backend/data/data_description.md).
// Used for the weekly grid and slot pickers even when the backend is offline.

export interface SlotInfo {
  id: string;
  day: string;
  period: string;
  start: string;
  end: string;
  evening: boolean;
  blocked: boolean;
}

export const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri"] as const;
export type Day = (typeof DAYS)[number];

export const DAYTIME_PERIODS = [
  { id: "P1", start: "08:30", end: "09:50" },
  { id: "P2", start: "09:50", end: "11:10" },
  { id: "P3", start: "11:10", end: "12:30" },
  { id: "P4", start: "13:30", end: "14:50" },
  { id: "P5", start: "14:50", end: "16:10" },
  { id: "P6", start: "16:10", end: "17:30" },
] as const;

export const EVENING_PERIODS = [
  { id: "E1", start: "17:30", end: "18:50" },
  { id: "E2", start: "18:50", end: "20:10" },
] as const;

export const PERIODS = [...DAYTIME_PERIODS, ...EVENING_PERIODS];

export const ALL_SLOTS: SlotInfo[] = DAYS.flatMap((day) => {
  const daytime = DAYTIME_PERIODS.map((p) => ({ ...p, evening: false }));
  const evening = day === "Fri" ? [] : EVENING_PERIODS.map((p) => ({ ...p, evening: true }));
  return [...daytime, ...evening].map((p) => ({
    id: `${day.toUpperCase()}-${p.id}`,
    day,
    period: p.id,
    start: p.start,
    end: p.end,
    evening: p.evening,
    blocked: day === "Fri" && p.id === "P4",
  }));
});

export const SLOT_BY_ID = new Map(ALL_SLOTS.map((slot) => [slot.id, slot]));

export function slotLabel(id: string): string {
  const slot = SLOT_BY_ID.get(id);
  return slot ? `${slot.day} ${slot.period}` : id;
}

export function periodTime(period: string): string {
  const found = PERIODS.find((p) => p.id === period);
  return found ? `${found.start}–${found.end}` : "";
}
