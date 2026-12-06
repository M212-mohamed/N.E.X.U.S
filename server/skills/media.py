"""Skill media: aprire un sito nel browser del server e cercare un brano su Spotify."""

from __future__ import annotations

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


def _open(url: str) -> None:
    """Apre l'URL sul server; se non c'è un browser non è un errore."""
    try:
        webbrowser.open(url)
    except Exception:
        pass


def _run_open_site(args: dict[str, Any]) -> str:
    site = str(args["site"]).lower()
    url = SITES[site]
    _open(url)
    return f"Ho aperto {LABELS.get(site, site)} sul server."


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
)

spotify_search = Skill(
    name="spotify_search",
    description="Cerca un brano o un artista su Spotify e apre i risultati.",
    run=_run_spotify_search,
)
