# Intelligent University Timetable Scheduling

**Course:** Artificial Intelligence · BSCS 5 · Bahria University Lahore Campus
**Assignment:** [3] Complex Computing Problem (CCP)
**Group:** [Group number] · **Members:** [Name 1 (Roll 1)], [Name 2 (Roll 2)], [Name 3 (Roll 3)]

---

## Abstract

Every semester a university department must assign courses to time slots, rooms and teachers.
Doing this by hand takes days and produces clashes, overfilled rooms and ignored preferences.
This project designs, implements and evaluates an automated timetabling system for a BSCS
department. We built a dataset from the department's real MoM 45th ACM BSCS roadmap, registered-course
records and faculty roster: 144 course offerings across 16 sections, 44 teachers,
19 rooms and 38 weekly slots, defined the problem formally with twelve hard and thirteen weighted soft
constraint terms, and implemented two metaheuristics ourselves: a Genetic Algorithm (GA)
and Simulated Annealing (SA). Both share a weighted objective that always prefers feasibility
and then optimizes student gaps, teacher preferences, workload balance, room compactness and
other institutional goals. The system is exposed through a React web GUI backed by FastAPI,
including a re-scheduling feature that repairs an existing timetable when a teacher becomes
unavailable or a room closes, instead of rebuilding it. Across 10 seeds on this dense
16-section dataset, SA reached a fully feasible timetable (0 hard violations) in 8 of 10 runs
(soft penalty 1506.5 ± 104.3, 156.9 ± 53.7 s per run), while GA at 60 generations averaged
1.1 hard violations with a soft penalty of 1786.1 ± 80.5 in 16.7 ± 1.3 s. SA is the reliable
choice for the official timetable; GA is about nine times faster and better suited to quick
drafts. We recommend SA for deployment when feasibility and quality matter, GA for fast
interactive what-if runs.

---

## 1. Introduction

Timetabling is a constrained combinatorial optimization problem: courses must be assigned to
(slot, room, teacher) triples while satisfying institutional rules and balancing competing
stakeholders' wishes. It is NP-hard -- even a simplified version contains graph coloring --
so exact optimization is unrealistic at departmental scale and heuristic search is the right
tool.

Stakeholders and what they want:

| Stakeholder | Wants |
|---|---|
| Students | No clashes, compact days, fair elective access, no classes in breaks |
| Teachers | Preferred slots, balanced daily load, research time, respect for MS/PhD schedules |
| Department head | A feasible, fair, explainable timetable; minimal disruption on changes |
| Administration | Efficient room use, policy compliance (prayer break, room capacity) |

The deliverables are a working system (solver + GUI + repair), a dataset, this report and a demo.

---

## 2. Dataset

We built the dataset from the department's real records: the *MoM 45th ACM Semester-wise
Revised Roadmap of BSCS* supplied course codes, titles, credit hours and the elective catalogue,
the *Registered Courses* records (Fall-2024 to Fall-2026) supplied teacher emails and the courses
they actually teach, and the department supplied its faculty roster (38-person department
roster plus six department faculty from the Fall 2026 timetable).

| Entity | Count |
|---|---|
| Course catalogue entries | 129 (128 unique codes + 1 duplicated entry) |
| Sections (semesters 1–8, A and B each) | 16 (A sections 50 students, B sections 25) |
| Teachers | 44 (38-person department roster + 6 department faculty) |
| Rooms | 19 (11 classrooms, 7 computer labs, 1 electronics/physics lab) |
| Offerings | 144 (theory, lab, shared electives) |
| Weekly sessions | 230 (188 theory sessions + 42 3-slot lab blocks) |
| Time slots | 38 (30 daytime + 8 evening) |

Every section takes the **complete roadmap of its semester** (for example BS (CS)-5 carries
AI + lab, OS + lab, Computer Architecture + lab, Theory of Automata, Design and Analysis of
Algorithms and Quran), plus a shared elective where one is offered.

The dataset is deliberately imperfect, like real department data: a duplicated course with
inconsistent casing, three teachers without preference data, two part-time teachers, teachers
with MS/PhD evening classes, uneven loads, rooms too small for the largest sections, and
electives shared across batches. The loader validates all of this and reports errors, warnings
and infos before anything is scheduled.

The room inventory is the department's real list from the Fall 2026 timetable (B1, B2,
F2–F5, T4, T6, FT4, FT5, FT7, SL1, SL2, PL1, PL2, NW-L, E-L), plus two generic computer
labs (LAB-5, LAB-6) added so the 16-section load is feasible: the complete degree load
needs 42 weekly lab blocks, which do not fit feasibly into the six original laboratories
at this load, but fit into the eight-lab inventory (19 rooms total). LAB-5/LAB-6 are
ordinary editable room records in the Dataset Viewer.

---

## 3. Formal Model

### 3.1 Variables and domains

A *session* is one schedulable meeting: a theory session (one slot), a lab block (three
consecutive slots) or an elective session. For each session `i`:

- `slot_i ∈ 38 weekly slots` (Friday P4 is blocked for prayer; evening slots are for MS programmes)
- `room_i ∈ 19 rooms` (lecture halls for theory; labs for lab sessions)
- `teacher_i ∈ 44 teachers` (qualified for the course area)

Search space (order of magnitude): ~230 sessions, each with roughly `30 slots × 17 rooms ×
teacher choices`; even ignoring teachers this is on the order of `510^230 ≈ 10^623` complete
assignments, and with teacher choice far more. Brute force is infeasible, and the problem is
NP-hard, motivating heuristic search.

### 3.2 Hard constraints (never violated in a final timetable)

| ID | Constraint |
|---|---|
| H1 | A teacher cannot teach two classes at the same time |
| H2 | A room cannot host two classes at the same time |
| H3 | A section cannot attend two classes at the same time (elective groups count against their member sections) |
| H4 | Room capacity must be at least the enrolled size |
| H5 | Labs only in lab rooms; lectures never in labs |
| H6 | Teachers only in their available slots |
| H7 | Every course receives its required weekly contact hours |
| H8 | A 3-credit lab is scheduled as one consecutive 3-slot block (never crossing lunch) |
| H9 | No classes during the Friday prayer window; fixed events/CSP hours are respected |
| H10 | A course's theory and laboratory components are taught by the same teacher |
| H11 | Lab sessions use rooms with the required specialization (GPU, Linux, network, physics) |
| H12 | A section does not exceed its configured maximum daily teaching hours |

### 3.3 Soft constraints (penalized)

| ID | Constraint | Default weight |
|---|---|---|
| S1 | Minimize gaps in each section's day | 3 |
| S2 | Avoid more than 3 consecutive lectures (teacher) | 4 |
| S2b | Avoid more than 3 consecutive lectures (section) | 4 |
| S3 | Honor teacher time preferences | 5 |
| S4 | Spread a course's sessions across days | 2 |
| S5 | Keep each batch in few rooms/buildings | 2 |
| S6 | Balance teacher daily workload | 3 |
| S7 | Avoid theory in the last slot of the day | 1 |
| S8 | Friday classes (beyond the prayer window) | 1 |
| S9 | Teacher weekly overload | 10 |
| S10 | Prefer theory before its lab | 2 |
| S11 | Avoid one-class days for a section | 2 |
| S12 | Don't waste specialized labs on courses that don't need them | 2 |

### 3.4 Objective

```
Score = 1000 × (hard violations) + Σ w_i × (soft violations_i)
```

Hard violations dominate by three orders of magnitude, so the search always prefers a feasible
timetable. Weights are configurable and were chosen with the stakeholder table above: teacher
preferences (5) and workload balance (3) are weighted above cosmetic goals (1--2), while
student gaps (3) are balanced against them. This is the explicit trade-off the brief asks us to
manage.

---

## 4. Solution Design

### 4.1 Genetic Algorithm [1]

- **Encoding:** direct chromosome -- one gene per session holding `(slot, room, teacher)`; lab
  sessions are single genes spanning three slots.
- **Initialization:** greedy most-constrained-first construction (labs first, then large
  sections) with randomized tie-breaks.
- **Selection:** tournament.
- **Crossover:** uniform / day-block crossover, followed by a repair pass that relocates
  hard-conflicting genes.
- **Mutation:** relocate, swap, room reassign, teacher reassign (feasibility-preserving
  operators with a repair safety net).
- **Elitism:** the best individuals survive unchanged.
- **Infeasibility handling:** penalty in the fitness plus repair, never rejection.

### 4.2 Simulated Annealing [2]

- **Initial solution:** greedy construction.
- **Neighborhood:** relocate one session by changing its slot, room, and/or teacher; lab
  blocks always move as one unit.
- **Acceptance:** `exp(-Δ/T)`, geometric cooling `T ← αT` with `α ∈ [0.99, 0.999]`, optional
  restarts.
- **Guided moves:** when the timetable is infeasible, conflicting sessions are preferred and
  several candidate moves are sampled to keep the one with the fewest local violations.
- **Hot restart:** if a run still ends infeasible, it is briefly reheated (a cold anneal cannot
  cross a hard barrier), stops at the first feasible timetable and cools down again to recover
  quality without leaving feasibility.

### 4.3 Re-scheduling (repair)

Given a solved timetable and new unavailability events (teacher unavailable in slots, room
closed in slots), the system:

1. marks the affected sessions (placed in a closed room slot, or taught by an unavailable teacher);
2. freezes every unaffected session;
3. anneals the affected set with a change penalty;
4. widens the unfrozen set only if needed;
5. runs a feasibility fallback and then greedily reverts changes while the timetable stays feasible;
6. reports a diff (moved sessions, kept count).

Measured from a solved feasible 230-session timetable (SA, seed 0, soft 1568.4): making the busiest teacher (14 weekly sessions) unavailable for one day kept 225 of 230 sessions (97.8%) with 0 hard violations; closing lab LAB-5 for one day kept 167 of 230 sessions (72.6%), also feasible. A full-week absence of the same teacher is the failure case: within the 60 s repair budget the search could not restore feasibility (94 of 230 kept, 18 hard violations remained). The repair is at its best exactly where the brief needs it most, on last-minute availability changes, but a saturated lab inventory and a full-week absence of a heavily loaded teacher still limit it -- and the diff it reports makes that visible instead of silently rebuilding.

---

## 5. Implementation

```
backend/
  core/     model · loader · weights · state (constraints+penalty) · greedy · ga · sa · repair · cli
  app/      FastAPI app · job runner · schemas · serialization
  data/     generator · dataset · data description
  experiments/ runner · plots
  tests/    31 automated tests (core, API integration, rooms/policies, roadmap coverage)
frontend/   React + Vite + TypeScript (Dataset · Dataset Viewer · Run · Compare Results · Timetable · Re-schedule · Manual Edit)
```

- The solver core is our own code; no external solver is called.
- Runs execute in background threads; the GUI polls status and draws the convergence chart.
- Timetable views per section, teacher and room; CSV export.
- Manual edit returns live hard/soft violation counts; the explain endpoint computes the current
  placement's local hard violations against the rest of the timetable.

![Run page with convergence chart](figures/ui-run.png)

![Weekly grid by section](figures/ui-timetable.png)

![Re-schedule diff](figures/ui-reschedule.png)

---

## 6. Experimental Evaluation

**Setup:** Intel Core i3-1115G4 (3.00 GHz, 4 threads), Python 3.14, default weights, final
16-section dataset (230 sessions). Base comparison: 10 seeds per solver (GA 60 generations,
population 40; SA 20 000 iterations). We report mean ± population standard deviation, following
standard nonparametric-comparison practice for stochastic optimizers [3].

| Experiment | Configuration | Metric | GA | SA |
|---|---|---|---|---|
| Base quality (10 seeds) | GA 60 gen / SA 20k iter | hard mean (range) / soft / runtime | 1.1 (0–2) / 1786.1 ± 80.5 / 16.7 ± 1.3 s | 0.2 (0 in 8/10 runs) / 1506.5 ± 104.3 / 156.9 ± 53.7 s |
| Scalability 50% (8 sections, 5 seeds) | same budgets | hard / soft / runtime | 0 / 700.6 ± 1.5 / 5.9 ± 0.3 s | 0 / 606.1 ± 25.4 / 15.3 ± 0.7 s |
| Scalability 150% (24 sections) | same budgets; SA capped at 90 s main anneal; GA 5 seeds, SA 3 seeds | hard mean / soft / runtime | 21.0 ± 1.4 / 3061.1 ± 76.5 / 30.6 ± 0.7 s | 15.0 ± 1.4 / 3106.3 ± 96.1 / 253.3 ± 39.5 s |
| Parameter study (SA) | cooling α {0.99, 0.995, 0.999}, 20k iter, 3 seeds each | soft mean (hard 0 in all 9 runs) | -- | 1506.6 ± 71.9 / 1528.3 ± 101.5 / 1520.4 ± 27.6 |
| Parameter study (GA) | population {20, 40, 60}, 60 gen, 3 seeds each | soft mean / runtime | 1786.7 ± 63.9 (8.7 s) / 1752.8 ± 43.6 (17.3 s) / 1822.0 ± 46.4 (33.1 s) | -- |
| Parameter study (GA) | mutation {0.05, 0.15, 0.30}, 60 gen, 3 seeds each | soft mean | 1587.4 ± 57.8 / 1752.8 ± 43.6 / 1941.0 ± 65.8 | -- |
| Re-scheduling (§4.3) | lab closed one day; busiest teacher off one day; same teacher off all week | kept %, hard | -- | 72.6% / 97.8% / 40.9%, hard 0 / 0 / 18 |

At 50% both solvers are feasible on every seed and SA's soft penalty is lower. At 150%
(24 sections against the same 44 teachers and 19 rooms) the instance is over-subscribed
and neither solver reaches feasibility (GA 21.0, SA 15.0 hard violations on average).
Runtime grows about 5x for GA (5.9 s → 30.6 s) and about 17x for SA (15.3 s → 253.3 s,
including hot-restart rounds on the infeasible instance) from the 50% to the 150% instance.

![Convergence: best soft penalty per iteration/generation, GA vs SA](figures/final-base-convergence.png)

![Soft penalty per seed](figures/final-base-soft.png)

![Runtime per seed](figures/final-base-runtime.png)

**Sensitivity:** SA quality is almost insensitive to the cooling rate in the tested range
(soft means 1506.6–1528.3, all feasible). For GA, larger populations at fixed generations do
not help (population 60 is worse and twice as slow as 40), while mutation rate matters clearly:
0.05 clearly beats the 0.15 default and 0.30 (1587.4 vs 1752.8 vs 1941.0). GA's remaining hard
violations on the base dataset (mean 1.1) are the practical limit of the 60-generation budget;
SA's two non-feasible base seeds ended at hard 1 despite hot-restart escalation.

**Error analysis:** on the base dataset the aggregated SA runs have mean hard 0.00 in the
3-seed error-analysis sample. The soft penalty of a typical SA timetable is dominated by
teacher daily-load imbalance (483.6 mean contribution) and preference mismatches (481.7),
followed by section consecutive runs (201.3) and section gaps (103.0), with overload (60.0)
and theory-after-lab (56.7) behind them. Errors appear when the instance is scaled to 150%:
across 3 seeds SA's 45 hard violations were 30 room clashes, 12 unavailable-teacher placements
and 3 event clashes; GA's 62 were 36 room clashes, 14 event clashes, 6 unavailable-teacher
placements, 4 section clashes and 2 teacher clashes. Fixed events and shared scarce resources
(rooms, popular teachers) break first once capacity runs out, which is why the event windows
and lab blocks are the most entangled constraints. This mirrors the bottleneck structure
reported for hybrid timetabling solvers [4].

---

## 7. Critical Discussion

**Recommendation:** SA for deployment. Across 10 seeds on the final dataset it reached a
mean soft penalty of 1506.5 against GA's 1786.1, and it was fully feasible in 8 of 10 runs
(GA averaged 1.1 hard violations at the same 60-generation budget), at the cost of
156.9 s versus 16.7 s per run. GA remains the better choice when many fast drafts are needed
(for example interactive what-if runs -- its mutation sweep also shows a cheaper 0.05 setting
improves it), and its population-based search is trivial to parallelize across cores.

**Limitations and failure cases:** the penalty evaluator re-scores the full timetable per move,
which bounds the number of SA iterations; repair can require a large neighborhood change when
the lab inventory is nearly saturated; the elective model treats a group as one pseudo-section
for gap penalties; teacher preferences, availability windows and weekly-hour caps are synthetic
attributes.

**Ethics and fairness:** a scheduler can systematically give junior or part-time staff worse
slots. Our weights favor teacher preferences strongly, but transparency matters: the department
should see the weights and be able to change them. Accountability rests with the department
head who approves the output -- the system is decision support, not an authority. Room and
elective allocation should be audited for fairness across batches.

**What we would do with more time:** incremental penalty evaluation for 10--50× more SA
iterations, a Pareto front of timetables, real enrollment data for elective clashes, and an
interactive drag-and-drop editor with live constraint feedback (partially implemented).

---

## 8. Conclusion

We modeled a real departmental timetabling problem, built a full dataset, implemented GA and SA
from scratch on a shared constraint engine, exposed the system through a web GUI, and supported
minimal-disruption repair. Simulated annealing reliably produces clash-free timetables on the
department-scale instance (8 of 10 runs feasible at a 20 000-iteration budget, more with larger
budgets) with better quality per run, while the genetic algorithm offers much faster turnaround
for drafts; together they turn a manual process that takes days into an interactive interface
with a repair mode for last-minute changes.

---

## References

1. Goldberg, D. E. *Genetic Algorithms in Search, Optimization and Machine Learning*, 1989.
2. Kirkpatrick, S., Gelatt, C. D., Vecchi, M. P. "Optimization by Simulated Annealing", *Science*, 1983.
3. Derrac, J., et al. "A practical tutorial on the use of nonparametric statistical tests as a methodology for comparing evolutionary and swarm intelligence algorithms", *Swarm and Evolutionary Computation*, 2011.
4. Müller, T. *ITC2007 solver description: A hybrid approach*, 2007 (timetabling benchmark reference).

---

## Appendix A -- Individual Contribution Statement

| Member | Contributions | % |
|---|---|---|
| [Name 1] | [e.g. data model, constraint engine, dataset, report lead] | [%] |
| [Name 2] | [e.g. GA, experiments, React frontend] | [%] |
| [Name 3] | [e.g. SA, repair, FastAPI, bonus features] | [%] |

## Appendix B -- Reproduction

```bash
python3 -m venv .venv && .venv/bin/pip install -r backend/requirements.txt
.venv/bin/python backend/data/generate_dataset.py
.venv/bin/python -m pytest backend/tests -q
.venv/bin/uvicorn backend.app.main:app --port 8000
cd frontend && npm install && npm run dev
```
