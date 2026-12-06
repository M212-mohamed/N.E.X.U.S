"""Speech to text locale con faster-whisper (nessun audio lascia la macchina)."""

from __future__ import annotations

from typing import Any


def default_prompt(wake: str = "nexus") -> str:
    """Esempi di comandi: spingono il modello a scrivere la wake word giusta.

    Senza questo, whisper trascrive spesso "Nexus" come "Next" o "Next was".
    """
    word = wake.capitalize()
    return (
        f"{word}, apri YouTube. "
        f"{word}, apri Spotify e metti Ice Cube. "
        f"{word}, apri Netflix."
    )


class Transcriber:
    def __init__(self, model_size: str = "tiny", language: str = "it", prompt: str | None = None) -> None:
        from faster_whisper import WhisperModel  # import pesante: solo qui

        self.model = WhisperModel(model_size, device="cpu", compute_type="int8")
        self.language = language
        self.prompt = prompt or None

    def transcribe(self, audio: Any) -> str:
        segments, _ = self.model.transcribe(
            audio,
            language=self.language,
            beam_size=1,
            vad_filter=False,
            condition_on_previous_text=False,
            initial_prompt=self.prompt,
        )
        return " ".join(segment.text.strip() for segment in segments).strip()
