"""Simulated annealing over the timetable state."""

from __future__ import annotations

import math
import random
import time
from dataclasses import dataclass, field

from .greedy import greedy_placements
from .model import Dataset, Session
from .results import ScheduleResult
from .state import EvalResult, Occupancy, Placement, ScheduleState, force_feasible
from .weights import Weights


@dataclass
class _Pools:
    slots: dict[int, list[str]]
    rooms: dict[str, list[str]]
    teachers: dict[str, list[str]]
    slots_by_session: dict[str, list[str]] = field(default_factory=dict)


def _build_pools(dataset: Dataset) -> _Pools:
    slots = {1: dataset.block_starts(1), 3: dataset.block_starts(3)}
    rooms: dict[str, list[str]] = {}
    teachers: dict[str, list[str]] = {}
    slots_by_session: dict[str, list[str]] = {}
    event_sections = dataset.event_busy_sections()
    event_teachers = dataset.event_busy_teachers()
    for session in dataset.sessions():
        candidates = [
            r.id for r in dataset.rooms
            if dataset.room_compatible(session, r) and r.capacity >= session.enrolled
        ]
        if not candidates:
            candidates = [r.id for r in dataset.rooms if dataset.room_compatible(session, r)]
        if not candidates:
            candidates = [r.id for r in dataset.rooms]
        rooms[session.id] = candidates
        if session.paired_theory_session_ids or session.paired_lab_session_ids:
            # Theory and lab of one course share a single teacher (hard rule).
            teachers[session.id] = [session.teacher_id]
        else:
            qualified = dataset.qualified_teachers(session)
            teachers[session.id] = qualified or [session.teacher_id]
        # Never propose a start whose occupied slots clash with a fixed event
        # for this session's sections or candidate teachers. This only removes
        # placements that are hard-infeasible by construction.
        section_keys = dataset.session_sections(session)
        candidate_teachers = teachers[session.id]
        filtered = []
        for start in slots[session.length]:
            occupied = dataset.occupied_slots(start, session.length)
            if any((section_key, slot_id) in event_sections
                   for section_key in section_keys for slot_id in occupied):
                continue
            if any((teacher_id, slot_id) in event_teachers
                   for teacher_id in candidate_teachers for slot_id in occupied):
                continue
            filtered.append(start)
        slots_by_session[session.id] = filtered or slots[session.length]
    return _Pools(slots=slots, rooms=rooms, teachers=teachers, slots_by_session=slots_by_session)


def _random_move(
    rng: random.Random,
    session: Session,
    pools: _Pools,
    current: Placement,
) -> Placement:
    starts = pools.slots_by_session.get(session.id) or pools.slots[session.length]
    for _ in range(8):
        slot_id = rng.choice(starts)
        room_id = rng.choice(pools.rooms[session.id])
        if rng.random() < 0.85:
            teacher_id = current.teacher_id
        else:
            teacher_id = rng.choice(pools.teachers[session.id])
        if (slot_id, room_id, teacher_id) != (
            current.slot_id,
            current.room_id,
            current.teacher_id,
        ):
            return Placement(slot_id, room_id, teacher_id)
    return Placement(
        rng.choice(starts),
        rng.choice(pools.rooms[session.id]),
        current.teacher_id,
    )


def anneal(
    dataset: Dataset,
    weights: Weights,
    rng: random.Random,
    iterations: int,
    initial_temp: float = 50.0,
    cooling_rate: float = 0.995,
    min_temp: float = 0.01,
    time_limit_s: float | None = None,
    progress_cb=None,
    initial_placements: dict[str, Placement] | None = None,
    frozen: set[str] | None = None,
    change_base: dict[str, Placement] | None = None,
    change_penalty: float = 0.0,
    deadline: float | None = None,
    stop_at_feasible: bool = False,
) -> dict:
    """Core annealing loop shared by SA and the repair workflow."""
    started = time.monotonic()
    if deadline is None and time_limit_s is not None:
        deadline = started + time_limit_s

    state = ScheduleState(dataset, weights)
    if initial_placements is None:
        placements, _, _ = greedy_placements(dataset, weights, seed=rng.randrange(1 << 30))
        state.placements = dict(placements)
    else:
        state.placements = dict(initial_placements)

    frozen = set(frozen or ())
    pools = _build_pools(dataset)
    session_ids = [s.id for s in dataset.sessions() if s.id in state.placements]
    movable = [sid for sid in session_ids if sid not in frozen]
    occupancy = Occupancy.from_placements(dataset, state.placements)

    evaluation = state.penalty()
    change_cost = 0.0
    if change_base is not None and change_penalty:
        change_cost = sum(
            change_penalty
            for sid, placement in state.placements.items()
            if change_base.get(sid) != placement
        )

    best_hard = evaluation.hard
    best_combined = (evaluation.soft if evaluation.hard == 0 else evaluation.total) + change_cost
    best_eval = evaluation
    best_placements = dict(state.placements)

    history: list[dict] = []
    accepted = 0
    executed = 0
    temp = initial_temp
    last_report = started

    if not movable or iterations <= 0:
        return {
            "placements": best_placements,
            "eval": best_eval,
            "history": history,
            "iterations": 0,
            "accepted": 0,
            "change_cost": change_cost,
        }

    for iteration in range(iterations):
        executed = iteration + 1
        now = time.monotonic()
        if iteration % 128 == 0:
            if deadline is not None and now >= deadline:
                executed = iteration
                break

        conflicts = state.hard_conflicts()
        if conflicts and rng.random() < 0.8:
            candidates = [sid for sid in conflicts if sid in movable]
            if candidates:
                weights_list = [conflicts[sid] for sid in candidates]
                session_id = rng.choices(candidates, weights=weights_list, k=1)[0]
            else:
                session_id = rng.choice(movable)
        else:
            session_id = rng.choice(movable)

        session = dataset.session_by_id[session_id]
        old_placement = state.placements[session_id]
        snapshot = state.snapshot()
        if conflicts:
            # Guided move: sample candidates and keep the one with the fewest
            # local hard violations (helps repair escape infeasible states).
            new_placement = None
            best_violations = None
            for _ in range(8):
                candidate = _random_move(rng, session, pools, old_placement)
                violations = sum(occupancy.violations(session, candidate).values())
                if best_violations is None or violations < best_violations:
                    best_violations = violations
                    new_placement = candidate
                    if violations == 0:
                        break
        else:
            new_placement = _random_move(rng, session, pools, old_placement)
        delta = state.apply_move(
            session_id, new_placement.slot_id, new_placement.room_id, new_placement.teacher_id
        )

        change_delta = 0.0
        if change_base is not None and change_penalty:
            old_is_base = change_base.get(session_id) == old_placement
            new_is_base = change_base.get(session_id) == new_placement
            if old_is_base and not new_is_base:
                change_delta = change_penalty
            elif not old_is_base and new_is_base:
                change_delta = -change_penalty
            delta += change_delta

        if delta <= 0 or rng.random() < math.exp(-delta / max(temp, 1e-9)):
            accepted += 1
            occupancy.remove(session, old_placement)
            occupancy.add(session, new_placement)
            change_cost += change_delta
            evaluation = state.penalty()
            combined = (
                evaluation.soft if evaluation.hard == 0 else evaluation.total
            ) + change_cost
            if evaluation.hard == 0:
                if best_hard > 0 or combined < best_combined:
                    best_hard = 0
                    best_combined = combined
                    best_eval = evaluation
                    best_placements = dict(state.placements)
            elif best_hard > 0 and combined < best_combined:
                best_hard = evaluation.hard
                best_combined = combined
                best_eval = evaluation
                best_placements = dict(state.placements)
            if stop_at_feasible and best_hard == 0:
                executed = iteration + 1
                break
        else:
            state.restore(session_id, old_placement, snapshot)

        temp = max(min_temp, temp * cooling_rate)

        now = time.monotonic()
        if iteration % 1000 == 999 or now - last_report >= 0.5:
            last_report = now
            entry = {
                "iteration": iteration + 1,
                "hard": evaluation.hard,
                "best_soft": best_eval.soft if best_hard == 0 else best_eval.soft,
                "current_total": evaluation.total,
            }
            history.append(entry)
            if progress_cb is not None:
                progress_cb(
                    {
                        "iteration": iteration + 1,
                        "hard": evaluation.hard,
                        "soft": evaluation.soft,
                        "best_soft": best_eval.soft,
                        "elapsed_s": now - started,
                    }
                )

    return {
        "placements": best_placements,
        "eval": best_eval,
        "history": history,
        "iterations": executed,
        "accepted": accepted,
        "change_cost": change_cost,
    }


def simulated_annealing(
    dataset: Dataset,
    weights: Weights,
    seed: int = 0,
    iterations: int = 100_000,
    initial_temp: float = 50.0,
    cooling_rate: float = 0.995,
    min_temp: float = 0.01,
    time_limit_s: float | None = None,
    progress_cb=None,
    initial_placements: dict[str, Placement] | None = None,
    frozen: set[str] | None = None,
) -> ScheduleResult:
    started = time.monotonic()
    rng = random.Random(seed)
    outcome = anneal(
        dataset,
        weights,
        rng,
        iterations=iterations,
        initial_temp=initial_temp,
        cooling_rate=cooling_rate,
        min_temp=min_temp,
        time_limit_s=time_limit_s,
        progress_cb=progress_cb,
        initial_placements=initial_placements,
        frozen=frozen,
    )
    evaluation: EvalResult = outcome["eval"]
    placements = outcome["placements"]
    if evaluation.hard > 0:
        # Deterministic polish: fix leftover hard violations when possible.
        polished = force_feasible(dataset, weights, placements)
        polished_state = ScheduleState(dataset, weights)
        polished_state.placements = dict(polished)
        polished_eval = polished_state.penalty()
        if polished_eval.hard <= evaluation.hard:
            placements, evaluation = polished, polished_eval
    if evaluation.hard > 0:
        # A cold anneal cannot cross a hard barrier (a worsening move costs
        # 1000).  Reheat briefly, stop at the first feasible timetable, then
        # cool down to recover quality without leaving feasibility.  Escalate
        # the temperature when a reheating round does not help.
        for offset, temperature in enumerate((800.0, 1200.0, 1600.0, 2200.0, 3000.0)):
            hot = anneal(
                dataset, weights, random.Random(seed + 991 + offset),
                iterations=max(2_000, min(iterations, 50_000)),
                initial_temp=temperature, cooling_rate=0.997, min_temp=0.05,
                initial_placements=placements, stop_at_feasible=True,
            )
            if hot["eval"].hard < evaluation.hard:
                placements, evaluation = hot["placements"], hot["eval"]
            if evaluation.hard == 0:
                break
        if evaluation.hard == 0 and evaluation.soft > 0:
            refine = anneal(
                dataset, weights, random.Random(seed + 992),
                iterations=max(1_000, min(iterations, 10_000)),
                initial_temp=10.0, cooling_rate=0.997, min_temp=0.01,
                initial_placements=placements,
            )
            if refine["eval"].hard == 0 and refine["eval"].soft < evaluation.soft:
                placements, evaluation = refine["placements"], refine["eval"]
    return ScheduleResult(
        solver="sa",
        placements=placements,
        hard=evaluation.hard,
        soft=evaluation.soft,
        total=evaluation.total,
        history=outcome["history"],
        explanations={},
        runtime_s=time.monotonic() - started,
        seed=seed,
        params={
            "iterations": iterations,
            "initial_temp": initial_temp,
            "cooling_rate": cooling_rate,
            "min_temp": min_temp,
            "time_limit_s": time_limit_s,
        },
        extra={
            "iterations_run": outcome["iterations"],
            "accepted": outcome["accepted"],
            "change_cost": outcome["change_cost"],
        },
    )
