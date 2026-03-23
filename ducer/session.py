"""Session — state management with file persistence."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Literal

from .coder import Coder
from .models import PlanStep
from .voice_manager import VoiceManager

log = logging.getLogger(__name__)

_SESSION_DIR = ".ducer"
_SESSION_FILE = "session.json"


@dataclass
class Session:
    """Tracks the state of a running Ducer session.

    State is persisted to ``{project_root}/.ducer/session.json``
    so it survives MCP server restarts and Claude Code session changes.
    """

    project_root: Path
    project_name: str
    granularity: int
    coder: Coder
    voice: VoiceManager
    plan_steps: list[PlanStep] = field(default_factory=list)
    completed_steps: list[int] = field(default_factory=list)
    state: Literal["idle", "active", "handoff", "complete"] = "idle"

    # ------------------------------------------------------------------
    # Plan management
    # ------------------------------------------------------------------

    def set_plan(self, steps: list[PlanStep]) -> None:
        self.plan_steps = steps
        self.completed_steps = []
        self.state = "active"
        self._save()
        log.info("Plan set: %d steps", len(steps))

    def revise_plan(self, from_step: int, steps: list[PlanStep]) -> None:
        self.plan_steps = [s for s in self.plan_steps if s.id < from_step] + steps
        self.completed_steps = [sid for sid in self.completed_steps if sid < from_step]
        self._save()
        log.info("Plan revised from step %d: %d steps total", from_step, len(self.plan_steps))

    def get_next_step(self) -> PlanStep | None:
        for step in self.plan_steps:
            if step.id not in self.completed_steps:
                return step
        return None

    # ------------------------------------------------------------------
    # Step lifecycle
    # ------------------------------------------------------------------

    def mark_step_completed(self, step_id: int) -> None:
        if step_id not in self.completed_steps:
            self.completed_steps.append(step_id)
        self.state = "active"
        self._save()
        log.info("Step %d completed", step_id)

    def mark_handoff(self, step_id: int) -> None:
        if step_id not in self.completed_steps:
            self.completed_steps.append(step_id)
        self.state = "handoff"
        self._save()
        log.info("Handoff at step %d", step_id)

    def mark_complete(self) -> None:
        self.state = "complete"
        self._save()
        log.info("Session complete")

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

    def _session_path(self) -> Path:
        return self.project_root / _SESSION_DIR / _SESSION_FILE

    def _save(self) -> None:
        path = self._session_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "project_name": self.project_name,
            "granularity": self.granularity,
            "plan_steps": [asdict(s) for s in self.plan_steps],
            "completed_steps": self.completed_steps,
            "state": self.state,
        }
        path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        log.debug("Session saved to %s", path)

    @classmethod
    def load(
        cls,
        project_root: Path,
        coder: Coder,
        voice: VoiceManager,
    ) -> Session | None:
        """Load a persisted session if one exists."""
        path = project_root / _SESSION_DIR / _SESSION_FILE
        if not path.exists():
            return None

        raw = json.loads(path.read_text(encoding="utf-8"))
        plan_steps = [PlanStep(**s) for s in raw.get("plan_steps", [])]

        session = cls(
            project_root=project_root,
            project_name=raw["project_name"],
            granularity=raw.get("granularity", 3),
            coder=coder,
            voice=voice,
            plan_steps=plan_steps,
            completed_steps=raw.get("completed_steps", []),
            state=raw.get("state", "idle"),
        )
        log.info("Session restored from %s (state=%s)", path, session.state)
        return session

    # ------------------------------------------------------------------
    # Resource output
    # ------------------------------------------------------------------

    def to_plan_dict(self) -> dict:
        """Return plan + progress for the ``ducer://plan/current`` resource."""
        next_step = self.get_next_step()
        return {
            "project_name": self.project_name,
            "granularity": self.granularity,
            "state": self.state,
            "completed_steps": self.completed_steps,
            "next_step": asdict(next_step) if next_step else None,
            "all_steps": [asdict(s) for s in self.plan_steps],
        }
