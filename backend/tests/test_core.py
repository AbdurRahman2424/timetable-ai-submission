"""Core solver tests: loader, blocks, penalty, move deltas, SA/GA/repair smoke."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from backend.core.ga import genetic_algorithm
from backend.core.greedy import greedy_schedule
from backend.core.loader import load_dataset
from backend.core.repair import repair_schedule
from backend.core.sa import _build_pools, simulated_annealing
from backend.core.state import Occupancy, Placement, ScheduleState
from backend.core.weights import HARD_WEIGHT, Weights

DATA = Path(__file__).resolve().parents[1] / "data" / "dataset_base.json"


def ds_slots_for(session, placement, dataset):
    """Every slot occupied by a placement (three consecutive for a lab block)."""
    return dataset.occupied_slots(placement.slot_id, session.length)


@pytest.fixture(scope="module")
def loaded():
    result = load_dataset(DATA)
    assert result.dataset is not None, result.report.errors
    return result


@pytest.fixture(scope="module")
def dataset(loaded):
    return loaded.dataset


@pytest.fixture(scope="module")
def greedy(dataset):
    return greedy_schedule(dataset, Weights.default(), seed=0)


# ---------------------------------------------------------------------------
# Loader
# ---------------------------------------------------------------------------
def test_loader_counts_and_duplicate_merge(loaded):
    report = loaded.report
    assert report.errors == []
    counts = report.counts
    expected = loaded.dataset.meta.get("counts", {})
    assert counts["courses"] == expected["courses_unique_codes"]
    assert counts["offerings"] == expected["offerings"]
    assert counts["sections"] == expected["sections"]
    assert counts["teachers"] == expected["teachers"]
    assert counts["rooms"] == expected["rooms"]
    assert counts["slots"] == expected["slots"]
    assert counts["sessions"] == len(loaded.dataset.sessions())

    assert any("duplicate course code" in warning for warning in report.warnings)
    dataset = loaded.dataset
    assert len(dataset.courses) == len({c.code for c in dataset.courses})
    assert any(c.code == "CSC 221" for c in dataset.courses)
    assert sum(1 for c in dataset.courses if c.code == "CSC 221") == 1
    assert f"C{len(dataset.courses) + 1:03d}" not in dataset.course_by_id
    # Every offering resolves to the single merged course entry.
    assert all(o.course_id in dataset.course_by_id for o in dataset.offerings)
    # Three teachers have no preferences -> warnings, neutral behaviour.
    assert sum("no slot preferences" in warning for warning in report.warnings) == 3


def test_loader_rejects_unknown_reference(tmp_path):
    raw = json.loads(DATA.read_text(encoding="utf-8"))
    raw["offerings"][0]["teacher_id"] = "T999"
    path = tmp_path / "broken.json"
    path.write_text(json.dumps(raw), encoding="utf-8")
    result = load_dataset(path)
    assert result.dataset is None
    assert any("unknown teacher" in error for error in result.report.errors)


# ---------------------------------------------------------------------------
# Blocks
# ---------------------------------------------------------------------------
def test_block_starts_are_valid_contiguous_windows(dataset):
    starts3 = dataset.block_starts(3)
    assert starts3
    for start in starts3:
        slots = dataset.occupied_slots(start, 3)
        assert len(slots) == 3
        assert len({dataset.slot_by_id[s].day for s in slots}) == 1
        assert not any(
            dataset.slot_by_id[s].blocked or dataset.slot_by_id[s].evening for s in slots
        )
        periods = {dataset.slot_by_id[s].period for s in slots}
        assert len(periods) == 3  # contiguous, allowed to cross the lunch break
        indexes = [dataset.period_index[s] for s in slots]
        assert indexes == list(range(indexes[0], indexes[0] + 3))

    assert "MON-P1" in starts3
    assert "MON-P4" in starts3
    assert "MON-P3" in starts3  # may cross lunch (only consecutive slots are required)
    assert "FRI-P4" not in starts3  # blocked (Friday prayer)
    assert "MON-E1" not in starts3  # labs never in evening slots

    starts1 = dataset.block_starts(1)
    assert "MON-P1" in starts1
    assert "FRI-P4" not in starts1
    assert all(not dataset.slot_by_id[s].evening for s in starts1)


# ---------------------------------------------------------------------------
# Penalty
# ---------------------------------------------------------------------------
def test_penalty_empty_schedule(dataset):
    state = ScheduleState(dataset, Weights.default())
    evaluation = state.penalty()
    assert (evaluation.hard, evaluation.soft, evaluation.total) == (0, 0.0, 0.0)
    assert not state.is_complete()


def test_penalty_complete_greedy_schedule(dataset, greedy):
    state = ScheduleState(dataset, Weights.default())
    state.placements = dict(greedy.placements)
    evaluation = state.penalty()
    assert state.is_complete()
    # Greedy may leave a small number of hard violations on this larger real
    # dataset; SA is the component that must deliver feasibility.
    assert 0 <= greedy.hard <= 10
    assert evaluation.hard == greedy.hard
    assert evaluation.total == pytest.approx(
        evaluation.hard * HARD_WEIGHT + evaluation.soft
    )
    # The breakdown must sum back to the totals.
    assert sum(evaluation.hard_by_type.values()) == evaluation.hard
    assert sum(evaluation.soft_by_type.values()) == pytest.approx(evaluation.soft)


def test_hard_constraints_detected(dataset):
    weights = Weights.default()
    sessions = dataset.sessions()
    theory = next(
        s for s in sessions if s.length == 1 and s.enrolled >= 50 and not s.elective_group_id
    )
    same_section = next(
        s
        for s in sessions
        if s.length == 1 and s.section_id == theory.section_id and s.id != theory.id
    )

    # Teacher / room / section clash in the same slot.
    state = ScheduleState(dataset, weights)
    state.place(theory.id, "MON-P1", "F2", theory.teacher_id)
    state.place(same_section.id, "MON-P1", "F2", theory.teacher_id)
    hard = state.penalty().hard_by_type
    assert hard.get("teacher_clash", 0) >= 1
    assert hard.get("room_clash", 0) >= 1
    assert hard.get("section_clash", 0) >= 1

    # Capacity, room type, blocked slot and fixed event.
    state = ScheduleState(dataset, weights)
    state.place(theory.id, "MON-P1", "B1", theory.teacher_id)  # capacity 30 < 50
    assert state.penalty().hard_by_type.get("room_capacity", 0) >= 1

    state = ScheduleState(dataset, weights)
    state.place(theory.id, "MON-P1", "PL1", theory.teacher_id)  # theory in a lab
    assert state.penalty().hard_by_type.get("room_type", 0) >= 1

    state = ScheduleState(dataset, weights)
    state.place(theory.id, "FRI-P4", "F2", theory.teacher_id)
    assert state.penalty().hard_by_type.get("blocked_slot", 0) >= 1

    section_session = next(
        s for s in sessions if s.length == 1 and s.section_id == "SEC-3A"
    )
    state = ScheduleState(dataset, weights)
    state.place(section_session.id, "WED-P5", "F2", section_session.teacher_id)
    assert state.penalty().hard_by_type.get("event_clash", 0) >= 1


def test_apply_move_delta_consistency(dataset, greedy):
    state = ScheduleState(dataset, Weights.default())
    state.placements = dict(greedy.placements)
    sessions = dataset.sessions()
    for session in sessions[:12]:
        slot = dataset.block_starts(session.length)[3]
        room = (
            next(r.id for r in dataset.rooms if r.type == "lab" and r.capacity >= session.enrolled)
            if session.course_type == "lab"
            else next(
                r.id
                for r in dataset.rooms
                if r.type != "lab" and r.capacity >= session.enrolled
            )
        )
        before = state.penalty().total
        delta = state.apply_move(session.id, slot, room, session.teacher_id)
        after = state.penalty().total
        assert delta == pytest.approx(after - before)


# ---------------------------------------------------------------------------
# Solver smoke tests
# ---------------------------------------------------------------------------
def test_sa_smoke(dataset):
    result = simulated_annealing(
        dataset, Weights.default(), seed=0, iterations=10_000, time_limit_s=45
    )
    assert len(result.placements) == len(dataset.sessions())
    assert result.hard == 0
    assert result.total == pytest.approx(result.hard * HARD_WEIGHT + result.soft)
    assert result.history


def test_ga_smoke(dataset, greedy):
    result = genetic_algorithm(
        dataset,
        Weights.default(),
        seed=0,
        population_size=8,
        generations=10,
        time_limit_s=60,
    )
    assert len(result.placements) == len(dataset.sessions())
    assert result.hard <= greedy.hard
    assert result.history


def test_repair_smoke() -> None:
    # Repair is smoke-tested on the compact dataset, whose greedy timetable is
    # feasible; the dense base dataset's greedy start is not (by design).
    weights = Weights.default()
    compact_path = DATA.parent / "dataset_compact.json"
    compact = load_dataset(compact_path).dataset
    assert compact is not None
    dataset = compact
    greedy = greedy_schedule(dataset, weights, seed=0)
    assert greedy.hard == 0
    pools = _build_pools(dataset)
    chosen = None
    for session in dataset.sessions():
        placement = greedy.placements[session.id]
        repair_dataset = dataset.with_overrides(
            room_unavailable={placement.room_id: ds_slots_for(session, placement, dataset)}
        )
        occupancy = Occupancy.from_placements(
            repair_dataset, greedy.placements, exclude=session.id
        )
        feasible = any(
            (slot, room) != (placement.slot_id, placement.room_id)
            and not occupancy.violations(session, Placement(slot, room, teacher))
            for slot in pools.slots_by_session.get(session.id) or pools.slots[session.length]
            for room in pools.rooms[session.id]
            for teacher in pools.teachers[session.id]
        )
        if feasible:
            chosen = (session, placement)
            break
    assert chosen is not None
    session, placement = chosen

    repaired = repair_schedule(
        dataset,
        weights,
        greedy.placements,
        closed_rooms={placement.room_id: [placement.slot_id]},
        seed=0,
        time_limit_s=10.0,
    )
    assert repaired.result.hard == 0
    assert repaired.changed
    # The affected session must move; other sessions may move too when the
    # lab inventory is tight, but feasibility is preserved.
    assert any(change["session_id"] == session.id for change in repaired.changed)
    assert repaired.kept > repaired.total / 2
    assert repaired.total == len(greedy.placements)


def test_weights_roundtrip():
    weights = Weights.default()
    assert Weights.from_dict(weights.to_dict()) == weights
    assert Weights.from_dict({"section_gap": 9, "unknown_key": 1}).section_gap == 9
