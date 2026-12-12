"""Schedule state: placements, hard/soft constraint evaluation, move deltas."""

from __future__ import annotations

import random
from collections import defaultdict
from dataclasses import dataclass, field

from .model import Dataset, Session
from .weights import HARD_WEIGHT, Weights


@dataclass(frozen=True)
class Placement:
    slot_id: str
    room_id: str
    teacher_id: str

    def to_dict(self) -> dict:
        return {"slot_id": self.slot_id, "room_id": self.room_id, "teacher_id": self.teacher_id}

    @classmethod
    def from_dict(cls, d: dict) -> "Placement":
        return cls(slot_id=d["slot_id"], room_id=d["room_id"], teacher_id=d["teacher_id"])


@dataclass
class EvalResult:
    hard: int
    soft: float
    total: float
    hard_by_type: dict[str, int] = field(default_factory=dict)
    soft_by_type: dict[str, float] = field(default_factory=dict)


class ScheduleState:
    """A (possibly partial) assignment of sessions to slot/room/teacher."""

    def __init__(self, dataset: Dataset, weights: Weights) -> None:
        dataset.sessions()  # ensure derived indexes/caches exist on any dataset copy
        self.dataset = dataset
        self.weights = weights
        self.placements: dict[str, Placement] = {}
        self._cache: EvalResult | None = None
        self._conflicts: dict[str, int] = {}
        self._event_slots: frozenset[str] | None = None

    # ------------------------------------------------------------------
    # Mutation
    # ------------------------------------------------------------------
    def place(self, session_id: str, slot_id: str, room_id: str, teacher_id: str) -> None:
        if session_id not in self.dataset.session_by_id:
            raise KeyError(f"unknown session {session_id!r}")
        if slot_id not in self.dataset.slot_by_id:
            raise KeyError(f"unknown slot {slot_id!r}")
        if room_id not in self.dataset.room_by_id:
            raise KeyError(f"unknown room {room_id!r}")
        if teacher_id not in self.dataset.teacher_by_id:
            raise KeyError(f"unknown teacher {teacher_id!r}")
        self.placements[session_id] = Placement(slot_id, room_id, teacher_id)
        self._cache = None

    def unplace(self, session_id: str) -> Placement:
        placement = self.placements.pop(session_id)
        self._cache = None
        return placement

    # ------------------------------------------------------------------
    # Evaluation
    # ------------------------------------------------------------------
    def penalty(self) -> EvalResult:
        if self._cache is None:
            self._cache = self._evaluate()
        return self._cache

    def is_complete(self) -> bool:
        return len(self.placements) == len(self.dataset.sessions())

    def copy(self) -> "ScheduleState":
        clone = ScheduleState(self.dataset, self.weights)
        clone.placements = dict(self.placements)
        return clone

    def apply_move(self, session_id: str, slot_id: str, room_id: str, teacher_id: str) -> float:
        """Apply a move and return the change in total penalty."""
        old_total = self.penalty().total
        self.unplace(session_id)
        self.place(session_id, slot_id, room_id, teacher_id)
        return self.penalty().total - old_total

    def hard_conflicts(self) -> dict[str, int]:
        """Sessions involved in hard violations, mapped to a severity count."""
        self.penalty()
        return dict(self._conflicts)

    # Fast save/restore used by annealing loops (avoids re-evaluating the
    # previous state after a rejected move).
    def snapshot(self) -> tuple[EvalResult, dict[str, int]]:
        return self.penalty(), dict(self._conflicts)

    def restore(
        self,
        session_id: str,
        placement: Placement,
        snapshot: tuple[EvalResult, dict[str, int]],
    ) -> None:
        self.placements[session_id] = placement
        self._cache, self._conflicts = snapshot

    # ------------------------------------------------------------------
    def _evaluate(self) -> EvalResult:
        ds = self.dataset
        w = self.weights
        hard: dict[str, int] = {}
        soft: dict[str, float] = {}
        conflicts: dict[str, int] = {}

        n_slots = len(ds.slots)
        slot_index = ds.slot_index
        slot_by_id = ds.slot_by_id
        slot_bit = ds.slot_bit
        session_by_id = ds.session_by_id
        room_by_id = ds.room_by_id
        teacher_by_id = ds.teacher_by_id
        qualified = ds._qualified_set
        section_keys_cache = ds._section_keys
        section_index = ds.section_index
        teacher_index = ds.teacher_index
        room_index = ds.room_index
        teacher_unavailable = ds.teacher_unavailable
        occupied = ds._occupied
        room_unavailable = ds.room_unavailable
        day_index = ds.day_index
        n_days = max(1, len(ds.day_order))

        ev_sections = ds.event_busy_sections()
        ev_rooms = ds.event_busy_rooms()
        ev_teachers = ds.event_busy_teachers()
        if self._event_slots is None:
            self._event_slots = frozenset(
                slot
                for mapping in (ev_sections, ev_rooms, ev_teachers)
                for (_, slot) in mapping
            )
        event_slots = self._event_slots

        teacher_occ: dict[int, list[str]] = {}
        room_occ: dict[int, list[str]] = {}
        section_occ: dict[int, list[str]] = {}

        section_day: dict[tuple[str, str], list[int]] = {}
        section_entries: dict[tuple[str, str], list[tuple[int, str]]] = {}
        teacher_day: dict[tuple[str, str], list[int]] = {}
        offering_days: dict[str, list[int]] = {}

        preference_penalty = 0
        friday_penalty = 0
        last_slot_penalty = 0
        lab_specialization = 0

        for sid, p in self.placements.items():
            session = session_by_id[sid]
            room = room_by_id[p.room_id]
            teacher = teacher_by_id[p.teacher_id]
            slots = occupied.get((p.slot_id, session.length))
            if slots is None:
                slots = ds.occupied_slots_tuple(p.slot_id, session.length)
            sec_keys = section_keys_cache[sid]

            # Static per-placement hard constraints.
            if room.capacity < session.enrolled:
                hard["room_capacity"] = hard.get("room_capacity", 0) + 1
                conflicts[sid] = conflicts.get(sid, 0) + 1
            if session.course_type == "lab":
                if not ds.room_type_ok(session, room):
                    hard["room_type"] = hard.get("room_type", 0) + 1
                    conflicts[sid] = conflicts.get(sid, 0) + 1
                elif not (ds.session_required_capabilities(session) <= frozenset(room.capabilities)):
                    hard["lab_capability"] = hard.get("lab_capability", 0) + 1
                    conflicts[sid] = conflicts.get(sid, 0) + 1
            elif not ds.room_type_ok(session, room):
                hard["room_type"] = hard.get("room_type", 0) + 1
                conflicts[sid] = conflicts.get(sid, 0) + 1
            if p.teacher_id not in qualified[sid]:
                hard["teacher_qualification"] = hard.get("teacher_qualification", 0) + 1
                conflicts[sid] = conflicts.get(sid, 0) + 1
            if session.paired_theory_session_ids:
                for theory_sid in session.paired_theory_session_ids:
                    theory_placement = self.placements.get(theory_sid)
                    if theory_placement is not None and theory_placement.teacher_id != p.teacher_id:
                        hard["teacher_pairing"] = hard.get("teacher_pairing", 0) + 1
                        conflicts[sid] = conflicts.get(sid, 0) + 1
                        break
            if session.course_type == "lab":
                # Soft: don't waste a specialized lab on a course that doesn't need it.
                extra_caps = frozenset(room.capabilities) - ds.session_required_capabilities(session)
                if extra_caps:
                    lab_specialization += w.lab_specialization * len(extra_caps)

            unavailable = teacher_unavailable.get(p.teacher_id, frozenset())
            start = slot_by_id[p.slot_id]
            start_index = ds.period_index[p.slot_id]
            day = start.day
            t_index = teacher_index[p.teacher_id]
            r_index = room_index[p.room_id]
            sec_indexes = [section_index[key] for key in sec_keys]

            for slot_id in slots:
                slot = slot_by_id[slot_id]
                s_index = slot_index[slot_id]
                key = t_index * n_slots + s_index
                holders = teacher_occ.get(key)
                if holders is None:
                    teacher_occ[key] = [sid]
                else:
                    holders.append(sid)
                key = r_index * n_slots + s_index
                holders = room_occ.get(key)
                if holders is None:
                    room_occ[key] = [sid]
                else:
                    holders.append(sid)
                for sec_index in sec_indexes:
                    key = sec_index * n_slots + s_index
                    holders = section_occ.get(key)
                    if holders is None:
                        section_occ[key] = [sid]
                    else:
                        holders.append(sid)
                if slot_id in event_slots:
                    for section_key in sec_keys:
                        if (section_key, slot_id) in ev_sections:
                            hard["event_clash"] = hard.get("event_clash", 0) + 1
                            conflicts[sid] = conflicts.get(sid, 0) + 1
                    if (p.room_id, slot_id) in ev_rooms:
                        hard["event_clash"] = hard.get("event_clash", 0) + 1
                        conflicts[sid] = conflicts.get(sid, 0) + 1
                    if (p.teacher_id, slot_id) in ev_teachers:
                        hard["event_clash"] = hard.get("event_clash", 0) + 1
                        conflicts[sid] = conflicts.get(sid, 0) + 1
                if slot_id in unavailable:
                    hard["teacher_unavailable"] = hard.get("teacher_unavailable", 0) + 1
                    conflicts[sid] = conflicts.get(sid, 0) + 1
                if slot.blocked:
                    hard["blocked_slot"] = hard.get("blocked_slot", 0) + 1
                    conflicts[sid] = conflicts.get(sid, 0) + 1
                if room_unavailable and (p.room_id, slot_id) in room_unavailable:
                    hard["room_closed"] = hard.get("room_closed", 0) + 1
                    conflicts[sid] = conflicts.get(sid, 0) + 1

                bit = slot_bit[slot_id]
                slot_day = slot.day
                key = (p.teacher_id, slot_day)
                entry = teacher_day.get(key)
                if entry is None:
                    teacher_day[key] = [bit, 1]
                else:
                    entry[0] |= bit
                    entry[1] += 1
                for section_key in sec_keys:
                    key = (section_key, slot_day)
                    entry = section_day.get(key)
                    if entry is None:
                        section_day[key] = [bit]
                    else:
                        entry[0] |= bit

            for section_key in sec_keys:
                section_entries.setdefault((section_key, day), []).append(
                    (start_index, room.building)
                )

            preference = teacher.preferences.get(p.slot_id, 0)
            if preference < 0:
                preference_penalty += w.teacher_preference * (-preference)
            counts = offering_days.get(session.offering_id)
            if counts is None:
                counts = [0] * n_days
                offering_days[session.offering_id] = counts
            counts[day_index[day]] += 1
            if session.course_type != "lab" and start.period in ("P6", "E2"):
                last_slot_penalty += w.last_slot_theory
            if day == "Fri":
                friday_penalty += w.friday * session.length

        # Resource clashes.
        for occupancy, name in (
            (teacher_occ, "teacher_clash"),
            (room_occ, "room_clash"),
            (section_occ, "section_clash"),
        ):
            for occupants in occupancy.values():
                if len(occupants) > 1:
                    excess = len(occupants) - 1
                    hard[name] = hard.get(name, 0) + excess
                    for occupant in occupants:
                        conflicts[occupant] = conflicts.get(occupant, 0) + excess

        # Section gaps, long runs, one-class days and the daily teaching-hour cap.
        gap_total = 0
        section_consecutive = 0
        one_class_days = 0
        daily_excess = 0
        daily_limit = ds.max_daily_section_hours
        for (section_key, _day), entry in section_day.items():
            mask = entry[0]
            previous = -1
            run = 0
            while mask:
                bit = mask & -mask
                index = bit.bit_length() - 1
                if previous >= 0 and index > previous + 1:
                    gap_total += index - previous - 1
                    run = 0
                run += 1
                if run > 3:
                    section_consecutive += 1
                previous = index
                mask ^= bit
            if section_key in ds.section_by_id:
                hours = entry[0].bit_count()
                if hours == 1:
                    one_class_days += 1
                if hours > daily_limit:
                    daily_excess += hours - daily_limit
        if gap_total:
            soft["section_gap"] = w.section_gap * gap_total
        if section_consecutive:
            soft["section_consecutive"] = w.section_consecutive * section_consecutive
        if one_class_days:
            soft["one_class_day"] = w.one_class_day * one_class_days
        if daily_excess:
            hard["section_daily_hours"] = daily_excess

        # Teacher consecutive runs and daily balance.
        consecutive = 0
        daily: dict[str, list[int]] = {}
        teacher_week: dict[str, int] = {}
        for (teacher_id, day), (mask, count) in teacher_day.items():
            teacher_week[teacher_id] = teacher_week.get(teacher_id, 0) + count
            day_counts = daily.get(teacher_id)
            if day_counts is None:
                day_counts = [0] * n_days
                daily[teacher_id] = day_counts
            day_counts[day_index[day]] += count
            run = 0
            previous = -2
            while mask:
                bit = mask & -mask
                index = bit.bit_length() - 1
                if index == previous + 1:
                    run += 1
                else:
                    run = 1
                if run > 3:
                    consecutive += 1
                previous = index
                mask ^= bit
        if consecutive:
            soft["teacher_consecutive"] = w.teacher_consecutive * consecutive

        # Course sessions spread across days.
        spread = 0
        for counts in offering_days.values():
            for count in counts:
                if count > 1:
                    spread += count - 1
        if spread:
            soft["course_day_spread"] = w.course_day_spread * spread

        # Building changes between consecutive classes of a section.
        transitions = 0
        for entries in section_entries.values():
            entries.sort()
            for (_, building_a), (_, building_b) in zip(entries, entries[1:]):
                if building_a != building_b:
                    transitions += 1
        if transitions:
            soft["room_compactness"] = w.room_compactness * transitions

        # Teacher daily balance.
        balance = 0.0
        for counts in daily.values():
            average = sum(counts) / n_days
            balance += sum((count - average) ** 2 for count in counts)
        if balance:
            soft["teacher_daily_balance"] = w.teacher_daily_balance * balance

        # Teacher weekly overload.
        overload = 0
        for teacher_id, slots_taught in teacher_week.items():
            maximum = teacher_by_id[teacher_id].max_weekly_hours
            if maximum and slots_taught > maximum:
                overload += slots_taught - maximum
        if overload:
            soft["teacher_overload"] = w.teacher_overload * overload

        if preference_penalty:
            soft["teacher_preference"] = preference_penalty
        if friday_penalty:
            soft["friday"] = friday_penalty
        if last_slot_penalty:
            soft["last_slot_theory"] = last_slot_penalty

        # Soft preference: theory of a course before its laboratory.
        theory_after_lab = 0
        for sid, p in self.placements.items():
            session = session_by_id[sid]
            if session.course_type != "lab" or not session.paired_theory_session_ids:
                continue
            lab_key = (day_index[slot_by_id[p.slot_id].day], ds.period_index[p.slot_id])
            latest_theory = None
            for theory_sid in session.paired_theory_session_ids:
                theory_placement = self.placements.get(theory_sid)
                if theory_placement is None:
                    continue
                theory_key = (
                    day_index[slot_by_id[theory_placement.slot_id].day],
                    ds.period_index[theory_placement.slot_id],
                )
                if latest_theory is None or theory_key > latest_theory:
                    latest_theory = theory_key
            if latest_theory is not None and lab_key < latest_theory:
                theory_after_lab += 1
        if theory_after_lab:
            soft["theory_before_lab"] = w.theory_before_lab * theory_after_lab
        if lab_specialization:
            soft["lab_specialization"] = lab_specialization

        hard_total = sum(hard.values())
        soft_total = sum(soft.values())
        self._conflicts = conflicts
        return EvalResult(
            hard=hard_total,
            soft=soft_total,
            total=hard_total * HARD_WEIGHT + soft_total,
            hard_by_type=hard,
            soft_by_type=soft,
        )

class Occupancy:
    """Incremental resource occupancy for fast single-session feasibility checks.

    Used by greedy construction and GA repair.  ``violations`` checks one
    candidate placement against everything already in the snapshot, so the
    session being moved must not be part of it (pass ``exclude`` when building).
    """

    def __init__(self, dataset: Dataset) -> None:
        dataset.sessions()
        self.dataset = dataset
        self.teacher: dict[tuple[str, str], set[str]] = {}
        self.room: dict[tuple[str, str], set[str]] = {}
        self.section: dict[tuple[str, str], set[str]] = {}
        self._ev_sections = dataset.event_busy_sections()
        self._ev_rooms = dataset.event_busy_rooms()
        self._ev_teachers = dataset.event_busy_teachers()
        self._room_unavailable = dataset.room_unavailable

    @classmethod
    def from_placements(
        cls,
        dataset: Dataset,
        placements: dict[str, Placement],
        exclude: str | None = None,
    ) -> "Occupancy":
        occupancy = cls(dataset)
        for session_id, placement in placements.items():
            if session_id == exclude:
                continue
            occupancy.add(dataset.session_by_id[session_id], placement)
        return occupancy

    def add(self, session: Session, placement: Placement) -> None:
        for slot_id in self.dataset.occupied_slots(placement.slot_id, session.length):
            self.teacher.setdefault((placement.teacher_id, slot_id), set()).add(session.id)
            self.room.setdefault((placement.room_id, slot_id), set()).add(session.id)
            for section_key in self.dataset.session_sections(session):
                self.section.setdefault((section_key, slot_id), set()).add(session.id)

    def remove(self, session: Session, placement: Placement) -> None:
        for slot_id in self.dataset.occupied_slots(placement.slot_id, session.length):
            for mapping, key in (
                (self.teacher, (placement.teacher_id, slot_id)),
                (self.room, (placement.room_id, slot_id)),
            ):
                holders = mapping.get(key)
                if holders:
                    holders.discard(session.id)
                    if not holders:
                        del mapping[key]
            for section_key in self.dataset.session_sections(session):
                key = (section_key, slot_id)
                holders = self.section.get(key)
                if holders:
                    holders.discard(session.id)
                    if not holders:
                        del self.section[key]

    def violations(self, session: Session, placement: Placement) -> dict[str, int]:
        ds = self.dataset
        counts: dict[str, int] = defaultdict(int)
        room = ds.room_by_id[placement.room_id]

        if room.capacity < session.enrolled:
            counts["room_capacity"] += 1
        if session.course_type == "lab":
            if not ds.room_type_ok(session, room):
                counts["room_type"] += 1
            elif not (ds.session_required_capabilities(session) <= frozenset(room.capabilities)):
                counts["lab_capability"] += 1
        elif not ds.room_type_ok(session, room):
            counts["room_type"] += 1
        if placement.teacher_id not in ds.qualified_teacher_set(session):
            counts["teacher_qualification"] += 1

        unavailable = ds.teacher_unavailable.get(placement.teacher_id, frozenset())
        sec_keys = ds.session_sections(session)
        for slot_id in ds.occupied_slots(placement.slot_id, session.length):
            slot = ds.slot_by_id[slot_id]
            if (placement.teacher_id, slot_id) in self.teacher:
                counts["teacher_clash"] += 1
            if (placement.room_id, slot_id) in self.room:
                counts["room_clash"] += 1
            for section_key in sec_keys:
                if (section_key, slot_id) in self.section:
                    counts["section_clash"] += 1
                if (section_key, slot_id) in self._ev_sections:
                    counts["event_clash"] += 1
            if (placement.room_id, slot_id) in self._ev_rooms:
                counts["event_clash"] += 1
            if (placement.teacher_id, slot_id) in self._ev_teachers:
                counts["event_clash"] += 1
            if slot_id in unavailable:
                counts["teacher_unavailable"] += 1
            if slot.blocked:
                counts["blocked_slot"] += 1
            if (placement.room_id, slot_id) in self._room_unavailable:
                counts["room_closed"] += 1
        return dict(counts)

    def hard_count(self, session: Session, placement: Placement) -> int:
        return sum(self.violations(session, placement).values())


def _relocate_one(state: ScheduleState, dataset: Dataset,
                  session_id: str, teachers: tuple[str, ...]) -> bool:
    """Move one conflicting session to the best strictly-improving placement."""
    session = dataset.session_by_id[session_id]
    old = state.placements[session_id]
    current = state.penalty()
    best: tuple[str, str, str] | None = None
    best_key: tuple[int, float] | None = None
    for start in dataset.block_starts(session.length):
        for room in dataset.rooms:
            if not dataset.room_compatible(session, room) or room.capacity < session.enrolled:
                continue
            for teacher_id in teachers:
                if (start, room.id, teacher_id) == (old.slot_id, old.room_id, old.teacher_id):
                    continue
                state.apply_move(session_id, start, room.id, teacher_id)
                evaluation = state.penalty()
                key = (evaluation.hard, evaluation.soft)
                if best_key is None or key < best_key:
                    best_key = key
                    best = (start, room.id, teacher_id)
                state.apply_move(session_id, old.slot_id, old.room_id, old.teacher_id)
                if key[0] == 0:
                    state.apply_move(session_id, *best)
                    return True
    if best is not None and best_key is not None and best_key < (current.hard, current.soft):
        state.apply_move(session_id, *best)
        return True
    return False


def _rearrange_section(state: ScheduleState, dataset: Dataset, section: str,
                       iterations: int = 4000) -> bool:
    """Large-neighbourhood fallback: re-anneal one section's sessions.

    Everything outside the section is frozen and the section's sessions are
    re-optimized for a short bounded run.  The result is kept only when it
    lowers the global hard count.
    """
    from .sa import anneal   # local import: sa imports this module

    movable = {s.id for s in dataset.sessions() if dataset.session_sections(s) == (section,)}
    if not movable:
        return False
    # Widen the neighbourhood to everything that shares a teacher or a room
    # with the section: a lab often cannot move because those sessions block
    # the only free 3-slot window.
    teachers = {state.placements[sid].teacher_id for sid in movable}
    rooms = {state.placements[sid].room_id for sid in movable}
    movable |= {
        sid for sid, placement in state.placements.items()
        if placement.teacher_id in teachers or placement.room_id in rooms
    }
    base = state.penalty().hard
    frozen = {sid for sid in state.placements if sid not in movable}
    outcome = anneal(
        dataset,
        state.weights,
        random.Random(0),
        iterations=iterations,
        initial_temp=800.0,
        cooling_rate=0.997,
        min_temp=0.05,
        initial_placements=state.placements,
        frozen=frozen,
        stop_at_feasible=True,
    )
    if outcome["eval"].hard < base:
        state.placements = dict(outcome["placements"])
        return True
    return False


def force_feasible(dataset: Dataset, weights: Weights,
                   placements: dict[str, Placement],
                   max_steps: int = 40) -> dict[str, Placement]:
    """Deterministically relocate hard-conflicting sessions to feasible slots.

    A time-boxed annealer may stop with a hard violation left over; this pass
    guarantees progress whenever a conflict-free placement exists.  Only
    sessions already in conflict are moved, keeping changes small.  When no
    single move helps, the whole section is re-arranged as a fallback.
    """
    state = ScheduleState(dataset, weights)
    state.placements = dict(placements)

    for _ in range(max_steps):
        conflicts = {sid: n for sid, n in state.hard_conflicts().items() if n}
        if not conflicts:
            break
        session_id = max(conflicts, key=conflicts.get)
        session = dataset.session_by_id[session_id]
        old = state.placements[session_id]
        if session.paired_theory_session_ids or session.paired_lab_session_ids:
            teachers = (old.teacher_id,)
        else:
            teachers = tuple(dict.fromkeys(
                (old.teacher_id, *dataset.qualified_teachers(session))))

        if _relocate_one(state, dataset, session_id, teachers):
            continue
        sections = dataset.session_sections(session)
        if not sections or not _rearrange_section(state, dataset, sections[0]):
            break

    return dict(state.placements)
