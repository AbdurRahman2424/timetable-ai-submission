import type { TimetableEntry } from "../types";
import { courseColor } from "../lib/format";
import { DAYS, PERIODS, SLOT_BY_ID, periodTime } from "../lib/slots";

interface WeeklyGridProps {
  entries: TimetableEntry[];
}

/**
 * Mon-Fri x P1-P6 weekly grid with evening rows. Multi-slot (lab) sessions are
 * rendered as one cell spanning consecutive rows.
 */
export function WeeklyGrid({ entries }: WeeklyGridProps) {
  const normalized = entries.map((entry) => ({
    entry,
    slots: Array.isArray(entry.slots) && entry.slots.length > 0 ? entry.slots : [entry.start_slot_id],
  }));

  const starts = new Map<string, TimetableEntry>();
  const covered = new Set<string>();
  for (const { entry, slots } of normalized) {
    starts.set(entry.start_slot_id, entry);
    for (const slot of slots) {
      if (slot !== entry.start_slot_id) covered.add(slot);
    }
  }

  return (
    <div className="table-scroll week-scroll">
      <table className="week-grid">
        <thead>
          <tr>
            <th className="corner">Period</th>
            {DAYS.map((day) => (
              <th key={day}>{day}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {PERIODS.map((period) => (
            <tr key={period.id} className={period.id.startsWith("E") ? "evening-row" : undefined}>
              <th className="period-cell">
                <strong>{period.id}</strong>
                <span>{periodTime(period.id)}</span>
              </th>
              {DAYS.map((day) => {
                const id = `${day.toUpperCase()}-${period.id}`;
                const slot = SLOT_BY_ID.get(id);
                if (!slot) return <td key={id} className="grid-na" />;
                if (covered.has(id)) return null;
                if (slot.blocked) {
                  return (
                    <td key={id} className="grid-blocked">
                      Blocked
                      <span>Friday prayer</span>
                    </td>
                  );
                }
                const entry = starts.get(id);
                if (!entry) return <td key={id} className="grid-empty" />;
                return (
                  <td key={id} rowSpan={spanFor(entry, normalized)} className="grid-course">
                    <CourseCell entry={entry} />
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function spanFor(
  entry: TimetableEntry,
  normalized: Array<{ entry: TimetableEntry; slots: string[] }>,
): number {
  const slots = normalized.find((item) => item.entry.session_id === entry.session_id)?.slots ?? [];
  const startIndex = PERIODS.findIndex((period) => period.id === entry.period);
  if (startIndex < 0) return 1;
  const day = entry.day.slice(0, 3).toUpperCase();
  let span = 1;
  for (let offset = 1; offset < Math.max(entry.length, 1); offset += 1) {
    const next = PERIODS[startIndex + offset];
    if (!next || !slots.includes(`${day}-${next.id}`)) break;
    span += 1;
  }
  return span;
}

function CourseCell({ entry }: { entry: TimetableEntry }) {
  const color = courseColor(entry.course_code);
  return (
    <div
      className="course-cell"
      style={{ background: color.bg, borderColor: color.border, color: color.text }}
      title={`${entry.course_code} · ${entry.course_name} · ${entry.teacher_name} · ${entry.room_name}`}
    >
      <div className="course-code">{entry.course_code}</div>
      <div className="course-name">{entry.course_name}</div>
      <div className="course-meta">{entry.teacher_name || entry.teacher_id}</div>
      <div className="course-meta">
        {entry.room_name || entry.room_id}
        {entry.section_name ? ` · ${entry.section_name}` : ""}
      </div>
    </div>
  );
}
