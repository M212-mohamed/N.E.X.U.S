"""Registro delle skill disponibili."""

from __future__ import annotations

from . import media, weather
from .base import Skill

SKILLS: dict[str, Skill] = {
    skill.name: skill
    for skill in (
        media.open_site,
        media.media_play,
        media.spotify_search,
        weather.weather_now,
    )
}


def get(name: str) -> Skill | None:
    return SKILLS.get(name)
