"""VoiceManager — TTS narration via macOS `say` command."""

from __future__ import annotations

import asyncio
import logging
import re
import shutil

log = logging.getLogger(__name__)


def _decompose_identifiers(text: str) -> str:
    """Decompose camelCase/PascalCase/acronym identifiers for TTS.

    Examples:
        MTLClearColor -> M T L Clear Color
        MTKView       -> M T K View
        clearColor    -> clear Color
        GridRenderer  -> Grid Renderer
        NSObject      -> N S Object
    """
    def _split_identifier(m: re.Match) -> str:
        word = m.group(0)
        # Split acronym runs followed by a capitalised word,
        # e.g. "MTKView" -> "MTK" + "View", then spell acronym.
        parts: list[str] = []
        # Words that should be read as-is, not spelled out
        _WHOLE_WORDS = {"ON", "OFF", "OK", "IF", "OR", "NO", "DO", "GO", "UP", "IN", "IT", "IS", "AT", "TO", "SO", "OF"}
        for segment in re.findall(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]+$|[A-Z][a-z]*|[a-z]+", word):
            if segment.isupper() and len(segment) > 1 and segment not in _WHOLE_WORDS:
                # Spell out acronym letter by letter with brief pauses
                parts.append(" [[slnc 20]] ".join(segment))
            else:
                parts.append(segment)
        return " ".join(parts)

    # Match words that look like identifiers: contain at least one
    # uppercase-lowercase transition or consecutive uppercase letters.
    # Use (?<![A-Za-z]) / (?![A-Za-z]) instead of \b for Japanese context.
    result = re.sub(
        r"(?<![A-Za-z])[a-z]*[A-Z][A-Za-z]*(?![A-Za-z])",
        _split_identifier,
        text,
    )
    # Ensure pauses between CJK characters and Latin text
    result = re.sub(r"(?<=[^\s\x00-\x7F])(?=[A-Za-z])", " [[slnc 100]] ", result)
    result = re.sub(r"(?<=[A-Za-z])(?=[^\s\x00-\x7F])", " [[slnc 100]] ", result)
    return result


def _insert_pauses(text: str) -> str:
    """Insert TTS pauses after punctuation and em dashes."""
    # em dash → pause
    text = text.replace("—", " [[slnc 300]] ")
    # Japanese punctuation → character + pause
    text = re.sub(r"([、。])", r"\1 [[slnc 300]] ", text)
    return text

# macOS Japanese voice (Kyoko is bundled by default).
# Falls back to system default if not available.
_DEFAULT_VOICE = "Kyoko"
_SAY_CMD = "say"


class VoiceManager:
    """Speaks narration lines using macOS ``say`` while code is being written.

    Parameters
    ----------
    voice:
        macOS voice name (e.g. ``"Kyoko"``, ``"Otoya"``).
    rate:
        Speech rate in words-per-minute.  Default 200 is a comfortable pace
        for Japanese explanations.
    enabled:
        Set to ``False`` to silence TTS (useful in tests / CI).
    """

    def __init__(
        self,
        voice: str = _DEFAULT_VOICE,
        rate: int = 200,
        enabled: bool = True,
    ) -> None:
        self.voice = voice
        self.rate = rate
        self.enabled = enabled
        self._current_proc: asyncio.subprocess.Process | None = None

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def speak(self, text: str) -> None:
        """Speak *text* aloud, blocking until speech finishes.

        If ``enabled`` is ``False`` the text is only logged.
        """
        if not text.strip():
            return

        text = _decompose_identifiers(text)
        text = _insert_pauses(text)
        log.info("[voice] %s", text)

        if not self.enabled:
            return

        if not shutil.which(_SAY_CMD):
            log.warning("`say` command not found — TTS disabled")
            self.enabled = False
            return

        try:
            self._current_proc = await asyncio.create_subprocess_exec(
                _SAY_CMD,
                "-v",
                self.voice,
                "-r",
                str(self.rate),
                text,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            await self._current_proc.wait()
            # macOS say exits before audio buffer fully flushes
            await asyncio.sleep(0.3)
        except Exception:
            log.exception("TTS failed")
        finally:
            self._current_proc = None

    async def speak_lines(self, lines: list[str]) -> None:
        """Speak a sequence of narration lines one by one."""
        for line in lines:
            await self.speak(line)

    async def interrupt(self) -> None:
        """Stop any in-progress speech immediately."""
        proc = self._current_proc
        if proc is not None and proc.returncode is None:
            proc.terminate()
            try:
                await asyncio.wait_for(proc.wait(), timeout=2.0)
            except asyncio.TimeoutError:
                proc.kill()
            self._current_proc = None
            log.info("[voice] interrupted")
