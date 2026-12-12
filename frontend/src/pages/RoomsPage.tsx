import { useCallback, useEffect, useMemo, useState } from "react";
import type { FormEvent } from "react";
import * as api from "../api";
import type { DatasetConfig, DatasetSummary, RoomRecord, RoomType, RoomsResponse } from "../types";
import { Badge } from "../components/Badge";
import type { Tone } from "../components/Badge";
import { Card } from "../components/Card";
import { ErrorBox } from "../components/ErrorBox";
import { Loading } from "../components/Loading";
import { errorMessage } from "../lib/format";

const FLOOR_ORDER = ["Basement", "First Floor", "Second Floor", "Third Floor", "Fourth Floor"];

const TYPE_META: Record<string, { label: string; tone: Tone }> = {
  classroom: { label: "Classroom", tone: "neutral" },
  lab: { label: "Laboratory", tone: "accent" },
  physics_lab: { label: "Physics / Hardware Lab", tone: "warn" },
  auditorium: { label: "Auditorium", tone: "accent" },
  library: { label: "Library", tone: "neutral" },
};

const ROOM_TYPES: RoomType[] = ["classroom", "lab", "physics_lab", "auditorium", "library"];

interface RoomForm {
  id: string;
  name: string;
  type: RoomType;
  floor: string;
  capacity: string;
  building: string;
  capabilities: string;
  equipment: string;
}

const EMPTY_FORM: RoomForm = {
  id: "",
  name: "",
  type: "classroom",
  floor: "",
  capacity: "50",
  building: "Main",
  capabilities: "",
  equipment: "",
};

function splitList(text: string): string[] {
  return text
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
}

function floorRank(floor: string): number {
  const index = FLOOR_ORDER.indexOf(floor);
  return index === -1 ? FLOOR_ORDER.length : index;
}

export function RoomsPage() {
  const [datasets, setDatasets] = useState<DatasetSummary[]>([]);
  const [dataset, setDataset] = useState("dataset_base");

  const [rooms, setRooms] = useState<RoomsResponse | null>(null);
  const [config, setConfig] = useState<DatasetConfig | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const [query, setQuery] = useState("");
  const [floorFilter, setFloorFilter] = useState("all");
  const [typeFilter, setTypeFilter] = useState("all");
  const [capabilityFilter, setCapabilityFilter] = useState("all");
  const [view, setView] = useState<"cards" | "table">("cards");

  const [formOpen, setFormOpen] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [form, setForm] = useState<RoomForm>(EMPTY_FORM);
  const [formError, setFormError] = useState("");
  const [saving, setSaving] = useState(false);

  const [maxDaily, setMaxDaily] = useState("6");
  const [labReqs, setLabReqs] = useState<Record<string, string[]>>({});
  const [defaultReqs, setDefaultReqs] = useState<string[]>([]);
  const [newCode, setNewCode] = useState("");
  const [newCaps, setNewCaps] = useState("");
  const [configError, setConfigError] = useState("");
  const [configNotice, setConfigNotice] = useState("");
  const [savingConfig, setSavingConfig] = useState(false);

  useEffect(() => {
    api.listDatasets().then(setDatasets).catch(() => undefined);
  }, []);

  const load = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const [roomData, cfg] = await Promise.all([
        api.listRooms(dataset),
        api.getConfig(dataset),
      ]);
      setRooms(roomData);
      setConfig(cfg);
      setMaxDaily(String(cfg.max_daily_section_hours));
      setLabReqs(cfg.lab_policy.course_requirements);
      setDefaultReqs(cfg.lab_policy.default_requirements);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [dataset]);

  useEffect(() => {
    void load();
  }, [load]);

  const filtered = useMemo(() => {
    if (!rooms) return [];
    const needle = query.trim().toLowerCase();
    return rooms.rooms.filter((room) => {
      if (floorFilter !== "all" && room.floor !== floorFilter) return false;
      if (typeFilter !== "all" && room.type !== typeFilter) return false;
      if (capabilityFilter !== "all" && !room.capabilities.includes(capabilityFilter)) return false;
      if (!needle) return true;
      const haystack = [room.id, room.name, room.floor, room.building, ...room.capabilities, ...room.equipment]
        .join(" ")
        .toLowerCase();
      return haystack.includes(needle);
    });
  }, [rooms, query, floorFilter, typeFilter, capabilityFilter]);

  const byFloor = useMemo(() => {
    const map = new Map<string, RoomRecord[]>();
    for (const room of filtered) {
      const key = room.floor || "Unassigned";
      if (!map.has(key)) map.set(key, []);
      map.get(key)?.push(room);
    }
    return [...map.entries()].sort((a, b) => floorRank(a[0]) - floorRank(b[0]) || a[0].localeCompare(b[0]));
  }, [filtered]);

  function resetForm() {
    setForm(EMPTY_FORM);
    setEditingId(null);
    setFormError("");
  }

  function beginAdd() {
    resetForm();
    setFormOpen(true);
  }

  function beginEdit(room: RoomRecord) {
    setEditingId(room.id);
    setForm({
      id: room.id,
      name: room.name,
      type: room.type,
      floor: room.floor,
      capacity: String(room.capacity),
      building: room.building,
      capabilities: room.capabilities.join(", "),
      equipment: room.equipment.join(", "),
    });
    setFormOpen(true);
    setFormError("");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  async function handleSaveRoom(event: FormEvent) {
    event.preventDefault();
    setFormError("");
    setNotice("");
    const payload = {
      name: form.name.trim(),
      type: form.type,
      floor: form.floor.trim(),
      capacity: Number(form.capacity),
      building: form.building.trim(),
      capabilities: splitList(form.capabilities),
      equipment: splitList(form.equipment),
    };
    setSaving(true);
    try {
      if (editingId) {
        await api.updateRoom(dataset, editingId, payload);
        setNotice(`Room ${editingId} updated.`);
      } else {
        await api.createRoom(dataset, { id: form.id.trim(), ...payload });
        setNotice(`Room ${form.id.trim()} added.`);
      }
      resetForm();
      setFormOpen(false);
      await load();
    } catch (err) {
      setFormError(errorMessage(err));
    } finally {
      setSaving(false);
    }
  }

  async function handleDelete(room: RoomRecord) {
    if (!window.confirm(`Delete ${room.name} (${room.id})? Existing saved runs keep their entries.`)) {
      return;
    }
    setNotice("");
    try {
      await api.deleteRoom(dataset, room.id);
      setNotice(`Room ${room.id} deleted.`);
      if (editingId === room.id) {
        resetForm();
        setFormOpen(false);
      }
      await load();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  function addRequirement() {
    const code = newCode.trim();
    if (!code) return;
    setLabReqs((previous) => ({ ...previous, [code]: splitList(newCaps) }));
    setNewCode("");
    setNewCaps("");
  }

  async function saveConfig() {
    setConfigError("");
    setConfigNotice("");
    setSavingConfig(true);
    try {
      await api.updateConfig(dataset, {
        max_daily_section_hours: Number(maxDaily),
        lab_policy: { course_requirements: labReqs, default_requirements: defaultReqs },
      });
      setConfigNotice("Scheduling settings saved. The next solver run will use them.");
      await load();
    } catch (err) {
      setConfigError(errorMessage(err));
    } finally {
      setSavingConfig(false);
    }
  }

  const stats = rooms?.stats;

  return (
    <div className="page">
      <div className="page-head">
        <div>
          <h2>Dataset Viewer</h2>
          <p>Browse and manage the university room dataset. Changes persist and drive the scheduler.</p>
        </div>
        <div className="form-row">
          <label className="field">
            <span>Dataset</span>
            <select value={dataset} onChange={(event) => setDataset(event.target.value)}>
              {(datasets.length ? datasets : [{ name: "dataset_base", path: "", counts: {} }]).map((item) => (
                <option key={item.name} value={item.name}>
                  {item.name}
                </option>
              ))}
            </select>
          </label>
          <button type="button" className="button secondary" onClick={() => void load()} disabled={loading}>
            Refresh
          </button>
        </div>
      </div>

      {error && <ErrorBox message={error} onRetry={() => void load()} />}
      {notice && <div className="notice success">{notice}</div>}

      {loading && !rooms ? (
        <Loading label="Loading room dataset…" />
      ) : (
        <>
          {stats && (
            <div className="stat-grid room-stats">
              <div className="stat"><span>Total rooms</span><strong>{stats.total}</strong></div>
              <div className="stat"><span>Classrooms</span><strong>{stats.classrooms}</strong></div>
              <div className="stat"><span>Laboratories</span><strong>{stats.laboratories}</strong></div>
              <div className="stat"><span>GPU-equipped labs</span><strong>{stats.gpu_labs}</strong></div>
              <div className="stat"><span>Auditoriums</span><strong>{stats.auditoriums}</strong></div>
              <div className="stat"><span>Floors</span><strong>{stats.floors}</strong></div>
            </div>
          )}

          <Card
            title="Room inventory"
            subtitle="Search and filter by floor, room type or equipment."
            actions={
              <button type="button" className="button" onClick={beginAdd}>
                + Add room
              </button>
            }
          >
            <div className="room-toolbar">
              <label className="field grow">
                <span>Search</span>
                <input
                  type="search"
                  placeholder="Name, id, capability…"
                  value={query}
                  onChange={(event) => setQuery(event.target.value)}
                />
              </label>
              <label className="field">
                <span>Floor</span>
                <select value={floorFilter} onChange={(event) => setFloorFilter(event.target.value)}>
                  <option value="all">All floors</option>
                  {(rooms?.floors ?? []).map((floor) => (
                    <option key={floor} value={floor}>{floor}</option>
                  ))}
                </select>
              </label>
              <label className="field">
                <span>Type</span>
                <select value={typeFilter} onChange={(event) => setTypeFilter(event.target.value)}>
                  <option value="all">All types</option>
                  {(rooms?.room_types ?? []).map((type) => (
                    <option key={type} value={type}>{TYPE_META[type]?.label ?? type}</option>
                  ))}
                </select>
              </label>
              <label className="field">
                <span>Equipment</span>
                <select value={capabilityFilter} onChange={(event) => setCapabilityFilter(event.target.value)}>
                  <option value="all">Any capability</option>
                  {(rooms?.capabilities ?? []).map((cap) => (
                    <option key={cap} value={cap}>{cap}</option>
                  ))}
                </select>
              </label>
              <div className="field">
                <span>View</span>
                <div className="segmented">
                  <button type="button" className={view === "cards" ? "active" : ""} onClick={() => setView("cards")}>Cards</button>
                  <button type="button" className={view === "table" ? "active" : ""} onClick={() => setView("table")}>Table</button>
                </div>
              </div>
            </div>

            <p className="muted room-count">
              {filtered.length} of {rooms?.rooms.length ?? 0} rooms shown
              {(floorFilter !== "all" || typeFilter !== "all" || capabilityFilter !== "all" || query) ? " (filtered)" : ""}
            </p>

            {formOpen && (
              <form className="room-form" onSubmit={handleSaveRoom}>
                <h3 className="subhead">{editingId ? `Edit room ${editingId}` : "Add a room"}</h3>
                <div className="form-row">
                  <label className="field">
                    <span>Room id</span>
                    <input
                      value={form.id}
                      disabled={Boolean(editingId)}
                      onChange={(event) => setForm({ ...form, id: event.target.value })}
                      placeholder="e.g. F7"
                      required
                    />
                  </label>
                  <label className="field grow">
                    <span>Name</span>
                    <input value={form.name} onChange={(event) => setForm({ ...form, name: event.target.value })} required />
                  </label>
                  <label className="field">
                    <span>Type</span>
                    <select value={form.type} onChange={(event) => setForm({ ...form, type: event.target.value as RoomType })}>
                      {ROOM_TYPES.map((type) => (
                        <option key={type} value={type}>{TYPE_META[type]?.label ?? type}</option>
                      ))}
                    </select>
                  </label>
                </div>
                <div className="form-row">
                  <label className="field">
                    <span>Floor</span>
                    <input
                      list="floor-options"
                      value={form.floor}
                      onChange={(event) => setForm({ ...form, floor: event.target.value })}
                      placeholder="e.g. First Floor"
                    />
                    <datalist id="floor-options">
                      {FLOOR_ORDER.map((floor) => <option key={floor} value={floor} />)}
                    </datalist>
                  </label>
                  <label className="field">
                    <span>Capacity</span>
                    <input type="number" min={1} value={form.capacity} onChange={(event) => setForm({ ...form, capacity: event.target.value })} required />
                  </label>
                  <label className="field">
                    <span>Building</span>
                    <input value={form.building} onChange={(event) => setForm({ ...form, building: event.target.value })} />
                  </label>
                  <label className="field grow">
                    <span>Capabilities (comma separated)</span>
                    <input value={form.capabilities} onChange={(event) => setForm({ ...form, capabilities: event.target.value })} placeholder="gpu, network, linux, physics" />
                  </label>
                  <label className="field grow">
                    <span>Equipment (comma separated)</span>
                    <input value={form.equipment} onChange={(event) => setForm({ ...form, equipment: event.target.value })} placeholder="Projector, Whiteboard" />
                  </label>
                </div>
                {formError && <ErrorBox message={formError} />}
                <div className="form-actions">
                  <button className="button" type="submit" disabled={saving}>
                    {saving ? "Saving…" : editingId ? "Save changes" : "Add room"}
                  </button>
                  <button type="button" className="button ghost" onClick={() => { setFormOpen(false); resetForm(); }}>
                    Cancel
                  </button>
                </div>
              </form>
            )}

            {view === "cards" ? (
              byFloor.length === 0 ? (
                <p className="muted">No rooms match the current filters.</p>
              ) : (
                byFloor.map(([floor, floorRooms]) => (
                  <section className="floor-group" key={floor}>
                    <header className="floor-head">
                      <h3>{floor}</h3>
                      <Badge>{floorRooms.length} rooms</Badge>
                    </header>
                    <div className="room-grid">
                      {floorRooms.map((room) => {
                        const gpu = room.capabilities.includes("gpu");
                        const meta = TYPE_META[room.type] ?? { label: room.type, tone: "neutral" as Tone };
                        return (
                          <article key={room.id} className={`room-card${gpu ? " gpu" : ""}`}>
                            <header>
                              <div>
                                <h4>{room.name}</h4>
                                <span className="room-id">{room.id} · {room.building || "Main"}</span>
                              </div>
                              <Badge tone={meta.tone}>{meta.label}</Badge>
                            </header>
                            <div className="room-meta">
                              <span>Capacity <strong>{room.capacity}</strong></span>
                              <span>Floor <strong>{room.floor || "–"}</strong></span>
                            </div>
                            {(room.capabilities.length > 0 || room.equipment.length > 0) && (
                              <div className="chip-row">
                                {gpu && <span className="cap-chip gpu">GPU</span>}
                                {room.capabilities.filter((cap) => cap !== "gpu").map((cap) => (
                                  <span key={cap} className="cap-chip">{cap}</span>
                                ))}
                                {room.equipment.map((item) => (
                                  <span key={`eq-${item}`} className="cap-chip equipment">{item}</span>
                                ))}
                              </div>
                            )}
                            <footer className="room-actions">
                              <button type="button" className="button ghost" onClick={() => beginEdit(room)}>Edit</button>
                              <button type="button" className="button ghost danger" onClick={() => void handleDelete(room)}>Delete</button>
                            </footer>
                          </article>
                        );
                      })}
                    </div>
                  </section>
                ))
              )
            ) : (
              <div className="table-scroll">
                <table className="room-table">
                  <thead>
                    <tr>
                      <th>Room</th><th>Id</th><th>Type</th><th>Floor</th><th>Capacity</th>
                      <th>Capabilities</th><th>Equipment</th><th />
                    </tr>
                  </thead>
                  <tbody>
                    {filtered.map((room) => (
                      <tr key={room.id}>
                        <td><strong>{room.name}</strong></td>
                        <td><code>{room.id}</code></td>
                        <td>{TYPE_META[room.type]?.label ?? room.type}</td>
                        <td>{room.floor || "–"}</td>
                        <td>{room.capacity}</td>
                        <td>
                          <div className="chip-row compact">
                            {room.capabilities.map((cap) => (
                              <span key={cap} className={`cap-chip${cap === "gpu" ? " gpu" : ""}`}>{cap}</span>
                            ))}
                          </div>
                        </td>
                        <td>{room.equipment.join(", ") || "–"}</td>
                        <td className="room-table-actions">
                          <button type="button" className="button ghost" onClick={() => beginEdit(room)}>Edit</button>
                          <button type="button" className="button ghost danger" onClick={() => void handleDelete(room)}>Delete</button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                {filtered.length === 0 && <p className="muted">No rooms match the current filters.</p>}
              </div>
            )}
          </Card>

          <Card
            title="Scheduling settings"
            subtitle="Stored with the dataset and used by every future timetable run."
          >
            <div className="config-grid">
              <label className="field">
                <span>Max teaching hours per section per day</span>
                <input type="number" min={1} max={12} value={maxDaily} onChange={(event) => setMaxDaily(event.target.value)} />
              </label>
              <label className="field">
                <span>Default lab requirements</span>
                <input
                  value={defaultReqs.join(", ")}
                  onChange={(event) => setDefaultReqs(splitList(event.target.value))}
                  placeholder="e.g. gpu"
                />
              </label>
            </div>

            <h3 className="subhead">Course laboratory requirements</h3>
            <p className="muted">
              A lab session is only placed in a room providing all required capabilities.
              AIC / AIL 301 need GPUs; CSL 320 needs Linux; CEL 223 needs networking.
            </p>
            <div className="requirements-list">
              {Object.entries(labReqs).sort(([a], [b]) => a.localeCompare(b)).map(([code, caps]) => (
                <span key={code} className="requirement-chip">
                  <strong>{code}</strong>
                  {caps.length ? caps.join(" + ") : "any lab"}
                  <button type="button" aria-label={`Remove ${code}`} onClick={() => setLabReqs((previous) => {
                    const next = { ...previous };
                    delete next[code];
                    return next;
                  })}>×</button>
                </span>
              ))}
              {Object.keys(labReqs).length === 0 && <span className="muted">No course-specific requirements.</span>}
            </div>
            <div className="form-row">
              <label className="field">
                <span>Course code</span>
                <input value={newCode} onChange={(event) => setNewCode(event.target.value)} placeholder="CSC 412" />
              </label>
              <label className="field grow">
                <span>Required capabilities</span>
                <input value={newCaps} onChange={(event) => setNewCaps(event.target.value)} placeholder="gpu" />
              </label>
              <button type="button" className="button secondary" onClick={addRequirement}>Add requirement</button>
            </div>

            {configError && <ErrorBox message={configError} />}
            {configNotice && <div className="notice success">{configNotice}</div>}
            <div className="form-actions">
              <button type="button" className="button" onClick={() => void saveConfig()} disabled={savingConfig}>
                {savingConfig ? "Saving…" : "Save scheduling settings"}
              </button>
              {config && (
                <span className="muted small">
                  Current limit: {config.max_daily_section_hours} h · {Object.keys(config.lab_policy.course_requirements).length} course requirement(s)
                </span>
              )}
            </div>
          </Card>
        </>
      )}
    </div>
  );
}
