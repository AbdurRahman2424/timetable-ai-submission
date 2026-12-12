"""Dataset loader with validation, normalisation and repair of known messiness."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .model import (
    Course,
    Dataset,
    ElectiveGroup,
    Event,
    Offering,
    Room,
    Section,
    Slot,
    Teacher,
)


@dataclass
class ValidationReport:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    infos: list[str] = field(default_factory=list)
    counts: dict = field(default_factory=dict)


@dataclass
class LoadResult:
    dataset: Dataset | None
    report: ValidationReport


def _as_list(value) -> list:
    return value if isinstance(value, list) else []


def _check_duplicate_ids(items: list[dict], label: str, errors: list[str]) -> None:
    seen: set[str] = set()
    for item in items:
        ident = item.get("id")
        if not isinstance(ident, str) or not ident:
            errors.append(f"{label} entry without a valid id: {item!r}")
            continue
        if ident in seen:
            errors.append(f"duplicate {label} id {ident!r}")
        seen.add(ident)


def load_dataset(path: str | Path) -> LoadResult:
    report = ValidationReport()
    errors, warnings, infos = report.errors, report.warnings, report.infos

    try:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        errors.append(f"could not read dataset: {exc}")
        return LoadResult(None, report)

    if not isinstance(raw, dict):
        errors.append("dataset root must be a JSON object")
        return LoadResult(None, report)

    for key in ("time", "rooms", "teachers", "sections", "courses", "offerings"):
        if key not in raw:
            errors.append(f"missing required top-level key {key!r}")
    if errors:
        return LoadResult(None, report)

    time_raw = raw.get("time") or {}
    slots_raw = _as_list(time_raw.get("slots"))
    rooms_raw = _as_list(raw.get("rooms"))
    teachers_raw = _as_list(raw.get("teachers"))
    sections_raw = _as_list(raw.get("sections"))
    courses_raw = _as_list(raw.get("courses"))
    offerings_raw = _as_list(raw.get("offerings"))
    groups_raw = _as_list(raw.get("elective_groups"))
    events_raw = _as_list(raw.get("events"))

    for items, label in (
        (slots_raw, "slot"),
        (rooms_raw, "room"),
        (teachers_raw, "teacher"),
        (sections_raw, "section"),
        (courses_raw, "course"),
        (offerings_raw, "offering"),
        (groups_raw, "elective group"),
        (events_raw, "event"),
    ):
        _check_duplicate_ids(items, label, errors)

    # -- slots ---------------------------------------------------------
    slots: list[Slot] = []
    slot_ids: set[str] = set()
    for item in slots_raw:
        sid = item.get("id")
        if not isinstance(sid, str) or not sid:
            continue
        if sid in slot_ids:
            continue
        day, period = item.get("day"), item.get("period")
        if not day or not period:
            errors.append(f"slot {sid!r} is missing day/period")
            continue
        slot_ids.add(sid)
        slots.append(
            Slot(
                id=sid,
                day=str(day),
                period=str(period),
                start=str(item.get("start") or ""),
                end=str(item.get("end") or ""),
                evening=bool(item.get("evening", False)),
                blocked=bool(item.get("blocked", False)),
            )
        )
    if not slots:
        errors.append("dataset contains no valid time slots")

    def check_slot_ref(slot_id, where: str, *, error: bool = True) -> bool:
        if slot_id in slot_ids:
            return True
        message = f"{where} references unknown slot {slot_id!r}"
        (errors if error else warnings).append(message)
        return False

    for slot_id in _as_list(time_raw.get("friday_prayer_window")):
        check_slot_ref(slot_id, "friday_prayer_window")

    # -- rooms ---------------------------------------------------------
    rooms: list[Room] = []
    room_ids: set[str] = set()
    for item in rooms_raw:
        rid = item.get("id")
        if not isinstance(rid, str) or not rid or rid in room_ids:
            continue
        room_ids.add(rid)
        raw_name = str(item.get("name") or rid)
        name = " ".join(raw_name.split())
        if name != raw_name:
            warnings.append(f"room {rid!r} name normalized from {raw_name!r} to {name!r}")
        rtype = str(item.get("type") or "classroom")
        if rtype == "lecture":  # legacy name used by older datasets
            rtype = "classroom"
        if rtype not in ("classroom", "lab", "physics_lab", "auditorium", "library"):
            warnings.append(f"room {rid!r} has unknown type {rtype!r}; treated as classroom")
            rtype = "classroom"
        try:
            capacity = int(item.get("capacity") or 0)
        except (TypeError, ValueError):
            errors.append(f"room {rid!r} has a non-numeric capacity")
            capacity = 0
        capabilities = tuple(sorted({str(c) for c in _as_list(item.get("capabilities"))}))
        equipment = tuple(str(e) for e in _as_list(item.get("equipment")))
        rooms.append(
            Room(
                id=rid,
                name=name,
                capacity=capacity,
                type=rtype,
                building=str(item.get("building") or ""),
                floor=str(item.get("floor") or ""),
                capabilities=capabilities,
                equipment=equipment,
            )
        )

    # -- teachers ------------------------------------------------------
    teachers: list[Teacher] = []
    teacher_ids: set[str] = set()
    for item in teachers_raw:
        tid = item.get("id")
        if not isinstance(tid, str) or not tid or tid in teacher_ids:
            continue
        teacher_ids.add(tid)
        unavailable = []
        for slot_id in _as_list(item.get("unavailable_slots")):
            if check_slot_ref(slot_id, f"teacher {tid!r} unavailable_slots"):
                unavailable.append(slot_id)
        preferences: dict[str, int] = {}
        raw_prefs = item.get("preferences") or {}
        if isinstance(raw_prefs, dict):
            for slot_id, value in raw_prefs.items():
                if check_slot_ref(slot_id, f"teacher {tid!r} preferences", error=False):
                    try:
                        preferences[slot_id] = int(value)
                    except (TypeError, ValueError):
                        warnings.append(
                            f"teacher {tid!r} preference for {slot_id!r} is not an integer"
                        )
        if not preferences:
            warnings.append(f"teacher {tid!r} has no slot preferences; treated as neutral")
        teachers.append(
            Teacher(
                id=tid,
                name=str(item.get("name") or tid),
                rank=str(item.get("rank") or ""),
                employment=str(item.get("employment") or ""),
                status=str(item.get("status") or ""),
                admin_role=item.get("admin_role"),
                areas=tuple(str(a) for a in _as_list(item.get("areas"))),
                max_weekly_hours=int(item.get("max_weekly_hours") or 0),
                unavailable_slots=tuple(sorted(set(unavailable))),
                preferences=preferences,
            )
        )

    # -- sections ------------------------------------------------------
    sections: list[Section] = []
    section_ids: set[str] = set()
    for item in sections_raw:
        sid = item.get("id")
        if not isinstance(sid, str) or not sid or sid in section_ids:
            continue
        section_ids.add(sid)
        sections.append(
            Section(
                id=sid,
                name=str(item.get("name") or sid),
                semester=int(item.get("semester") or 0),
                size=int(item.get("size") or 0),
            )
        )

    # -- courses (merge duplicate codes) -------------------------------
    courses: list[Course] = []
    course_ids: set[str] = set()
    course_by_code: dict[str, dict] = {}
    remap: dict[str, str] = {}
    for item in courses_raw:
        cid = item.get("id")
        if not isinstance(cid, str) or not cid:
            continue
        code = str(item.get("code") or "").strip()
        key = code.lower()
        if key and key in course_by_code:
            first = course_by_code[key]
            remap[cid] = first["id"]
            warnings.append(
                f"duplicate course code {code!r}: {cid} merged into {first['id']}"
            )
            continue
        if cid in course_ids:
            continue
        course_ids.add(cid)
        if key:
            course_by_code[key] = item
        courses.append(
            Course(
                id=cid,
                code=code,
                name=str(item.get("name") or ""),
                semester=int(item.get("semester") or 0),
                type=str(item.get("type") or "theory"),
                credit_hours=int(item.get("credit_hours") or 0),
                sessions_per_week=int(item.get("sessions_per_week") or 1),
                session_length=int(item.get("session_length") or 1),
                area=str(item.get("area") or ""),
                elective=bool(item.get("elective", False)),
                paired_theory_id=item.get("paired_theory_id"),
            )
        )

    if remap:
        from dataclasses import replace as _replace

        courses = [
            _replace(course, paired_theory_id=remap.get(course.paired_theory_id, course.paired_theory_id))
            for course in courses
        ]

    # -- elective groups ----------------------------------------------
    elective_groups: list[ElectiveGroup] = []
    group_ids: set[str] = set()
    for item in groups_raw:
        gid = item.get("id")
        if not isinstance(gid, str) or not gid or gid in group_ids:
            continue
        group_ids.add(gid)
        members = tuple(str(s) for s in _as_list(item.get("member_sections")))
        elective_groups.append(
            ElectiveGroup(
                id=gid,
                course_id=str(item.get("course_id") or ""),
                member_sections=members,
                enrolled=int(item.get("enrolled") or 0),
            )
        )

    # -- offerings -----------------------------------------------------
    offerings: list[Offering] = []
    offering_ids: set[str] = set()
    for item in offerings_raw:
        oid = item.get("id")
        if not isinstance(oid, str) or not oid or oid in offering_ids:
            continue
        offering_ids.add(oid)
        course_id = remap.get(item.get("course_id"), item.get("course_id"))
        offerings.append(
            Offering(
                id=oid,
                course_id=str(course_id or ""),
                section_id=item.get("section_id"),
                elective_group_id=item.get("elective_group_id"),
                teacher_id=str(item.get("teacher_id") or ""),
                enrolled=int(item.get("enrolled") or 0),
                kind=str(item.get("kind") or "theory"),
            )
        )

    # -- events --------------------------------------------------------
    events: list[Event] = []
    event_ids: set[str] = set()
    for item in events_raw:
        eid = item.get("id")
        if not isinstance(eid, str) or not eid or eid in event_ids:
            continue
        event_ids.add(eid)
        events.append(
            Event(
                id=eid,
                name=str(item.get("name") or eid),
                audience=str(item.get("audience") or "students"),
                sections=tuple(str(s) for s in _as_list(item.get("sections"))),
                slots=tuple(str(s) for s in _as_list(item.get("slots"))),
                room_id=item.get("room_id"),
            )
        )

    # -- reference validation -----------------------------------------
    course_ids_final = {c.id for c in courses}
    for offering in offerings:
        if offering.course_id not in course_ids_final:
            errors.append(
                f"offering {offering.id!r} references unknown course {offering.course_id!r}"
            )
        if offering.teacher_id not in teacher_ids:
            errors.append(
                f"offering {offering.id!r} references unknown teacher {offering.teacher_id!r}"
            )
        if offering.section_id is not None and offering.section_id not in section_ids:
            errors.append(
                f"offering {offering.id!r} references unknown section {offering.section_id!r}"
            )
        if offering.elective_group_id is not None and offering.elective_group_id not in group_ids:
            errors.append(
                f"offering {offering.id!r} references unknown elective group "
                f"{offering.elective_group_id!r}"
            )
        if offering.section_id is None and offering.elective_group_id is None:
            errors.append(
                f"offering {offering.id!r} has neither a section nor an elective group"
            )

    for group in elective_groups:
        if group.course_id not in course_ids_final:
            errors.append(
                f"elective group {group.id!r} references unknown course {group.course_id!r}"
            )
        for member in group.member_sections:
            if member not in section_ids:
                errors.append(
                    f"elective group {group.id!r} references unknown section {member!r}"
                )

    for event in events:
        for section_ref in event.sections:
            if section_ref != "ALL" and section_ref not in section_ids:
                errors.append(
                    f"event {event.id!r} references unknown section {section_ref!r}"
                )
        for slot_id in event.slots:
            check_slot_ref(slot_id, f"event {event.id!r}")
        if event.room_id and event.room_id not in room_ids:
            errors.append(f"event {event.id!r} references unknown room {event.room_id!r}")

    # -- capacity sanity ----------------------------------------------
    if sections and rooms:
        largest = max(s.size for s in sections)
        for room in rooms:
            if room.capacity < largest:
                infos.append(
                    f"room {room.id!r} capacity {room.capacity} cannot host the largest "
                    f"section ({largest})"
                )
        for section in sections:
            if not any(r.capacity >= section.size for r in rooms):
                warnings.append(
                    f"section {section.id!r} size {section.size} exceeds every room capacity"
                )

    if errors:
        return LoadResult(None, report)

    # -- settings and lab policy --------------------------------------
    settings_raw = raw.get("settings") or {}
    settings: dict = {}
    if isinstance(settings_raw, dict):
        daily = settings_raw.get("max_daily_section_hours", 6)
        try:
            daily = int(daily)
        except (TypeError, ValueError):
            errors.append("settings.max_daily_section_hours must be an integer")
            daily = 6
        if not 1 <= daily <= 12:
            errors.append("settings.max_daily_section_hours must be between 1 and 12")
            daily = 6
        settings["max_daily_section_hours"] = daily
    else:
        warnings.append("settings must be an object; defaults used")
        settings["max_daily_section_hours"] = 6

    lab_policy_raw = raw.get("lab_policy") or {}
    lab_policy: dict = {"course_requirements": {}, "default_requirements": []}
    if isinstance(lab_policy_raw, dict):
        reqs = lab_policy_raw.get("course_requirements") or {}
        if isinstance(reqs, dict):
            for code, caps in reqs.items():
                if not isinstance(caps, list) or not all(isinstance(c, str) for c in caps):
                    errors.append(
                        f"lab_policy.course_requirements[{code!r}] must be a list of strings")
                    continue
                lab_policy["course_requirements"][str(code)] = list(dict.fromkeys(caps))
        else:
            errors.append("lab_policy.course_requirements must be an object")
        default_caps = lab_policy_raw.get("default_requirements") or []
        if isinstance(default_caps, list) and all(isinstance(c, str) for c in default_caps):
            lab_policy["default_requirements"] = list(dict.fromkeys(default_caps))
        else:
            errors.append("lab_policy.default_requirements must be a list of strings")
    else:
        warnings.append("lab_policy must be an object; no lab requirements enforced")

    known_codes = {c.code for c in courses}
    for code in lab_policy["course_requirements"]:
        if code not in known_codes:
            warnings.append(f"lab_policy references unknown course code {code!r}")

    dataset = Dataset(
        meta=raw.get("meta") or {},
        slots=slots,
        rooms=rooms,
        teachers=teachers,
        sections=sections,
        courses=courses,
        offerings=offerings,
        elective_groups=elective_groups,
        events=events,
        settings=settings,
        lab_policy=lab_policy,
    )

    report.counts = {
        "slots": len(dataset.slots),
        "rooms": len(dataset.rooms),
        "teachers": len(dataset.teachers),
        "sections": len(dataset.sections),
        "courses": len(dataset.courses),
        "offerings": len(dataset.offerings),
        "elective_groups": len(dataset.elective_groups),
        "events": len(dataset.events),
        "sessions": len(dataset.sessions()),
    }
    return LoadResult(dataset, report)
