"""Common result container returned by every solver."""

from __future__ import annotations

from dataclasses import dataclass, field

from .state import Placement


@dataclass
class ScheduleResult:
    solver: str
    placements: dict[str, Placement]
    hard: int
    soft: float
    total: float
    history: list[dict] = field(default_factory=list)
    explanations: dict[str, list[str]] = field(default_factory=dict)
    runtime_s: float = 0.0
    seed: int = 0
    params: dict = field(default_factory=dict)
    extra: dict = field(default_factory=dict)

    # Convenience for the API / CLI layers.
    def to_dict(self) -> dict:
        return {
            "solver": self.solver,
            "placements": {sid: p.to_dict() for sid, p in self.placements.items()},
            "hard": self.hard,
            "soft": self.soft,
            "total": self.total,
            "history": self.history,
            "explanations": self.explanations,
            "runtime_s": self.runtime_s,
            "seed": self.seed,
            "params": self.params,
            "extra": self.extra,
        }
