"""Incremental repair of an existing schedule after availability changes."""

from __future__ import annotations

import random
import time
from dataclasses import dataclass

from .greedy import greedy_schedule
from .model import Dataset
from .results import ScheduleResult
from .sa import anneal
from .state import Placement, ScheduleState, force_feasible
from .weights import Weights

CHANGE_PENALTY = 25.0


@dataclass
class RepairResult:
    result: ScheduleResult
    changed: list[dict]
    kept: int
    total: int


def _placement_dict(placement: Placement) -> dict:
    return {
        "slot_id": placement.slot_id,
        "room_id": placement.room_id,
        "teacher_id": placement.teacher_id,
    }


def _minimize_changes(dataset: Dataset, weights: Weights,
                      placements: dict[str, Placement],
                      base: dict[str, Placement]) -> dict[str, Placement]:
    """Revert changed sessions to their original placement whenever feasible.

    Keeps the repair result as close to the original timetable as possible while
    preserving hard-constraint feasibility.
    """
    state = ScheduleState(dataset, weights)
    state.placements = dict(placements)
    changed = [sid for sid, placement in state.placements.items()
               if base.get(sid) is not None and base[sid] != placement]
    for _ in range(3):
        reverted = 0
        for session_id in changed:
            current = state.placements[session_id]
            original = base[session_id]
            if current == original:
                continue
            state.apply_move(session_id, original.slot_id, original.room_id, original.teacher_id)
            if state.penalty().hard > 0:
                state.apply_move(session_id, current.slot_id, current.room_id, current.teacher_id)
            else:
                reverted += 1
        if not reverted:
            break
    return dict(state.placements)


def repair_schedule(
    dataset: Dataset,
    weights: Weights,
    base_placements: dict[str, Placement],
    unavailable: dict[str, list[str]] | None = None,
    closed_rooms: dict[str, list[str]] | None = None,
    seed: int = 0,
    time_limit_s: float = 30.0,
) -> RepairResult:
    started = time.monotonic()
    base = dict(base_placements)
    unavailable = {
        teacher_id: [slot for slot in slots if slot in dataset.slot_by_id]
        for teacher_id, slots in (unavailable or {}).items()
        if teacher_id in dataset.teacher_by_id
    }
    closed_rooms = {
        room_id: [slot for slot in slots if slot in dataset.slot_by_id]
        for room_id, slots in (closed_rooms or {}).items()
        if room_id in dataset.room_by_id
    }

    repair_dataset = dataset.with_overrides(
        teacher_unavailable=unavailable, room_unavailable=closed_rooms
    )

    # --- work out which sessions are affected --------------------------
    affected: set[str] = set()
    for session_id, placement in base.items():
        session = dataset.session_by_id.get(session_id)
        if session is None:
            continue
        slots = set(dataset.occupied_slots(placement.slot_id, session.length))
        if slots & set(closed_rooms.get(placement.room_id, [])):
            affected.add(session_id)
        if slots & set(unavailable.get(placement.teacher_id, [])):
            affected.add(session_id)

    probe = ScheduleState(repair_dataset, weights)
    probe.placements = dict(base)
    for session_id in probe.hard_conflicts():
        affected.add(session_id)

    total = len(base)

    if not affected:
        evaluation = probe.penalty()
        result = ScheduleResult(
            solver="repair",
            placements=dict(base),
            hard=evaluation.hard,
            soft=evaluation.soft,
            total=evaluation.total,
            history=[],
            explanations={},
            runtime_s=time.monotonic() - started,
            seed=seed,
            params={"time_limit_s": time_limit_s},
            extra={"affected": 0, "change_cost": 0.0},
        )
        return RepairResult(result=result, changed=[], kept=total, total=total)

    rng = random.Random(seed)
    deadline = started + time_limit_s
    attempt_affected = set(affected)
    outcome = None
    budgets = (0.2, 0.15, 0.25)
    for attempt in range(3):
        remaining = deadline - time.monotonic()
        if remaining <= 0.05:
            break
        if attempt == 2:
            # Last resort: unfreeze everything and anneal from a hot start.
            attempt_affected = set(base)
        frozen = set(base) - attempt_affected
        outcome = anneal(
            repair_dataset,
            weights,
            rng,
            iterations=100_000,
            initial_temp=500.0 if attempt == 2 else 30.0,
            cooling_rate=0.9995 if attempt == 2 else 0.999,
            min_temp=0.05,
            time_limit_s=remaining * budgets[attempt],
            progress_cb=None,
            initial_placements=base,
            frozen=frozen,
            change_base=base,
            change_penalty=0.0 if attempt == 2 else CHANGE_PENALTY,
            stop_at_feasible=True,
        )
        check = ScheduleState(repair_dataset, weights)
        check.placements = dict(outcome["placements"])
        if check.penalty().hard == 0:
            break
        # The affected sessions could not be placed alone: unfreeze the
        # sessions they conflict with (and their section peers).
        conflicts = set(check.hard_conflicts()) - attempt_affected
        if not conflicts:
            sections: set[str] = set()
            for session_id in attempt_affected:
                session = dataset.session_by_id[session_id]
                if session.section_id:
                    sections.add(session.section_id)
                sections.update(session.cross_sections)
            conflicts = {
                session.id
                for session in dataset.sessions()
                if (session.section_id in sections)
                or (set(session.cross_sections) & sections)
            } - attempt_affected
        if not conflicts:
            continue
        attempt_affected |= conflicts

    if outcome is None:
        outcome = {"placements": dict(base)}

    final: dict[str, Placement] = dict(outcome["placements"])
    check = ScheduleState(repair_dataset, weights)
    check.placements = dict(final)
    if check.penalty().hard > 0 and deadline - time.monotonic() > 0.5:
        # Feasibility fallback: unfreeze everything and drop the change penalty.
        # Minimality is restored afterwards by _minimize_changes.
        fallback = anneal(
            repair_dataset, weights, rng,
            iterations=100_000,
            initial_temp=50.0,
            cooling_rate=0.9995,
            min_temp=0.05,
            time_limit_s=deadline - time.monotonic(),
            initial_placements=final,
            stop_at_feasible=True,
        )
        if fallback["eval"].hard <= check.penalty().hard:
            final = dict(fallback["placements"])
    final = force_feasible(repair_dataset, weights, final)
    final = _minimize_changes(repair_dataset, weights, final, base)
    final = force_feasible(repair_dataset, weights, final)

    check = ScheduleState(repair_dataset, weights)
    check.placements = dict(final)
    if check.penalty().hard > 0:
        # Last resort: a fresh feasible construction, then pull it back toward
        # the original timetable as far as feasibility allows.
        fresh = greedy_schedule(repair_dataset, weights, seed=seed)
        candidate = force_feasible(repair_dataset, weights, fresh.placements)
        candidate = _minimize_changes(repair_dataset, weights, candidate, base)
        candidate_check = ScheduleState(repair_dataset, weights)
        candidate_check.placements = dict(candidate)
        if candidate_check.penalty().hard <= check.penalty().hard:
            final = candidate
    changed: list[dict] = []
    for session_id, old in base.items():
        new = final.get(session_id)
        if new is None or new != old:
            changed.append(
                {
                    "session_id": session_id,
                    "old": _placement_dict(old),
                    "new": _placement_dict(new) if new is not None else None,
                }
            )

    state = ScheduleState(repair_dataset, weights)
    state.placements = dict(final)
    evaluation = state.penalty()

    result = ScheduleResult(
        solver="repair",
        placements=final,
        hard=evaluation.hard,
        soft=evaluation.soft,
        total=evaluation.total,
        history=outcome["history"],
        explanations={},
        runtime_s=time.monotonic() - started,
        seed=seed,
        params={
            "time_limit_s": time_limit_s,
            "change_penalty": CHANGE_PENALTY,
            "unavailable": unavailable,
            "closed_rooms": closed_rooms,
        },
        extra={
            "affected": len(affected),
            "change_cost": outcome["change_cost"],
            "iterations_run": outcome["iterations"],
        },
    )
    return RepairResult(
        result=result,
        changed=changed,
        kept=total - len(changed),
        total=total,
    )
