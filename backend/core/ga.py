"""Genetic algorithm with direct encoding, tournament selection, uniform/block
crossover, relocate/swap/room/teacher mutations, hard-conflict repair and
elitism.

The crossover and mutation operators are feasibility-aware: they only commit a
change when the affected session has no hard violation against the current
occupancy.  ``_repair_genome`` remains as the safety net (and is used when a
perturbed genome is still infeasible).
"""

from __future__ import annotations

import random
import time

from .greedy import greedy_placements
from .model import Dataset
from .results import ScheduleResult
from .sa import _build_pools
from .state import Occupancy, Placement, ScheduleState
from .weights import Weights

Genome = dict[str, Placement]


def _evaluate(dataset: Dataset, weights: Weights, genome: Genome):
    state = ScheduleState(dataset, weights)
    state.placements = dict(genome)
    return state.penalty()


def _state(dataset: Dataset, weights: Weights, genome: Genome) -> ScheduleState:
    state = ScheduleState(dataset, weights)
    state.placements = dict(genome)
    return state


def _tournament(scored, rng: random.Random, size: int) -> Genome:
    contenders = rng.sample(scored, min(size, len(scored)))
    return min(contenders, key=lambda item: item[0])[3]


def _crossover(
    a: Genome, b: Genome, dataset: Dataset, rng: random.Random
) -> Genome:
    """Uniform or day-block crossover that only accepts clash-free swaps."""
    child = dict(a)
    session_ids = list(child)
    rng.shuffle(session_ids)
    occupancy = Occupancy.from_placements(dataset, child)
    block = rng.random() < 0.5
    day = rng.choice(dataset.day_order) if block else None
    for session_id in session_ids:
        if rng.random() < 0.5:
            continue
        candidate = b[session_id]
        if candidate == child[session_id]:
            continue
        if block and dataset.slot_by_id[candidate.slot_id].day != day:
            continue
        session = dataset.session_by_id[session_id]
        occupancy.remove(session, child[session_id])
        if not occupancy.violations(session, candidate):
            child[session_id] = candidate
        occupancy.add(session, child[session_id])
    return child


def _candidate_move(session, pools, rng: random.Random) -> Placement:
    return Placement(
        rng.choice(pools.slots[session.length]),
        rng.choice(pools.rooms[session.id]),
        rng.choice(pools.teachers[session.id]),
    )


def _mutate(
    genome: Genome,
    dataset: Dataset,
    pools,
    rng: random.Random,
    mutation_rate: float,
) -> None:
    """Feasibility-preserving relocate/swap/room/teacher mutations."""
    occupancy = Occupancy.from_placements(dataset, genome)
    session_ids = list(genome)
    for session_id in session_ids:
        if rng.random() >= mutation_rate:
            continue
        session = dataset.session_by_id[session_id]
        old = genome[session_id]
        kind = rng.choices(
            ["relocate", "swap", "room", "teacher"], weights=[4, 2, 2, 1], k=1
        )[0]

        if kind == "swap":
            same_length = [
                other
                for other in session_ids
                if other != session_id
                and dataset.session_by_id[other].length == session.length
            ]
            if not same_length:
                continue
            other_id = rng.choice(same_length)
            other_session = dataset.session_by_id[other_id]
            other_old = genome[other_id]
            occupancy.remove(session, old)
            occupancy.remove(other_session, other_old)
            if (
                not occupancy.violations(session, other_old)
                and not occupancy.violations(other_session, old)
            ):
                genome[session_id], genome[other_id] = other_old, old
                occupancy.add(session, other_old)
                occupancy.add(other_session, old)
            else:
                occupancy.add(session, old)
                occupancy.add(other_session, other_old)
            continue

        occupancy.remove(session, old)
        best = old
        for _ in range(6):
            if kind == "room":
                candidate = Placement(
                    old.slot_id, rng.choice(pools.rooms[session.id]), old.teacher_id
                )
            elif kind == "teacher":
                candidate = Placement(
                    old.slot_id, old.room_id, rng.choice(pools.teachers[session.id])
                )
            else:
                candidate = _candidate_move(session, pools, rng)
            if not occupancy.violations(session, candidate):
                best = candidate
                break
        genome[session_id] = best
        occupancy.add(session, best)


def _repair_genome(
    genome: Genome,
    dataset: Dataset,
    weights: Weights,
    pools,
    rng: random.Random,
    max_sessions: int = 10,
) -> Genome:
    """Greedily re-place sessions involved in hard conflicts.

    Occupancy is maintained incrementally; the conflict list is computed once
    per call so this stays cheap enough to run on GA children when needed.
    """
    genome = dict(genome)
    state = _state(dataset, weights, genome)
    conflicts = state.hard_conflicts()
    if not conflicts:
        return genome

    occupancy = Occupancy.from_placements(dataset, genome)
    targets = sorted(conflicts, key=lambda sid: conflicts[sid], reverse=True)[:max_sessions]
    for session_id in targets:
        session = dataset.session_by_id[session_id]
        old = genome[session_id]
        occupancy.remove(session, old)
        slots = list(pools.slots[session.length])
        rng.shuffle(slots)
        rooms = list(pools.rooms[session_id])
        rng.shuffle(rooms)
        teacher_options = [old.teacher_id]
        for teacher_id in pools.teachers[session_id]:
            if teacher_id not in teacher_options:
                teacher_options.append(teacher_id)
            if len(teacher_options) >= 2:
                break

        best = None
        best_violated = None
        feasible_found = 0
        for slot_id in slots[:10]:
            for room_id in rooms[:4]:
                for teacher_id in teacher_options:
                    candidate = Placement(slot_id, room_id, teacher_id)
                    violations = occupancy.violations(session, candidate)
                    total = sum(violations.values())
                    slot = dataset.slot_by_id[slot_id]
                    preference = dataset.teacher_by_id[teacher_id].preferences.get(slot_id, 0)
                    score = (
                        -preference
                        + (2 if slot.day == "Fri" else 0)
                        + (1 if slot.period in ("P6", "E2") else 0)
                        + rng.random() * 0.5
                    )
                    if total == 0:
                        feasible_found += 1
                        if best is None or score < best[0]:
                            best = (score, candidate)
                    elif best_violated is None or (total, score) < best_violated[:2]:
                        best_violated = (total, score, candidate)
            if feasible_found >= 4:
                break
        if best is not None:
            genome[session_id] = best[1]
        elif best_violated is not None:
            genome[session_id] = best_violated[2]
        else:
            genome[session_id] = old
        occupancy.add(session, genome[session_id])
    return genome


def genetic_algorithm(
    dataset: Dataset,
    weights: Weights,
    seed: int = 0,
    population_size: int = 40,
    generations: int = 150,
    crossover_rate: float = 0.9,
    mutation_rate: float = 0.15,
    elite_size: int = 2,
    tournament_size: int = 3,
    time_limit_s: float | None = None,
    progress_cb=None,
) -> ScheduleResult:
    started = time.monotonic()
    deadline = started + time_limit_s if time_limit_s is not None else None
    rng = random.Random(seed)
    pools = _build_pools(dataset)

    # --- initial population ------------------------------------------
    population: list[Genome] = []
    base, _, _ = greedy_placements(dataset, weights, seed=rng.randrange(1 << 30))
    population.append(base)
    session_ids = list(base)
    seen = {tuple(sorted(base.items()))}
    attempts = 0
    while len(population) < population_size and attempts < population_size * 10:
        attempts += 1
        genome = dict(base)
        _mutate(genome, dataset, pools, rng, mutation_rate=0.3)
        key = tuple(sorted(genome.items()))
        if key in seen:
            continue
        seen.add(key)
        population.append(genome)
    while len(population) < population_size:
        population.append(dict(base))

    best_hard: int | None = None
    best_soft = float("inf")
    best_total = float("inf")
    best_genome: Genome | None = None
    history: list[dict] = []
    completed = 0

    for generation in range(generations):
        if deadline is not None and time.monotonic() >= deadline:
            break
        scored = []
        for genome in population:
            evaluation = _evaluate(dataset, weights, genome)
            scored.append((evaluation.total, evaluation.hard, evaluation.soft, genome))
            if evaluation.hard == 0:
                if best_hard != 0 or evaluation.soft < best_soft:
                    best_hard, best_soft, best_total = 0, evaluation.soft, evaluation.total
                    best_genome = dict(genome)
            elif (best_hard is None or best_hard > 0) and evaluation.total < best_total:
                best_hard, best_soft, best_total = (
                    evaluation.hard,
                    evaluation.soft,
                    evaluation.total,
                )
                best_genome = dict(genome)
        scored.sort(key=lambda item: item[0])
        completed = generation + 1
        history.append(
            {
                "iteration": generation + 1,
                "hard": best_hard if best_hard is not None else scored[0][1],
                "best_soft": best_soft if best_hard is not None else scored[0][2],
                "current_total": best_total if best_genome is not None else scored[0][0],
            }
        )
        if progress_cb is not None:
            progress_cb(
                {
                    "generation": generation + 1,
                    "best_hard": best_hard,
                    "best_soft": best_soft,
                    "best_total": best_total,
                    "population_best": scored[0][0],
                    "elapsed_s": time.monotonic() - started,
                }
            )

        next_population = [dict(genome) for _, _, _, genome in scored[: max(1, elite_size)]]
        while len(next_population) < population_size:
            parent_a = _tournament(scored, rng, tournament_size)
            parent_b = _tournament(scored, rng, tournament_size)
            if rng.random() < crossover_rate:
                child = _crossover(parent_a, parent_b, dataset, rng)
            else:
                child = dict(parent_a)
            _mutate(child, dataset, pools, rng, mutation_rate)
            if _evaluate(dataset, weights, child).hard > 0:
                child = _repair_genome(child, dataset, weights, pools, rng)
            next_population.append(child)
        population = next_population

    if best_genome is None:
        best_genome = dict(population[0])
        evaluation = _evaluate(dataset, weights, best_genome)
        best_hard, best_soft, best_total = evaluation.hard, evaluation.soft, evaluation.total

    return ScheduleResult(
        solver="ga",
        placements=best_genome,
        hard=best_hard if best_hard is not None else 0,
        soft=best_soft,
        total=best_total,
        history=history,
        explanations={},
        runtime_s=time.monotonic() - started,
        seed=seed,
        params={
            "population_size": population_size,
            "generations": generations,
            "crossover_rate": crossover_rate,
            "mutation_rate": mutation_rate,
            "elite_size": elite_size,
            "tournament_size": tournament_size,
            "time_limit_s": time_limit_s,
        },
        extra={"generations_run": completed},
    )
