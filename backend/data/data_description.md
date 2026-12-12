# Dataset Description

**Default file:** `backend/data/dataset_base.json` (complete roadmap load)
**Small demo file:** `backend/data/dataset_compact.json` (`--profile compact`)
**Generated:** 2026-12-10, seed 42
**Sources:** the department's *MoM 45th ACM — Semester-wise Revised Roadmap of BSCS*
(course codes, titles, credit hours, electives), the *Registered Courses* records for
Fall-2024 through Fall-2026, and the department's faculty roster (38-person roster + 6 faculty = 44).

This dataset is based on **real Bahria University BSCS records**. A few realistic
imperfections are deliberately preserved (see section 4).

Regenerate with:

```bash
python backend/data/generate_dataset.py                    # dataset_base.json (default)
python backend/data/generate_dataset.py --profile compact  # dataset_compact.json
```

The included datasets and generator use pseudonyms and omit teacher email addresses.

The real source lists live in `backend/data/real_catalog.py`. When more department data
arrives, add it there and regenerate; do not hand-edit the JSON.

---

## 1. Summary

| Entity | `dataset_base` (default) | `dataset_compact` (demo) |
|---|---|---|
| Course catalogue entries | 129 (128 unique codes + 1 deliberately duplicated entry) | same |
| Sections (batches) | 16 — semesters 1–8, sections A and B each; sizes 50 (A) or 25 (B) | same |
| Teachers | 44 (38-person department roster + 6 department faculty) | 44 |
| Rooms | 19 (11 classrooms, 7 computer labs, 1 electronics/physics lab) | 19 |
| Course offerings | 144 | 66 |
| Weekly sessions | 230 (188 theory sessions + 42 3-slot lab blocks) | 116 |
| Elective groups | 2 | 2 |
| Events / CSP hours | 2 | 2 |
| Time slots | 38 (30 daytime + 8 evening), Monday–Friday | same |

Every semester 1–8 runs two sections (A, 50 students, and B, 25 students) — 16 sections,
meeting the brief's minimum of 16 sections/batches. Every section
in `dataset_base` takes **every course of its semester's roadmap** (for example BS (CS)-5:
AI + lab, OS + lab, Computer Architecture + lab, Theory of Automata, Design and Analysis of
Algorithms, Quran) plus a shared elective when its group is offered. `dataset_compact`
keeps a small rotated subset per section so demos stay fast.

Section sizes are 50 or 25 as required by the brief. Lab sessions are one consecutive
3-slot block; theory is two 1-slot meetings per week.

---

## 2. Courses

Every course code, title and credit hour comes from the MoM 45th ACM roadmap:

- Semester 1–8 core courses (e.g. `CSC 113 Computer Programming`, `CSC 320 Operating Systems`,
  `CSC 412 Artificial Intelligence`, `CSC 407 Information Security`).
- Lab codes paired with their theory codes (`CSL 320`, `CSL 411`, `CEL 323`, ...).
- General education, mathematics/supporting and Islamic studies courses.
- The full elective catalogue (`CSC 441 Natural Language Processing`, `CSC 449 Neural Networks
  & Fuzzy Logic`, `AIC 301 Machine Learning`, `CSC 464 Computer Vision`, `CSC 488 Big Data
  Analytics`, ...).

Credit hours drive contact hours: 3-credit theory → two 1-slot sessions/week; 2-credit theory →
two sessions; 1-credit lab → one consecutive 3-slot block.

---

## 3. Teachers

The dataset contains 44 pseudonymized teachers. Course assignments follow the source records. Email addresses have been removed.

Synthetic attributes (preferences, availability, weekly-hour caps, part-time flags) are
generated per person exactly as before; they model messy real-world availability, not
personal facts.

---

## 4. Deliberately messy cases

| Case | Where | Expected handling |
|---|---|---|
| Duplicate course code, inconsistent casing | `CSC 221` appears as "Data Structure & Algorithm" and "data structure & algorithm" | Merge, warn, remap offerings to the first entry |
| Missing teacher preferences | 3 teachers have `preferences: {}` | Treat as neutral; warn |
| Part-time availability | 2 teachers restricted to P1–P3 | Enforce via `unavailable_slots` |
| MS/PhD schedules | 7 teachers marked `pursuing-MS` have evening classes blocked on some days | Enforce via `unavailable_slots` |
| Uneven teacher loads | `max_weekly_hours` ranges 10–20 | Respect caps, balance softly |
| Rooms too small | B1 (30 seats) and B2 (40 seats) cannot host 50-student sections | Capacity is a hard constraint |
| Shared electives | Elective groups span multiple batches | Cross-section clash constraint |

---

## 5. Time grid and schema

- Days: Mon–Fri; periods P1 08:30–09:50 … P6 16:10–17:30; evening E1–E2 (Mon–Thu).
- `FRI-P4` is blocked (Friday prayer). `WED-P5` hosts the CSP hour; `THU-P6` the departmental
  seminar. Slot ids are `DAY-PERIOD`, e.g. `MON-P3`.
- JSON entities: `meta`, `time`, `rooms`, `teachers`, `sections`, `courses`, `offerings`,
  `elective_groups`, `events`. Teacher records also carry `email` and `taught_codes`.

## 6. Assumptions

- Each section takes all courses of its semester in `dataset_base` (3 theory + 1 lab per
  section in `dataset_compact`).
- Theory sessions are 2 × 1 slot per week; lab sessions are one 3-slot block per week.
- Lab blocks are consecutive slots on one day; they may cross the lunch break.
- Section sizes are 50 or 25; elective groups are 35–45 students.
- The evening slots exist for MS programmes; they are not needed by BSCS sections.
- A course offered through an elective group is not offered again as a core course to the
  same section (semester 6 lists `AIC 301` / `CSC 452` in both places).

### Two load profiles

- `dataset_base.json` (default) is the complete roadmap load for every section. It is
  feasible: SA reaches **0 hard violations** (verified: 20 000 iterations, seed 0, and a
  150 000-iteration wrapper run with hard 0 / soft 1538.6).
- `dataset_compact.json` is a small demo load (3 theory + 1 lab per section) for fast runs,
  screenshots and videos.

## 7. Room inventory and laboratory specialization

The room inventory is editable at runtime (Dataset Viewer → Add/Edit/Delete, persisted to
this JSON) and is the department's real list from the Fall 2026 timetable: B1, B2, F2–F5,
T4, T6, FT4, FT5, FT7, SL1, SL2, PL1, PL2, NW-L and E-L — plus two generic computer labs
(LAB-5, LAB-6) added so the 16-section load's 42 weekly lab blocks fit feasibly
(19 rooms, 8 labs in total). Rooms carry `floor`, `capabilities` and `equipment`:

| Capability | Rooms |
|---|---|
| `gpu` | Software Lab 1, Programming Lab 1, Programming Lab 2 |
| `network` | Networks Lab |
| `linux` | Software Lab 2 |
| `physics` | Electronics Lab |

Course requirements live in `lab_policy.course_requirements` (editable in the app). A lab
session is only placed in a room providing every required capability, e.g. AI/ML/CV/DL labs
need `gpu`, OS labs need `linux`, networking labs need `network`, physics practicals need the
physics lab. The theory and laboratory components of one course are always taught by the
same teacher.
