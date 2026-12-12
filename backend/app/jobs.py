"""Background solver jobs, progress tracking and persistence."""
from __future__ import annotations

import json
import threading
import time
import traceback
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from backend.core.ga import genetic_algorithm
from backend.core.loader import load_dataset
from backend.core.repair import repair_schedule
from backend.core.sa import simulated_annealing
from backend.core.weights import Weights

from .serialization import placements_from_json, result_to_dict

# Defaults documented in docs/CONTRACT.md
GA_DEFAULTS = {
    "population_size": 40,
    "generations": 150,
    "crossover_rate": 0.9,
    "mutation_rate": 0.15,
    "elite_size": 2,
    "tournament_size": 3,
    "time_limit_s": 120.0,
}
SA_DEFAULTS = {
    "iterations": 100_000,
    "initial_temp": 50.0,
    "cooling_rate": 0.995,
    "min_temp": 0.01,
    "time_limit_s": 120.0,
}
PARAM_DEFAULTS = {"ga": GA_DEFAULTS, "sa": SA_DEFAULTS}


def resolve_params(solver: str, params: dict | None) -> dict:
    defaults = dict(PARAM_DEFAULTS.get(solver, {}))
    for key, value in (params or {}).items():
        if key in defaults and value is not None:
            defaults[key] = value
    return defaults


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class Job:
    run_id: str
    dataset_name: str
    dataset_path: str
    solver: str
    seed: int
    params: dict
    weights: dict
    status: str = "queued"
    progress: dict = field(default_factory=dict)
    best_hard: int | None = None
    best_soft: float | None = None
    elapsed_s: float = 0.0
    error: str | None = None
    history: list[dict] = field(default_factory=list)
    result: dict | None = None
    diff: dict | None = None
    parent_run_id: str | None = None
    created_at: str = field(default_factory=_now)

    def to_public(self) -> dict:
        raw_progress = self.progress
        detail = raw_progress if isinstance(raw_progress, dict) else {}
        iteration = detail.get("iteration", 0) or 0
        total = self.params.get("iterations") or self.params.get("generations") or 0
        if isinstance(raw_progress, (int, float)):
            fraction = float(raw_progress)
        elif self.status == "done":
            fraction = 1.0
        elif total:
            fraction = min(1.0, iteration / total)
        else:
            fraction = 0.0
        return {
            "run_id": self.run_id,
            "status": self.status,
            "progress": round(fraction, 4),
            "progress_detail": detail,
            "best_hard": self.best_hard,
            "best_soft": self.best_soft,
            "elapsed_s": self.elapsed_s,
            "error": self.error,
            "solver": self.solver,
            "seed": self.seed,
            "dataset_name": self.dataset_name,
            "params": self.params,
            "parent_run_id": self.parent_run_id,
            "created_at": self.created_at,
            "has_result": self.result is not None,
        }

    def persisted(self) -> dict:
        return {
            "job": self.to_public(),
            "history": self.history,
            "result": self.result,
            "diff": self.diff,
        }

    @classmethod
    def from_persisted(cls, data: dict) -> "Job":
        meta = data.get("job", {})
        return cls(
            run_id=meta["run_id"],
            dataset_name=meta.get("dataset_name", ""),
            dataset_path="",
            solver=meta.get("solver", ""),
            seed=meta.get("seed", 0),
            params=meta.get("params", {}),
            weights={},
            status=meta.get("status", "done"),
            progress=meta.get("progress", {}),
            best_hard=meta.get("best_hard"),
            best_soft=meta.get("best_soft"),
            elapsed_s=meta.get("elapsed_s", 0.0),
            error=meta.get("error"),
            history=data.get("history", []),
            result=data.get("result"),
            diff=data.get("diff"),
            parent_run_id=meta.get("parent_run_id"),
            created_at=meta.get("created_at", ""),
        )


class JobStore:
    """Thread-safe in-memory job store with JSON persistence under results/runs."""

    def __init__(self, runs_dir: Path):
        self.runs_dir = runs_dir
        self.runs_dir.mkdir(parents=True, exist_ok=True)
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()

    # -- basics ---------------------------------------------------------
    def create(self, **kwargs) -> Job:
        run_id = "run-" + uuid.uuid4().hex[:10]
        job = Job(run_id=run_id, **kwargs)
        with self._lock:
            self._jobs[run_id] = job
        return job

    def get(self, run_id: str) -> Job | None:
        with self._lock:
            job = self._jobs.get(run_id)
        if job is not None:
            return job
        return self._load_from_disk(run_id)

    def list_runs(self, limit: int = 30) -> list[dict]:
        with self._lock:
            jobs = list(self._jobs.values())
            known = {j.run_id for j in jobs}
        for path in self.runs_dir.glob("run-*.json"):
            if path.stem not in known:
                loaded = self._load_from_disk(path.stem)
                if loaded is not None:
                    jobs.append(loaded)
        jobs.sort(key=lambda j: j.created_at, reverse=True)
        return [j.to_public() for j in jobs[:limit]]

    def update(self, run_id: str, **fields) -> None:
        with self._lock:
            job = self._jobs.get(run_id)
            if job is None:
                return
            for key, value in fields.items():
                setattr(job, key, value)

    def append_history(self, run_id: str, entry: dict) -> None:
        with self._lock:
            job = self._jobs.get(run_id)
            if job is not None:
                job.history.append(entry)

    def persist(self, run_id: str) -> None:
        with self._lock:
            job = self._jobs.get(run_id)
            if job is None:
                return
            payload = job.persisted()
        path = self.runs_dir / f"{run_id}.json"
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        tmp.replace(path)

    def _load_from_disk(self, run_id: str) -> Job | None:
        if not run_id or "/" in run_id or "\\" in run_id or ".." in run_id:
            return None
        path = self.runs_dir / f"{run_id}.json"
        if not path.exists():
            return None
        try:
            job = Job.from_persisted(json.loads(path.read_text(encoding="utf-8")))
        except Exception:
            return None
        with self._lock:
            self._jobs.setdefault(run_id, job)
        return job


# ---------------------------------------------------------------------------
# Workers
# ---------------------------------------------------------------------------

def _progress_callback(store: JobStore, run_id: str, started: float):
    def callback(progress: dict) -> None:
        elapsed = round(time.time() - started, 3)
        store.update(
            run_id,
            progress=progress,
            best_hard=progress.get("hard"),
            best_soft=progress.get("best_soft"),
            elapsed_s=elapsed,
        )
        store.append_history(run_id, {
            "iteration": progress.get("iteration", 0),
            "hard": progress.get("hard", 0),
            "best_soft": progress.get("best_soft", 0.0),
            "current_total": progress.get("soft", progress.get("best_soft", 0.0)),
        })
    return callback


def _run_solver(store: JobStore, run_id: str) -> None:
    job = store.get(run_id)
    if job is None:
        return
    started = time.time()
    store.update(run_id, status="running")
    try:
        loaded = load_dataset(job.dataset_path)
        if loaded.dataset is None:
            raise ValueError("Dataset errors: " + "; ".join(loaded.report.errors))
        dataset = loaded.dataset
        weights = Weights.from_dict(job.weights) if job.weights else Weights.default()
        callback = _progress_callback(store, run_id, started)
        params = dict(job.params)

        if job.solver == "ga":
            result = genetic_algorithm(dataset, weights, seed=job.seed,
                                       progress_cb=callback, **params)
        else:
            result = simulated_annealing(dataset, weights, seed=job.seed,
                                         progress_cb=callback, **params)

        store.update(
            run_id,
            status="done",
            result=result_to_dict(result),
            best_hard=result.hard,
            best_soft=result.soft,
            elapsed_s=round(result.runtime_s, 3),
            history=result.history or job.history,
        )
    except Exception as exc:  # noqa: BLE001 - report any failure to the client
        store.update(run_id, status="error", error=f"{exc}\n{traceback.format_exc()}")
    finally:
        store.persist(run_id)


def start_solver(store: JobStore, job: Job) -> None:
    thread = threading.Thread(target=_run_solver, args=(store, job.run_id), daemon=True)
    thread.start()


def _run_repair(store: JobStore, run_id: str, parent_run_id: str,
                unavailable: dict, closed_rooms: dict, time_limit_s: float) -> None:
    job = store.get(run_id)
    parent = store.get(parent_run_id)
    if job is None or parent is None or parent.result is None:
        store.update(run_id, status="error", error="Parent run has no result")
        return
    store.update(run_id, status="running")
    try:
        loaded = load_dataset(parent.dataset_path)
        if loaded.dataset is None:
            raise ValueError("Dataset errors: " + "; ".join(loaded.report.errors))
        dataset = loaded.dataset
        weights = Weights.from_dict(job.weights) if job.weights else Weights.default()
        base = placements_from_json(parent.result["placements"])
        repair = repair_schedule(
            dataset, weights, base,
            unavailable=unavailable or None,
            closed_rooms=closed_rooms or None,
            seed=job.seed,
            time_limit_s=time_limit_s,
        )
        store.update(
            run_id,
            status="done",
            result=result_to_dict(repair.result),
            diff={"changed": repair.changed, "kept": repair.kept, "total": repair.total},
            best_hard=repair.result.hard,
            best_soft=repair.result.soft,
            elapsed_s=round(repair.result.runtime_s, 3),
            history=repair.result.history or [],
        )
    except Exception as exc:  # noqa: BLE001
        store.update(run_id, status="error", error=f"{exc}\n{traceback.format_exc()}")
    finally:
        store.persist(run_id)


def start_repair(store: JobStore, parent: Job, unavailable: dict, closed_rooms: dict,
                 time_limit_s: float, seed: int = 0) -> Job:
    job = store.create(
        dataset_name=parent.dataset_name,
        dataset_path=parent.dataset_path,
        solver="repair",
        seed=seed,
        params={"time_limit_s": time_limit_s},
        weights=parent.weights,
        parent_run_id=parent.run_id,
    )
    thread = threading.Thread(
        target=_run_repair,
        args=(store, job.run_id, parent.run_id, unavailable, closed_rooms, time_limit_s),
        daemon=True,
    )
    thread.start()
    return job


def run_repair_sync(store: JobStore, parent: Job, unavailable: dict, closed_rooms: dict,
                    time_limit_s: float, seed: int = 0) -> Job:
    """Run a repair synchronously (used by the HTTP endpoint) and return the job."""
    job = store.create(
        dataset_name=parent.dataset_name,
        dataset_path=parent.dataset_path,
        solver="repair",
        seed=seed,
        params={"time_limit_s": time_limit_s},
        weights=parent.weights,
        parent_run_id=parent.run_id,
    )
    _run_repair(store, job.run_id, parent.run_id, unavailable, closed_rooms, time_limit_s)
    return job

