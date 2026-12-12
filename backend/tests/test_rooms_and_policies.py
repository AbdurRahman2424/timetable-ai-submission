"""Tests for the room inventory, room CRUD, lab specialization and scheduling policies."""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.core.loader import load_dataset
from backend.core.sa import simulated_annealing
from backend.core.state import ScheduleState
from backend.core.weights import Weights

DATA = Path(__file__).resolve().parents[1] / "data" / "dataset_base.json"
client = TestClient(app)


@pytest.fixture(scope="module")
def dataset():
    loaded = load_dataset(DATA)
    assert loaded.dataset is not None, loaded.report.errors
    return loaded.dataset


# ---------------------------------------------------------------------------
# Inventory
# ---------------------------------------------------------------------------
def test_room_inventory(dataset) -> None:
    rooms = {r.id: r for r in dataset.rooms}
    assert len(rooms) == 19

    labs = [r for r in rooms.values() if r.type in ("lab", "physics_lab")]
    assert len(labs) == 8

    gpu = sorted(r.name for r in rooms.values() if "gpu" in r.capabilities)
    assert gpu == ["Programming Lab 1", "Programming Lab 2", "Software Lab 1"]

    floors = {r.floor for r in rooms.values()}
    assert floors == {"Basement", "First Floor", "Second Floor", "Third Floor", "Fourth Floor"}

    network = [r for r in rooms.values() if "network" in r.capabilities]
    assert len(network) == 1 and network[0].name == "Networks Lab"
    linux = [r for r in rooms.values() if "linux" in r.capabilities]
    assert len(linux) == 1 and "Linux" in " ".join(linux[0].equipment)
    physics = [r for r in rooms.values() if r.type == "physics_lab"]
    assert len(physics) == 1 and physics[0].name == "Electronics Lab"


def test_lab_policy_loaded(dataset) -> None:
    assert dataset.course_requirements.get("CSC 412") == frozenset({"gpu"})
    assert dataset.course_requirements.get("CSL 320") == frozenset({"linux"})
    assert dataset.max_daily_section_hours == 6


# ---------------------------------------------------------------------------
# Room CRUD via the API (on a throw-away dataset copy)
# ---------------------------------------------------------------------------
def test_room_crud_and_persistence() -> None:
    uploads = DATA.parent / "uploads"
    uploads.mkdir(exist_ok=True)
    name = "test_rooms"
    target = uploads / f"{name}.json"
    shutil.copy(DATA, target)
    try:
        payload = client.get(f"/api/datasets/{name}/rooms").json()
        assert payload["stats"]["total"] == 19
        assert payload["stats"]["gpu_labs"] == 3
        assert payload["stats"]["classrooms"] == 11
        assert payload["stats"]["laboratories"] == 8

        created = client.post(f"/api/datasets/{name}/rooms", json={
            "id": "TEST-1", "name": "Test Room", "type": "classroom",
            "floor": "First Floor", "capacity": 45, "building": "Main",
            "capabilities": ["projector"], "equipment": ["Whiteboard"],
        })
        assert created.status_code == 200, created.text
        assert client.get(f"/api/datasets/{name}/rooms").json()["stats"]["total"] == 20

        updated = client.put(f"/api/datasets/{name}/rooms/TEST-1", json={
            "name": "Renamed Room", "type": "lab", "capabilities": ["gpu"],
        })
        assert updated.status_code == 200, updated.text
        payload = client.get(f"/api/datasets/{name}/rooms").json()
        room = next(r for r in payload["rooms"] if r["id"] == "TEST-1")
        assert room["name"] == "Renamed Room"
        assert room["type"] == "lab"
        assert "gpu" in room["capabilities"]
        assert payload["stats"]["gpu_labs"] == 4

        deleted = client.delete(f"/api/datasets/{name}/rooms/TEST-1")
        assert deleted.status_code == 200
        assert client.get(f"/api/datasets/{name}/rooms").json()["stats"]["total"] == 19

        # Persisted on disk, not just in memory.
        reloaded = load_dataset(target).dataset
        assert reloaded is not None and len(reloaded.rooms) == 19

        bad = client.post(f"/api/datasets/{name}/rooms",
                          json={"id": "X", "name": "X", "type": "spaceship"})
        assert bad.status_code == 400
        duplicate = client.post(f"/api/datasets/{name}/rooms",
                                json={"id": "F2", "name": "Dup"})
        assert duplicate.status_code == 409
    finally:
        target.unlink(missing_ok=True)


def test_config_api() -> None:
    original = client.get("/api/datasets/dataset_base/config").json()
    assert original["max_daily_section_hours"] == 6
    try:
        response = client.put("/api/datasets/dataset_base/config",
                              json={"max_daily_section_hours": 5})
        assert response.status_code == 200, response.text
        assert client.get("/api/datasets/dataset_base/config").json()[
            "max_daily_section_hours"] == 5
    finally:
        client.put("/api/datasets/dataset_base/config",
                   json={"max_daily_section_hours": original["max_daily_section_hours"]})


# ---------------------------------------------------------------------------
# Scheduling constraints
# ---------------------------------------------------------------------------
def _gpu_lab_session(dataset):
    return next(s for s in dataset.sessions()
                if s.course_type == "lab" and "gpu" in dataset.session_required_capabilities(s))


def test_gpu_lab_cannot_use_non_gpu_room(dataset) -> None:
    session = _gpu_lab_session(dataset)
    non_gpu = next(r for r in dataset.rooms if r.type == "lab" and "gpu" not in r.capabilities)
    state = ScheduleState(dataset, Weights.default())
    state.place(session.id, dataset.block_starts(3)[0], non_gpu.id, session.teacher_id)
    assert state.penalty().hard_by_type.get("lab_capability", 0) >= 1

    gpu_room = next(r for r in dataset.rooms if "gpu" in r.capabilities)
    state = ScheduleState(dataset, Weights.default())
    state.place(session.id, dataset.block_starts(3)[0], gpu_room.id, session.teacher_id)
    assert state.penalty().hard_by_type.get("lab_capability", 0) == 0


def test_solutions_respect_lab_specialization(dataset) -> None:
    result = simulated_annealing(dataset, Weights.default(), seed=0,
                                 iterations=3000, time_limit_s=60)
    for session_id, placement in result.placements.items():
        session = dataset.session_by_id[session_id]
        if session.course_type == "lab":
            room = dataset.room_by_id[placement.room_id]
            assert dataset.room_compatible(session, room), (
                session_id, room.id, sorted(dataset.session_required_capabilities(session)))


def test_teacher_lab_pairing_is_hard(dataset) -> None:
    pair = next((s for s in dataset.sessions()
                 if s.course_type == "lab" and s.paired_theory_session_ids), None)
    assert pair is not None, "dataset has no theory-lab pair"
    theory = dataset.session_by_id[pair.paired_theory_session_ids[0]]
    other_teacher = next(t.id for t in dataset.teachers if t.id != theory.teacher_id)

    state = ScheduleState(dataset, Weights.default())
    state.place(theory.id, "MON-P1", "F2", theory.teacher_id)
    state.place(pair.id, dataset.block_starts(3)[0], "PL1", other_teacher)
    assert state.penalty().hard_by_type.get("teacher_pairing", 0) >= 1

    state = ScheduleState(dataset, Weights.default())
    state.place(theory.id, "MON-P1", "F2", theory.teacher_id)
    state.place(pair.id, dataset.block_starts(3)[0], "PL1", theory.teacher_id)
    assert state.penalty().hard_by_type.get("teacher_pairing", 0) == 0


def test_max_daily_section_hours_is_hard(dataset) -> None:
    section = dataset.sections[0]
    sessions = [s for s in dataset.sessions()
                if s.section_id == section.id and s.length == 1][:3]
    assert len(sessions) == 3
    original = dataset.max_daily_section_hours
    dataset.max_daily_section_hours = 2
    try:
        state = ScheduleState(dataset, Weights.default())
        for i, session in enumerate(sessions):
            state.place(session.id, f"MON-P{4 + i}", "F2", session.teacher_id)
        assert state.penalty().hard_by_type.get("section_daily_hours", 0) >= 1
    finally:
        dataset.max_daily_section_hours = original


def test_one_class_day_is_penalized(dataset) -> None:
    section = dataset.sections[0]
    session = next(s for s in dataset.sessions()
                   if s.section_id == section.id and s.length == 1)
    state = ScheduleState(dataset, Weights.default())
    state.place(session.id, "MON-P4", "F2", session.teacher_id)
    assert state.penalty().soft_by_type.get(
        "one_class_day", 0) >= Weights.default().one_class_day


def test_theory_before_lab_preference(dataset) -> None:
    pair = next((s for s in dataset.sessions()
                 if s.course_type == "lab" and s.paired_theory_session_ids), None)
    assert pair is not None
    theory = dataset.session_by_id[pair.paired_theory_session_ids[0]]
    weight = Weights.default().theory_before_lab

    state = ScheduleState(dataset, Weights.default())
    state.place(pair.id, "MON-P1", "PL1", theory.teacher_id)     # lab Mon
    state.place(theory.id, "WED-P1", "F2", theory.teacher_id)      # theory Wed
    assert state.penalty().soft_by_type.get("theory_before_lab", 0) >= weight

    state = ScheduleState(dataset, Weights.default())
    state.place(theory.id, "MON-P1", "F2", theory.teacher_id)      # theory Mon
    state.place(pair.id, "WED-P1", "PL1", theory.teacher_id)     # lab Wed
    assert state.penalty().soft_by_type.get("theory_before_lab", 0) == 0
