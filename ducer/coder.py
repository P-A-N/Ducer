"""Coder — writes code to files with block-by-block narration."""

from __future__ import annotations

import logging
from pathlib import Path

from .voice_manager import VoiceManager

log = logging.getLogger(__name__)


class Coder:
    """Writes code to the project directory in block units,
    narrating via VoiceManager between blocks.

    Parameters
    ----------
    project_root:
        Absolute or relative path to the project directory.
    voice:
        ``VoiceManager`` instance for TTS narration.
    """

    def __init__(self, project_root: Path, voice: VoiceManager) -> None:
        self.root = project_root.resolve()
        self.voice = voice

    async def write_files(
        self,
        files: dict[str, str],
        narration: list[str],
    ) -> list[str]:
        """Write code files in block units, interleaved with narration.

        Parameters
        ----------
        files:
            Mapping of relative file path to source code.
        narration:
            Narration lines to speak between code blocks.
            Expected: len(narration) == total blank-line-separated blocks.

        Returns
        -------
        List of file paths written.
        """
        narration_iter = iter(narration)
        written_files: list[str] = []

        for filepath, code in files.items():
            if not code:
                log.warning("No code provided for %s — skipping", filepath)
                continue

            abs_path = self.root / filepath
            abs_path.parent.mkdir(parents=True, exist_ok=True)

            await self.voice.speak(f"{filepath} を作成します。")

            blocks = _split_code_blocks(code)
            written = ""

            for block in blocks:
                narration_line = next(narration_iter, None)
                if narration_line:
                    await self.voice.speak(narration_line)

                written += block
                abs_path.write_text(written, encoding="utf-8")

            log.info("Wrote %s (%d chars)", filepath, len(written))
            written_files.append(filepath)

        return written_files

    async def write_skeleton(self, file_path: str, skeleton: str) -> None:
        """Write a skeleton file for user-owned code."""
        abs_path = self.root / file_path
        abs_path.parent.mkdir(parents=True, exist_ok=True)
        abs_path.write_text(skeleton, encoding="utf-8")
        log.info("Wrote skeleton %s", file_path)


def _split_code_blocks(code: str) -> list[str]:
    """Split source code into logical blocks separated by blank lines.

    Each block includes the trailing newline(s) so concatenation
    reproduces the original code.
    """
    lines = code.split("\n")
    blocks: list[str] = []
    current: list[str] = []

    for line in lines:
        current.append(line)
        if line.strip() == "" and current:
            blocks.append("\n".join(current))
            current = []

    if current:
        blocks.append("\n".join(current))

    return blocks
