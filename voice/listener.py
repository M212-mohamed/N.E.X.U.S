"""Thread che ascolta il microfono e sveglia l'agente alla wake word."""

from __future__ import annotations

import asyncio
import threading
import time
from datetime import datetime

from server.config import Config
from . import audio, pipeline
from .tts import Speaker


class VoiceListener(threading.Thread):
    def __init__(self, agent, config: Config) -> None:
        super().__init__(daemon=True, name="nexus-voice")
        self.agent = agent
        self.config = config
        self._stop_event = threading.Event()
        self._lock = threading.Lock()
        self._transcriber = None
        self._speaker = Speaker(config.tts_voice, config.tts_speed) if config.tts_enabled else None
        self._status: dict[str, object] = {
            "state": "starting",
            "engine": "faster-whisper",
            "model": config.stt_model,
            "wake_word": config.wake_word,
            "tts": bool(config.tts_enabled),
            "tts_voice": config.tts_voice,
            "tts_error": "",
            "last_heard": "",
            "last_reply": "",
            "last_wake_at": "",
            "device": "",
            "level": 0.0,
            "error": "",
        }
        self._followup_until = 0.0

    # --- stato condiviso con l'API -------------------------------------

    def status(self) -> dict[str, object]:
        with self._lock:
            return dict(self._status)

    def _update(self, **fields: object) -> None:
        with self._lock:
            self._status.update(fields)

    def stop(self) -> None:
        self._stop_event.set()

    # --- ciclo di ascolto ----------------------------------------------

    def run(self) -> None:
        model_loaded = False
        while not self._stop_event.is_set():
            problem = audio.check(self.config.voice_device)
            if problem:
                self._update(state="error", error=problem, device="", level=0.0)
                # Riprova: il microfono può comparire dopo (USB) o dopo il login.
                if self._stop_event.wait(5.0):
                    break
                continue

            if not model_loaded:
                try:
                    from .stt import Transcriber, default_prompt

                    self._transcriber = Transcriber(
                        self.config.stt_model,
                        self.config.stt_language,
                        self.config.stt_prompt or default_prompt(self.config.wake_word),
                    )
                    model_loaded = True
                except Exception as exc:
                    self._update(
                        state="error",
                        error=f"modello vocale non caricato: {exc}",
                        level=0.0,
                    )
                    if self._stop_event.wait(10.0):
                        break
                    continue

            try:
                with audio.Microphone(self.config.voice_device) as microphone:
                    self._update(
                        state="listening",
                        device=microphone.name,
                        error="",
                    )
                    self._loop(microphone)
            except Exception as exc:
                self._update(state="error", error=str(exc), level=0.0)
                if self._stop_event.wait(5.0):
                    break
                continue
            if self._stop_event.is_set():
                break
            # _loop esce solo quando stop è richiesto.
            break
        self._update(state="stopped", level=0.0)

    def _loop(self, microphone) -> None:
        frame_seconds = audio.FRAME / audio.SAMPLE_RATE
        buffer: list = []
        speaking = False
        quiet = 0.0
        last_level_at = 0.0

        for frame in microphone.frames():
            if self._stop_event.is_set():
                return
            level = audio.energy(frame)
            now = time.monotonic()
            if now - last_level_at >= 0.25:
                last_level_at = now
                self._update(level=round(level, 4))
            if level >= self.config.energy_threshold:
                buffer.append(frame)
                speaking = True
                quiet = 0.0
            elif speaking:
                buffer.append(frame)
                quiet += frame_seconds
                if quiet >= self.config.silence_seconds:
                    self._handle(buffer)
                    buffer, speaking, quiet = [], False, 0.0
            if speaking and len(buffer) * frame_seconds >= self.config.max_utterance_seconds:
                self._handle(buffer)
                buffer, speaking, quiet = [], False, 0.0

    def _handle(self, frames: list) -> None:
        recording = audio.stack(frames)
        if recording is None or self._transcriber is None:
            return
        text = self._transcriber.transcribe(recording)
        if not text:
            self._update(state="listening")
            return

        self._update(state="thinking", last_heard=text, error="")
        try:
            from . import wakeword

            now = time.monotonic()
            has_wake, _command = wakeword.find(text, self.config.wake_word)
            if has_wake:
                result = asyncio.run(
                    pipeline.handle(self.agent, text, self.config.wake_word)
                )
                if result["matched"]:
                    # Dopo «Nexus, ...» si continua a parlare per 20 s senza ripeterlo;
                    # se ha sentito solo «Nexus», aspetta il comando per 10 s.
                    self._followup_until = time.monotonic() + (
                        10.0 if not result["command"] else 20.0
                    )
            elif now < self._followup_until:
                result = asyncio.run(pipeline.command(self.agent, text))
                self._followup_until = time.monotonic() + 20.0
            else:
                result = asyncio.run(
                    pipeline.handle(self.agent, text, self.config.wake_word)
                )
        except Exception as exc:
            self._update(state="listening", error=str(exc))
            return

        if not result["matched"]:
            self._update(state="listening")
            return

        self._update(
            state="listening",
            last_reply=result["reply"],
            last_wake_at=datetime.now().isoformat(timespec="seconds"),
        )

        if self._speaker is not None and result["reply"]:
            self._update(state="speaking")
            problem = self._speaker.speak(str(result["reply"]))
            self._update(state="listening", tts_error=problem or "")
