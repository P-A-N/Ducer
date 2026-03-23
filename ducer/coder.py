"""Coder — narrates code blocks and optionally writes files."""

from __future__ import annotations

import logging
from pathlib import Path

from .voice_manager import VoiceManager

log = logging.getLogger(__name__)


class Coder:
    """Narrates code block-by-block via VoiceManager.
    File writing can be handled externally (e.g. via Xcode MCP).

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

    async def narrate_files(
        self,
        files: dict[str, str],
        narration: list[str],
    ) -> list[str]:
        """Narrate code files block-by-block.

        Speaks narration interleaved with code blocks but does NOT write files.
        The caller (Claude Code) is responsible for writing via the appropriate
        tool (e.g. Xcode MCP).

        Parameters
        ----------
        files:
            Mapping of relative file path to source code.
        narration:
            Narration lines to speak between code blocks.
            Expected: len(narration) == total blank-line-separated blocks.

        Returns
        -------
        List of file paths narrated.
        """
        narration_iter = iter(narration)
        narrated_files: list[str] = []

        for filepath, code in files.items():
            if not code:
                log.warning("No code provided for %s — skipping", filepath)
                continue

            await self.voice.speak(f"{filepath} を作成します。")

            blocks = _split_code_blocks(code)

            for block in blocks:
                narration_line = next(narration_iter, None)
                if narration_line:
                    await self.voice.speak(narration_line)

            log.info("Narrated %s (%d blocks)", filepath, len(blocks))
            narrated_files.append(filepath)

        return narrated_files

    async def write_and_narrate_files(
        self,
        files: dict[str, str],
        narration: list[str],
    ) -> list[str]:
        """Write code files to disk with interleaved narration.

        Used when no IDE MCP is available. Ducer writes directly to filesystem.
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
