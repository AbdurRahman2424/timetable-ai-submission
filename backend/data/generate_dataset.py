#!/usr/bin/env python3
"""Generate the Bahria University BSCS timetabling dataset from real records.

Sources (supplied by the department):
  - MoM 45th ACM: semester-wise revised BSCS roadmap (semesters 1-8), course
    codes, titles, credit hours and the elective catalogue.
  - Registered Courses, Fall-2024 .. Fall-2026: the teachers who actually
    teach each course, with their email addresses.

A few realistic imperfections are preserved on purpose (see data_description.md):
a duplicated course code, missing teacher preferences,
part-time and MS/PhD staff, uneven loads and rooms too small for large sections.

Usage:
    python backend/data/generate_dataset.py [--seed 42] [--out PATH]
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from real_catalog import (  # noqa: E402
    COURSES,
    SEMESTER_COURSES,
    TEACHER_OF,
    TEACHERS,
)

# ---------------------------------------------------------------------------
# Time grid
# ---------------------------------------------------------------------------

DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri"]
LECTURE_PERIODS = [
    ("P1", "08:30", "09:50"),
    ("P2", "09:50", "11:10"),
    ("P3", "11:10", "12:30"),
    ("P4", "13:30", "14:50"),
    ("P5", "14:50", "16:10"),
    ("P6", "16:10", "17:30"),
]
EVENING_PERIODS = [("E1", "17:30", "18:50"), ("E2", "18:50", "20:10")]
FRIDAY_PRAYER_WINDOW = ["FRI-P4"]


def build_time_grid() -> dict:
    days = list(DAYS)
    slots = []
    for day in days:
        for pid, start, end in LECTURE_PERIODS:
            sid = f"{day.upper()}-{pid}"
            slots.append({
                "id": sid,
                "day": day,
                "period": pid,
                "start": start,
                "end": end,
                "evening": False,
                "blocked": sid in FRIDAY_PRAYER_WINDOW,
            })
    for day in DAYS[:4]:
        for pid, start, end in EVENING_PERIODS:
            slots.append({
                "id": f"{day.upper()}-{pid}",
                "day": day,
                "period": pid,
                "start": start,
                "end": end,
                "evening": True,
                "blocked": False,
            })
    return {
        "days": days,
        "lecture_periods": [{"id": p, "start": s, "end": e} for p, s, e in LECTURE_PERIODS],
        "evening_periods": [{"id": p, "start": s, "end": e} for p, s, e in EVENING_PERIODS],
        "friday_prayer_window": FRIDAY_PRAYER_WINDOW,
        "slots": slots,
    }


# ---------------------------------------------------------------------------
# Sections
# ---------------------------------------------------------------------------

LETTERS = ["A", "B", "C", "D"]
SECTION_SIZES = {"A": 50, "B": 25, "C": 50, "D": 25}


def build_sections() -> list[dict]:
    """Semesters 1-8 each run sections A and B (16 sections in total)."""
    letters = {semester: ("A", "B") for semester in range(1, 9)}
    return [
        {
            "id": f"SEC-{sem}{letter}",
            "name": f"BS (CS)-{sem} ({letter}) Morning",
            "semester": sem,
            "size": SECTION_SIZES[letter],
        }
        for sem, sem_letters in letters.items()
        for letter in sem_letters
    ]


# ---------------------------------------------------------------------------
# Courses
# ---------------------------------------------------------------------------

def sessions_for(credit_hours: int, ctype: str) -> tuple[int, int]:
    if ctype == "lab":
        return 1, 3                      # one consecutive 3-slot block
    return (2 if credit_hours >= 2 else 1), 1


def build_catalog() -> list[dict]:
    catalog: list[dict] = []
    for index, (code, title, credits, ctype, semester, area, elective) in enumerate(COURSES):
        count, length = sessions_for(credits, ctype)
        catalog.append({
            "id": f"C{index + 1:03d}",
            "code": code,
            "name": title,
            "semester": semester,
            "type": ctype,
            "credit_hours": credits,
            "sessions_per_week": count,
            "session_length": length,
            "area": area,
            "elective": elective,
        })

    # Pair lab codes with their theory code (same course number, with a few
    # known exceptions from the official roadmap).
    by_code = {c["code"]: c for c in catalog}
    overrides = {"CSL 411": "CSC 412", "GSL 113": "GSC 114", "SEN 320": "SEN 321"}
    family = {"CSL": "CSC", "CEL": "CEN", "SEL": "SEN", "AIL": "AIC", "GSL": "GSC"}
    for course in catalog:
        if course["type"] != "lab":
            continue
        theory_code = overrides.get(course["code"])
        if theory_code is None:
            number = course["code"].split()[-1]
            wanted = family.get(course["code"].split()[0])
            candidates = [c["code"] for c in catalog
                          if c["type"] == "theory" and c["code"].split()[-1] == number
                          and (wanted is None or c["code"].startswith(wanted))]
            if not candidates:
                candidates = [c["code"] for c in catalog
                              if c["type"] == "theory" and c["code"].split()[-1] == number]
            theory_code = candidates[0] if candidates else None
        if theory_code and theory_code in by_code:
            course["paired_theory_id"] = by_code[theory_code]["id"]

    # Deliberate messy case: a duplicate entry with inconsistent casing.
    source = next(c for c in catalog if c["code"] == "CSC 221")
    duplicate = dict(source)
    duplicate["id"] = f"C{len(catalog) + 1:03d}"
    duplicate["name"] = "data structure & algorithm"
    catalog.append(duplicate)
    return catalog


# ---------------------------------------------------------------------------
# Teachers
# ---------------------------------------------------------------------------

PREFERENCE_BY_PERIOD = {"P1": -1, "P2": 1, "P3": 2, "P4": 0, "P5": -1, "P6": -2}


def build_teachers(rng: random.Random, time_grid: dict, by_code: dict) -> list[dict]:
    main_slots = [s["id"] for s in time_grid["slots"] if not s["evening"] and not s["blocked"]]
    evening_slots = [s["id"] for s in time_grid["slots"] if s["evening"]]

    code_area = {code: c["area"] for code, c in by_code.items()}
    missing_pref = {4, 8, 24}        # teachers whose preference data never arrived
    part_time = {17, 30}             # part-time staff

    teachers: list[dict] = []
    for i, (name, email, codes) in enumerate(TEACHERS):
        areas = sorted({code_area[code] for code in codes if code in code_area})
        if not areas:
            areas = ["CS"]

        if name.startswith("DR."):
            rank = "Associate Professor" if i % 3 == 0 else "Assistant Professor"
        elif name.startswith("MS.") or name.startswith("MR."):
            rank = "Lecturer"
        else:
            rank = "Assistant Professor" if i % 2 == 0 else "Lecturer"

        status = "none"
        if rank == "Assistant Professor" and i % 3 == 0:
            status = "pursuing-PhD"
        elif rank == "Lecturer" and i % 4 == 0:
            status = "pursuing-MS"

        employment = "part-time" if i in part_time else "full-time"
        admin_role = None

        unavailable: set[str] = set()
        for sid in main_slots:
            if rng.random() < 0.18:
                unavailable.add(sid)
        if employment == "part-time":
            unavailable |= {s for s in main_slots if s.split("-")[1] not in ("P1", "P2", "P3")}
        if status in ("pursuing-MS", "pursuing-PhD"):
            ms_days = rng.sample(["MON", "TUE", "WED", "THU"], k=2)
            unavailable |= {s for s in evening_slots if s.split("-")[0] in ms_days}
        else:
            unavailable |= set(rng.sample(evening_slots, k=len(evening_slots) // 2))
        if admin_role:
            unavailable |= {s for s in main_slots if s.endswith("P1")}

        preferences: dict[str, int] = {}
        if i not in missing_pref:
            for sid in main_slots:
                if sid in unavailable:
                    continue
                period = sid.split("-")[1]
                weight = PREFERENCE_BY_PERIOD.get(period, 0)
                if sid.startswith("FRI"):
                    weight -= 1
                weight += rng.choice([-1, 0, 0, 0, 1])
                preferences[sid] = max(-3, min(3, weight))

        teachers.append({
            "id": f"T{i + 1:02d}",
            "name": name,
            "email": email,
            "rank": rank,
            "employment": employment,
            "status": status,
            "admin_role": admin_role,
            "areas": areas,
            "taught_codes": codes,
            "max_weekly_hours": rng.choice([10, 12, 12, 14, 14, 16, 16, 18, 20]),
            "unavailable_slots": sorted(unavailable),
            "preferences": preferences,
        })
    return teachers


# ---------------------------------------------------------------------------
# Rooms
# ---------------------------------------------------------------------------

def build_rooms() -> list[dict]:
    """Department room inventory, taken from the Fall 2026 timetable sheet."""
    rooms = [
        # -- Basement ----------------------------------------------------
        ("B1", "B1", "Basement", "classroom", 30, [], ["Projector"]),
        ("B2", "B2", "Basement", "classroom", 40, [], ["Projector"]),
        # -- First floor -------------------------------------------------
        ("F2", "F2", "First Floor", "classroom", 50, [], ["Projector"]),
        ("F3", "F3", "First Floor", "classroom", 50, [], ["Projector"]),
        ("F4", "F4", "First Floor", "classroom", 50, [], ["Projector"]),
        ("F5", "F5", "First Floor", "classroom", 50, [], ["Projector"]),
        # -- Second floor: laboratories ----------------------------------
        ("SL1", "Software Lab 1", "Second Floor", "lab", 50, ["gpu"],
         ["Workstations", "Software environment"]),
        ("SL2", "Software Lab 2", "Second Floor", "lab", 50, ["linux"],
         ["Linux workstations", "OS practical environment"]),
        ("PL1", "Programming Lab 1", "Second Floor", "lab", 50, ["gpu"],
         ["GPU workstations", "Programming environment"]),
        ("PL2", "Programming Lab 2", "Second Floor", "lab", 50, ["gpu"],
         ["GPU workstations", "Programming environment"]),
        ("NW-L", "Networks Lab", "Second Floor", "lab", 50, ["network"],
         ["Routers", "Switches", "Network simulators"]),
        ("E-L", "Electronics Lab", "Second Floor", "physics_lab", 50, ["physics"],
         ["Electronics apparatus", "Physics workbenches"]),
        # Two generic computer labs added for the 16-section load (42 lab
        # blocks/week); editable in the Dataset Viewer like every room.
        ("LAB-5", "Computer Lab 5", "Second Floor", "lab", 50, [], ["Workstations"]),
        ("LAB-6", "Computer Lab 6", "Second Floor", "lab", 50, [], ["Workstations"]),
        # -- Third floor -------------------------------------------------
        ("T4", "T4", "Third Floor", "classroom", 50, [], ["Projector"]),
        ("T6", "T6", "Third Floor", "classroom", 50, [], ["Projector"]),
        # -- Fourth floor ------------------------------------------------
        ("FT4", "FT4", "Fourth Floor", "classroom", 50, [], ["Projector"]),
        ("FT5", "FT5", "Fourth Floor", "classroom", 50, [], ["Projector"]),
        ("FT7", "FT7", "Fourth Floor", "classroom", 50, [], ["Projector"]),
    ]
    return [
        {
            "id": rid, "name": name, "floor": floor, "type": rtype,
            "capacity": capacity, "building": "Main",
            "capabilities": capabilities, "equipment": equipment,
        }
        for rid, name, floor, rtype, capacity, capabilities, equipment in rooms
    ]


# ---------------------------------------------------------------------------
# Electives, offerings and events
# ---------------------------------------------------------------------------

ELECTIVES = [
    ("CSC 441", ["SEC-5A", "SEC-5B"], 45),
    ("AIC 301", ["SEC-6A", "SEC-6B"], 40),
]

# Laboratory requirements per course code (editable at runtime via the API).
LAB_REQUIREMENTS = {
    # GPU-dependent computing courses
    "CSC 412": ["gpu"], "CSL 411": ["gpu"],
    "AIC 301": ["gpu"], "AIL 301": ["gpu"],
    "CSC 464": ["gpu"], "AIC 401": ["gpu"], "AIL 401": ["gpu"], "CEL 444": ["gpu"],
    # Operating systems / Linux
    "CSC 320": ["linux"], "CSL 320": ["linux"],
    # Networking
    "CEN 223": ["network"], "CEL 223": ["network"],
    # Physics / hardware
    "GSC 114": ["physics"], "GSL 113": ["physics"],
}


def build_offerings(rng: random.Random, sections: list[dict], catalog: list[dict],
                    teachers: list[dict], elective_groups: list[dict], time_grid: dict,
                    profile: str = "compact") -> list[dict]:
    offerings: list[dict] = []
    by_code: dict[str, dict] = {}
    for course in catalog:
        by_code.setdefault(course["code"], course)   # keep the first entry; duplicates stay for the merge test
    teacher_by_id = {t["id"]: t for t in teachers}
    area_teachers: dict[str, list[dict]] = {}
    for teacher in teachers:
        for area in teacher["areas"]:
            area_teachers.setdefault(area, []).append(teacher)
    canonical_by_name = {t["name"]: t for t in teachers}
    load = {t["id"]: 0 for t in teachers}
    lab_count = {t["id"]: 0 for t in teachers}

    main_slots = [s["id"] for s in time_grid["slots"] if not s["evening"] and not s["blocked"]]
    teacher_free = {
        t["id"]: {s for s in main_slots if s in t["unavailable_slots"]}
        for t in teachers
    }

    def free_windows(teacher: dict) -> int:
        free = set(main_slots) - teacher_free[teacher["id"]]
        blocked = set(FRIDAY_PRAYER_WINDOW)
        return sum(
            1 for day in time_grid["days"] for periods in (("P1", "P2", "P3"), ("P4", "P5", "P6"))
            if not ({f"{day.upper()}-{p}" for p in periods} & blocked)
            and {f"{day.upper()}-{p}" for p in periods} <= free
        )

    windows_by_teacher = {t["id"]: free_windows(t) for t in teachers}
    paired_theory_ids = {
        c["paired_theory_id"] for c in catalog
        if c["type"] == "lab" and c.get("paired_theory_id")
    }

    # A teacher is only usable for a course if they have enough free slots
    # left for it: a lab needs a free 3-slot window, theory a free single slot.
    # Theory courses with a paired lab are taught by labs' teacher, so their
    # teacher also needs at least two free lab windows of slack.
    def usable(teacher: dict, course: dict) -> bool:
        if course["area"] not in teacher["areas"]:
            return False
        free = set(main_slots) - teacher_free[teacher["id"]]
        contact = course["sessions_per_week"] * course["session_length"]
        if load[teacher["id"]] + contact > len(free):
            return False
        if course["type"] == "lab":
            return lab_count[teacher["id"]] < windows_by_teacher[teacher["id"]]
        if course["id"] in paired_theory_ids:
            return (windows_by_teacher[teacher["id"]] - lab_count[teacher["id"]] >= 2
                    and len(free - set(FRIDAY_PRAYER_WINDOW)) >= 1)
        return len(free - set(FRIDAY_PRAYER_WINDOW)) >= 1

    def pick_teacher(course: dict) -> str:
        contact = course["sessions_per_week"] * course["session_length"]
        canonical_name = TEACHER_OF.get(course["code"])
        choices = [t for t in teachers if usable(t, course)]
        canonical = canonical_by_name.get(canonical_name) if canonical_name else None
        if canonical in choices:
            choices.remove(canonical)
            choices.insert(0, canonical)
        if not choices:
            # Last resort: any area-qualified teacher with the most free slots.
            choices = sorted(
                (t for t in teachers if course["area"] in t["areas"]),
                key=lambda t: len(teacher_free[t["id"]]),
            )
        # Spread the load: prefer the teacher with the most spare capacity,
        # using the registration-record teacher only as a tie-break. For
        # paired theory/lab courses, spare lab windows matter most because
        # the theory teacher is forced onto the lab by the pairing rule.
        def rank(teacher: dict) -> tuple:
            cap = teacher["max_weekly_hours"] or 1
            projected = load[teacher["id"]] + contact
            paired = course["type"] == "lab" or course["id"] in paired_theory_ids
            slack = windows_by_teacher[teacher["id"]] - lab_count[teacher["id"]]
            window_penalty = 0 if slack >= 3 else 1 if slack == 2 else 2
            return (
                projected > cap,
                window_penalty if paired else 0,
                load[teacher["id"]] / cap,
                0 if teacher is canonical else 1,
            )

        choices.sort(key=rank)
        chosen = choices[0]
        load[chosen["id"]] += contact
        if course["type"] == "lab":
            lab_count[chosen["id"]] += 1
        return chosen["id"]

    def add(course: dict, section_id: str | None, enrolled: int, kind: str,
            group_id: str | None = None, forced_teacher: str | None = None) -> None:
        teacher_id = forced_teacher or pick_teacher(course)
        if forced_teacher and forced_teacher in teacher_by_id:
            contact = course["sessions_per_week"] * course["session_length"]
            load[teacher_id] += contact
            if course["type"] == "lab":
                lab_count[teacher_id] += 1
        offerings.append({
            "id": f"O{len(offerings) + 1:03d}",
            "course_id": course["id"],
            "section_id": section_id,
            "elective_group_id": group_id,
            "teacher_id": teacher_id,
            "enrolled": enrolled,
            "kind": kind,
        })

    theory_teacher: dict[tuple[str, str], str] = {}
    # A course offered through an elective group is not offered again as a core
    # course to the same section (semester 6 lists AIC 301 / CSC 452 twice).
    elective_codes_by_section: dict[str, set[str]] = {}
    for group in elective_groups:
        code = next(c["code"] for c in catalog if c["id"] == group["course_id"])
        for member in group["member_sections"]:
            elective_codes_by_section.setdefault(member, set()).add(code)

    for section in sections:
        semester = section["semester"]
        letter_idx = LETTERS.index(section["id"][-1])
        pool = [code for code in SEMESTER_COURSES.get(semester, [])
                if code not in elective_codes_by_section.get(section["id"], set())]
        if profile == "full":
            # The real roadmap load: every course the semester carries, e.g.
            # BS (CS)-5 has AI + lab, OS + lab, CA + lab, ToA, DAA.
            theory_codes = [code for code in pool if by_code[code]["type"] == "theory"]
            lab_codes = [code for code in pool if by_code[code]["type"] == "lab"]
        else:
            # Seven courses per section, rotated across the A-D sections.
            chosen = [pool[(letter_idx + k) % len(pool)] for k in range(min(7, len(pool)))]
            theory_codes = [code for code in chosen if by_code[code]["type"] == "theory"]
            lab_codes = [code for code in chosen if by_code[code]["type"] == "lab"]

        # Ensure a lab is offered together with its theory course so the
        # theory-lab teacher pairing rule applies to real offerings.
        if lab_codes and theory_codes:
            paired_id = by_code[lab_codes[0]].get("paired_theory_id")
            if paired_id:
                paired_code = next(c["code"] for c in catalog if c["id"] == paired_id)
                if paired_code not in theory_codes:
                    theory_codes = theory_codes[:-1] + [paired_code]
        if profile != "full":
            theory_codes = theory_codes[:3]

        for code in theory_codes:
            course = by_code[code]
            add(course, section["id"], section["size"], "theory")
            theory_teacher[(section["id"], course["id"])] = offerings[-1]["teacher_id"]

        selected_labs = lab_codes if profile == "full" else lab_codes[:1]
        for code in selected_labs:
            lab = by_code[code]
            paired = lab.get("paired_theory_id")
            add(lab, section["id"], section["size"], "lab",
                forced_teacher=theory_teacher.get((section["id"], paired)) if paired else None)

    for group in elective_groups:
        course = by_code[next(c for c in catalog if c["id"] == group["course_id"])["code"]]
        add(course, None, group["enrolled"], "elective", group_id=group["id"])

    return offerings


def build_events() -> list[dict]:
    return [
        {
            "id": "EV-1",
            "name": "CSP Hour",
            "audience": "students",
            "sections": ["ALL"],
            "slots": ["WED-P5"],
            "room_id": None,
        },
        {
            "id": "EV-2",
            "name": "Departmental Seminar",
            "audience": "teachers",
            "sections": [],
            "slots": ["THU-P6"],
            "room_id": None,
        },
    ]


# ---------------------------------------------------------------------------
# Assembly
# ---------------------------------------------------------------------------

def generate(seed: int, profile: str = "compact") -> dict:
    rng = random.Random(seed)
    time_grid = build_time_grid()
    sections = build_sections()
    catalog = build_catalog()
    by_code = {c["code"]: c for c in catalog}
    teachers = build_teachers(rng, time_grid, by_code)
    rooms = build_rooms()
    elective_groups = [
        {
            "id": f"EG-{i + 1}",
            "course_id": by_code[code]["id"],
            "member_sections": members,
            "enrolled": enrolled,
        }
        for i, (code, members, enrolled) in enumerate(ELECTIVES)
    ]
    offerings = build_offerings(rng, sections, catalog, teachers, elective_groups, time_grid,
                                profile=profile)

    dataset = {
        "meta": {
            "name": ("Bahria University Lahore - BSCS Timetabling Dataset (real roadmap, "
                     f"{profile} load)"),
            "version": "2.0",
            "profile": profile,
            "seed": seed,
            "generated": "2026-12-08",
            "sources": [
                "MoM 45th ACM: Semester-wise Revised Roadmap of BSCS",
                "Registered Courses, Fall-2024 to Fall-2026 (Bahria University portal)",
            ],
            "description": (
                "Real BSCS course codes, titles, credit hours and teacher names from the "
                "department. Contains a few deliberately messy entries for validation."
            ),
            "counts": {
                "courses_catalog_entries": len(catalog),
                "courses_unique_codes": len({c["code"] for c in catalog}),
                "sections": len(sections),
                "teachers": len(teachers),
                "rooms": len(rooms),
                "labs": sum(1 for r in rooms if r["type"] in ("lab", "physics_lab")),
                "offerings": len(offerings),
                "elective_groups": len(elective_groups),
                "slots": len(time_grid["slots"]),
            },
        },
        "time": time_grid,
        "rooms": rooms,
        "teachers": teachers,
        "sections": sections,
        "courses": catalog,
        "offerings": offerings,
        "elective_groups": elective_groups,
        "settings": {
            "max_daily_section_hours": 6,
        },
        "lab_policy": {
            "course_requirements": LAB_REQUIREMENTS,
            "default_requirements": [],
        },
        "events": build_events(),
    }
    return dataset


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--profile", choices=["full", "compact"], default="full",
                        help="full = the real roadmap load (default); compact = small demo load")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()

    out = args.out or Path(__file__).resolve().parent / (
        "dataset_base.json" if args.profile == "full" else "dataset_compact.json")
    dataset = generate(args.seed, profile=args.profile)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(dataset, indent=2), encoding="utf-8")

    print(f"Wrote {out}")
    for key, value in dataset["meta"]["counts"].items():
        print(f"  {key:24s} {value}")
    print("  messy cases             duplicate course, missing prefs, part-time/MS teachers")


if __name__ == "__main__":
    main()
