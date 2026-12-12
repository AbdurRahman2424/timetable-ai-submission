"""FastAPI application for the Intelligent University Timetable Scheduling system."""
from __future__ import annotations

import csv
import io
import json
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from fastapi.staticfiles import StaticFiles

from backend.core.loader import load_dataset
from backend.core.state import Occupancy, ScheduleState
from backend.core.weights import Weights

from .jobs import JobStore, resolve_params, run_repair_sync, start_solver
from .schemas import (CompareRequest, ConfigUpdate, EditRequest, RescheduleRequest, RoomIn,
                      RoomUpdate, RunRequest)
from .serialization import placements_from_json

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "backend" / "data"
UPLOAD_DIR = DATA_DIR / "uploads"
RUNS_DIR = PROJECT_ROOT / "results" / "runs"

app = FastAPI(title="Timetable AI", version="0.1.0",
              description="Intelligent University Timetable Scheduling API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

store = JobStore(RUNS_DIR)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _safe_name(name: str) -> str:
    if not name or "/" in name or "\\" in name or ".." in name:
        raise HTTPException(status_code=400, detail="Invalid dataset name")
    return name


def _dataset_files() -> dict[str, Path]:
    files: dict[str, Path] = {}
    if UPLOAD_DIR.exists():
        for path in sorted(UPLOAD_DIR.glob("*.json")):
            files[path.stem] = path
    for path in sorted(DATA_DIR.glob("*.json")):
        files[path.stem] = path
    return files


def _dataset_path(name: str) -> Path:
    _safe_name(name)
    files = _dataset_files()
    if name not in files:
        raise HTTPException(status_code=404, detail=f"Dataset '{name}' not found")
    return files[name]


def _load_dataset(name: str):
    loaded = load_dataset(_dataset_path(name))
    if loaded.dataset is None:
        raise HTTPException(status_code=422, detail={"errors": loaded.report.errors})
    return loaded.dataset, loaded.report


def _get_job(run_id: str):
    job = store.get(run_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found")
    return job


ROOM_TYPES = {"classroom", "lab", "physics_lab", "auditorium", "library"}


def _room_dict(room) -> dict:
    return {
        "id": room.id,
        "name": room.name,
        "type": room.type,
        "floor": room.floor,
        "capacity": room.capacity,
        "building": room.building,
        "capabilities": list(room.capabilities),
        "equipment": list(room.equipment),
    }


def _validate_room(room: dict) -> None:
    if not isinstance(room.get("id"), str) or not room["id"].strip():
        raise HTTPException(status_code=400, detail="Room id is required")
    if not isinstance(room.get("name"), str) or not room["name"].strip():
        raise HTTPException(status_code=400, detail="Room name is required")
    if room.get("type") not in ROOM_TYPES:
        raise HTTPException(status_code=400,
                            detail=f"Room type must be one of {sorted(ROOM_TYPES)}")
    capacity = room.get("capacity")
    if not isinstance(capacity, int) or capacity <= 0:
        raise HTTPException(status_code=400, detail="Room capacity must be a positive integer")
    for key in ("capabilities", "equipment"):
        value = room.get(key, [])
        if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
            raise HTTPException(status_code=400, detail=f"Room {key} must be a list of strings")


def _rooms_payload(name: str) -> dict:
    dataset, _ = _load_dataset(name)
    rooms = [_room_dict(r) for r in dataset.rooms]
    stats = {
        "total": len(rooms),
        "classrooms": sum(1 for r in rooms if r["type"] == "classroom"),
        "laboratories": sum(1 for r in rooms if r["type"] in ("lab", "physics_lab")),
        "gpu_labs": sum(1 for r in rooms if "gpu" in r["capabilities"]),
        "auditoriums": sum(1 for r in rooms if r["type"] == "auditorium"),
        "libraries": sum(1 for r in rooms if r["type"] == "library"),
        "floors": len({r["floor"] for r in rooms if r["floor"]}),
    }
    return {
        "rooms": rooms,
        "stats": stats,
        "floors": sorted({r["floor"] for r in rooms if r["floor"]}),
        "room_types": sorted({r["type"] for r in rooms}),
        "capabilities": sorted({cap for r in rooms for cap in r["capabilities"]}),
        "equipment": sorted({item for r in rooms for item in r["equipment"]}),
    }


def _mutate_dataset(name: str, mutator) -> dict:
    """Apply a mutation to a dataset file, validate it, then persist atomically."""
    path = _dataset_path(name)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=422, detail=f"Dataset is not valid JSON: {exc}") from exc

    mutator(raw)

    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(raw, indent=2), encoding="utf-8")
    loaded = load_dataset(tmp)
    if loaded.dataset is None:
        tmp.unlink(missing_ok=True)
        raise HTTPException(status_code=422, detail={"errors": loaded.report.errors})

    counts = loaded.report.counts
    meta_counts = raw.setdefault("meta", {}).setdefault("counts", {})
    meta_counts.update({
        "courses_catalog_entries": len(raw.get("courses", [])),
        "courses_unique_codes": counts.get("courses", 0),
        "sections": counts.get("sections", 0),
        "teachers": counts.get("teachers", 0),
        "rooms": counts.get("rooms", 0),
        "labs": sum(1 for r in raw.get("rooms", [])
                    if r.get("type") in ("lab", "physics_lab")),
        "offerings": counts.get("offerings", 0),
        "elective_groups": counts.get("elective_groups", 0),
        "slots": counts.get("slots", 0),
    })
    tmp.write_text(json.dumps(raw, indent=2), encoding="utf-8")
    tmp.replace(path)
    return {
        "ok": True,
        "warnings": loaded.report.warnings,
        "infos": loaded.report.infos,
        "counts": meta_counts,
    }


def _summary(dataset) -> dict:
    return {
        "name": dataset.meta.get("name", ""),
        "counts": dataset.meta.get("counts", {}),
        "sections": [{"id": s.id, "name": s.name, "semester": s.semester, "size": s.size}
                     for s in dataset.sections],
        "teachers": [{"id": t.id, "name": t.name, "rank": t.rank, "areas": list(t.areas),
                      "max_weekly_hours": t.max_weekly_hours}
                     for t in dataset.teachers],
        "rooms": [_room_dict(r) for r in dataset.rooms],
        "courses": [{"id": c.id, "code": c.code, "name": c.name, "semester": c.semester,
                     "type": c.type, "credit_hours": c.credit_hours, "area": c.area}
                    for c in dataset.courses],
        "slots": [{"id": s.id, "day": s.day, "period": s.period, "start": s.start,
                   "end": s.end, "evening": s.evening, "blocked": s.blocked}
                  for s in dataset.slots],
        "settings": {"max_daily_section_hours": dataset.max_daily_section_hours},
        "lab_policy": {
            "course_requirements": {code: sorted(caps)
                                    for code, caps in dataset.course_requirements.items()},
            "default_requirements": sorted(dataset.default_lab_requirements),
        },
    }


def _elective_section_name(dataset, group_id: str | None) -> str:
    if not group_id:
        return ""
    group = dataset.elective_group_by_id.get(group_id)
    if group is None:
        return f"Elective {group_id}"
    members = "/".join(dataset.section_by_id[m].name for m in group.member_sections
                       if m in dataset.section_by_id)
    return f"Elective {members}" if members else f"Elective {group_id}"


def _timetable_entries(job, dataset) -> list[dict]:
    if job.result is None:
        raise HTTPException(status_code=409, detail="Run has no result yet")
    placements = placements_from_json(job.result.get("placements", {}))
    entries = []
    for session in dataset.sessions():
        placement = placements.get(session.id)
        if placement is None:
            continue
        slots = dataset.occupied_slots(placement.slot_id, session.length)
        first = dataset.slot_by_id[placement.slot_id]
        course = dataset.course_by_id[session.course_id]
        room = dataset.room_by_id.get(placement.room_id)
        teacher = dataset.teacher_by_id[placement.teacher_id]
        if session.elective_group_id:
            section_id = session.elective_group_id
            section_name = _elective_section_name(dataset, session.elective_group_id)
        else:
            section = dataset.section_by_id[session.section_id]
            section_id, section_name = section.id, section.name
        entries.append({
            "session_id": session.id,
            "start_slot_id": placement.slot_id,
            "slots": slots,
            "day": first.day,
            "period": first.period,
            "length": session.length,
            "room_id": placement.room_id,
            "room_name": room.name.strip() if room else placement.room_id,
            "teacher_id": placement.teacher_id,
            "teacher_name": teacher.name,
            "section_id": section_id,
            "section_name": section_name,
            "elective_group_id": session.elective_group_id,
            "course_code": course.code,
            "course_name": course.name,
            "course_type": course.type,
            "enrolled": session.enrolled,
        })
    return entries


def _csv_text(entries: list[dict], dataset) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["section", "day", "period", "start_time", "end_time", "course_code",
                     "course_name", "course_type", "teacher", "room", "building", "enrolled"])
    for entry in entries:
        slots = entry["slots"]
        first = dataset.slot_by_id[slots[0]]
        last = dataset.slot_by_id[slots[-1]]
        room = dataset.room_by_id.get(entry["room_id"])
        writer.writerow([
            entry["section_name"], entry["day"],
            entry["period"] if entry["length"] == 1 else f"{entry['period']}-{last.period}",
            first.start, last.end, entry["course_code"], entry["course_name"],
            entry["course_type"], entry["teacher_name"], entry["room_name"],
            room.building if room else "", entry["enrolled"],
        ])
    return buffer.getvalue()


# ---------------------------------------------------------------------------
# Meta
# ---------------------------------------------------------------------------

@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}


# ---------------------------------------------------------------------------
# Datasets
# ---------------------------------------------------------------------------

@app.get("/api/datasets")
def list_datasets() -> list[dict]:
    result = []
    for name, path in _dataset_files().items():
        loaded = load_dataset(path)
        counts = loaded.report.counts or (
            loaded.dataset.meta.get("counts", {}) if loaded.dataset else {})
        result.append({"name": name, "path": str(path), "counts": counts,
                       "valid": loaded.dataset is not None})
    result.sort(key=lambda item: (item["name"] != "dataset_base", item["name"]))
    return result


@app.get("/api/datasets/{name}")
def get_dataset(name: str) -> dict:
    dataset, _ = _load_dataset(name)
    payload = {"name": name, **_summary(dataset)}
    return payload


@app.get("/api/datasets/{name}/validate")
def validate_dataset(name: str) -> dict:
    loaded = load_dataset(_dataset_path(name))
    return {
        "errors": loaded.report.errors,
        "warnings": loaded.report.warnings,
        "infos": loaded.report.infos,
        "counts": loaded.report.counts,
    }


@app.post("/api/datasets")
async def upload_dataset(file: UploadFile = File(...)) -> dict:
    if not (file.filename or "").lower().endswith(".json"):
        raise HTTPException(status_code=400, detail="Dataset must be a .json file")
    raw = await file.read()
    if len(raw) > 5 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="Dataset exceeds 5 MB")
    try:
        json.loads(raw)
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=400, detail=f"Invalid JSON: {exc}") from exc

    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    name = Path(file.filename or "upload.json").stem
    target = UPLOAD_DIR / f"{name}.json"
    target.write_bytes(raw)

    loaded = load_dataset(target)
    return {
        "name": name,
        "errors": loaded.report.errors,
        "warnings": loaded.report.warnings,
        "infos": loaded.report.infos,
        "counts": loaded.report.counts,
        "valid": loaded.dataset is not None,
    }


# ---------------------------------------------------------------------------
# Rooms and scheduling configuration
# ---------------------------------------------------------------------------

@app.get("/api/datasets/{name}/rooms")
def list_rooms(name: str) -> dict:
    return _rooms_payload(name)


@app.post("/api/datasets/{name}/rooms")
def add_room(name: str, room: RoomIn) -> dict:
    entry = room.model_dump()

    def mutate(raw: dict) -> None:
        rooms = raw.setdefault("rooms", [])
        if any(r.get("id") == entry["id"] for r in rooms):
            raise HTTPException(status_code=409, detail=f"Room '{entry['id']}' already exists")
        _validate_room(entry)
        rooms.append(entry)

    return _mutate_dataset(name, mutate)


@app.put("/api/datasets/{name}/rooms/{room_id}")
def update_room(name: str, room_id: str, update: RoomUpdate) -> dict:
    changes = {k: v for k, v in update.model_dump().items() if v is not None}

    def mutate(raw: dict) -> None:
        rooms = raw.setdefault("rooms", [])
        room = next((r for r in rooms if r.get("id") == room_id), None)
        if room is None:
            raise HTTPException(status_code=404, detail=f"Room '{room_id}' not found")
        room.update(changes)
        _validate_room(room)

    return _mutate_dataset(name, mutate)


@app.delete("/api/datasets/{name}/rooms/{room_id}")
def delete_room(name: str, room_id: str) -> dict:
    def mutate(raw: dict) -> None:
        rooms = raw.setdefault("rooms", [])
        if not any(r.get("id") == room_id for r in rooms):
            raise HTTPException(status_code=404, detail=f"Room '{room_id}' not found")
        raw["rooms"] = [r for r in rooms if r.get("id") != room_id]

    return _mutate_dataset(name, mutate)


@app.get("/api/datasets/{name}/config")
def get_config(name: str) -> dict:
    dataset, _ = _load_dataset(name)
    return {
        "max_daily_section_hours": dataset.max_daily_section_hours,
        "lab_policy": {
            "course_requirements": {code: sorted(caps)
                                    for code, caps in dataset.course_requirements.items()},
            "default_requirements": sorted(dataset.default_lab_requirements),
        },
        "soft_weights": Weights.default().to_dict(),
    }


@app.put("/api/datasets/{name}/config")
def update_config(name: str, config: ConfigUpdate) -> dict:
    def mutate(raw: dict) -> None:
        if config.max_daily_section_hours is not None:
            if not 1 <= config.max_daily_section_hours <= 12:
                raise HTTPException(status_code=400,
                                    detail="max_daily_section_hours must be between 1 and 12")
            raw.setdefault("settings", {})["max_daily_section_hours"] = \
                config.max_daily_section_hours
        if config.lab_policy is not None:
            raw["lab_policy"] = config.lab_policy

    return _mutate_dataset(name, mutate)


# ---------------------------------------------------------------------------
# Runs
# ---------------------------------------------------------------------------

@app.get("/api/runs")
def list_runs() -> list[dict]:
    return store.list_runs()


def _run_comparison(job) -> dict:
    result = job.result or {}
    placements_data = result.get("placements") or {}
    hard = result.get("hard", job.best_hard)
    soft = result.get("soft", job.best_soft)
    total = result.get("total")
    if total is None and hard is not None and soft is not None:
        total = hard * 1000 + soft
    hard_by_type: dict[str, int] = {}
    soft_by_type: dict[str, float] = {}
    if placements_data:
        try:
            dataset, _report = _load_dataset(job.dataset_name)
            weights = Weights.from_dict(job.weights) if job.weights else Weights.default()
            state = ScheduleState(dataset, weights)
            state.placements = placements_from_json(placements_data)
            evaluation = state.penalty()
            hard_by_type = dict(evaluation.hard_by_type)
            soft_by_type = {k: round(v, 3) for k, v in evaluation.soft_by_type.items()}
        except Exception:
            pass
    return {
        "run_id": job.run_id,
        "status": job.status,
        "solver": job.solver,
        "seed": job.seed,
        "dataset_name": job.dataset_name,
        "created_at": job.created_at,
        "parent_run_id": job.parent_run_id,
        "params": job.params or result.get("params", {}),
        "has_result": job.result is not None,
        "sessions": len(placements_data) or None,
        "hard": hard,
        "soft": soft,
        "total": total,
        "runtime_s": result.get("runtime_s", job.elapsed_s),
        "elapsed_s": job.elapsed_s,
        "hard_by_type": hard_by_type,
        "soft_by_type": soft_by_type,
        "error": job.error,
    }


@app.post("/api/runs/compare")
def compare_runs(request: CompareRequest) -> dict:
    runs = [_run_comparison(_get_job(run_id)) for run_id in request.run_ids]
    candidates = [r for r in runs if r["has_result"] and r["hard"] is not None]
    best_run_id = None
    if candidates:
        best = min(
            candidates,
            key=lambda r: (
                r["hard"],
                r["soft"] if r["soft"] is not None else float("inf"),
                r["runtime_s"] if r["runtime_s"] is not None else float("inf"),
            ),
        )
        best_run_id = best["run_id"]
    return {"runs": runs, "best_run_id": best_run_id}


@app.post("/api/runs")
def create_run(request: RunRequest) -> dict:
    _dataset_path(request.dataset_name)  # 404 early
    params = resolve_params(request.solver, request.params)
    job = store.create(
        dataset_name=request.dataset_name,
        dataset_path=str(_dataset_path(request.dataset_name)),
        solver=request.solver,
        seed=request.seed,
        params=params,
        weights=request.weights or {},
    )
    start_solver(store, job)
    return {"run_id": job.run_id}


@app.get("/api/runs/{run_id}")
def get_run(run_id: str) -> dict:
    return _get_job(run_id).to_public()


@app.get("/api/runs/{run_id}/convergence")
def get_convergence(run_id: str) -> dict:
    job = _get_job(run_id)
    return {"history": job.history}


@app.get("/api/runs/{run_id}/timetable")
def get_timetable(run_id: str) -> dict:
    job = _get_job(run_id)
    dataset, _ = _load_dataset(job.dataset_name)
    entries = _timetable_entries(job, dataset)
    elective_sections = [
        {"id": g.id, "name": _elective_section_name(dataset, g.id)}
        for g in dataset.elective_groups
    ]
    return {
        "entries": entries,
        "sections": [{"id": s.id, "name": s.name} for s in dataset.sections] + elective_sections,
        "teachers": [{"id": t.id, "name": t.name} for t in dataset.teachers],
        "rooms": [{"id": r.id, "name": r.name.strip(), "type": r.type, "floor": r.floor,
                   "capabilities": list(r.capabilities)} for r in dataset.rooms],
    }


@app.get("/api/runs/{run_id}/export.csv")
def export_csv(run_id: str) -> Response:
    job = _get_job(run_id)
    dataset, _ = _load_dataset(job.dataset_name)
    entries = _timetable_entries(job, dataset)
    return Response(
        content=_csv_text(entries, dataset),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{run_id}.csv"'},
    )


@app.post("/api/runs/{run_id}/reschedule")
def reschedule(run_id: str, request: RescheduleRequest) -> dict:
    parent = _get_job(run_id)
    if parent.result is None:
        raise HTTPException(status_code=409, detail="Run has no timetable yet")
    if not parent.dataset_path:  # job restored from disk
        parent.dataset_path = str(_dataset_path(parent.dataset_name))
    job = run_repair_sync(
        store, parent,
        unavailable=request.unavailable,
        closed_rooms=request.closed_rooms,
        time_limit_s=request.time_limit_s,
        seed=request.seed,
    )
    if job.status == "error":
        raise HTTPException(status_code=500, detail=job.error)
    return {"run_id": job.run_id, "diff": job.diff}


@app.post("/api/runs/{run_id}/edit")
def edit_run(run_id: str, request: EditRequest) -> dict:
    job = _get_job(run_id)
    if job.result is None:
        raise HTTPException(status_code=409, detail="Run has no timetable yet")
    dataset, _ = _load_dataset(job.dataset_name)
    weights = Weights.from_dict(job.weights) if job.weights else Weights.default()

    placements = placements_from_json(job.result.get("placements", {}))
    if request.session_id not in placements:
        raise HTTPException(status_code=404, detail="Session not found in this run")

    state = ScheduleState(dataset, weights)
    for sid, placement in placements.items():
        state.place(sid, placement.slot_id, placement.room_id, placement.teacher_id)

    before = state.penalty()
    try:
        state.apply_move(request.session_id, request.slot_id, request.room_id, request.teacher_id)
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    after = state.penalty()

    violations = [f"{kind}: {count}"
                  for kind, count in sorted(after.hard_by_type.items()) if count]
    return {
        "ok": after.hard <= before.hard,
        "hard": after.hard,
        "soft": after.soft,
        "violations": violations,
        "violation_details": [{"type": kind, "count": count}
                              for kind, count in sorted(after.hard_by_type.items()) if count],
        "delta": {"hard": after.hard - before.hard,
                  "soft": round(after.soft - before.soft, 3)},
    }


@app.get("/api/runs/{run_id}/explain/{session_id}")
def explain(run_id: str, session_id: str) -> dict:
    job = _get_job(run_id)
    if job.result is None:
        raise HTTPException(status_code=409, detail="Run has no result yet")
    dataset, _report = _load_dataset(job.dataset_name)
    session = dataset.session_by_id.get(session_id)
    if session is None:
        raise HTTPException(status_code=404, detail=f"Unknown session '{session_id}'")
    placements = placements_from_json(job.result.get("placements", {}))
    current = placements.get(session_id)
    reasons = list((job.result.get("explanations") or {}).get(session_id, []))
    hard_by_type: dict[str, int] = {}
    if current is not None:
        occupancy = Occupancy.from_placements(dataset, placements, exclude=session_id)
        hard_by_type = {
            kind: count
            for kind, count in occupancy.violations(session, current).items() if count
        }
        labels = {
            "room_capacity": "room capacity is below the enrolled size",
            "room_type": "room type does not match the session type",
            "lab_capability": "lab room lacks a required capability",
            "teacher_qualification": "teacher is not qualified for this course area",
            "teacher_clash": "teacher is already teaching another session in an occupied slot",
            "room_clash": "room is already occupied in an occupied slot",
            "section_clash": "section already has a session in an occupied slot",
            "event_clash": "placement clashes with a fixed event/CSP slot",
            "teacher_unavailable": "teacher is unavailable in an occupied slot",
            "blocked_slot": "placement uses a blocked slot",
            "room_closed": "room is closed in an occupied slot",
        }
        for kind, count in sorted(hard_by_type.items()):
            reasons.append(f"{labels.get(kind, kind)} ({count} slot check{'s' if count != 1 else ''})")
        if session.paired_theory_session_ids:
            paired_teachers = {
                placements[sid].teacher_id
                for sid in session.paired_theory_session_ids
                if sid in placements
            }
            if paired_teachers and current.teacher_id not in paired_teachers:
                hard_by_type["teacher_pairing"] = hard_by_type.get("teacher_pairing", 0) + 1
                reasons.append("theory and lab components must share the same teacher")
    if not reasons:
        reasons = ["Current placement has no hard violations against the rest of the timetable."]
    return {
        "session_id": session_id,
        "reasons": reasons,
        "current": {
            "slot_id": current.slot_id if current else None,
            "room_id": current.room_id if current else None,
            "teacher_id": current.teacher_id if current else None,
            "hard_by_type": hard_by_type,
        },
    }


# ---------------------------------------------------------------------------
# Serve the built React app when available
# ---------------------------------------------------------------------------

_FRONTEND_DIST = PROJECT_ROOT / "frontend" / "dist"
if _FRONTEND_DIST.exists():
    app.mount("/", StaticFiles(directory=_FRONTEND_DIST, html=True), name="frontend")
