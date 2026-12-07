"""Playback audio: cerca il brano, lo scarica sul server e lo serve al browser.

Il mini server è headless: le casse vere sono quelle del dispositivo su cui apri
la chat, quindi l'audio viene servito come file e riprodotto lì.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / ".cache" / "media"

# Nome file ammesso: chiave esadecimale + estensione audio nota (niente path).
NAME = re.compile(r"^[a-f0-9]{16}\.(m4a|webm|mp3|opus|ogg|wav)$")
TYPES = {
    ".m4a": "audio/mp4",
    ".webm": "audio/webm",
    ".mp3": "audio/mpeg",
    ".opus": "audio/ogg",
    ".ogg": "audio/ogg",
    ".wav": "audio/wav",
}


class PlaybackUnavailable(RuntimeError):
    """Playback non possibile: libreria mancante, rete bloccata, brano troppo lungo."""


_LAST: dict | None = None


def last() -> dict | None:
    """Ultimo brano preparato, per allegare il player alla risposta."""
    return _LAST


_QUEUE: list[dict] = []
_INDEX = -1
_PLAYING = False


def active() -> bool:
    return bool(_QUEUE)


def current() -> dict | None:
    if 0 <= _INDEX < len(_QUEUE):
        return _QUEUE[_INDEX]
    return None


def state() -> dict:
    track = current()
    return {
        "playing": _PLAYING and track is not None,
        "url": str(track["url"]) if track else "",
        "title": str(track["title"]) if track else "",
        "index": _INDEX,
        "count": len(_QUEUE),
        "queue": [str(item["title"]) for item in _QUEUE],
    }


def start(result: dict) -> None:
    global _INDEX, _PLAYING
    _QUEUE.append(result)
    _INDEX = len(_QUEUE) - 1
    _PLAYING = True


def control(action: str) -> str:
    """play/pause/next/previous/stop sul player del browser."""
    global _INDEX, _PLAYING
    track = current()
    if track is None:
        raise PlaybackUnavailable("Non c'è niente in riproduzione.")

    if action in ("play", "resume"):
        _PLAYING = True
        return f"Riprendo «{track['title']}»."
    if action == "pause":
        _PLAYING = False
        return f"In pausa: «{track['title']}»."
    if action == "stop":
        _PLAYING = False
        return "Musica ferma."
    if action in ("next", "previous"):
        target = _INDEX + (1 if action == "next" else -1)
        if not 0 <= target < len(_QUEUE):
            _PLAYING = False
            raise PlaybackUnavailable(
                "Fine della coda." if action == "next" else "Sei già al primo brano."
            )
        _INDEX = target
        _PLAYING = True
        return f"Ora: «{_QUEUE[_INDEX]['title']}»."
    raise PlaybackUnavailable(f"Comando player sconosciuto: {action}")


def _key(query: str) -> str:
    return hashlib.sha1(query.strip().lower().encode("utf-8")).hexdigest()[:16]


def audio_path(name: str) -> Path | None:
    """Percorso di un file servibile, oppure None se il nome non è ammesso."""
    if not NAME.match(name):
        return None
    path = (CACHE / name).resolve()
    if CACHE.resolve() not in path.parents or not path.is_file():
        return None
    return path


def media_type(path: Path) -> str:
    return TYPES.get(path.suffix.lower(), "application/octet-stream")


def cache_stats() -> dict[str, int]:
    """Quanti file ci sono nella cache audio e quanto occupano."""
    files = 0
    size = 0
    if CACHE.exists():
        for path in CACHE.iterdir():
            if path.is_file():
                files += 1
                size += path.stat().st_size
    return {"files": files, "bytes": size}


def clear_cache() -> dict[str, int]:
    """Svuota la cache audio e ferma il player. Restituisce cosa ha rimosso."""
    global _LAST, _INDEX, _PLAYING
    stats = cache_stats()
    if CACHE.exists():
        for path in CACHE.iterdir():
            if path.is_file():
                path.unlink(missing_ok=True)
    _LAST = None
    _QUEUE.clear()
    _INDEX = -1
    _PLAYING = False
    return stats


def _friendly(exc: Exception) -> str:
    text = str(exc)
    if "Sign in to confirm" in text or "bot" in text.lower():
        return (
            "YouTube chiede un accesso da questa rete (controllo anti-bot). "
            "Da casa di solito basta riprovare; se insiste, esporta i cookie del browser "
            "e imposta [media] cookies_file in config/nexus.toml."
        )
    return f"Non riesco a scaricare il brano: {text[:300]}"


def _download(query: str, cookies: str, key: str) -> dict:
    try:
        import yt_dlp
    except ImportError as exc:
        raise PlaybackUnavailable(
            "yt-dlp non installato: pip install -r requirements-media.txt"
        ) from exc

    CACHE.mkdir(parents=True, exist_ok=True)
    target = query if query.startswith(("http://", "https://")) else f"ytsearch1:{query}"
    options = {
        "format": "bestaudio/best",
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "socket_timeout": 20,
        "outtmpl": str(CACHE / f"{key}.%(ext)s"),
    }
    if cookies:
        options["cookiefile"] = cookies

    try:
        with yt_dlp.YoutubeDL(options) as ydl:
            info = ydl.extract_info(target, download=True)
    except Exception as exc:  # yt-dlp alza tipi propri
        raise PlaybackUnavailable(_friendly(exc)) from exc

    if info.get("_type") == "playlist":
        entries = info.get("entries") or []
        if not entries:
            raise PlaybackUnavailable("Nessun risultato per questa ricerca.")
        info = entries[0]

    files = sorted(CACHE.glob(f"{key}.*"))
    files = [f for f in files if f.suffix != ".json"]
    if not files:
        raise PlaybackUnavailable("Il brano è stato trovato ma il file non è stato salvato.")

    result = {
        "title": str(info.get("title") or query),
        "duration": int(info.get("duration") or 0),
        "url": f"/api/media/audio/{files[0].name}",
        "file": files[0].name,
    }
    (CACHE / f"{key}.json").write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    return result


async def prepare(query: str, cookies: str = "", max_seconds: int = 900) -> dict:
    """Scarica (o riusa dalla cache) il brano e restituisce titolo e URL locale."""
    global _LAST
    query = query.strip()
    if not query:
        raise PlaybackUnavailable("Mi serve il nome di un brano o di un artista.")

    key = _key(query)
    sidecar = CACHE / f"{key}.json"
    if sidecar.is_file():
        try:
            cached = json.loads(sidecar.read_text(encoding="utf-8"))
        except ValueError:
            cached = None
        if cached and audio_path(str(cached.get("file", ""))):
            _LAST = cached
            return cached

    result = await asyncio.to_thread(_download, query, cookies, key)
    _LAST = result
    if max_seconds and result["duration"] > max_seconds:
        raise PlaybackUnavailable(
            f"«{result['title']}» dura {result['duration'] // 60} minuti: troppo lunga "
            f"(limite {max_seconds // 60} minuti, [media] max_seconds)."
        )
    return result
