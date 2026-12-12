#!/usr/bin/env python3
"""Plot experiment output produced by backend.experiments.runner.

Examples:
    .venv/bin/python -m backend.experiments.plots \
        --history results/experiments/experiments-XXXX.history.jsonl \
        --csv results/experiments/experiments-XXXX.csv \
        --out-dir results/plots
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def load_history(path: Path) -> dict[str, list[dict]]:
    grouped: dict[str, list[dict]] = defaultdict(list)
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        grouped[record["solver"]].append(record)
    return grouped


def plot_convergence(history_path: Path, out_png: Path) -> None:
    grouped = load_history(history_path)
    solvers = list(grouped.items())
    fig, axes = plt.subplots(1, len(solvers), sharey=True, figsize=(9 * len(solvers), 5), squeeze=False)
    for ax, (solver, records) in zip(axes[0], solvers):
        curves = []
        shortest = None
        for record in records:
            history = record.get("history") or []
            if len(history) < 2:
                continue
            xs = np.array([h["iteration"] for h in history], dtype=float)
            ys = np.array([h["best_soft"] for h in history], dtype=float)
            curves.append((xs, ys))
            shortest = ys[-1] if shortest is None else shortest
        if not curves:
            continue
        max_iter = min(curve[0][-1] for curve in curves)
        grid = np.linspace(0, max_iter, 200)
        interpolated = np.array([np.interp(grid, xs, ys) for xs, ys in curves])
        mean = interpolated.mean(axis=0)
        std = interpolated.std(axis=0)
        ax.plot(grid, mean, label=f"{solver} (n={len(curves)})")
        ax.fill_between(grid, mean - std, mean + std, alpha=0.18)
        ax.set_title(solver)
        ax.set_xlabel("iteration / generation")
        ax.grid(alpha=0.25)
        ax.legend()
    axes[0][0].set_ylabel("best soft penalty")
    fig.suptitle("Convergence (mean ± std across seeds)")
    fig.tight_layout()
    out_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_png, dpi=140)
    plt.close(fig)


def plot_metric(csv_path: Path, metric: str, out_png: Path) -> None:
    rows = list(csv.DictReader(csv_path.open(encoding="utf-8")))
    by_solver: dict[str, list[float]] = defaultdict(list)
    for row in rows:
        by_solver[row["solver"]].append(float(row[metric]))

    fig, ax = plt.subplots(figsize=(7, 4.5))
    labels = sorted(by_solver)
    data = [by_solver[label] for label in labels]
    ax.boxplot(data, tick_labels=labels)
    for i, values in enumerate(data, start=1):
        ax.scatter([i] * len(values), values, alpha=0.55, zorder=3)
    ax.set_ylabel(metric)
    ax.set_title(f"{metric} by solver")
    ax.grid(alpha=0.25, axis="y")
    fig.tight_layout()
    out_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_png, dpi=140)
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--history", type=Path, required=True)
    parser.add_argument("--csv", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, default=PROJECT_ROOT / "results" / "plots")
    args = parser.parse_args()

    stem = args.csv.stem
    plot_convergence(args.history, args.out_dir / f"{stem}-convergence.png")
    plot_metric(args.csv, "soft", args.out_dir / f"{stem}-soft.png")
    plot_metric(args.csv, "runtime_s", args.out_dir / f"{stem}-runtime.png")
    print(f"Wrote plots to {args.out_dir}")


if __name__ == "__main__":
    main()
