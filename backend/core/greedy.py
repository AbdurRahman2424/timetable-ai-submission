"""Most-constrained-first greedy construction."""

from __future__ import annotations

import random
import time
from collections import defaultdict

from .model import Dataset, Session
from .results import ScheduleResult
from .state import Occupancy, Placement, ScheduleState
from .weights import Weights


def _session_order(dataset: Dataset) -> list[Session]:
    """Labs first (fewest valid blocks), then electives, then tight/large theory."""

    def key(session: Session):
        teacher = dataset.teacher_by_id[session.teacher_id]
        return (
            0 if session.length == 3 else 1,
            0 if session.elective_group_id else 1,
            -len(teacher.unavailable_slots),
            -session.enrolled,
            -len(session.cross_sections),
            len(dataset.qualified_teachers(session)),
            session.id,
        )

    return sorted(dataset.sessions(), key=key)


def _candidate_rooms(dataset: Dataset, session: Session):
    rooms = [
        r.id for r in dataset.rooms
        if dataset.room_compatible(session, r) and r.capacity >= session.enrolled
    ]
    if not rooms:
        rooms = [r.id for r in dataset.rooms if dataset.room_compatible(session, r)]
    if not rooms:
        rooms = [r.id for r in dataset.rooms if r.capacity >= session.enrolled]
    if not rooms:
        rooms = [r.id for r in dataset.rooms]
    return rooms


def _teacher_options(dataset: Dataset, session: Session, limit: int = 4) -> list[str]:
    # Theory and lab of one course share a single teacher (hard pairing rule).
    if session.paired_theory_session_ids or session.paired_lab_session_ids:
        return [session.teacher_id]
    qualified = dataset.qualified_teachers(session)
    options = [session.teacher_id]
    for teacher_id in qualified:
        if teacher_id != session.teacher_id and teacher_id not in options:
            options.append(teacher_id)
        if len(options) >= limit:
            break
    return options


def greedy_placements(
    dataset: Dataset,
    weights: Weights,
    seed: int = 0,
    randomness: float = 0.0,
    search_limit: int | None = None,
) -> tuple[dict, dict[str, list[str]], list[dict]]:
    """Build a schedule greedily.

    Returns ``(placements, explanations, history)``.  ``randomness`` adds
    jitter to the candidate score (used for GA diversity); ``search_limit``
    caps how many feasible candidates are scored per session.
    """
    rng = random.Random(seed)
    state = ScheduleState(dataset, weights)
    occupancy = Occupancy(dataset)
    explanations: dict[str, list[str]] = {}
    history: list[dict] = []

    section_day_indexes: dict[tuple[str, str], set[int]] = defaultdict(set)
    section_day_buildings: dict[tuple[str, str], set[str]] = defaultdict(set)
    teacher_day_indexes: dict[tuple[str, str], set[int]] = defaultdict(set)
    teacher_day_count: dict[tuple[str, str], int] = defaultdict(int)
    offering_days: dict[str, set[str]] = defaultdict(set)

    def score_candidate(session: Session, slot_id: str, room_id: str, teacher_id: str) -> float:
        slot = dataset.slot_by_id[slot_id]
        index = dataset.period_index[slot_id]
        room = dataset.room_by_id[room_id]
        teacher = dataset.teacher_by_id[teacher_id]
        score = 0.0
        score -= teacher.preferences.get(slot_id, 0) * 0.2 * weights.teacher_preference
        for section_key in dataset.session_sections(session):
            existing = section_day_indexes.get((section_key, slot.day))
            if existing:
                distance = min(abs(index - i) for i in existing)
                if distance > 1:
                    score += weights.section_gap * (distance - 1)
            buildings = section_day_buildings.get((section_key, slot.day))
            if buildings and room.building not in buildings:
                score += weights.room_compactness
        same_day = teacher_day_indexes.get((teacher_id, slot.day), set())
        left = 0
        i = index - 1
        while i in same_day:
            left += 1
            i -= 1
        right = 0
        i = index + 1
        while i in same_day:
            right += 1
            i += 1
        run = left + 1 + right
        if run > 3:
            score += weights.teacher_consecutive * (run - 3)
        if slot.day in offering_days.get(session.offering_id, set()):
            score += weights.course_day_spread * 2
        if session.course_type != "lab" and slot.period in ("P6", "E2"):
            score += weights.last_slot_theory
        if slot.day == "Fri":
            score += weights.friday * session.length
        score += weights.teacher_daily_balance * teacher_day_count.get((teacher_id, slot.day), 0) * 0.5
        score += rng.random() * randomness
        return score

    for position, session in enumerate(_session_order(dataset)):
        slots = dataset.block_starts(session.length)
        rooms = _candidate_rooms(dataset, session)
        teachers = _teacher_options(dataset, session)
        reasons: dict[str, int] = defaultdict(int)
        feasible: list[tuple[float, str, str, str]] = []
        best_violated: tuple[int, float, str, str, str] | None = None
        tried = 0

        for slot_id in slots:
            for room_id in rooms:
                for teacher_id in teachers:
                    tried += 1
                    violations = occupancy.violations(
                        session, Placement(slot_id, room_id, teacher_id)
                    )
                    if violations:
                        for kind, count in violations.items():
                            reasons[kind] += count
                        total = sum(violations.values())
                        score = score_candidate(session, slot_id, room_id, teacher_id)
                        if best_violated is None or (total, score) < best_violated[:2]:
                            best_violated = (total, score, slot_id, room_id, teacher_id)
                        continue
                    score = score_candidate(session, slot_id, room_id, teacher_id)
                    feasible.append((score, slot_id, room_id, teacher_id))
                    if search_limit is not None and len(feasible) >= search_limit:
                        break
                if search_limit is not None and len(feasible) >= search_limit:
                    break
            if search_limit is not None and len(feasible) >= search_limit:
                break

        if feasible:
            feasible.sort(key=lambda item: item[0])
            _, slot_id, room_id, teacher_id = feasible[0]
        elif best_violated is not None:
            total, _, slot_id, room_id, teacher_id = best_violated
            reasons["_placed_with"] = total
        else:
            explanations[session.id] = [f"no room/slot/teacher candidate (tried {tried})"]
            continue

        state.place(session.id, slot_id, room_id, teacher_id)
        occupancy.add(session, state.placements[session.id])
        slot = dataset.slot_by_id[slot_id]
        index = dataset.period_index[slot_id]
        for section_key in dataset.session_sections(session):
            section_day_indexes[(section_key, slot.day)].add(index)
            section_day_buildings[(section_key, slot.day)].add(
                dataset.room_by_id[room_id].building
            )
        for slot_id_occupied in dataset.occupied_slots(slot_id, session.length):
            occupied_slot = dataset.slot_by_id[slot_id_occupied]
            teacher_day_indexes[(teacher_id, occupied_slot.day)].add(
                dataset.period_index[slot_id_occupied]
            )
            teacher_day_count[(teacher_id, occupied_slot.day)] += 1
        offering_days[session.offering_id].add(slot.day)

        if reasons:
            parts = []
            if "_placed_with" in reasons:
                parts.append(
                    f"no feasible placement; best candidate has {reasons['_placed_with']} "
                    f"hard violation(s)"
                )
            rejected = {
                kind: count
                for kind, count in reasons.items()
                if kind != "_placed_with" and kind not in ("teacher_qualification",)
            }
            if rejected:
                summary = ", ".join(
                    f"{kind} x{count}"
                    for kind, count in sorted(rejected.items(), key=lambda kv: -kv[1])[:4]
                )
                parts.append(f"rejected candidates: {summary}")
            explanations[session.id] = parts

        if position % 10 == 9 or position == len(dataset.sessions()) - 1:
            evaluation = state.penalty()
            history.append(
                {
                    "iteration": position + 1,
                    "hard": evaluation.hard,
                    "best_soft": evaluation.soft,
                    "current_total": evaluation.total,
                }
            )

    return dict(state.placements), explanations, history


def greedy_schedule(dataset: Dataset, weights: Weights, seed: int = 0) -> ScheduleResult:
    started = time.monotonic()
    placements, explanations, history = greedy_placements(dataset, weights, seed=seed)
    state = ScheduleState(dataset, weights)
    state.placements = dict(placements)
    evaluation = state.penalty()
    return ScheduleResult(
        solver="greedy",
        placements=placements,
        hard=evaluation.hard,
        soft=evaluation.soft,
        total=evaluation.total,
        history=history,
        explanations=explanations,
        runtime_s=time.monotonic() - started,
        seed=seed,
        params={},
        extra={"placed": len(placements), "sessions": len(dataset.sessions())},
    )
