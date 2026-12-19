"""Meteo da Open-Meteo: nessuna chiave, solo nome della città e coordinate."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

import httpx

from .config import Config

GEO_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
USER_AGENT = "N.E.X.U.S/0.1 (assistente self-hosted)"
ROOT = Path(__file__).resolve().parent.parent
STATE = ROOT / "data" / "weather.json"

# Codici WMO usati da Open-Meteo.
CODES = {
    0: "sereno",
    1: "quasi sereno",
    2: "parzialmente nuvoloso",
    3: "coperto",
    45: "nebbia",
    48: "nebbia con brina",
    51: "pioviggine leggera",
    53: "pioviggine",
    55: "pioviggine intensa",
    56: "pioviggine gelata",
    57: "pioviggine gelata intensa",
    61: "pioggia leggera",
    63: "pioggia",
    65: "pioggia forte",
    66: "pioggia gelata",
    67: "pioggia gelata forte",
    71: "neve leggera",
    73: "neve",
    75: "neve forte",
    77: "granelli di neve",
    80: "rovesci leggeri",
    81: "rovesci",
    82: "rovesci forti",
    85: "rovesci di neve",
    86: "rovesci di neve forti",
    95: "temporale",
    96: "temporale con grandine",
    99: "temporale forte con grandine",
}


class WeatherUnavailable(RuntimeError):
    """Meteo non disponibile: città mancante, servizio irraggiungibile, risposta strana."""


class CityMissing(WeatherUnavailable):
    """Nessuna città: l'agente deve chiederla e ricordarla."""


def _city_from_timezone(zone: str) -> str:
    """«Europe/Rome» → «Rome»; «UTC» e i fusi generici non sono una città."""
    name = zone.strip().rstrip("/")
    if not name:
        return ""
    city = name.rsplit("/", 1)[-1].replace("_", " ").strip()
    if not city or city.upper() in {"UTC", "GMT", "LOCALTIME"}:
        return ""
    if city.upper().startswith("GMT"):
        return ""
    return city


def system_city() -> str:
    """La città del fuso orario scelto quando è stato installato Debian."""
    try:
        zone = Path("/etc/timezone").read_text(encoding="utf-8").strip()
    except OSError:
        zone = ""
    city = _city_from_timezone(zone)
    if city:
        return city
    try:
        target = str(Path("/etc/localtime").readlink())
    except OSError:
        target = ""
    city = _city_from_timezone(target)
    if city:
        return city
    info = getattr(datetime.now().astimezone().tzinfo, "key", "")
    return _city_from_timezone(info or "")


def remembered_location() -> str:
    """La città salvata dall'ultima volta, se c'è."""
    try:
        data = json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    if not isinstance(data, dict):
        return ""
    return str(data.get("location") or "").strip()


def save_location(city: str) -> None:
    """Ricorda la città in data/weather.json, senza far fallire la risposta."""
    city = city.strip()
    if not city:
        return
    try:
        STATE.parent.mkdir(parents=True, exist_ok=True)
        temp = STATE.with_suffix(".tmp")
        temp.write_text(
            json.dumps({"location": city}, ensure_ascii=False), encoding="utf-8"
        )
        temp.replace(STATE)
    except OSError:
        pass


def describe(code: object) -> str:
    try:
        return CODES[int(code)]
    except (KeyError, TypeError, ValueError):
        return "condizioni variabili"


def _degrees(value: object) -> int:
    return round(float(value))


def _format(name: str, data: dict) -> str:
    current = data.get("current") or {}
    daily = data.get("daily") or {}

    temperature = _degrees(current["temperature_2m"])
    apparent = _degrees(current.get("apparent_temperature", temperature))
    parts = [
        f"A {name} ora ci sono {temperature} °C, "
        f"{describe(current.get('weather_code'))}."
    ]
    if abs(apparent - temperature) >= 1:
        parts.append(f"Percepiti {apparent} °C.")

    highs = daily.get("temperature_2m_max") or []
    lows = daily.get("temperature_2m_min") or []
    codes = daily.get("weather_code") or []
    if highs and lows:
        today = f"Oggi tra {_degrees(lows[0])} e {_degrees(highs[0])} °C"
        if codes:
            today += f", {describe(codes[0])}"
        parts.append(today + ".")
    if len(highs) > 1 and len(lows) > 1:
        tomorrow = f"Domani tra {_degrees(lows[1])} e {_degrees(highs[1])} °C"
        if len(codes) > 1:
            tomorrow += f", {describe(codes[1])}"
        parts.append(tomorrow + ".")
    return " ".join(parts)


async def report(location: str, config: Config) -> str:
    """Meteo attuale e previsioni di oggi e domani, in italiano."""
    place = (
        location.strip()
        or config.weather_location.strip()
        or remembered_location()
        or system_city()
    )
    if not place:
        raise CityMissing(
            "Dimmi di dove sei: per esempio «sono di Roma». "
            "Così me lo ricordo per la prossima volta."
        )

    headers = {"User-Agent": USER_AGENT}
    try:
        async with httpx.AsyncClient(
            timeout=config.weather_timeout, headers=headers
        ) as client:
            geo = await client.get(
                GEO_URL,
                params={
                    "name": place,
                    "count": 1,
                    "language": "it",
                    "format": "json",
                },
            )
            geo.raise_for_status()
            results = geo.json().get("results") or []
            if not results:
                raise WeatherUnavailable(
                    f"Non trovo «{place}»: prova con una città o un capoluogo."
                )
            found = results[0]
            forecast = await client.get(
                FORECAST_URL,
                params={
                    "latitude": found["latitude"],
                    "longitude": found["longitude"],
                    "current": "temperature_2m,apparent_temperature,weather_code",
                    "daily": "weather_code,temperature_2m_max,temperature_2m_min",
                    "timezone": "auto",
                    "forecast_days": 2,
                },
            )
            forecast.raise_for_status()
            return _format(str(found.get("name") or place), forecast.json())
    except WeatherUnavailable:
        raise
    except httpx.HTTPError as exc:
        raise WeatherUnavailable(
            "Non riesco a raggiungere il servizio meteo: controlla la connessione."
        ) from exc
    except (KeyError, TypeError, ValueError) as exc:
        raise WeatherUnavailable(
            "Il servizio meteo ha risposto in un formato inatteso."
        ) from exc
