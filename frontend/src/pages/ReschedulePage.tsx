import { useCallback, useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";
import * as api from "../api";
import type { RescheduleRequest, RescheduleResponse, TimetableResponse } from "../types";
import { Card } from "../components/Card";
import { ErrorBox } from "../components/ErrorBox";
import { EmptyState, Loading } from "../components/Loading";
import { RunSelector } from "../components/RunSelector";
import { SlotPicker } from "../components/SlotPicker";
import { entityOptions, errorMessage } from "../lib/format";
import type { EntityOption } from "../lib/format";
import { rememberRun } from "../lib/recentRuns";
import { slotLabel } from "../lib/slots";

type Mode = "teacher" | "room";

interface ReschedulePageProps {
  onOpenRun: (runId: string) => void;
}

export function ReschedulePage({ onOpenRun }: ReschedulePageProps) {
  const [runId, setRunId] = useState("");
  const [timetable, setTimetable] = useState<TimetableResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [loadError, setLoadError] = useState("");

  const [mode, setMode] = useState<Mode>("teacher");
  const [entityId, setEntityId] = useState("");
  const [selectedSlots, setSelectedSlots] = useState<Set<string>>(new Set());
  const [timeLimit, setTimeLimit] = useState(30);

  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState("");
  const [result, setResult] = useState<RescheduleResponse | null>(null);

  const load = useCallback(async (id: string) => {
    setLoading(true);
    setLoadError("");
    setTimetable(null);
    try {
      setTimetable(await api.getTimetable(id));
    } catch (err) {
      setLoadError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (runId) void load(runId);
  }, [runId, load]);

  const options = useMemo<EntityOption[]>(() => {
    if (!timetable) return [];
    const list = mode === "teacher" ? timetable.teachers : timetable.rooms;
    const fallback =
      mode === "teacher"
        ? timetable.entries.map((entry) => ({
            id: entry.teacher_id,
            name: entry.teacher_name || entry.teacher_id,
          }))
        : timetable.entries.map((entry) => ({
            id: entry.room_id,
            name: entry.room_name || entry.room_id,
          }));
    return entityOptions(list as unknown[], fallback);
  }, [timetable, mode]);

  useEffect(() => {
    setEntityId((current) => {
      if (options.length === 0) return "";
      return options.some((option) => option.id === current) ? current : options[0].id;
    });
  }, [options]);

  function changeMode(next: Mode) {
    setMode(next);
    setEntityId("");
    setSelectedSlots(new Set());
    setResult(null);
    setSubmitError("");
  }

  function toggleSlot(slotId: string) {
    setSelectedSlots((current) => {
      const next = new Set(current);
      if (next.has(slotId)) next.delete(slotId);
      else next.add(slotId);
      return next;
    });
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!runId || !entityId || selectedSlots.size === 0) return;
    setSubmitting(true);
    setSubmitError("");
    setResult(null);
    try {
      const slots = [...selectedSlots];
      const body: RescheduleRequest = {
        unavailable: mode === "teacher" ? { [entityId]: slots } : {},
        closed_rooms: mode === "room" ? { [entityId]: slots } : {},
        time_limit_s: timeLimit,
      };
      const response = await api.reschedule(runId, body);
      setResult(response);
      rememberRun({ run_id: response.run_id, solver: "repair", label: "Re-scheduled" });
    } catch (err) {
      setSubmitError(errorMessage(err));
    } finally {
      setSubmitting(false);
    }
  }

  const entityName = options.find((option) => option.id === entityId)?.name ?? entityId;

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h2>Re-schedule</h2>
          <p>Mark a teacher unavailable or close a room for chosen slots, then repair the schedule.</p>
        </div>
      </div>

      <Card title="Source run" subtitle="The repair reads the placements of this run.">
        <RunSelector runId={runId} onSelect={setRunId} />
      </Card>

      {loadError && <ErrorBox message={loadError} onRetry={() => runId && void load(runId)} />}
      {loading && <Loading label="Loading timetable…" />}
      {!runId && !loading && (
        <EmptyState title="No run selected" hint="Pick the run you want to repair." />
      )}

      {timetable && !loading && (
        <Card title="Repair request" subtitle="POST /api/runs/{run_id}/reschedule">
          <form className="stack" onSubmit={handleSubmit}>
            <div className="form-row">
              <div className="field">
                <span>Constraint</span>
                <div className="segmented">
                  <button
                    type="button"
                    className={mode === "teacher" ? "active" : ""}
                    onClick={() => changeMode("teacher")}
                  >
                    Teacher unavailable
                  </button>
                  <button
                    type="button"
                    className={mode === "room" ? "active" : ""}
                    onClick={() => changeMode("room")}
                  >
                    Close a room
                  </button>
                </div>
              </div>

              <label className="field grow">
                <span>{mode === "teacher" ? "Teacher" : "Room"}</span>
                <select
                  value={entityId}
                  onChange={(event) => {
                    setEntityId(event.target.value);
                    setSelectedSlots(new Set());
                    setResult(null);
                  }}
                >
                  {options.map((option) => (
                    <option key={option.id} value={option.id}>
                      {option.name}
                    </option>
                  ))}
                </select>
              </label>

              <label className="field">
                <span>
                  Time limit <em>seconds</em>
                </span>
                <input
                  type="number"
                  min={1}
                  value={timeLimit}
                  onChange={(event) => setTimeLimit(Number(event.target.value))}
                />
              </label>
            </div>

            <div className="picker-head">
              <span className="subhead">
                Slots to {mode === "teacher" ? "mark unavailable" : "close"} for{" "}
                <strong>{entityName || "…"}</strong>
              </span>
              <div className="picker-actions">
                <span className="muted">{selectedSlots.size} selected</span>
                <button
                  type="button"
                  className="button ghost"
                  onClick={() => setSelectedSlots(new Set())}
                  disabled={selectedSlots.size === 0}
                >
                  Clear
                </button>
              </div>
            </div>

            <SlotPicker selected={selectedSlots} onToggle={toggleSlot} disabled={submitting} />

            {submitError && <ErrorBox message={submitError} />}

            <div className="form-actions">
              <button
                className="button"
                type="submit"
                disabled={submitting || !entityId || selectedSlots.size === 0}
              >
                {submitting ? "Repairing…" : "Repair schedule"}
              </button>
              <span className="muted">
                Unaffected sessions are frozen; only conflicting ones may move.
              </span>
            </div>
          </form>
        </Card>
      )}

      {result && (
        <Card
          title="Repair result"
          actions={
            <button
              type="button"
              className="button secondary"
              onClick={() => onOpenRun(result.run_id)}
            >
              Open in Timetable
            </button>
          }
        >
          <div className="chip-row">
            <span className="count-chip">
              <span>New run</span>
              <code>{result.run_id}</code>
            </span>
            <span className="count-chip">
              <span>Kept</span>
              <strong>
                {result.diff.kept ?? 0} / {result.diff.total ?? 0}
              </strong>
            </span>
            <span className="count-chip">
              <span>Moved</span>
              <strong>{(result.diff.changed ?? []).length}</strong>
            </span>
          </div>

          {(result.diff.changed ?? []).length === 0 ? (
            <p className="muted">No sessions needed to move.</p>
          ) : (
            <div className="table-scroll">
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Session</th>
                    <th>Old slot</th>
                    <th>New slot</th>
                    <th>Old room</th>
                    <th>New room</th>
                    <th>Old teacher</th>
                    <th>New teacher</th>
                  </tr>
                </thead>
                <tbody>
                  {(result.diff.changed ?? []).map((change) => (
                    <tr key={change.session_id}>
                      <td>
                        <code>{change.session_id}</code>
                      </td>
                      <td>{slotLabel(change.old.slot_id)}</td>
                      <td>
                        <strong>{slotLabel(change.new.slot_id)}</strong>
                      </td>
                      <td>{change.old.room_id}</td>
                      <td>
                        <strong>{change.new.room_id}</strong>
                      </td>
                      <td>{change.old.teacher_id}</td>
                      <td>
                        <strong>{change.new.teacher_id}</strong>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      )}
    </div>
  );
}
