"""Pydantic request/response schemas for the timetable API."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class RunRequest(BaseModel):
    dataset_name: str
    solver: Literal["ga", "sa"] = "sa"
    seed: int = 0
    params: dict = Field(default_factory=dict)
    weights: dict | None = None


class CompareRequest(BaseModel):
    run_ids: list[str] = Field(min_length=2, max_length=10)


class RescheduleRequest(BaseModel):
    unavailable: dict[str, list[str]] = Field(default_factory=dict)
    closed_rooms: dict[str, list[str]] = Field(default_factory=dict)
    time_limit_s: float = 30.0
    seed: int = 0


class EditRequest(BaseModel):
    session_id: str
    slot_id: str
    room_id: str
    teacher_id: str


class RoomIn(BaseModel):
    id: str
    name: str
    type: str = "classroom"
    floor: str = ""
    capacity: int = 50
    building: str = "Main"
    capabilities: list[str] = Field(default_factory=list)
    equipment: list[str] = Field(default_factory=list)


class RoomUpdate(BaseModel):
    name: str | None = None
    type: str | None = None
    floor: str | None = None
    capacity: int | None = None
    building: str | None = None
    capabilities: list[str] | None = None
    equipment: list[str] | None = None


class ConfigUpdate(BaseModel):
    max_daily_section_hours: int | None = None
    lab_policy: dict | None = None
