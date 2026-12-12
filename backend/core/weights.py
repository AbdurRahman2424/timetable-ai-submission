"""Penalty weights for the timetable optimisation.

The hard-constraint multiplier keeps any feasible schedule strictly better than
an infeasible one: one hard violation costs more than the worst plausible soft
penalty.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, fields

HARD_WEIGHT = 1000


@dataclass(frozen=True)
class Weights:
    """Relative importance of each soft constraint."""

    section_gap: int = 3
    teacher_consecutive: int = 4
    section_consecutive: int = 4
    teacher_preference: int = 5
    course_day_spread: int = 2
    room_compactness: int = 2
    teacher_daily_balance: int = 3
    last_slot_theory: int = 1
    teacher_overload: int = 10
    friday: int = 1
    theory_before_lab: int = 2
    one_class_day: int = 2
    lab_specialization: int = 2

    @classmethod
    def default(cls) -> "Weights":
        return cls()

    @classmethod
    def from_dict(cls, d: dict) -> "Weights":
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in dict(d).items() if k in known})

    def to_dict(self) -> dict:
        return asdict(self)
