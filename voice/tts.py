"""Text to speech locale con Piper: l'audio viene generato sul mini server."""

from __future__ import annotations

import argparse
import io
import sys
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VOICE_DIR = ROOT / "models" / "piper"
DEFAULT_VOICE = "it_IT-riccardo-x_low"


class TtsUnavailable(RuntimeError):
    """piper o la voce non sono installati."""


def voice_path(name: str) -> Path:
    return VOICE_DIR / f"{name}.onnx"


def download(voice: str = DEFAULT_VOICE) -> str:
    from piper_tts.download_voices import download_voice

    VOICE_DIR.mkdir(parents=True, exist_ok=True)
    return download_voice(voice, VOICE_DIR)


class Speaker:
    def __init__(self, voice: str = DEFAULT_VOICE, speed: float = 1.0) -> None:
        self.voice = voice
        self.speed = speed
        self._engine = None

    def _load(self):
        if self._engine is not None:
            return self._engine
        try:
            from piper_tts import PiperVoice
        except ImportError as exc:
            raise TtsUnavailable(
                "piper-tts non installato: pip install -r requirements-voice.txt"
            ) from exc
        path = voice_path(self.voice)
        if not path.exists():
            raise TtsUnavailable(
                f"voce Piper mancante ({path}). Scaricala con: python -m voice.tts --download {self.voice}"
            )
        self._engine = PiperVoice.load(path)
        return self._engine

    def wav_bytes(self, text: str) -> bytes:
        from piper_tts import SynthesisConfig

        engine = self._load()
        config = SynthesisConfig(length_scale=1.0 / max(self.speed, 0.2))
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as out:
            engine.synthesize_wav(text, out, syn_config=config)
        return buffer.getvalue()

    def pcm(self, text: str) -> tuple[bytes, int]:
        data = self.wav_bytes(text)
        with wave.open(io.BytesIO(data), "rb") as wav:
            return wav.readframes(wav.getnframes()), wav.getframerate()

    def speak(self, text: str) -> str | None:
        """Riproduce sul server. Restituisce il motivo se non è possibile."""
        try:
            frames, rate = self.pcm(text)
        except TtsUnavailable as exc:
            return str(exc)
        except Exception as exc:
            return f"errore di sintesi: {exc}"

        try:
            import numpy as np
            import sounddevice as sd
        except Exception as exc:
            return f"audio non disponibile: {exc}"

        samples = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
        try:
            sd.play(samples, rate)
            sd.wait()
        except Exception as exc:
            return f"riproduzione non riuscita: {exc}"
        return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Sintetizza una frase con Piper.")
    parser.add_argument("text", nargs="?", help="frase da pronunciare")
    parser.add_argument("out", nargs="?", default="tts.wav", help="file WAV di uscita")
    parser.add_argument("--download", nargs="?", const=DEFAULT_VOICE, help="scarica una voce")
    parser.add_argument("--voice", default=DEFAULT_VOICE)
    parser.add_argument("--speed", type=float, default=1.0)
    args = parser.parse_args(argv)

    if args.download:
        print(download(args.download))
        return 0
    if not args.text:
        parser.error("serve una frase, oppure --download")
    Path(args.out).write_bytes(Speaker(args.voice, args.speed).wav_bytes(args.text))
    print(f"scritto {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
