"""Domain model for the university timetabling problem.

The entities mirror the JSON dataset schema; :class:`Dataset` additionally
pre-computes the derived structures the solvers need (sessions, valid block
starts, occupied slots, qualified teachers, fixed-event busy maps).
"""

from __future__ import annotations

from dataclasses import dataclass, field, replace


@dataclass(frozen=True)
class Slot:
    id: str
    day: str
    period: str
    start: str = ""
    end: str = ""
    evening: bool = False
    blocked: bool = False


@dataclass(frozen=True)
class Room:
    id: str
    name: str
    capacity: int
    type: str
    building: str = ""
    floor: str = ""
    capabilities: tuple[str, ...] = ()
    equipment: tuple[str, ...] = ()


@dataclass(frozen=True)
class Teacher:
    id: str
    name: str
    rank: str = ""
    employment: str = ""
    status: str = ""
    admin_role: str | None = None
    areas: tuple[str, ...] = ()
    max_weekly_hours: int = 0
    unavailable_slots: tuple[str, ...] = ()
    preferences: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True)
class Section:
    id: str
    name: str
    semester: int = 0
    size: int = 0


@dataclass(frozen=True)
class Course:
    id: str
    code: str
    name: str
    semester: int = 0
    type: str = "theory"
    credit_hours: int = 0
    sessions_per_week: int = 1
    session_length: int = 1
    area: str = ""
    elective: bool = False
    paired_theory_id: str | None = None


@dataclass(frozen=True)
class Offering:
    id: str
    course_id: str
    section_id: str | None
    elective_group_id: str | None
    teacher_id: str
    enrolled: int = 0
    kind: str = "theory"


@dataclass(frozen=True)
class ElectiveGroup:
    id: str
    course_id: str
    member_sections: tuple[str, ...] = ()
    enrolled: int = 0


@dataclass(frozen=True)
class Event:
    id: str
    name: str
    audience: str = "students"
    sections: tuple[str, ...] = ()
    slots: tuple[str, ...] = ()
    room_id: str | None = None


@dataclass(frozen=True)
class Session:
    """One weekly class meeting of an offering.

    Labs are a single 3-slot session; theory/elective offerings produce
    ``sessions_per_week`` 1-slot sessions.  Elective sessions use the elective
    group id as ``section_id`` and list the member sections in
    ``cross_sections`` so clashes are counted against all of them.
    """

    id: str
    offering_id: str
    course_id: str
    course_type: str
    section_id: str | None
    elective_group_id: str | None
    cross_sections: tuple[str, ...]
    teacher_id: str
    enrolled: int
    length: int
    index: int
    area: str
    paired_theory_session_ids: tuple[str, ...] = ()
    paired_lab_session_ids: tuple[str, ...] = ()


class Dataset:
    """Validated dataset plus the derived structures used by the solvers."""

    def __init__(
        self,
        meta: dict,
        slots: list[Slot],
        rooms: list[Room],
        teachers: list[Teacher],
        sections: list[Section],
        courses: list[Course],
        offerings: list[Offering],
        elective_groups: list[ElectiveGroup],
        events: list[Event],
        room_unavailable: dict[tuple[str, str], str] | None = None,
        settings: dict | None = None,
        lab_policy: dict | None = None,
    ) -> None:
        self.meta = dict(meta or {})
        self.slots = list(slots)
        self.rooms = list(rooms)
        self.teachers = list(teachers)
        self.sections = list(sections)
        self.courses = list(courses)
        self.offerings = list(offerings)
        self.elective_groups = list(elective_groups)
        self.events = list(events)
        # (room_id, slot_id) -> reason; used by the repair workflow only.
        self.room_unavailable = dict(room_unavailable or {})

        # Institutional settings and lab requirements (editable at runtime).
        self.settings = dict(settings or {})
        self.max_daily_section_hours = int(self.settings.get("max_daily_section_hours", 6) or 6)
        self.lab_policy = dict(lab_policy or {})
        self.course_requirements: dict[str, frozenset[str]] = {
            str(code): frozenset(str(cap) for cap in caps)
            for code, caps in (self.lab_policy.get("course_requirements") or {}).items()
        }
        self.default_lab_requirements = frozenset(
            str(cap) for cap in (self.lab_policy.get("default_requirements") or ())
        )

        self.slot_by_id = {s.id: s for s in self.slots}
        self.room_by_id = {r.id: r for r in self.rooms}
        self.teacher_by_id = {t.id: t for t in self.teachers}
        self.section_by_id = {s.id: s for s in self.sections}
        self.course_by_id = {c.id: c for c in self.courses}
        self.offering_by_id = {o.id: o for o in self.offerings}
        self.elective_group_by_id = {g.id: g for g in self.elective_groups}
        self.event_by_id = {e.id: e for e in self.events}

        # Day / period ordering taken from the slot list order.
        self.day_order: list[str] = []
        self.slots_by_day: dict[str, list[Slot]] = {}
        for slot in self.slots:
            if slot.day not in self.slots_by_day:
                self.slots_by_day[slot.day] = []
                self.day_order.append(slot.day)
            self.slots_by_day[slot.day].append(slot)
        self.period_index: dict[str, int] = {}
        for day_slots in self.slots_by_day.values():
            for i, slot in enumerate(day_slots):
                self.period_index[slot.id] = i
        self.slot_index: dict[str, int] = {s.id: i for i, s in enumerate(self.slots)}
        self.slot_bit: dict[str, int] = {
            slot.id: 1 << self.period_index[slot.id] for slot in self.slots
        }
        self.teacher_index: dict[str, int] = {t.id: i for i, t in enumerate(self.teachers)}
        self.room_index: dict[str, int] = {r.id: i for i, r in enumerate(self.rooms)}
        self.section_index: dict[str, int] = {s.id: i for i, s in enumerate(self.sections)}
        for group in self.elective_groups:
            self.section_index.setdefault(group.id, len(self.section_index))
        self.day_index: dict[str, int] = {d: i for i, d in enumerate(self.day_order)}

        # Teacher availability as a set for O(1) membership tests.
        self.teacher_unavailable: dict[str, frozenset[str]] = {
            t.id: frozenset(t.unavailable_slots) for t in self.teachers
        }

        self._sessions: list[Session] | None = None
        self.session_by_id: dict[str, Session] = {}
        self._block_starts: dict[int, list[str]] = {}
        self._occupied: dict[tuple[str, int], tuple[str, ...]] = {}
        self._qualified: dict[str, tuple[str, ...]] = {}
        self._qualified_set: dict[str, frozenset[str]] = {}
        self._section_keys: dict[str, tuple[str, ...]] = {}
        self._event_sections: dict[tuple[str, str], str] | None = None
        self._event_rooms: dict[tuple[str, str], str] | None = None
        self._event_teachers: dict[tuple[str, str], str] | None = None

    # ------------------------------------------------------------------
    # Derived views
    # ------------------------------------------------------------------
    def sessions(self) -> list[Session]:
        if self._sessions is None:
            sessions: list[Session] = []
            for offering in self.offerings:
                course = self.course_by_id[offering.course_id]
                is_lab = course.type == "lab" or offering.kind == "lab"
                length = 3 if is_lab else 1
                count = 1 if is_lab else max(1, course.sessions_per_week)
                if offering.elective_group_id:
                    group = self.elective_group_by_id[offering.elective_group_id]
                    cross = tuple(group.member_sections)
                    section_id = offering.elective_group_id
                else:
                    cross = ()
                    section_id = offering.section_id
                for i in range(count):
                    sessions.append(
                        Session(
                            id=f"{offering.id}-S{i + 1}",
                            offering_id=offering.id,
                            course_id=offering.course_id,
                            course_type="lab" if is_lab else "theory",
                            section_id=section_id,
                            elective_group_id=offering.elective_group_id,
                            cross_sections=cross,
                            teacher_id=offering.teacher_id,
                            enrolled=offering.enrolled,
                            length=length,
                            index=i,
                            area=course.area,
                        )
                    )
            # Pair every lab session with its theory sessions (same section).
            theory_by_key: dict[tuple[str | None, str], list[str]] = {}
            for session in sessions:
                if session.course_type == "theory":
                    theory_by_key.setdefault((session.section_id, session.course_id), []).append(session.id)
            paired_sessions: list[Session] = []
            for session in sessions:
                if session.course_type == "lab":
                    course = self.course_by_id[session.course_id]
                    pair_ids = tuple(
                        theory_by_key.get((session.section_id, course.paired_theory_id), ())
                    ) if course.paired_theory_id else ()
                    if pair_ids:
                        session = replace(session, paired_theory_session_ids=pair_ids)
                paired_sessions.append(session)
            sessions = paired_sessions

            # Reverse links: which labs pair with each theory session.
            labs_by_theory: dict[str, list[str]] = {}
            for session in sessions:
                for theory_sid in session.paired_theory_session_ids:
                    labs_by_theory.setdefault(theory_sid, []).append(session.id)
            sessions = [
                replace(session, paired_lab_session_ids=tuple(labs_by_theory.get(session.id, ())))
                if session.id in labs_by_theory else session
                for session in sessions
            ]

            self._sessions = sessions
            self.session_by_id = {s.id: s for s in sessions}
            for session in sessions:
                self.session_sections(session)
                self.qualified_teacher_set(session)
        return self._sessions

    def block_starts(self, length: int) -> list[str]:
        """Start slots for a session of ``length`` slots.

        A block must stay on one day, follow the day's period order, avoid
        blocked and evening slots.  Three-slot blocks additionally may not
        cross the lunch break (only P1-P3 and P4-P6 windows qualify).
        """
        if length in self._block_starts:
            return self._block_starts[length]
        starts: list[str] = []
        for day in self.day_order:
            day_slots = self.slots_by_day[day]
            for i, slot in enumerate(day_slots):
                if slot.blocked or slot.evening:
                    continue
                window = day_slots[i : i + length]
                if len(window) < length:
                    continue
                if any(s.blocked or s.evening for s in window):
                    continue
                starts.append(slot.id)
        self._block_starts[length] = starts
        return starts

    def occupied_slots(self, start_slot_id: str, length: int) -> list[str]:
        return list(self.occupied_slots_tuple(start_slot_id, length))

    def occupied_slots_tuple(self, start_slot_id: str, length: int) -> tuple[str, ...]:
        key = (start_slot_id, length)
        if key in self._occupied:
            return self._occupied[key]
        slot = self.slot_by_id[start_slot_id]
        day_slots = self.slots_by_day[slot.day]
        start = next(i for i, s in enumerate(day_slots) if s.id == start_slot_id)
        occupied = tuple(s.id for s in day_slots[start : start + length])
        self._occupied[key] = occupied
        return occupied

    def qualified_teachers(self, session: Session) -> list[str]:
        if session.id not in self._qualified:
            qualified = tuple(t.id for t in self.teachers if session.area in t.areas)
            self._qualified[session.id] = qualified
            self._qualified_set[session.id] = frozenset(qualified)
        return list(self._qualified[session.id])

    def qualified_teacher_set(self, session: Session) -> frozenset[str]:
        if session.id not in self._qualified_set:
            self.qualified_teachers(session)
        return self._qualified_set[session.id]

    def session_sections(self, session: Session) -> tuple[str, ...]:
        """All section-ish keys a session occupies (group + member sections)."""
        cached = self._section_keys.get(session.id)
        if cached is not None:
            return cached
        keys: list[str] = []
        if session.section_id:
            keys.append(session.section_id)
        keys.extend(section for section in session.cross_sections if section not in keys)
        self._section_keys[session.id] = tuple(keys)
        return self._section_keys[session.id]

    # ------------------------------------------------------------------
    # Lab specialization
    # ------------------------------------------------------------------
    def session_required_capabilities(self, session: Session) -> frozenset[str]:
        """Capabilities a lab must provide (course code, then paired theory, then default)."""
        course = self.course_by_id.get(session.course_id)
        if course is None:
            return self.default_lab_requirements
        caps = self.course_requirements.get(course.code)
        if caps is None and course.paired_theory_id:
            paired = self.course_by_id.get(course.paired_theory_id)
            if paired is not None:
                caps = self.course_requirements.get(paired.code)
        return caps if caps is not None else self.default_lab_requirements

    def room_type_ok(self, session: Session, room: Room) -> bool:
        if session.course_type == "lab":
            required = self.session_required_capabilities(session)
            if "physics" in required:
                return room.type in ("physics_lab", "lab")
            return room.type == "lab"
        return room.type in ("classroom", "auditorium")

    def room_compatible(self, session: Session, room: Room) -> bool:
        """Type, specialization and capabilities of a room for a session."""
        if not self.room_type_ok(session, room):
            return False
        if session.course_type == "lab":
            return self.session_required_capabilities(session) <= frozenset(room.capabilities)
        return True

    # ------------------------------------------------------------------
    # Fixed events
    # ------------------------------------------------------------------
    def _build_event_maps(self) -> None:
        sections: dict[tuple[str, str], str] = {}
        rooms: dict[tuple[str, str], str] = {}
        teachers: dict[tuple[str, str], str] = {}
        all_sections = list(self.section_by_id)
        for event in self.events:
            section_ids: list[str] = []
            for ref in event.sections:
                if ref == "ALL":
                    section_ids.extend(all_sections)
                elif ref in self.section_by_id:
                    section_ids.append(ref)
            for slot_id in event.slots:
                for section_id in section_ids:
                    sections[(section_id, slot_id)] = event.id
                if event.room_id:
                    rooms[(event.room_id, slot_id)] = event.id
                if event.audience == "teachers":
                    for teacher in self.teachers:
                        teachers[(teacher.id, slot_id)] = event.id
        self._event_sections = sections
        self._event_rooms = rooms
        self._event_teachers = teachers

    def event_busy_sections(self) -> dict[tuple[str, str], str]:
        if self._event_sections is None:
            self._build_event_maps()
        return self._event_sections or {}

    def event_busy_rooms(self) -> dict[tuple[str, str], str]:
        if self._event_rooms is None:
            self._build_event_maps()
        return self._event_rooms or {}

    def event_busy_teachers(self) -> dict[tuple[str, str], str]:
        if self._event_teachers is None:
            self._build_event_maps()
        return self._event_teachers or {}

    # ------------------------------------------------------------------
    # Repair helpers
    # ------------------------------------------------------------------
    def with_overrides(
        self,
        teacher_unavailable: dict[str, list[str]] | None = None,
        room_unavailable: dict[str, list[str]] | None = None,
    ) -> "Dataset":
        """Return a copy with extra unavailability / room closures.

        Entity objects are shared; only affected teachers are re-created and
        the room-closure map is merged.
        """
        teacher_unavailable = teacher_unavailable or {}
        room_unavailable = room_unavailable or {}
        teachers: list[Teacher] = []
        for teacher in self.teachers:
            extra = teacher_unavailable.get(teacher.id)
            if extra:
                merged = tuple(sorted(set(teacher.unavailable_slots) | set(extra)))
                teacher = replace(teacher, unavailable_slots=merged)
            teachers.append(teacher)
        merged_rooms = dict(self.room_unavailable)
        for room_id, slots in room_unavailable.items():
            for slot_id in slots:
                merged_rooms[(room_id, slot_id)] = "closed"
        return Dataset(
            self.meta,
            self.slots,
            self.rooms,
            teachers,
            self.sections,
            self.courses,
            self.offerings,
            self.elective_groups,
            self.events,
            room_unavailable=merged_rooms,
            settings=self.settings,
            lab_policy=self.lab_policy,
        )

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return (
            f"Dataset(slots={len(self.slots)}, rooms={len(self.rooms)}, "
            f"teachers={len(self.teachers)}, sections={len(self.sections)}, "
            f"courses={len(self.courses)}, offerings={len(self.offerings)})"
        )
