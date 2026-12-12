#!/usr/bin/env python3
"""Experiment runner: multi-seed comparisons, parameter sweeps, scalability.

Examples:
    .venv/bin/python -m backend.experiments.runner --solvers ga,sa --seeds 10
    .venv/bin/python -m backend.experiments.runner --solvers sa --seeds 5 --sweep cooling_rate=0.99,0.995,0.999
    .venv/bin/python -m backend.experiments.runner --solvers sa --seeds 3 --scale 0.5
    .venv/bin/python -m backend.experiments.runner --quick        # tiny smoke run

Outputs CSV rows and a JSON-lines history file under results/experiments/.
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
import time
from pathlib import Path

from backend.core.ga import genetic_algorithm
from backend.core.loader import load_dataset
from backend.core.sa import simulated_annealing
from backend.core.weights import Weights

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RESULTS_DIR = PROJECT_ROOT / "results" / "experiments"
DEFAULT_DATASET = PROJECT_ROOT / "backend" / "data" / "dataset_base.json"

SOLVERS = {
    "ga": genetic_algorithm,
    "sa": simulated_annealing,
}


def parse_sweep(text: str) -> tuple[str, list]:
    """Parse a sweep specification like 'cooling_rate=0.99,0.995,0.999'."""
    key, _, values = text.partition("=")
    if not key or not values:
        raise SystemExit(f"Invalid --sweep value {text!r}; expected KEY=v1,v2,...")
    return key.strip(), [json.loads(value) for value in values.split(",")]


def build_scaled_dataset(base_path: Path, factor: float, out_path: Path) -> Path:
    """Build a 0.5x / 1.5x variant by dropping or duplicating sections and offerings."""
    raw = json.loads(base_path.read_text(encoding="utf-8"))
    sections = raw["sections"]
    offerings = raw["offerings"]

    if factor < 1.0:
        keep_count = max(1, round(len(sections) * factor))
        kept = sections[:keep_count]
        kept_ids = {s["id"] for s in kept}
        raw["sections"] = kept
        for group in raw["elective_groups"]:
            group["member_sections"] = [m for m in group["member_sections"] if m in kept_ids]
        raw["elective_groups"] = [g for g in raw["elective_groups"] if g["member_sections"]]
        kept_group_ids = {g["id"] for g in raw["elective_groups"]}
        raw["offerings"] = [
            o for o in offerings
            if (o["section_id"] and o["section_id"] in kept_ids)
            or (o["elective_group_id"] and o["elective_group_id"] in kept_group_ids)
        ]
    elif factor > 1.0:
        copies = int(round(len(sections) * (factor - 1.0)))
        new_sections = []
        for i in range(copies):
            src = sections[i % len(sections)]
            new_sections.append({**src, "id": f"{src['id']}-X{i + 1}",
                                 "name": f"{src['name']}-X{i + 1}"})
        raw["sections"] = sections + new_sections
        new_offerings = []
        for i, section in enumerate(new_sections):
            src_id = section["id"].split("-X")[0]
            for offering in offerings:
                if offering["section_id"] == src_id:
                    new_offerings.append({
                        **offering,
                        "id": f"{offering['id']}-X{i + 1}",
                        "section_id": section["id"],
                    })
        raw["offerings"] = offerings + new_offerings

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(raw, indent=2), encoding="utf-8")
    return out_path


def run_once(dataset, weights, solver: str, seed: int, params: dict) -> dict:
    started = time.time()
    result = SOLVERS[solver](dataset, weights, seed=seed, **params)
    return {
        "solver": solver,
        "seed": seed,
        "hard": result.hard,
        "soft": round(result.soft, 3),
        "total": round(result.total, 3),
        "runtime_s": round(result.runtime_s or (time.time() - started), 3),
        "iterations": params.get("iterations", params.get("generations", "")),
        "history": result.history,
    }


def summarize(rows: list[dict], key: str) -> dict:
    values = [r[key] for r in rows]
    return {
        "mean": round(statistics.mean(values), 3),
        "std": round(statistics.pstdev(values), 3) if len(values) > 1 else 0.0,
        "min": min(values),
        "max": max(values),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dataset", type=Path, default=DEFAULT_DATASET)
    parser.add_argument("--solvers", default="ga,sa")
    parser.add_argument("--seeds", type=int, default=10)
    parser.add_argument("--time-limit", type=float, default=None)
    parser.add_argument("--sweep", default=None,
                        help="parameter sweep, e.g. cooling_rate=0.99,0.995 (one solver at a time)")
    parser.add_argument("--scale", type=float, default=1.0,
                        help="dataset size factor: 0.5, 1.0 or 1.5")
    parser.add_argument("--quick", action="store_true", help="tiny smoke run")
    parser.add_argument("--sa-iterations", type=int, default=None)
    parser.add_argument("--ga-generations", type=int, default=None)
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args()

    dataset_path = args.dataset
    if args.scale != 1.0:
        dataset_path = build_scaled_dataset(
            args.dataset, args.scale,
            RESULTS_DIR / f"dataset_scale_{args.scale}.json")

    loaded = load_dataset(dataset_path)
    if loaded.dataset is None:
        raise SystemExit("Dataset errors: " + "; ".join(loaded.report.errors))
    dataset = loaded.dataset
    weights = Weights.default()

    solver_names = [s.strip() for s in args.solvers.split(",") if s.strip()]
    if args.sweep and len(solver_names) != 1:
        raise SystemExit("--sweep needs exactly one solver")
    sweep_values = None
    sweep_key = None
    if args.sweep:
        sweep_key, sweep_values = parse_sweep(args.sweep)

    base_params = {
        "ga": {"generations": 5 if args.quick else 150,
               "population_size": 20 if args.quick else 40},
        "sa": {"iterations": 1000 if args.quick else 100_000},
    }
    if args.ga_generations is not None:
        base_params["ga"]["generations"] = args.ga_generations
    if args.sa_iterations is not None:
        base_params["sa"]["iterations"] = args.sa_iterations
    if args.time_limit:
        for params in base_params.values():
            params["time_limit_s"] = args.time_limit
    if args.quick:
        for params in base_params.values():
            params["time_limit_s"] = 20

    stamp = time.strftime("%Y%m%d-%H%M%S")
    out_csv = args.out or RESULTS_DIR / f"experiments-{stamp}.csv"
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    history_path = out_csv.with_suffix(".history.jsonl")

    all_rows: list[dict] = []
    with history_path.open("w", encoding="utf-8") as history_file:
        for solver in solver_names:
            param_variants = [base_params.get(solver, {})]
            if sweep_values is not None:
                param_variants = [{**base_params.get(solver, {}), sweep_key: value}
                                  for value in sweep_values]
            for params in param_variants:
                for seed in range(args.seeds):
                    row = run_once(dataset, weights, solver, seed, params)
                    row["params"] = json.dumps(params, sort_keys=True)
                    row["scale"] = args.scale
                    history_file.write(json.dumps({
                        "solver": solver, "seed": seed, "params": params,
                        "history": row.pop("history"),
                    }) + "\n")
                    all_rows.append(row)
                    print(f"{solver:3s} seed={seed:2d} {row['params']:60s} "
                          f"hard={row['hard']:3d} soft={row['soft']:9.1f} "
                          f"time={row['runtime_s']:7.2f}s")

    fields = ["solver", "seed", "params", "scale", "hard", "soft", "total", "runtime_s", "iterations"]
    with out_csv.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(all_rows)

    print("\nSummary")
    for solver in solver_names:
        rows = [r for r in all_rows if r["solver"] == solver]
        if not rows:
            continue
        print(f"  {solver}: hard {summarize(rows, 'hard')}, soft {summarize(rows, 'soft')}, "
              f"runtime {summarize(rows, 'runtime_s')}")
    print(f"\nWrote {out_csv} and {history_path}")


if __name__ == "__main__":
    main()
