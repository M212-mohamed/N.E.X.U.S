"""Skill media: aprire un sito nel browser del server e cercare un brano su Spotify."""

from __future__ import annotations

import os
import sys
import webbrowser
from typing import Any
from urllib.parse import quote

from .base import Skill

SITES = {
    "youtube": "https://www.youtube.com",
    "spotify": "https://open.spotify.com",
    "netflix": "https://www.netflix.com",
}

LABELS = {"youtube": "YouTube", "spotify": "Spotify", "netflix": "Netflix"}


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
    label = LABELS.get(site, site)
    url = SITES[site]
    if _open(url):
        return f"Ho aperto {label} nel browser del server."
    return f"Il server non ha un browser: {label} → {url}"


def _run_spotify_search(args: dict[str, Any]) -> str:
    query = str(args["query"]).strip()
    _open(f"https://open.spotify.com/search/{quote(query)}")
    return (
        f"Ho aperto la ricerca di Spotify per «{query}». "
        "La riproduzione vera e propria arriva con la v0.3."
    )


open_site = Skill(
    name="open_site",
    description="Apre un sito conosciuto (youtube, spotify, netflix) nel browser del server.",
    run=_run_open_site,
    parameters={
        "type": "object",
        "properties": {
            "site": {
                "type": "string",
                "enum": sorted(SITES),
                "description": "Sito da aprire",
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
