"""VoiceManager — TTS narration via OpenAI TTS API or macOS `say` command."""

from __future__ import annotations

import asyncio
import logging
import os
import re
import shutil
import tempfile
from pathlib import Path

log = logging.getLogger(__name__)


def _load_dotenv() -> None:
    """Load .env file from the project root if OPENAI_API_KEY is not already set."""
    if os.environ.get("OPENAI_API_KEY"):
        return
    env_path = Path(__file__).resolve().parent.parent / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if key and key not in os.environ:
            os.environ[key] = value
            log.info("[env] Loaded %s from .env", key)


_load_dotenv()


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
    # em dash -> pause
    text = text.replace("\u2014", " [[slnc 300]] ")
    # Japanese punctuation -> character + pause
    text = re.sub(r"([\u3001\u3002])", r"\1 [[slnc 300]] ", text)
    return text

# macOS Japanese voice (Kyoko is bundled by default).
# Falls back to system default if not available.
_DEFAULT_VOICE = "Kyoko"
_SAY_CMD = "say"


class VoiceManager:
    """Speaks narration lines using OpenAI TTS API (default) or macOS ``say``.

    Parameters
    ----------
    backend:
        ``"openai"`` (default) or ``"say"``.  When ``"openai"`` is selected
        but ``OPENAI_API_KEY`` is not set, falls back to ``"say"`` automatically.
    voice:
        macOS voice name for ``say`` backend (e.g. ``"Kyoko"``).
    rate:
        Speech rate in words-per-minute for ``say`` backend.
    tts_model:
        OpenAI TTS model (``"tts-1"`` or ``"tts-1-hd"``).
    tts_voice:
        OpenAI voice name (alloy, echo, fable, onyx, nova, shimmer).
    enabled:
        Set to ``False`` to silence TTS (useful in tests / CI).
    """

    def __init__(
        self,
        backend: str = "openai",
        voice: str = _DEFAULT_VOICE,
        rate: int = 200,
        tts_model: str = "tts-1",
        tts_voice: str = "alloy",
        tts_speed: float = 1.0,
        tts_instructions: str = "",
        enabled: bool = True,
    ) -> None:
        self.voice = voice
        self.rate = rate
        self.enabled = enabled
        self._tts_model = tts_model
        self._tts_voice = tts_voice
        self._tts_speed = tts_speed
        self._tts_instructions = tts_instructions
        self._current_proc: asyncio.subprocess.Process | None = None
        self._openai_client = None  # lazy init

        # Resolve backend with API key check
        if backend == "openai" and not os.environ.get("OPENAI_API_KEY"):
            log.warning("OPENAI_API_KEY not set — falling back to macOS say")
            self._backend = "say"
        else:
            self._backend = backend

        log.info("[voice] backend=%s, enabled=%s", self._backend, self.enabled)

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

        if self._backend == "openai":
            await self._speak_openai(text)
        else:
            processed = _decompose_identifiers(text)
            processed = _insert_pauses(processed)
            await self._speak_say(processed)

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

    # ------------------------------------------------------------------
    # say backend
    # ------------------------------------------------------------------

    async def _speak_say(self, text: str) -> None:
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
            log.exception("TTS (say) failed")
        finally:
            self._current_proc = None

    # ------------------------------------------------------------------
    # OpenAI TTS backend
    # ------------------------------------------------------------------

    def _get_openai_client(self):
        if self._openai_client is None:
            from openai import AsyncOpenAI
            self._openai_client = AsyncOpenAI()
        return self._openai_client

    async def _speak_openai(self, text: str) -> None:
        tmp_path = None
        try:
            client = self._get_openai_client()
            log.info("[voice:openai] Requesting TTS: model=%s, voice=%s, speed=%.2f, len=%d\n  INPUT: %s",
                     self._tts_model, self._tts_voice, self._tts_speed, len(text), text)
            kwargs = {
                "model": self._tts_model,
                "voice": self._tts_voice,
                "speed": self._tts_speed,
                "input": text,
            }
            if self._tts_instructions and self._tts_model not in ("tts-1", "tts-1-hd"):
                kwargs["instructions"] = self._tts_instructions
            response = await client.audio.speech.create(**kwargs)

            # Write MP3 to temp file
            fd, tmp_path = tempfile.mkstemp(suffix=".mp3")
            os.close(fd)
            content = await response.aread()
            with open(tmp_path, "wb") as f:
                f.write(content)

            log.info("[voice:openai] MP3 ready (%d bytes)", len(content))

            # Check interrupt before playback
            if self._current_proc is not None:
                return

            self._current_proc = await asyncio.create_subprocess_exec(
                "afplay",
                tmp_path,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            await self._current_proc.wait()
        except Exception as e:
            error_msg = str(e)
            # Extract useful info from OpenAI errors
            error_type = type(e).__name__
            log.warning("[voice:openai] FAILED (%s): %s — falling back to say",
                        error_type, error_msg[:200])
            processed = _decompose_identifiers(text)
            processed = _insert_pauses(processed)
            await self._speak_say(processed)
        finally:
            self._current_proc = None
            if tmp_path and os.path.exists(tmp_path):
                os.unlink(tmp_path)
