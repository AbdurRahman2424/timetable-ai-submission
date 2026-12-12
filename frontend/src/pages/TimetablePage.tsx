import { useCallback, useEffect, useMemo, useState } from "react";
import * as api from "../api";
import type { TimetableEntry, TimetableResponse } from "../types";
import { Card } from "../components/Card";
import { ErrorBox } from "../components/ErrorBox";
import { EmptyState, Loading } from "../components/Loading";
import { RunSelector } from "../components/RunSelector";
import { WeeklyGrid } from "../components/WeeklyGrid";
import { courseColor, entityOptions, errorMessage } from "../lib/format";
import type { EntityOption } from "../lib/format";
import { slotLabel } from "../lib/slots";

type ViewMode = "section" | "teacher" | "room";

const MODE_LABELS: Record<ViewMode, string> = {
  section: "Section",
  teacher: "Teacher",
  room: "Room",
};

export function TimetablePage({ initialRunId }: { initialRunId?: string | null }) {
  const [runId, setRunId] = useState(initialRunId ?? "");
  const [timetable, setTimetable] = useState<TimetableResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [mode, setMode] = useState<ViewMode>("section");
  const [entityId, setEntityId] = useState("");

  useEffect(() => {
    if (initialRunId) setRunId(initialRunId);
  }, [initialRunId]);

  const load = useCallback(async (id: string) => {
    setLoading(true);
    setError("");
    setTimetable(null);
    try {
      setTimetable(await api.getTimetable(id));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (runId) void load(runId);
  }, [runId, load]);

  const options = useMemo<EntityOption[]>(() => {
    if (!timetable) return [];
    const list =
      mode === "section"
        ? timetable.sections
        : mode === "teacher"
          ? timetable.teachers
          : timetable.rooms;
    return entityOptions(list as unknown[], fallbackOptions(timetable.entries, mode));
  }, [timetable, mode]);

  useEffect(() => {
    setEntityId((current) => {
      if (options.length === 0) return "";
      return options.some((option) => option.id === current) ? current : options[0].id;
    });
  }, [options]);

  const filtered = useMemo(() => {
    if (!timetable) return [];
    if (!entityId) return timetable.entries;
    return timetable.entries.filter((entry) => {
      if (mode === "section") {
        return entry.section_id === entityId || entry.elective_group_id === entityId;
      }
      if (mode === "teacher") return entry.teacher_id === entityId;
      return entry.room_id === entityId;
    });
  }, [timetable, mode, entityId]);

  const courses = useMemo(() => {
    const map = new Map<string, string>();
    for (const entry of filtered) map.set(entry.course_code, entry.course_name);
    return [...map.entries()].sort((a, b) => a[0].localeCompare(b[0]));
  }, [filtered]);

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h2>Timetable</h2>
          <p>Weekly view of a finished run by section, teacher or room.</p>
        </div>
      </div>

      <Card title="Run" subtitle="Pick a recent run or paste a run id.">
        <RunSelector runId={runId} onSelect={setRunId} />
      </Card>

      {error && <ErrorBox message={error} onRetry={() => runId && void load(runId)} />}
      {loading && <Loading label="Loading timetable…" />}
      {!runId && !loading && (
        <EmptyState
          title="No run selected"
          hint="Start a run in the Run tab, or paste a run id above."
        />
      )}

      {timetable && !loading && (
        <Card
          title="Weekly timetable"
          subtitle={`${filtered.length} of ${timetable.entries.length} placed sessions shown`}
          actions={
            <a className="button secondary" href={api.exportCsvUrl(runId)} download>
              Export CSV
            </a>
          }
        >
          <div className="toolbar">
            <div className="segmented" role="tablist" aria-label="Group timetable by">
              {(Object.keys(MODE_LABELS) as ViewMode[]).map((view) => (
                <button
                  key={view}
                  type="button"
                  role="tab"
                  aria-selected={mode === view}
                  className={mode === view ? "active" : ""}
                  onClick={() => setMode(view)}
                >
                  {MODE_LABELS[view]}
                </button>
              ))}
            </div>

            <label className="field grow">
              <span>{MODE_LABELS[mode]}</span>
              <select value={entityId} onChange={(event) => setEntityId(event.target.value)}>
                {options.map((option) => (
                  <option key={option.id} value={option.id}>
                    {option.name}
                  </option>
                ))}
              </select>
            </label>
          </div>

          {courses.length > 0 && (
            <div className="legend">
              {courses.map(([code, name]) => {
                const color = courseColor(code);
                return (
                  <span className="legend-item" key={code} title={name}>
                    <span
                      className="legend-swatch"
                      style={{ background: color.bg, borderColor: color.border }}
                    />
                    {code}
                  </span>
                );
              })}
            </div>
          )}

          {filtered.length === 0 ? (
            <EmptyState title="No sessions match this filter" />
          ) : (
            <WeeklyGrid entries={filtered} />
          )}

          <details className="entries-details">
            <summary>Session list ({filtered.length})</summary>
            <div className="table-scroll">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Session</th>
                    <th>Course</th>
                    <th>Type</th>
                    <th>Section</th>
                    <th>Teacher</th>
                    <th>Room</th>
                    <th>Slots</th>
                    <th>Enrolled</th>
                  </tr>
                </thead>
                <tbody>
                  {filtered.map((entry) => (
                    <tr key={entry.session_id}>
                      <td>
                        <code>{entry.session_id}</code>
                      </td>
                      <td>
                        <strong>{entry.course_code}</strong> · {entry.course_name}
                      </td>
                      <td>{entry.course_type}</td>
                      <td>{entry.section_name ?? entry.section_id ?? "–"}</td>
                      <td>{entry.teacher_name || entry.teacher_id}</td>
                      <td>{entry.room_name || entry.room_id}</td>
                      <td>
                        {(Array.isArray(entry.slots) && entry.slots.length > 0
                          ? entry.slots
                          : [entry.start_slot_id]
                        )
                          .map(slotLabel)
                          .join(", ")}
                      </td>
                      <td>{entry.enrolled}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        </Card>
      )}
    </div>
  );
}

function fallbackOptions(entries: TimetableEntry[], mode: ViewMode): EntityOption[] {
  const map = new Map<string, EntityOption>();
  for (const entry of entries) {
    if (mode === "section") {
      const id = entry.section_id ?? entry.elective_group_id;
      if (id) map.set(id, { id, name: entry.section_name ?? id });
    } else if (mode === "teacher") {
      map.set(entry.teacher_id, {
        id: entry.teacher_id,
        name: entry.teacher_name || entry.teacher_id,
      });
    } else if (mode === "room") {
      map.set(entry.room_id, { id: entry.room_id, name: entry.room_name || entry.room_id });
    }
  }
  return [...map.values()];
}
