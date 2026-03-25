"""Data models for Ducer."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal


@dataclass
class PlanStep:
    """A step in the implementation plan (structure only, no code)."""

    id: int
    title: str
    description: str
    rationale: str
    owner: Literal["ai", "handoff"]
    files: list[str] = field(default_factory=list)
    completion_criteria: str = ""
    message: str = ""
    buildable: bool = True
    purpose: str = ""  # scaffold, core, verify, extend
