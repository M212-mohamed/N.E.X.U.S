"""Microfono del mini server: 16 kHz mono, frame da 50 ms.

Sceglie il microfono predefinito del sistema; se non si apre, prova gli altri
ingressi (PipeWire, PulseAudio, ALSA) e, se serve, riproduce a 16 kHz partendo
dalla frequenza nativa del dispositivo.
"""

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


def list_inputs(sd: Any | None = None) -> list[dict[str, Any]]:
    """Tutti gli ingressi audio visti da PortAudio, con indice e nome."""
    if sd is None:
        _, sd, error = _load()
        if error or sd is None:
            return []
    try:
        devices = sd.query_devices()
        hostapis = sd.query_hostapis()
    except Exception:
        return []

    def api_name(index: int) -> str:
        try:
            return str(hostapis[index].get("name", ""))
        except Exception:
            return ""

    inputs: list[dict[str, Any]] = []
    for index, device in enumerate(devices):
        try:
            channels = int(device.get("max_input_channels", 0))
        except Exception:
            channels = 0
        if channels <= 0:
            continue
        inputs.append(
            {
                "index": index,
                "name": str(device.get("name", f"dispositivo {index}")),
                "hostapi": api_name(int(device.get("hostapi", -1))),
                "channels": channels,
                "samplerate": float(device.get("default_samplerate") or SAMPLE_RATE),
            }
        )
    return inputs


def _preferred_item(inputs: list[dict[str, Any]], preferred: str) -> dict[str, Any] | None:
    wanted = preferred.strip().lower()
    if not wanted:
        return None
    for item in inputs:
        if wanted.isdigit() and item["index"] == int(wanted):
            return item
        if wanted in item["name"].lower():
            return item
    return None


def resolve_input(sd: Any, preferred: str = "") -> dict[str, Any] | None:
    """Sceglie l'ingresso: quello indicato in config oppure il predefinito."""
    inputs = list_inputs(sd)
    if not inputs:
        return None
    if str(preferred or "").strip():
        return _preferred_item(inputs, str(preferred))

    try:
        default = sd.default.device
        default_in = int(default[0]) if isinstance(default, (list, tuple)) else int(default)
    except Exception:
        default_in = -1
    if default_in >= 0:
        for item in inputs:
            if item["index"] == default_in:
                return item
    try:
        info = sd.query_devices(kind="input")
        name = str(info.get("name", ""))
        for item in inputs:
            if item["name"] == name:
                return item
    except Exception:
        pass
    for key in ("pipewire", "pulse", "default", "sysdefault"):
        for item in inputs:
            if key in item["name"].lower():
                return item
    return inputs[0]


def _device_list(inputs: list[dict[str, Any]]) -> str:
    return ", ".join(item["name"] for item in inputs[:6])


def check(device: str = "") -> str | None:
    """None se c'è un microfono utilizzabile, altrimenti il motivo."""
    _, sd, error = _load()
    if error:
        return error
    inputs = list_inputs(sd)
    if not inputs:
        return (
            "nessun microfono: controlla di essere nel gruppo audio "
            "(sudo usermod -aG audio $USER, poi fai un nuovo login) "
            "e che il microfono sia collegato"
        )
    if str(device or "").strip() and _preferred_item(inputs, str(device)) is None:
        return f"microfono «{device}» non trovato. Disponibili: {_device_list(inputs)}"
    if resolve_input(sd, str(device)) is None:
        return f"nessun microfono selezionabile. Disponibili: {_device_list(inputs)}"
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


def _friendly_open_error(exc: Exception | None) -> str:
    text = str(exc).strip() if exc is not None else ""
    low = text.lower()
    if "permission" in low or "access" in low or "permesso" in low or "denied" in low:
        return (
            "permesso negato sul microfono: aggiungi l'utente al gruppo audio "
            "(sudo usermod -aG audio $USER) e rifai il login"
        )
    if "busy" in low or "occupato" in low:
        return "microfono occupato da un altro programma"
    if "sample rate" in low or "frequenza" in low:
        return "il microfono non accetta nessuna frequenza supportata"
    if "no default" in low or "device -1" in low or "not found" in low:
        return "nessun microfono trovato dal sistema"
    if text:
        return f"non riesco ad aprire il microfono: {text[:240]}"
    return "nessun microfono disponibile"


def _candidates(sd: Any, preferred: str) -> list[dict[str, Any]]:
    inputs = list_inputs(sd)
    if not inputs:
        raise RuntimeError("nessun microfono trovato dal sistema")
    chosen = resolve_input(sd, preferred)
    if chosen is None:
        raise RuntimeError(
            f"microfono «{preferred}» non trovato. Disponibili: {_device_list(inputs)}"
        )
    rest = [item for item in inputs if item["index"] != chosen["index"]]

    def priority(item: dict[str, Any]) -> int:
        name = item["name"].lower()
        for level, key in enumerate(("pipewire", "pulse", "default", "sysdefault")):
            if key in name:
                return level
        return 10

    rest.sort(key=priority)
    return [chosen] + rest[:3]


class Microphone:
    """Contesto che apre lo stream e restituisce i frame uno alla volta."""

    def __init__(
        self,
        device: str = "",
        sample_rate: int = SAMPLE_RATE,
        frame: int = FRAME,
    ) -> None:
        self.device = device
        self.sample_rate = sample_rate
        self.frame = frame
        self.name = ""
        self._stream = None
        self._sd = None
        self._np = None
        self._rate = sample_rate
        self._block = frame

    def __enter__(self) -> "Microphone":
        np, sd, error = _load()
        if error or np is None or sd is None:
            raise RuntimeError(error or "audio non disponibile")
        self._np = np
        self._sd = sd

        last_error: Exception | None = None
        for item in _candidates(sd, self.device):
            rates: list[int] = [self.sample_rate]
            native = int(round(item.get("samplerate") or 0))
            for rate in (self.sample_rate, native, 48000, 44100):
                if rate > 0 and rate not in rates:
                    rates.append(rate)
            for rate in rates:
                block = max(1, int(round(rate * self.frame / self.sample_rate)))
                for channels in (1, 2):
                    stream = None
                    try:
                        stream = sd.InputStream(
                            device=item["index"],
                            samplerate=rate,
                            channels=channels,
                            dtype=DTYPE,
                            blocksize=block,
                        )
                        stream.start()
                        self._stream = stream
                        self._rate = rate
                        self._block = block
                        host = item["hostapi"]
                        self.name = f"{item['name']} · {host}" if host else item["name"]
                        return self
                    except Exception as exc:
                        last_error = exc
                        if stream is not None:
                            try:
                                stream.close()
                            except Exception:
                                pass
        raise RuntimeError(_friendly_open_error(last_error))

    def __exit__(self, *exc_info: object) -> None:
        if self._stream is not None:
            try:
                self._stream.stop()
            finally:
                self._stream.close()
                self._stream = None

    def frames(self):
        while True:
            data, _overflowed = self._stream.read(self._block)
            block = data[:, 0].astype("float32", copy=True)
            if self._rate == self.sample_rate and len(block) == self.frame:
                yield block
                continue
            # Frequenza diversa da 16 kHz: riporta il blocco a 50 ms (800 campioni).
            np = self._np
            source = np.linspace(0.0, 1.0, len(block), endpoint=False)
            target = np.linspace(0.0, 1.0, self.frame, endpoint=False)
            yield np.interp(target, source, block).astype("float32")
