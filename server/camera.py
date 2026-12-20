"""Fotocamera del server: frame JPEG letti da V4L2 tramite ffmpeg.

Il mini server è headless: non apre finestre. La webcam serve la vista live
nella chat e le foto che scarichi dal browser. ffmpeg è già installato per il
playback, quindi non serve compilare OpenCV.
"""

from __future__ import annotations

import getpass
import os
import re
import shutil
import signal
import subprocess
import threading
import time
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .config import Config

BOUNDARY = "nexusframe"

ROOT = Path(__file__).resolve().parent.parent
RECORDINGS = ROOT / "data" / "camera"
RECORDING_NAME = re.compile(r"^registrazione-\d{8}-\d{6}(?:-\d+)?\.mp4$")

_lock = threading.Lock()
_streaming = False
# Ultimo frame prodotto dalla diretta: lo usa lo scatto foto mentre la vista è aperta.
_latest: tuple[float, bytes] | None = None


class CameraUnavailable(RuntimeError):
    """Fotocamera spenta, occupata o non leggibile."""


@dataclass
class _Recording:
    process: subprocess.Popen[bytes]
    name: str
    path: Path
    started: float
    max_seconds: int


_record_lock = threading.Lock()
_recording: _Recording | None = None
_record_timer: threading.Timer | None = None


def _ffmpeg() -> str | None:
    return shutil.which("ffmpeg")


def problem(config: Config) -> str:
    """Il motivo per cui la fotocamera non è usabile, oppure stringa vuota."""
    if not config.camera_enabled:
        return "Fotocamera disattivata: imposta enabled = true in [camera] di config/nexus.toml."
    if _ffmpeg() is None:
        return "ffmpeg non installato: sudo apt install ffmpeg."
    if not Path(config.camera_device).exists():
        return (
            f"Dispositivo {config.camera_device} non trovato: collega la webcam "
            "o cambia device in [camera]."
        )
    return ""


def available(config: Config) -> bool:
    return not problem(config)


def status(config: Config) -> dict[str, object]:
    issue = problem(config)
    with _lock:
        streaming = _streaming
    with _record_lock:
        recording = _recording
    return {
        "enabled": config.camera_enabled,
        "available": not issue,
        "device": config.camera_device,
        "width": config.camera_width,
        "height": config.camera_height,
        "fps": config.camera_fps,
        "error": issue,
        "streaming": streaming,
        "recording": recording is not None,
        "recording_name": recording.name if recording else "",
        "recording_seconds": (
            round(time.monotonic() - recording.started, 1) if recording else 0
        ),
        "recording_max_seconds": recording.max_seconds if recording else 0,
    }


def _run_quiet(cmd: list[str], timeout: int = 180) -> tuple[bool, str]:
    try:
        result = subprocess.run(
            cmd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except Exception as exc:
        return False, str(exc)
    if result.returncode == 0:
        return True, ""
    lines = (result.stderr or result.stdout or "").strip().splitlines()
    return False, (lines[-1][:240] if lines else f"codice {result.returncode}")


def _install_package(package: str) -> tuple[bool, str]:
    """Prova a installare un pacchetto con apt, senza chiedere password."""
    if os.geteuid() == 0:
        if not shutil.which("apt-get"):
            return False, "apt-get non disponibile su questo sistema."
        return _run_quiet(["apt-get", "install", "-y", package])
    if shutil.which("apt-get") and shutil.which("sudo"):
        ok, detail = _run_quiet(["sudo", "-n", "apt-get", "install", "-y", package])
        if ok:
            return True, ""
        low = detail.lower()
        if "password" not in low and ("unable to locate" in low or "not found" in low):
            # Prova con l'elenco pacchetti aggiornato.
            _run_quiet(["sudo", "-n", "apt-get", "update"], timeout=120)
            ok, detail = _run_quiet(["sudo", "-n", "apt-get", "install", "-y", package])
            if ok:
                return True, ""
    return (
        False,
        f"Serve installare {package}: apri il terminale e scrivi "
        f"«sudo apt install -y {package}», poi riprova.",
    )


def install(config: Config) -> dict[str, object]:
    """Installa/ripara quello che serve alla fotocamera e dice cosa manca."""
    notes: list[str] = []
    if _ffmpeg() is None:
        ok, detail = _install_package("ffmpeg")
        if not ok:
            return {"ok": False, "message": detail, "status": status(config)}
        notes.append("ffmpeg installato.")

    devices = sorted(str(path) for path in Path("/dev").glob("video*"))
    if not devices:
        return {
            "ok": False,
            "message": "Nessuna webcam trovata: collega la webcam USB e riprova.",
            "status": status(config),
        }
    device = Path(config.camera_device)
    if not device.exists():
        return {
            "ok": False,
            "message": (
                f"Trovate webcam ({', '.join(devices)}), ma non {config.camera_device}. "
                "Cambia device in [camera] di config/nexus.toml."
            ),
            "status": status(config),
        }
    if not os.access(device, os.R_OK):
        user = getpass.getuser()
        added = False
        if os.geteuid() == 0 or shutil.which("sudo"):
            cmd = ["usermod", "-aG", "video", user]
            if os.geteuid() != 0:
                cmd = ["sudo", "-n"] + cmd
            added, _ = _run_quiet(cmd, timeout=30)
        if added:
            return {
                "ok": False,
                "message": (
                    f"{user} aggiunto al gruppo video. Fai logout e login "
                    "(o riavvia) e riprova."
                ),
                "status": status(config),
            }
        return {
            "ok": False,
            "message": (
                f"La webcam {config.camera_device} non è accessibile: esegui "
                f"«sudo usermod -aG video {user}», rifai il login e riprova."
            ),
            "status": status(config),
        }

    issue = problem(config)
    if issue:
        return {"ok": False, "message": issue, "status": status(config)}
    notes.append("Fotocamera pronta.")
    return {"ok": True, "message": " ".join(notes), "status": status(config)}


def _friendly(stderr: bytes) -> str:
    text = stderr.decode("utf-8", "replace").strip()
    if "Permission denied" in text:
        return (
            "La fotocamera non è accessibile: aggiungi l'utente al gruppo video "
            "(sudo usermod -aG video $USER) e rifai il login."
        )
    if "Device or resource busy" in text:
        return "La fotocamera è già in uso da un altro programma."
    last = text.splitlines()[-1] if text else "ffmpeg non ha restituito frame"
    return f"Non riesco a leggere la fotocamera: {last[:300]}"


def _snapshot_args(config: Config) -> list[str]:
    return [
        _ffmpeg() or "ffmpeg",
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "v4l2",
        "-i",
        config.camera_device,
        "-frames:v",
        "1",
        "-q:v",
        "4",
        "-f",
        "image2pipe",
        "-vcodec",
        "mjpeg",
        "-",
    ]


def _stream_args(config: Config) -> list[str]:
    width = max(2, config.camera_width // 2 * 2)
    height = max(2, config.camera_height // 2 * 2)
    fps = max(1, min(30, config.camera_fps))
    return [
        _ffmpeg() or "ffmpeg",
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "v4l2",
        "-i",
        config.camera_device,
        "-vf",
        (
            f"fps={fps},"
            f"scale={width}:{height}:force_original_aspect_ratio=decrease"
        ),
        "-q:v",
        "6",
        "-f",
        "image2pipe",
        "-vcodec",
        "mjpeg",
        "-",
    ]


def snapshot(config: Config) -> bytes:
    """Un JPEG: l'ultimo frame della diretta, oppure una cattura singola."""
    issue = problem(config)
    if issue:
        raise CameraUnavailable(issue)
    with _record_lock:
        if _recording is not None:
            raise CameraUnavailable(
                "Registrazione in corso: fermala per scattare una foto."
            )

    with _lock:
        latest = _latest
        streaming = _streaming
    if latest is not None and (streaming or time.monotonic() - latest[0] < 3):
        return latest[1]

    try:
        result = subprocess.run(
            _snapshot_args(config), capture_output=True, timeout=15, check=False
        )
    except subprocess.TimeoutExpired as exc:
        raise CameraUnavailable("La fotocamera non risponde.") from exc
    if result.returncode != 0 or not result.stdout.startswith(b"\xff\xd8"):
        raise CameraUnavailable(_friendly(result.stderr))
    return result.stdout


def reserve(config: Config) -> None:
    """Prenota l'unica diretta disponibile (una webcam non si apre due volte)."""
    global _streaming
    issue = problem(config)
    if issue:
        raise CameraUnavailable(issue)
    with _record_lock:
        if _recording is not None:
            raise CameraUnavailable(
                "Registrazione in corso: fermala per aprire la diretta."
            )
    with _lock:
        fresh = _latest is not None and time.monotonic() - _latest[0] < 3
        if _streaming and fresh:
            raise CameraUnavailable("La diretta è già aperta in un'altra scheda.")
        _streaming = True


def _frames(config: Config) -> Iterator[bytes]:
    """Legge lo stream MJPEG di ffmpeg e separa i singoli JPEG."""
    global _latest
    process = subprocess.Popen(
        _stream_args(config),
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        bufsize=0,
    )
    buffer = b""
    try:
        assert process.stdout is not None
        while True:
            chunk = process.stdout.read(65536)
            if not chunk:
                break
            buffer += chunk
            while True:
                start = buffer.find(b"\xff\xd8")
                if start < 0:
                    buffer = b"\xff" if buffer.endswith(b"\xff") else b""
                    break
                end = buffer.find(b"\xff\xd9", start + 2)
                if end < 0:
                    buffer = buffer[start:]
                    if len(buffer) > 2_000_000:
                        buffer = buffer[-2:]
                    break
                frame = buffer[start : end + 2]
                buffer = buffer[end + 2 :]
                with _lock:
                    _latest = (time.monotonic(), frame)
                yield frame
    finally:
        if process.poll() is None:
            process.kill()
        process.wait()


def stream(config: Config) -> Iterator[bytes]:
    """Parti multipart per la vista live nella pagina."""
    global _streaming
    try:
        for frame in _frames(config):
            yield (
                b"--"
                + BOUNDARY.encode("ascii")
                + b"\r\nContent-Type: image/jpeg\r\nContent-Length: "
                + str(len(frame)).encode("ascii")
                + b"\r\n\r\n"
                + frame
                + b"\r\n"
            )
    finally:
        with _lock:
            _streaming = False


def _stream_live() -> bool:
    """Una diretta con frame recenti tiene la webcam occupata."""
    with _lock:
        streaming = _streaming
        latest = _latest
    return streaming and latest is not None and time.monotonic() - latest[0] < 3


def _recording_args(config: Config, path: Path) -> list[str]:
    width = max(2, config.camera_width // 2 * 2)
    height = max(2, config.camera_height // 2 * 2)
    fps = max(1, min(30, config.camera_record_fps))
    return [
        _ffmpeg() or "ffmpeg",
        "-nostdin",
        "-hide_banner",
        "-loglevel",
        "error",
        "-f",
        "v4l2",
        "-i",
        config.camera_device,
        "-vf",
        (
            f"fps={fps},"
            f"scale={width}:{height}:force_original_aspect_ratio=decrease"
        ),
        "-an",
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-crf",
        "30",
        "-pix_fmt",
        "yuv420p",
        "-movflags",
        "+faststart",
        str(path),
    ]


def _next_recording_path() -> Path:
    RECORDINGS.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    path = RECORDINGS / f"registrazione-{stamp}.mp4"
    index = 2
    while path.exists():
        path = RECORDINGS / f"registrazione-{stamp}-{index}.mp4"
        index += 1
    return path


def _auto_stop() -> None:
    try:
        stop_recording()
    except CameraUnavailable:
        pass


def start_recording(config: Config) -> dict[str, object]:
    """Avvia ffmpeg su file: H.264 dentro data/camera, senza audio."""
    global _recording, _record_timer
    issue = problem(config)
    if issue:
        raise CameraUnavailable(issue)
    if _stream_live():
        raise CameraUnavailable("Ferma la diretta prima di registrare.")
    with _record_lock:
        if _recording is not None:
            raise CameraUnavailable("C'è già una registrazione in corso.")

    path = _next_recording_path()
    process = subprocess.Popen(
        _recording_args(config, path),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    # Se ffmpeg esce subito (webcam occupata, encoder mancante) l'errore va detto ora.
    time.sleep(0.4)
    if process.poll() is not None:
        error = process.stderr.read() if process.stderr else b""
        path.unlink(missing_ok=True)
        raise CameraUnavailable(
            _friendly(error) if error else "La registrazione non è partita."
        )

    limit = max(10, min(config.camera_max_record_seconds, 3600))
    timer = threading.Timer(limit, _auto_stop)
    timer.daemon = True
    with _record_lock:
        _recording = _Recording(
            process=process,
            name=path.name,
            path=path,
            started=time.monotonic(),
            max_seconds=limit,
        )
        _record_timer = timer
    timer.start()
    return {
        "message": "Registrazione avviata.",
        "name": path.name,
        "max_seconds": limit,
        "seconds": 0,
    }


def stop_recording() -> dict[str, object]:
    """Ferma ffmpeg con SIGINT, così il file MP4 viene chiuso correttamente."""
    global _recording, _record_timer
    with _record_lock:
        recording = _recording
        if recording is None:
            raise CameraUnavailable("Nessuna registrazione in corso.")
        _recording = None
        timer = _record_timer
        _record_timer = None
    if timer is not None:
        timer.cancel()

    process = recording.process
    if process.poll() is None:
        try:
            process.send_signal(signal.SIGINT)
        except ProcessLookupError:
            pass
        try:
            process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            process.terminate()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()

    error = process.stderr.read() if process.stderr else b""
    if process.stderr is not None:
        process.stderr.close()
    path = recording.path
    if not path.exists() or path.stat().st_size == 0:
        path.unlink(missing_ok=True)
        raise CameraUnavailable(
            _friendly(error) if error else "La registrazione non ha prodotto un file."
        )
    return {
        "message": "Registrazione salvata.",
        "name": path.name,
        "bytes": path.stat().st_size,
        "url": f"/api/camera/recordings/{path.name}",
        "seconds": round(time.monotonic() - recording.started, 1),
    }


def recording_path(name: str) -> Path | None:
    """Percorso di una registrazione servibile, oppure None."""
    if not RECORDING_NAME.match(name):
        return None
    path = (RECORDINGS / name).resolve()
    if RECORDINGS.resolve() not in path.parents or not path.is_file():
        return None
    return path


def recordings() -> list[dict[str, object]]:
    """Registrazioni presenti, dalla più recente."""
    if not RECORDINGS.exists():
        return []
    items: list[dict[str, object]] = []
    for path in RECORDINGS.iterdir():
        if not path.is_file() or not RECORDING_NAME.match(path.name):
            continue
        info = path.stat()
        items.append(
            {
                "name": path.name,
                "bytes": info.st_size,
                "created": datetime.fromtimestamp(info.st_mtime).isoformat(
                    timespec="seconds"
                ),
                "url": f"/api/camera/recordings/{path.name}",
            }
        )
    return sorted(items, key=lambda item: str(item["created"]), reverse=True)


def delete_recording(name: str) -> str:
    with _record_lock:
        current = _recording
    if current is not None and current.name == name:
        raise CameraUnavailable("Ferma la registrazione prima di eliminarla.")
    path = recording_path(name)
    if path is None:
        raise CameraUnavailable("Registrazione non trovata.")
    path.unlink()
    return "Registrazione eliminata."
