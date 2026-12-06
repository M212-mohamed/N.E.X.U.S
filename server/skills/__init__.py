"""Registro delle skill disponibili."""

from __future__ import annotations

from . import media, tv
from .base import Skill

SKILLS: dict[str, Skill] = {
    skill.name: skill
    for skill in (media.open_site, media.media_play, media.spotify_search, *tv.TV_SKILLS)
}


def get(name: str) -> Skill | None:
    return SKILLS.get(name)
