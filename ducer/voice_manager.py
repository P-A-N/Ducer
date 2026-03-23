"""VoiceManager — TTS narration via macOS `say` command."""

from __future__ import annotations

import asyncio
import logging
import shutil

log = logging.getLogger(__name__)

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
