import { useCallback, useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";
import * as api from "../api";
import type { EditResponse, TimetableEntry, TimetableResponse } from "../types";
import { Badge } from "../components/Badge";
import { Card } from "../components/Card";
import { ErrorBox } from "../components/ErrorBox";
import { EmptyState, Loading } from "../components/Loading";
import { RunSelector } from "../components/RunSelector";
import { entityOptions, errorMessage } from "../lib/format";
import type { EntityOption } from "../lib/format";
import { ALL_SLOTS, slotLabel } from "../lib/slots";

export function ManualEditPage() {
  const [runId, setRunId] = useState("");
  const [timetable, setTimetable] = useState<TimetableResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [loadError, setLoadError] = useState("");

  const [search, setSearch] = useState("");
  const [sessionId, setSessionId] = useState("");
  const [slotId, setSlotId] = useState("");
  const [roomId, setRoomId] = useState("");
  const [teacherId, setTeacherId] = useState("");

  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState("");
  const [result, setResult] = useState<EditResponse | null>(null);

  const load = useCallback(async (id: string) => {
    setLoading(true);
    setLoadError("");
    setTimetable(null);
    setSessionId("");
    setSlotId("");
    setRoomId("");
    setTeacherId("");
    setResult(null);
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

  const entries = useMemo(() => timetable?.entries ?? [], [timetable]);

  const visibleEntries = useMemo(() => {
    const query = search.trim().toLowerCase();
    if (!query) return entries;
    return entries.filter((entry) =>
      [
        entry.session_id,
        entry.course_code,
        entry.course_name,
        entry.section_name ?? "",
        entry.teacher_name ?? "",
        entry.teacher_id,
        entry.day,
        entry.period,
      ]
        .join(" ")
        .toLowerCase()
        .includes(query),
    );
  }, [entries, search]);

  const selectableEntries = useMemo(() => {
    if (!sessionId || visibleEntries.some((entry) => entry.session_id === sessionId)) {
      return visibleEntries;
    }
    const selected = entries.find((entry) => entry.session_id === sessionId);
    return selected ? [selected, ...visibleEntries] : visibleEntries;
  }, [visibleEntries, entries, sessionId]);

  const selectedEntry = useMemo(
    () => entries.find((entry) => entry.session_id === sessionId),
    [entries, sessionId],
  );

  const roomOptions = useMemo<EntityOption[]>(() => {
    if (!timetable) return [];
    return entityOptions(
      timetable.rooms as unknown[],
      timetable.entries.map((entry) => ({
        id: entry.room_id,
        name: entry.room_name || entry.room_id,
      })),
    );
  }, [timetable]);

  const teacherOptions = useMemo<EntityOption[]>(() => {
    if (!timetable) return [];
    return entityOptions(
      timetable.teachers as unknown[],
      timetable.entries.map((entry) => ({
        id: entry.teacher_id,
        name: entry.teacher_name || entry.teacher_id,
      })),
    );
  }, [timetable]);

  function selectSession(id: string) {
    setSessionId(id);
    setResult(null);
    setSaveError("");
    const entry = entries.find((candidate) => candidate.session_id === id);
    if (entry) {
      setSlotId(entry.start_slot_id);
      setRoomId(entry.room_id);
      setTeacherId(entry.teacher_id);
    } else {
      setSlotId("");
      setRoomId("");
      setTeacherId("");
    }
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!runId || !sessionId || !slotId || !roomId || !teacherId) return;
    setSaving(true);
    setSaveError("");
    setResult(null);
    try {
      const response = await api.editRun(runId, {
        session_id: sessionId,
        slot_id: slotId,
        room_id: roomId,
        teacher_id: teacherId,
      });
      setResult(response);
    } catch (err) {
      setSaveError(errorMessage(err));
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h2>Manual Edit</h2>
          <p>Move one placed session, then inspect the hard/soft penalties it causes.</p>
        </div>
      </div>

      <Card title="Run" subtitle="Pick the run whose timetable you want to edit.">
        <RunSelector runId={runId} onSelect={setRunId} />
      </Card>

      {loadError && <ErrorBox message={loadError} onRetry={() => runId && void load(runId)} />}
      {loading && <Loading label="Loading timetable…" />}
      {!runId && !loading && (
        <EmptyState title="No run selected" hint="Pick a run to edit its placement." />
      )}

      {timetable && !loading && (
        <Card title="Edit a placed session" subtitle="POST /api/runs/{run_id}/edit">
          <div className="form-grid">
            <label className="field">
              <span>Search sessions</span>
              <input
                value={search}
                placeholder="course, section, teacher, session id…"
                onChange={(event) => setSearch(event.target.value)}
              />
            </label>

            <label className="field">
              <span>Placed session</span>
              <select value={sessionId} onChange={(event) => selectSession(event.target.value)}>
                <option value="">Select a session…</option>
                {selectableEntries.map((entry) => (
                  <option key={entry.session_id} value={entry.session_id}>
                    {sessionLabel(entry)}
                  </option>
                ))}
              </select>
            </label>
          </div>

          {selectedEntry && (
            <div className="chip-row">
              <span className="count-chip">
                <span>Current slot</span>
                <strong>{slotLabel(selectedEntry.start_slot_id)}</strong>
              </span>
              <span className="count-chip">
                <span>Room</span>
                <strong>{selectedEntry.room_name || selectedEntry.room_id}</strong>
              </span>
              <span className="count-chip">
                <span>Teacher</span>
                <strong>{selectedEntry.teacher_name || selectedEntry.teacher_id}</strong>
              </span>
            </div>
          )}

          <form className="stack" onSubmit={handleSubmit}>
            <div className="form-grid">
              <label className="field">
                <span>New slot</span>
                <select
                  value={slotId}
                  disabled={!sessionId}
                  onChange={(event) => setSlotId(event.target.value)}
                >
                  <option value="">Select a slot…</option>
                  {ALL_SLOTS.map((slot) => (
                    <option key={slot.id} value={slot.id}>
                      {slot.day} {slot.period} · {slot.start}–{slot.end}
                      {slot.evening ? " · evening" : ""}
                      {slot.blocked ? " · blocked" : ""}
                    </option>
                  ))}
                </select>
              </label>

              <label className="field">
                <span>New room</span>
                <select
                  value={roomId}
                  disabled={!sessionId}
                  onChange={(event) => setRoomId(event.target.value)}
                >
                  <option value="">Select a room…</option>
                  {roomOptions.map((room) => (
                    <option key={room.id} value={room.id}>
                      {room.name}
                    </option>
                  ))}
                </select>
              </label>

              <label className="field">
                <span>New teacher</span>
                <select
                  value={teacherId}
                  disabled={!sessionId}
                  onChange={(event) => setTeacherId(event.target.value)}
                >
                  <option value="">Select a teacher…</option>
                  {teacherOptions.map((teacher) => (
                    <option key={teacher.id} value={teacher.id}>
                      {teacher.name}
                    </option>
                  ))}
                </select>
              </label>
            </div>

            {saveError && <ErrorBox message={saveError} />}

            <div className="form-actions">
              <button
                className="button"
                type="submit"
                disabled={saving || !sessionId || !slotId || !roomId || !teacherId}
              >
                {saving ? "Applying…" : "Apply edit"}
              </button>
              <span className="muted">The backend re-evaluates the whole schedule after the move.</span>
            </div>
          </form>
        </Card>
      )}

      {result && (
        <Card title="Edit result">
          <div className="badge-row">
            <Badge tone={result.ok ? "success" : "danger"}>
              {result.ok ? "Accepted" : "Hard violations remain"}
            </Badge>
            <Badge tone={result.hard === 0 ? "success" : "danger"}>Hard {result.hard}</Badge>
            <Badge tone="accent">Soft {(result.soft ?? 0).toFixed(1)}</Badge>
          </div>

          {(result.violations ?? []).length === 0 ? (
            <p className="muted">No violations reported for this placement.</p>
          ) : (
            <ul className="violation-list">
              {(result.violations ?? []).map((violation, index) => (
                <li key={index}>{violation}</li>
              ))}
            </ul>
          )}
        </Card>
      )}
    </div>
  );
}

function sessionLabel(entry: TimetableEntry): string {
  const section = entry.section_name ?? entry.section_id ?? "elective";
  return `${entry.course_code} · ${section} · ${entry.teacher_name || entry.teacher_id} · ${entry.day} ${entry.period}`;
}
