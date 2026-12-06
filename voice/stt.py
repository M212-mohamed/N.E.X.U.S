"""Speech to text locale con faster-whisper (nessun audio lascia la macchina)."""

from __future__ import annotations

from typing import Any


class Transcriber:
    def __init__(self, model_size: str = "tiny", language: str = "it") -> None:
        from faster_whisper import WhisperModel  # import pesante: solo qui

        self.model = WhisperModel(model_size, device="cpu", compute_type="int8")
        self.language = language

    def transcribe(self, audio: Any) -> str:
        segments, _ = self.model.transcribe(
            audio,
            language=self.language,
            beam_size=1,
            vad_filter=False,
            condition_on_previous_text=False,
        )
        return " ".join(segment.text.strip() for segment in segments).strip()
