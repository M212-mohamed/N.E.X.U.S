"""Microfono del mini server: 16 kHz mono, frame da 50 ms."""

from __future__ import annotations

from typing import Any

SAMPLE_RATE = 16000
FRAME = 800  # 50 ms
DTYPE = "float32"


def _load() -> tuple[Any | None, Any | None, str | None]:
    try:
        import numpy as np
        import sounddevice as sd
    except Exception as exc:  # libreria assente o PortAudio non installato
        return None, None, f"audio non disponibile: {exc}"
    return np, sd, None


def check() -> str | None:
    """None se c'è un microfono utilizzabile, altrimenti il motivo."""
    _, sd, error = _load()
    if error:
        return error
    try:
        sd.query_devices(kind="input")
    except Exception as exc:
        return f"nessun microfono: {exc}"
    return None


def energy(frame: Any) -> float:
    np, _, _ = _load()
    if np is None:
        return 0.0
    return float(np.sqrt(np.mean(np.square(frame))))


def stack(frames: list[Any]) -> Any | None:
    np, _, _ = _load()
    if np is None or not frames:
        return None
    return np.concatenate(frames)


class Microphone:
    """Contesto che apre lo stream e restituisce i frame uno alla volta."""

    def __init__(self, sample_rate: int = SAMPLE_RATE, frame: int = FRAME) -> None:
        self.sample_rate = sample_rate
        self.frame = frame
        self._stream = None
        self._sd = None

    def __enter__(self) -> "Microphone":
        _, sd, error = _load()
        if error:
            raise RuntimeError(error)
        self._sd = sd
        self._stream = sd.InputStream(
            samplerate=self.sample_rate,
            channels=1,
            dtype=DTYPE,
            blocksize=self.frame,
        )
        self._stream.start()
        return self

    def __exit__(self, *exc_info: object) -> None:
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
            self._stream = None

    def frames(self):
        while True:
            data, overflowed = self._stream.read(self.frame)
            yield data[:, 0].copy()
