"""Constraint-violation analysis for the report (run from timetable-ai/).

Aggregates hard violations by type and soft-penalty contributors across
seeds 0, 1 and 2, for the base dataset and the 150% scaled dataset.
"""
from __future__ import annotations

import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from backend.core.ga import genetic_algorithm  # noqa: E402
from backend.core.loader import load_dataset  # noqa: E402
from backend.core.sa import simulated_annealing  # noqa: E402
from backend.core.state import ScheduleState  # noqa: E402
from backend.core.weights import Weights  # noqa: E402
from backend.experiments.runner import build_scaled_dataset  # noqa: E402

BASE = Path("backend/data/dataset_base.json")
SCALED = Path("/tmp/opencode/error-analysis-150.json")
SEEDS = (0, 1, 2)


def aggregate(dataset, results) -> tuple[float, dict, dict]:
    weights = Weights.default()
    hard_total = 0.0
    hard_by_type: Counter[str] = Counter()
    soft_totals: defaultdict[str, float] = defaultdict(float)
    for result in results:
        state = ScheduleState(dataset, weights)
        state.placements = dict(result.placements)
        evaluation = state.penalty()
        hard_total += evaluation.hard
        hard_by_type.update(evaluation.hard_by_type)
        for key, value in evaluation.soft_by_type.items():
            soft_totals[key] += value
    n = max(1, len(results))
    return (
        hard_total / n,
        dict(sorted(hard_by_type.items(), key=lambda kv: -kv[1])),
        {k: round(v / n, 1) for k, v in sorted(soft_totals.items(), key=lambda kv: -kv[1])},
    )


def report(label: str, dataset, results) -> None:
    hard, by_type, soft = aggregate(dataset, results)
    print(f"{label}: mean hard {hard:.2f} total-by-type {by_type}")
    print(f"  mean soft contributors: {soft}")


def main() -> None:
    weights = Weights.default()
    dataset = load_dataset(BASE).dataset
    base_results = [
        simulated_annealing(dataset, weights, seed=seed, iterations=20_000, time_limit_s=120)
        for seed in SEEDS
    ]
    report("100% SA (3 seeds)", dataset, base_results)

    scaled_path = build_scaled_dataset(BASE, 1.5, SCALED)
    scaled = load_dataset(scaled_path).dataset
    sa_results = [
        simulated_annealing(scaled, weights, seed=seed, iterations=20_000, time_limit_s=120)
        for seed in SEEDS
    ]
    ga_results = [
        genetic_algorithm(scaled, weights, seed=seed, generations=60)
        for seed in SEEDS
    ]
    report("150% SA (3 seeds)", scaled, sa_results)
    report("150% GA (3 seeds)", scaled, ga_results)


if __name__ == "__main__":
    main()
