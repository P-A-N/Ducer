"""Spec loader — load project definitions from YAML/JSON files."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import yaml

from .models import PlanStep

log = logging.getLogger(__name__)

# Fields that map directly to PlanStep constructor
_PLAN_STEP_FIELDS = {
    "id", "title", "description", "rationale", "owner",
    "files", "completion_criteria", "message", "buildable",
    "purpose",
}


def load_spec(spec_path: str) -> dict:
    """Read and validate a project spec file (YAML or JSON).

    Parameters
    ----------
    spec_path : str
        Path to the spec file (.yaml, .yml, or .json).

    Returns
    -------
    dict
        Parsed spec with validated structure.

    Raises
    ------
    FileNotFoundError
        If the spec file does not exist.
    ValueError
        If the spec is missing required fields or has invalid structure.
    """
    path = Path(spec_path).resolve()
    if not path.exists():
        raise FileNotFoundError(f"Spec file not found: {path}")

    text = path.read_text(encoding="utf-8")
    if path.suffix in (".yaml", ".yml", ".ducer"):
        raw = yaml.safe_load(text)
    else:
        raw = json.loads(text)

    # Validate required top-level fields
    for field in ("spec_version", "project", "session", "steps"):
        if field not in raw:
            raise ValueError(f"Spec missing required field: {field}")

    if raw["spec_version"] != 1:
        raise ValueError(
            f"Unsupported spec_version: {raw['spec_version']} (expected 1)"
        )

    # Validate project fields
    project = raw["project"]
    for field in ("name", "description"):
        if field not in project:
            raise ValueError(f"project missing required field: {field}")

    # Validate steps
    steps = raw["steps"]
    if not isinstance(steps, list) or len(steps) == 0:
        raise ValueError("steps must be a non-empty list")

    for i, step in enumerate(steps):
        if "id" not in step:
            raise ValueError(f"Step at index {i} missing required field: id")
        if "title" not in step:
            raise ValueError(f"Step {step.get('id', i)} missing required field: title")
        if "owner" not in step:
            raise ValueError(f"Step {step.get('id', i)} missing required field: owner")

    # Validate one step = one file
    for step in steps:
        files = step.get("files", [])
        if len(files) > 1:
            log.warning(
                "Step %s: multiple files (%s). One step = one file principle violated.",
                step.get("id", "?"), ", ".join(files),
            )

    log.info("Loaded spec: %s (%d steps)", project["name"], len(steps))
    return raw


def extract_plan_steps(spec: dict) -> list[PlanStep]:
    """Extract PlanStep objects from a spec (structure only, no code/narration).

    Parameters
    ----------
    spec : dict
        Parsed spec from :func:`load_spec`.

    Returns
    -------
    list[PlanStep]
        List of plan steps suitable for ``Session.set_plan``.
    """
    result = []
    for step_dict in spec["steps"]:
        kwargs = {k: v for k, v in step_dict.items() if k in _PLAN_STEP_FIELDS}
        # Ensure defaults for optional fields
        kwargs.setdefault("description", "")
        kwargs.setdefault("rationale", "")
        kwargs.setdefault("files", [])
        kwargs.setdefault("completion_criteria", "")
        kwargs.setdefault("message", "")
        kwargs.setdefault("buildable", True)
        result.append(PlanStep(**kwargs))
    return result


def get_step_content(spec: dict, step_id: int) -> dict | None:
    """Get blocks and gotchas for a specific step.

    Supports both the new ``blocks`` format and the legacy
    ``code``/``narration``/``comments`` format (auto-converted).

    Parameters
    ----------
    spec : dict
        Parsed spec.
    step_id : int
        Step ID to look up.

    Returns
    -------
    dict | None
        Dict with keys: mode, blocks, gotchas.
        None if step_id is not found.
    """
    for step in spec["steps"]:
        if step["id"] == step_id:
            mode = step.get("mode", "create")
            blocks = step.get("blocks")

            if blocks is None:
                # Legacy format: convert code/narration/comments → blocks
                blocks = _convert_legacy_to_blocks(step, mode)

            return {
                "mode": mode,
                "blocks": blocks,
                "gotchas": step.get("gotchas", []),
            }
    return None


def _convert_legacy_to_blocks(step: dict, mode: str) -> list[dict] | None:
    """Convert legacy code/narration/comments format to blocks array.

    Legacy create mode has: code (dict), narration (list), comments (list)
    Legacy edit mode has: edits (list of {file, old, new}), narration, comments
    """
    if mode == "edit":
        edits = step.get("edits")
        if not edits:
            return None
        narration = step.get("narration", [])
        comments = step.get("comments", [])
        blocks = []
        for i, edit in enumerate(edits):
            block: dict = {
                "file": edit["file"],
                "old": edit["old"],
                "new": edit["new"],
            }
            if i < len(narration):
                block["narration"] = narration[i]
            if i < len(comments):
                block["comment"] = comments[i]
            blocks.append(block)
        return blocks
    else:
        code = step.get("code")
        if not code:
            return None
        narration = step.get("narration", [])
        comments = step.get("comments", [])
        blocks = []
        narr_idx = 0
        for filename, source in code.items():
            # Split by blank lines to match legacy behavior
            raw_blocks = _split_code_blocks_legacy(source)
            for raw_block in raw_blocks:
                block: dict = {"file": filename, "code": raw_block}
                if narr_idx < len(narration):
                    block["narration"] = narration[narr_idx]
                if narr_idx < len(comments):
                    block["comment"] = comments[narr_idx]
                narr_idx += 1
                blocks.append(block)
        return blocks


def _split_code_blocks_legacy(code: str) -> list[str]:
    """Split source code into blocks at blank lines (legacy compat)."""
    import re

    parts = re.split(r"(?<=\n)(\n)", code)
    blocks: list[str] = []
    current = ""
    for part in parts:
        current += part
        if part == "\n" and current.strip():
            blocks.append(current)
            current = ""
    if current:
        blocks.append(current)
    return blocks


def get_global_gotchas(spec: dict) -> list[dict]:
    """Get project-level gotchas that apply to all steps.

    Parameters
    ----------
    spec : dict
        Parsed spec.

    Returns
    -------
    list[dict]
        List of gotcha dicts with problem/cause/prevention/scope.
    """
    return spec.get("gotchas", [])


def get_scaffolding(spec: dict) -> dict | None:
    """Get scaffolding configuration (directories, files, instructions).

    Parameters
    ----------
    spec : dict
        Parsed spec.

    Returns
    -------
    dict | None
        Scaffolding config or None if not defined.
    """
    return spec.get("scaffolding")


def get_session_config(spec: dict) -> dict:
    """Get session configuration from a spec.

    Parameters
    ----------
    spec : dict
        Parsed spec.

    Returns
    -------
    dict
        Session config with ide, granularity, voice_name, etc.
    """
    session = spec.get("session", {})
    return {
        "ide": session.get("ide", ""),
        "project_path": session.get("project_path", ""),
        "granularity": session.get("granularity", 3),
        "tts_backend": session.get("tts_backend", "openai"),
        "tts_model": session.get("tts_model", "gpt-4o-mini-tts"),
        "tts_voice": session.get("tts_voice", "alloy"),
        "tts_speed": session.get("tts_speed", 1.0),
        "tts_instructions": session.get("tts_instructions", "Speak in a calm, relaxed tone."),
        "voice_name": session.get("voice_name", "Kyoko"),
        "rate": session.get("rate", 200),
        "voice_enabled": session.get("voice_enabled", True),
    }
