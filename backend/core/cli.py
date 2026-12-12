"""Command line entry point: ``python -m backend.core.cli``."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .ga import genetic_algorithm
from .greedy import greedy_schedule
from .loader import load_dataset
from .sa import simulated_annealing
from .weights import Weights


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="backend.core.cli", description=__doc__)
    parser.add_argument("--dataset", required=True, help="path to a dataset JSON file")
    parser.add_argument("--solver", required=True, choices=["greedy", "sa", "ga"])
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--iterations", type=int, default=None, help="SA iterations")
    parser.add_argument("--generations", type=int, default=None, help="GA generations")
    parser.add_argument("--time-limit", type=float, default=None, help="seconds")
    parser.add_argument("--out", default=None, help="write placements/hard/soft JSON here")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    loaded = load_dataset(args.dataset)
    if loaded.dataset is None:
        for error in loaded.report.errors:
            print(f"error: {error}", file=sys.stderr)
        return 1

    dataset = loaded.dataset
    weights = Weights.default()

    if args.solver == "greedy":
        result = greedy_schedule(dataset, weights, seed=args.seed)
    elif args.solver == "sa":
        result = simulated_annealing(
            dataset,
            weights,
            seed=args.seed,
            iterations=args.iterations if args.iterations is not None else 100_000,
            time_limit_s=args.time_limit,
        )
    else:
        result = genetic_algorithm(
            dataset,
            weights,
            seed=args.seed,
            generations=args.generations if args.generations is not None else 150,
            time_limit_s=args.time_limit,
        )

    feasible = result.hard == 0 and len(result.placements) == len(dataset.sessions())
    print(
        f"solver={result.solver} hard={result.hard} soft={result.soft:.1f} "
        f"total={result.total:.1f} runtime={result.runtime_s:.2f}s "
        f"feasible={'yes' if feasible else 'no'}"
    )

    if args.out:
        payload = {
            "placements": {sid: p.to_dict() for sid, p in result.placements.items()},
            "hard": result.hard,
            "soft": result.soft,
        }
        Path(args.out).write_text(json.dumps(payload, indent=2), encoding="utf-8")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
