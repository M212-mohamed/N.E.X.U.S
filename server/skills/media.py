"""Skill media: aprire un sito nel browser del server e cercare un brano su Spotify."""

from __future__ import annotations

import os
import re
import sys
import webbrowser
from typing import Any
from urllib.parse import quote

from .base import Skill

SITES = {
    "youtube": "https://www.youtube.com",
    "spotify": "https://open.spotify.com",
    "netflix": "https://www.netflix.com",
    "wikipedia": "https://it.wikipedia.org",
    "github": "https://github.com",
    "gmail": "https://mail.google.com",
    "google": "https://www.google.com",
    "twitch": "https://www.twitch.tv",
    "raiplay": "https://www.raiplay.it",
    "instagram": "https://www.instagram.com",
    "amazon": "https://www.amazon.it",
    "whatsapp": "https://web.whatsapp.com",
}

LABELS = {
    "youtube": "YouTube",
    "spotify": "Spotify",
    "netflix": "Netflix",
    "wikipedia": "Wikipedia",
    "github": "GitHub",
    "gmail": "Gmail",
    "google": "Google",
    "twitch": "Twitch",
    "raiplay": "RaiPlay",
    "instagram": "Instagram",
    "amazon": "Amazon",
    "whatsapp": "WhatsApp Web",
}

DOMAIN = re.compile(r"^(?P<host>[a-z0-9][a-z0-9-]*(?:\.[a-z0-9-]+)*\.[a-z]{2,})$", re.IGNORECASE)


def resolve_site(name: str) -> tuple[str, str] | None:
    """Traduce un nome noto o un dominio in (etichetta, URL). None se non lo conosce."""
    key = name.strip().lower().rstrip(".")
    if key in SITES:
        return LABELS.get(key, key.title()), SITES[key]
    if DOMAIN.match(key):
        return key, f"https://{key}"
    return None


def browser_available() -> bool:
    """Su un server senza sessione grafica non esiste un browser da aprire."""
    if sys.platform.startswith("linux"):
        return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))
    return True


def _open(url: str) -> bool:
    """Apre l'URL sul server e dice se ci è riuscito davvero."""
    if not browser_available():
        return False
    try:
        return bool(webbrowser.open(url))
    except Exception:
        return False


def _run_open_site(args: dict[str, Any]) -> str:
    site = str(args["site"]).lower()
    resolved = resolve_site(site)
    if resolved is None:
        return f"Non conosco «{site}»: usa youtube, netflix, spotify o un dominio come wikipedia.org."
    label, url = resolved
    if _open(url):
        return f"Ho aperto {label} nel browser del server."
    return f"Il server non ha un browser: {label} → {url}"


def _run_spotify_search(args: dict[str, Any]) -> str:
    query = str(args["query"]).strip()
    _open(f"https://open.spotify.com/search/{quote(query)}")
    return f"Ho aperto la ricerca di Spotify per «{query}»: scegli tu il brano dai risultati."


open_site = Skill(
    name="open_site",
    description=(
        "Apre un sito nel browser del server: un nome noto (youtube, netflix, spotify, "
        "wikipedia, github, ...) oppure un dominio come wikipedia.org."
    ),
    run=_run_open_site,
    parameters={
        "type": "object",
        "properties": {
            "site": {
                "type": "string",
                "description": "Nome del sito (youtube) oppure dominio (wikipedia.org)",
            }
        },
        "required": ["site"],
    },
)

spotify_search = Skill(
    name="spotify_search",
    description="Cerca un brano o un artista su Spotify e apre i risultati.",
    run=_run_spotify_search,
    parameters={
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "Artista o brano da cercare"}
        },
        "required": ["query"],
    },
)


def _cookies() -> tuple[str, int]:
    from server.config import load_config

    config = load_config()
    return config.media_cookies, config.media_max_seconds


async def _run_play(args: dict[str, Any]) -> str:
    from server import playback

    query = str(args["query"]).strip()
    cookies, max_seconds = _cookies()
    try:
        result = await playback.prepare(query, cookies, max_seconds)
        playback.start(result)
        return f"Riproduco «{result['title']}»: usa il player nella chat."
    except playback.PlaybackUnavailable as exc:
        fallback = _run_spotify_search({"query": query})
        return f"{exc} Intanto: {fallback}"


media_play = Skill(
    name="media_play",
    description="Riproduce davvero un brano o un artista, cercandolo e servendo l'audio al browser.",
    run=_run_play,
    parameters={
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "Brano o artista da riprodurre"}
        },
        "required": ["query"],
    },
)
