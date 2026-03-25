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
    written_files: dict[int, list[str]] = field(default_factory=dict)
    state: Literal["idle", "active", "handoff", "complete"] = "idle"
    spec: dict | None = None
    spec_path: str | None = None

    # ------------------------------------------------------------------
    # Plan management
    # ------------------------------------------------------------------

    def set_plan(self, steps: list[PlanStep]) -> None:
        self.plan_steps = steps
        self.completed_steps = []
        self.written_files = {}
        self.state = "active"
        self._save()
        log.info("Plan set: %d steps", len(steps))

    def revise_plan(self, from_step: int, steps: list[PlanStep]) -> None:
        self.plan_steps = [s for s in self.plan_steps if s.id < from_step] + steps
        self.completed_steps = [sid for sid in self.completed_steps if sid < from_step]
        self._save()
        log.info("Plan revised from step %d: %d steps total", from_step, len(self.plan_steps))

    def insert_step_after_completed(self, step: PlanStep) -> None:
        """Insert a step right after the last completed step."""
        if not self.completed_steps:
            # Nothing completed yet — insert at the beginning
            self.plan_steps.insert(0, step)
        else:
            last_completed = self.completed_steps[-1]
            idx = next(
                (i for i, s in enumerate(self.plan_steps) if s.id == last_completed),
                len(self.plan_steps) - 1,
            )
            self.plan_steps.insert(idx + 1, step)
        self._save()
        log.info("Inserted adhoc step '%s' after last completed step", step.title)

    def get_next_step(self) -> PlanStep | None:
        for step in self.plan_steps:
            if step.id not in self.completed_steps:
                return step
        return None

    def get_step_content(self, step_id: int) -> dict | None:
        """Get spec content (code/narration/gotchas) for a step.

        Returns None if no spec is loaded or step is not found.
        """
        if self.spec is None:
            return None
        from .spec_loader import get_step_content
        return get_step_content(self.spec, step_id)

    def get_next_step_gotchas(self) -> list[dict]:
        """Get combined gotchas (global + step-level) for the next step."""
        if self.spec is None:
            return []
        from .spec_loader import get_global_gotchas, get_step_content
        gotchas = list(get_global_gotchas(self.spec))
        next_step = self.get_next_step()
        if next_step:
            content = get_step_content(self.spec, next_step.id)
            if content and content.get("gotchas"):
                gotchas.extend(content["gotchas"])
        return gotchas

    # ------------------------------------------------------------------
    # Step lifecycle
    # ------------------------------------------------------------------

    def record_written_files(self, step_id: int, files: list[str]) -> None:
        """Record which files were written during a step."""
        self.written_files[step_id] = files
        self._save()
        log.info("Recorded %d files for step %d", len(files), step_id)

    def goto_step(self, target: int) -> list[str]:
        """Roll back to a target step, deleting files from later steps.

        Parameters
        ----------
        target : int
            0 = full reset (clear everything).
            N > 0 = roll back so that step N is the next to execute
            (steps >= N are undone).

        Returns
        -------
        list[str]
            Relative paths of deleted files.
        """
        deleted: list[str] = []

        if target == 0:
            # Collect from both written_files and plan_steps to ensure
            # nothing is missed (written_files may not track all files).
            all_files: set[str] = set()
            for files in self.written_files.values():
                all_files.update(files)
            for step in self.plan_steps:
                all_files.update(step.files)
            deleted.extend(all_files)
            self.completed_steps = []
            self.written_files = {}
            self.plan_steps = []
            self.state = "idle"
        else:
            # Validate target exists in plan
            valid_ids = {s.id for s in self.plan_steps}
            if target not in valid_ids:
                raise ValueError(f"Step {target} is not in the plan.")
            # Collect files from steps >= target
            step_ids_to_remove = [sid for sid in self.completed_steps if sid >= target]
            for sid in step_ids_to_remove:
                deleted.extend(self.written_files.pop(sid, []))
            self.completed_steps = [sid for sid in self.completed_steps if sid < target]
            self.state = "active"

        # Delete files from disk
        for filepath in deleted:
            abs_path = self.project_root / filepath
            abs_path.unlink(missing_ok=True)
            log.info("Deleted %s", abs_path)

        self._save()
        log.info("goto_step(%d): deleted %d files", target, len(deleted))
        return deleted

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
            "written_files": {str(k): v for k, v in self.written_files.items()},
            "state": self.state,
            "spec_path": self.spec_path,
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

        written_files = {
            int(k): v for k, v in raw.get("written_files", {}).items()
        }

        # Restore spec from spec_path if available
        spec_path = raw.get("spec_path")
        spec = None
        if spec_path:
            try:
                from .spec_loader import load_spec
                spec = load_spec(spec_path)
                log.info("Spec restored from %s", spec_path)
            except Exception as e:
                log.warning("Failed to restore spec from %s: %s", spec_path, e)

        session = cls(
            project_root=project_root,
            project_name=raw["project_name"],
            granularity=raw.get("granularity", 3),
            coder=coder,
            voice=voice,
            plan_steps=plan_steps,
            completed_steps=raw.get("completed_steps", []),
            written_files=written_files,
            state=raw.get("state", "idle"),
            spec=spec,
            spec_path=spec_path,
        )
        log.info("Session restored from %s (state=%s)", path, session.state)
        return session

    # ------------------------------------------------------------------
    # Resource output
    # ------------------------------------------------------------------

    def to_plan_dict(self) -> dict:
        """Return plan + progress for the ``ducer://plan/current`` resource."""
        next_step = self.get_next_step()
        result = {
            "project_name": self.project_name,
            "granularity": self.granularity,
            "state": self.state,
            "completed_steps": self.completed_steps,
            "next_step": asdict(next_step) if next_step else None,
            "all_steps": [asdict(s) for s in self.plan_steps],
        }
        # Include spec-related info if a spec is loaded
        if self.spec is not None:
            result["has_spec"] = True
            result["next_step_gotchas"] = self.get_next_step_gotchas()
            if next_step:
                content = self.get_step_content(next_step.id)
                result["next_step_has_code"] = (
                    content is not None and content.get("blocks") is not None
                )
        return result
