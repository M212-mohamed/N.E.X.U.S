"""Thread che ascolta il microfono e sveglia l'agente alla wake word."""

from __future__ import annotations

import asyncio
import threading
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
            "error": "",
        }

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
        problem = audio.check()
        if problem:
            self._update(state="error", error=problem)
            return

        try:
            from .stt import Transcriber, default_prompt

            self._transcriber = Transcriber(
                self.config.stt_model,
                self.config.stt_language,
                self.config.stt_prompt or default_prompt(self.config.wake_word),
            )
        except Exception as exc:
            self._update(state="error", error=f"modello vocale non caricato: {exc}")
            return

        self._update(state="listening")
        try:
            with audio.Microphone() as microphone:
                self._loop(microphone)
        except Exception as exc:
            self._update(state="error", error=str(exc))
        else:
            self._update(state="stopped")

    def _loop(self, microphone) -> None:
        frame_seconds = audio.FRAME / audio.SAMPLE_RATE
        buffer: list = []
        speaking = False
        quiet = 0.0

        for frame in microphone.frames():
            if self._stop_event.is_set():
                return
            if audio.energy(frame) >= self.config.energy_threshold:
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
            result = asyncio.run(pipeline.handle(self.agent, text, self.config.wake_word))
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
