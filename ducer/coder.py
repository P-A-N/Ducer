"""Coder — writes code to files with block-by-block narration."""

from __future__ import annotations

import asyncio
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
    ide_open_cmd:
        Command prefix to open files in the IDE (e.g. ``["open", "-a", "Xcode"]``).
        If set, each file is opened before writing begins.
    """

    def __init__(
        self,
        project_root: Path,
        voice: VoiceManager,
        ide_open_cmd: list[str] | None = None,
    ) -> None:
        self.root = project_root.resolve()
        self.voice = voice
        self.ide_open_cmd = ide_open_cmd

    def ensure_files_exist(self, blocks: list[dict]) -> None:
        """Create empty files on disk so the IDE can detect them early.

        Called before narration starts, giving the IDE time to recognise
        newly created files via FSEvents before ``xed`` is invoked.
        """
        seen: set[str] = set()
        for block in blocks:
            filepath = block["file"]
            if filepath in seen:
                continue
            seen.add(filepath)
            abs_path = self.root / filepath
            abs_path.parent.mkdir(parents=True, exist_ok=True)
            if not abs_path.exists():
                abs_path.write_text("", encoding="utf-8")
                log.debug("[FILE] Pre-created empty: %s", abs_path)
            else:
                log.debug("[FILE] Already exists: %s (%d bytes)", abs_path, abs_path.stat().st_size)

    async def write_blocks(
        self,
        blocks: list[dict],
        *,
        silent: bool = False,
    ) -> list[str]:
        """Write code blocks to files with interleaved narration.

        Each block is a dict with keys:
        - ``file``: relative file path
        - ``code``: source code for this block
        - ``narration`` (optional): text to speak after writing
        - ``comment`` (optional): code comment inserted before the block

        Blocks targeting the same file are appended sequentially.
        The narration/code pairing is structural — no blank-line splitting.

        Parameters
        ----------
        blocks:
            List of block dicts.
        silent:
            If True, skip TTS narration and IDE open. Files are still written.

        Returns
        -------
        List of file paths written.
        """
        written_files: list[str] = []
        current_file: str | None = None
        abs_path: Path | None = None

        for i, block in enumerate(blocks):
            filepath = block["file"]
            code = block.get("code", "")
            narration_line = block.get("narration")
            comment_line = block.get("comment")

            if not code:
                # ナレーションのみのブロック（まとめ等）
                if not silent and narration_line:
                    log.debug("[NARR] >>> narration-only block %d: %s", i + 1, narration_line[:60])
                    await self.voice.speak(narration_line)
                    log.debug("[NARR] <<< narration-only block %d done", i + 1)
                continue

            # 新しいファイルの場合、初期化する
            if filepath != current_file:
                current_file = filepath
                abs_path = self.root / filepath
                abs_path.parent.mkdir(parents=True, exist_ok=True)

                if not silent:
                    log.debug("[NARR] >>> creating %s", filepath)
                    await self.voice.speak(f"{filepath} を作成します。")
                    log.debug("[NARR] <<< creating done")
                    log.debug("[IDE] >>> xed start: %s", abs_path)
                    await self._open_in_ide(abs_path)
                    log.debug("[IDE] <<< xed done: %s", abs_path.name)

                # ファイル内容をクリアしてブロック書き込みに備える
                abs_path.write_text("", encoding="utf-8")

                if filepath not in written_files:
                    written_files.append(filepath)

            comment_prefix = _comment_prefix_for(filepath)
            block_start_line = abs_path.read_text(encoding="utf-8").count("\n") + 1

            log.debug("[CODE] >>> Writing block %d/%d to %s (%d chars)",
                      i + 1, len(blocks), filepath, len(code))
            with abs_path.open("a", encoding="utf-8") as f:
                if comment_line:
                    f.write(_format_comment(comment_line, comment_prefix))
                f.write(code)
            log.debug("[CODE] <<< Block %d written (file size now: %d)",
                      i + 1, abs_path.stat().st_size)

            if not silent:
                await self._open_in_ide(abs_path, line=block_start_line)
                if narration_line:
                    log.debug("[NARR] >>> block %d: %s", i + 1, narration_line[:60])
                    await self.voice.speak(narration_line)
                    log.debug("[NARR] <<< block %d done", i + 1)

        for filepath in written_files:
            total_size = (self.root / filepath).stat().st_size
            log.info("Wrote %s (%d bytes)", filepath, total_size)

        return written_files

    async def edit_blocks(
        self,
        blocks: list[dict],
        *,
        silent: bool = False,
    ) -> list[str]:
        """Apply edits to existing files with interleaved narration.

        Each block is a dict with keys:
        - ``file``: relative file path
        - ``old``: exact string to find
        - ``new``: replacement string
        - ``narration`` (optional): text to speak after applying edit
        - ``comment`` (optional): code comment inserted above the new code

        Parameters
        ----------
        blocks:
            List of edit block dicts.
        silent:
            If True, skip TTS narration and IDE open.

        Returns
        -------
        List of file paths edited.
        """
        edited_files: list[str] = []

        for i, block in enumerate(blocks):
            filepath = block["file"]
            old = block["old"]
            new = block["new"]
            narration_line = block.get("narration")
            comment_line = block.get("comment")
            abs_path = self.root / filepath
            comment_prefix = _comment_prefix_for(filepath)

            if not abs_path.exists():
                log.error("[EDIT] File not found: %s", abs_path)
                continue

            content = abs_path.read_text(encoding="utf-8")
            if old not in content:
                log.error("[EDIT] old string not found in %s", filepath)
                continue

            # Build replacement with optional comment
            replacement = ""
            if comment_line:
                replacement += _format_comment(comment_line, comment_prefix)
            replacement += new

            edit_pos = content.index(old)
            edit_line = content[:edit_pos].count("\n") + 1

            new_content = content.replace(old, replacement, 1)
            abs_path.write_text(new_content, encoding="utf-8")
            log.debug("[EDIT] Applied edit %d/%d to %s", i + 1, len(blocks), filepath)

            if filepath not in edited_files:
                edited_files.append(filepath)

            if not silent:
                await self._open_in_ide(abs_path, line=edit_line)
                if narration_line:
                    log.debug("[NARR] >>> edit %d: %s", i + 1, narration_line[:60])
                    await self.voice.speak(narration_line)
                    log.debug("[NARR] <<< edit %d done", i + 1)

        for filepath in edited_files:
            log.info("Edited %s", filepath)

        return edited_files

    async def write_skeleton(self, file_path: str, skeleton: str) -> None:
        """Write a skeleton file for user-owned code."""
        abs_path = self.root / file_path
        abs_path.parent.mkdir(parents=True, exist_ok=True)
        await self._open_in_ide(abs_path)
        abs_path.write_text(skeleton, encoding="utf-8")
        log.info("Wrote skeleton %s", file_path)

    async def _open_in_ide(self, abs_path: Path, *, line: int | None = None) -> None:
        """Open a file in the IDE if ide_open_cmd is configured."""
        import os
        import time

        if not self.ide_open_cmd:
            log.debug("No IDE open command configured — skipping")
            return
        log.debug("IDE open: cmd=%s, path=%s, line=%s, file_exists=%s, PATH=%s",
                   self.ide_open_cmd, abs_path, line, abs_path.exists(), os.environ.get("PATH", "N/A"))
        t0 = time.monotonic()
        try:
            args = list(self.ide_open_cmd)
            if line is not None:
                args.extend(["-l", str(line)])
            args.append(str(abs_path))
            proc = await asyncio.create_subprocess_exec(
                *args,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await proc.communicate()
            elapsed_ms = (time.monotonic() - t0) * 1000
            stdout_str = stdout.decode().strip() if stdout else ""
            stderr_str = stderr.decode().strip() if stderr else ""
            if proc.returncode != 0:
                log.error("IDE open failed (rc=%d, %.0fms): %s — stderr=%s, stdout=%s",
                          proc.returncode, elapsed_ms, abs_path.name, stderr_str, stdout_str)
            else:
                log.info("Opened %s in IDE (rc=0, %.0fms, stdout=%r, stderr=%r)",
                         abs_path.name, elapsed_ms, stdout_str, stderr_str)
        except Exception:
            log.exception("Failed to open %s in IDE", abs_path.name)


def _format_comment(comment: str, prefix: str, max_width: int = 80) -> str:
    """Format a comment string with line wrapping and appropriate style.

    - Single-line comments use line-comment prefix (e.g. ``// ...``).
    - Multi-line comments use block style (e.g. ``/* ... */``) for C-family languages.
    - Long lines are wrapped at *max_width* characters.
    """
    import textwrap

    lines = comment.split("\n")
    use_block = len(lines) > 1 and prefix == "//"

    if use_block:
        # Block comment style: /* ... */
        wrapped: list[str] = []
        for line in lines:
            if line.strip():
                wrapped.extend(textwrap.wrap(line, width=max_width - 4))  # " * " = 4 chars
            else:
                wrapped.append("")
        result = "/*\n"
        for wl in wrapped:
            result += f" * {wl}\n" if wl.strip() else " *\n"
        result += " */\n"
        return result
    else:
        # Single-line comment style: // ...
        wrapped_lines: list[str] = []
        for line in lines:
            if line.strip():
                for wl in textwrap.wrap(line, width=max_width - len(prefix) - 1):
                    wrapped_lines.append(f"{prefix} {wl}")
            else:
                wrapped_lines.append(prefix)
        return "\n".join(wrapped_lines) + "\n"


def _comment_prefix_for(filepath: str) -> str:
    """Return the line-comment prefix for the given file extension."""
    ext = Path(filepath).suffix.lower()
    if ext in (".py", ".rb", ".sh", ".yaml", ".yml", ".toml"):
        return "#"
    if ext in (".html", ".xml"):
        return "<!--"
    # Default: C-style line comment (Swift, Metal, JS, TS, C, C++, Java, Go, etc.)
    return "//"


