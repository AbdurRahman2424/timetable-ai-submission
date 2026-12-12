"""Serialization helpers shared by the API and the background jobs."""
from __future__ import annotations

from backend.core.results import ScheduleResult
from backend.core.state import Placement


def placement_to_dict(placement: Placement) -> dict:
    return {
        "slot_id": placement.slot_id,
        "room_id": placement.room_id,
        "teacher_id": placement.teacher_id,
    }


def placements_to_json(placements: dict[str, Placement]) -> dict[str, dict]:
    return {sid: placement_to_dict(p) for sid, p in placements.items()}


def placements_from_json(data: dict[str, dict]) -> dict[str, Placement]:
    return {sid: Placement(**p) for sid, p in data.items()}


def result_to_dict(result: ScheduleResult) -> dict:
    # ScheduleResult may carry an EvalResult in extra; keep it JSON friendly.
    extra = dict(result.extra or {})
    return {
        "solver": result.solver,
        "placements": placements_to_json(result.placements),
        "hard": result.hard,
        "soft": result.soft,
        "total": result.total,
        "history": list(result.history or []),
        "explanations": {k: list(v) for k, v in (result.explanations or {}).items()},
        "runtime_s": result.runtime_s,
        "seed": result.seed,
        "params": dict(result.params or {}),
        "extra": extra,
    }
