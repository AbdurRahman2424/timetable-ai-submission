"""One-off repair measurements for the report (run from timetable-ai/)."""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.core.greedy import greedy_schedule  # noqa: E402
from backend.core.loader import load_dataset  # noqa: E402
from backend.core.repair import repair_schedule  # noqa: E402
from backend.core.sa import simulated_annealing  # noqa: E402
from backend.core.weights import Weights  # noqa: E402


def main() -> None:
    weights = Weights.default()
    dataset = load_dataset("backend/data/dataset_base.json").dataset
    # A quality base timetable (the repair numbers depend on how packed it is).
    # 20k iterations without a time limit: on the dense 16-section dataset a
    # truncated 100k run (300 s cap) ends at hard=1, which would contaminate
    # every repair measurement; the full 20k anneal reaches hard=0 (seed 0).
    base = simulated_annealing(dataset, weights, seed=0, iterations=20_000)
    print("base hard", base.hard, "soft", round(base.soft, 1), "sessions", len(base.placements))
    total = len(base.placements)

    closed_room = max(
        ((room, count) for room, count in
         Counter(p.room_id for p in base.placements.values()).items()
         if room in {r.id for r in dataset.rooms if r.type in ("lab", "physics_lab")}),
        key=lambda item: item[1],
    )[0]
    monday = [s.id for s in dataset.slots if s.day == "Mon"]
    closed = {closed_room: monday}
    room_repair = repair_schedule(dataset, weights, base.placements,
                                  closed_rooms=closed, seed=0, time_limit_s=60)
    print(f"room closed one day ({closed_room}): kept {room_repair.kept}/{total} "
          f"({100 * room_repair.kept / total:.1f}%) hard {room_repair.result.hard}")

    counts = Counter(p.teacher_id for p in base.placements.values())
    teacher = counts.most_common(1)[0][0]
    print("teacher chosen:", teacher, "sessions", counts[teacher])
    one_day = [s.id for s in dataset.slots if s.day == "Mon"]
    day_repair = repair_schedule(dataset, weights, base.placements,
                                 unavailable={teacher: one_day}, seed=0, time_limit_s=30)
    print(f"teacher off one day: kept {day_repair.kept}/{total} "
          f"({100 * day_repair.kept / total:.1f}%) hard {day_repair.result.hard}")

    main_slots = [s.id for s in dataset.slots if not s.evening]
    week_repair = repair_schedule(dataset, weights, base.placements,
                                  unavailable={teacher: main_slots}, seed=0, time_limit_s=60)
    print(f"teacher off all week: kept {week_repair.kept}/{total} "
          f"({100 * week_repair.kept / total:.1f}%) hard {week_repair.result.hard}")


if __name__ == "__main__":
    main()
