# Intelligent University Timetable Scheduling

A university timetabling system developed for the BSCS Artificial Intelligence Complex Computing Problem assignment at Bahria University Lahore. It uses a shared constraint engine and two independently implemented search algorithms, Genetic Algorithm (GA) and Simulated Annealing (SA), to generate and improve timetables.

## Demo

[Watch or download the narrated timetable tour](demo/TimetableTour-tts.mp4) (2 minutes 51 seconds). The tour shows the dataset, solver, timetable and re-scheduling workflow. GitHub may open the video file page or download it depending on your browser.

## Features

- Validate a realistic dataset with missing preferences, shared electives and other inconsistencies.
- Generate timetables using GA or SA and inspect their penalties and convergence.
- View schedules by section, teacher or room, and export them as CSV.
- Re-schedule after a teacher becomes unavailable or a room closes.
- Edit placements and inspect constraint violations.

The objective penalizes hard constraint violations and weighted soft preferences. Final schedules should be checked for zero hard violations before use. Repair reports its changes and may fail to restore feasibility for severe disruptions.

## Dataset

The full dataset includes 16 sections, 44 teachers, 19 rooms and 230 weekly sessions. The repository datasets use teacher pseudonyms and omit email addresses. A compact dataset is included for faster exploration. The generator, schema and assumptions are described in [the dataset description](backend/data/data_description.md).

## Requirements

- Python 3 and Node.js with npm
- A terminal on Linux, macOS or Windows with equivalent virtual environment commands

## Run locally

From the repository root, create the Python environment and install dependencies.

```bash
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt
```

Build the frontend.

```bash
cd frontend
npm ci
npm run build
cd ..
```

Start the application.

```bash
.venv/bin/uvicorn backend.app.main:app --port 8000
```

Open http://localhost:8000. The API documentation is available at http://localhost:8000/docs.

For frontend development, run `npm run dev` inside `frontend/` while the backend is running.

## Run the algorithms

```bash
.venv/bin/python -m backend.core.cli --dataset backend/data/dataset_base.json --solver greedy
.venv/bin/python -m backend.core.cli --dataset backend/data/dataset_base.json --solver sa --iterations 20000
.venv/bin/python -m backend.core.cli --dataset backend/data/dataset_base.json --solver ga --generations 60
```

Run the automated tests with `.venv/bin/python -m pytest backend/tests -q`.

## Experiments

The [report draft](report/report.md) describes the model, solver designs, evaluation, limitations and ethical considerations. It includes the base comparison across 10 seeds, scalability, parameter studies and error analysis. The final report requires completion of the group details and contribution statements.

To run a 10-seed comparison:

```bash
.venv/bin/python -m backend.experiments.runner --solvers ga,sa --seeds 10 --ga-generations 60 --sa-iterations 20000
```

Results are generated under `results/experiments/`. Individual runs are stochastic and runtime depends on the machine. See the report and `backend/experiments/` for study configurations.

## Project layout

| Path | Contents |
| --- | --- |
| `backend/core/` | Constraint engine, GA, SA and repair |
| `backend/app/` | FastAPI endpoints and background jobs |
| `backend/data/` | Datasets, generator and description |
| `backend/experiments/` | Experiment runner and plotting |
| `backend/tests/` | Solver and API tests |
| `frontend/` | React and Vite interface |
| `report/` | Report draft and figures |
| `demo/` | Narrated video tour |

## Team

- Mian AbdurRahman Qayyum — 03-134242-039
- Abdullah Akbar — 03-134242-005
