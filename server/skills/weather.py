"""Skill meteo: condizioni attuali e previsioni di oggi e domani."""

from __future__ import annotations

from typing import Any

from .. import weather
from .base import Skill


async def _run_weather(args: dict[str, Any]) -> str:
    from ..config import load_config

    location = str(args.get("location") or "").strip()
    try:
        return await weather.report(location, load_config())
    except weather.WeatherUnavailable as exc:
        return str(exc)


weather_now = Skill(
    name="weather",
    description=(
        "Meteo attuale e previsioni di oggi e domani per una città, con Open-Meteo. "
        "Se la città non è indicata usa quella di [weather] nella configurazione."
    ),
    run=_run_weather,
    parameters={
        "type": "object",
        "properties": {
            "location": {
                "type": "string",
                "description": (
                    "Città per il meteo, per esempio «Milano»; "
                    "vuoto per la città configurata"
                ),
            }
        },
    },
)
