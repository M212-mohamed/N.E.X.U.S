"""Nucleo dell'agente: i comandi brevi passano da regole, il resto dal modello locale."""

from __future__ import annotations

import inspect
import re
from dataclasses import dataclass

import httpx

from . import skills
from .config import Config
from .skills.tv import TvUnavailable

WAKE = re.compile(r"^\s*(?:hey\s+|ok\s+)?n\.?e\.?x\.?u\.?s\b[\s,!:.]*", re.IGNORECASE)
OPEN = re.compile(r"^(?:apri|aprimi|open)\s+(?P<site>[\wàèéìòù]+)\s*$", re.IGNORECASE)
PLAY_SPOTIFY = re.compile(
    r"^(?:apri|open)\s+spotify\s+e\s+(?:metti(?:\s+su)?|riproduci|play)\s+(?P<query>.+)$",
    re.IGNORECASE,
)
PLAY = re.compile(r"^(?:metti(?:\s+su)?|riproduci|play)\s+(?P<query>.+)$", re.IGNORECASE)

TV_WORD = re.compile(r"\b(?:tv|tele|televisore|televisione)\b", re.IGNORECASE)
POWER = re.compile(
    r"^(?P<action>accendi|spegni)\s+(?:la\s+)?(?:tv|televisione)$", re.IGNORECASE
)
APP_ON_TV = re.compile(r"^(?:apri|aprimi|open|avvia)\s+(?P<app>.+)$", re.IGNORECASE)
MEDIA = re.compile(
    r"^(?P<action>metti in pausa|pausa|riprendi|riproduci|play|stop|ferma|avanti|indietro|next|previous)$",
    re.IGNORECASE,
)
VOLUME_UP = re.compile(
    r"^(?:alza|aumenta)\s+(?:il\s+)?volume$|^volume\s+(?:su|più)$", re.IGNORECASE
)
VOLUME_DOWN = re.compile(
    r"^(?:abbassa|diminuisci)\s+(?:il\s+)?volume$|^volume\s+(?:giù|meno)$", re.IGNORECASE
)
MUTE = re.compile(r"^(?:muto|silenzio|muta)$", re.IGNORECASE)
UNMUTE = re.compile(r"^(?:togli il muto|smuta)$", re.IGNORECASE)
TRAILING_PREP = re.compile(r"\s+(?:su|sul|sulla|sullo|in|nella|nel|alla|della)\s*$", re.IGNORECASE)
LEADING_PREP = re.compile(
    r"^(?:(?:nella|nello|sulla|sullo|sul|nel|in|alla|della|la|il)\s+)+", re.IGNORECASE
)

MEDIA_ACTIONS = {
    "metti in pausa": "pause",
    "pausa": "pause",
    "riprendi": "play",
    "riproduci": "play",
    "play": "play",
    "stop": "stop",
    "ferma": "stop",
    "avanti": "fast_forward",
    "next": "fast_forward",
    "indietro": "rewind",
    "previous": "rewind",
}

SYSTEM_PROMPT = (
    "Sei N.E.X.U.S, un assistente self-hosted che gira su un mini server di casa. "
    "Rispondi in {language}, in modo breve e concreto. "
    "Le azioni che sai fare oggi sono: {skills}. "
    "Se ti chiedono qualcosa che non puoi fare, dillo invece di inventare."
)


@dataclass
class Reply:
    text: str
    source: str  # "rules", "model" oppure "offline"
    skill: str | None = None


def _clean(text: str) -> str:
    return WAKE.sub("", text).strip()


def _without_tv(text: str) -> str:
    stripped = re.sub(r"\s+", " ", TV_WORD.sub(" ", text)).strip()
    return LEADING_PREP.sub("", stripped).strip()


def _without_trailing_prep(text: str) -> str:
    return TRAILING_PREP.sub("", text).strip()


class Agent:
    def __init__(self, config: Config) -> None:
        self.config = config
        self.history: list[dict[str, str]] = []

    def reset(self) -> None:
        self.history.clear()

    async def chat(self, message: str) -> Reply:
        reply = await self._route(_clean(message))
        if reply is None:
            reply = await self._ask_model(message)
        self.history.append({"role": "user", "content": message})
        self.history.append({"role": "assistant", "content": reply.text})
        del self.history[:-20]
        return reply

    # --- regole ---------------------------------------------------------

    async def _call(self, skill_name: str, args: dict[str, object]) -> str:
        skill = skills.get(skill_name)
        if skill is None:
            raise TvUnavailable(f"skill «{skill_name}» mancante")
        result = skill.run(args)
        if inspect.isawaitable(result):
            result = await result
        return str(result)

    async def _tv(self, skill_name: str, args: dict[str, object]) -> Reply:
        try:
            return Reply(await self._call(skill_name, args), "rules", skill_name)
        except TvUnavailable as exc:
            return Reply(str(exc), "rules")
        except Exception as exc:
            return Reply(f"Problema con la TV: {exc}", "rules")

    async def _tv_control(self, command: str) -> Reply | None:
        if MUTE.match(command):
            return await self._tv("tv_volume", {"action": "mute"})
        if UNMUTE.match(command):
            return await self._tv("tv_volume", {"action": "unmute"})
        if VOLUME_UP.match(command):
            return await self._tv("tv_volume", {"action": "up"})
        if VOLUME_DOWN.match(command):
            return await self._tv("tv_volume", {"action": "down"})
        media = MEDIA.match(command)
        if media:
            action = MEDIA_ACTIONS.get(media.group("action").lower())
            if action:
                return await self._tv("tv_media", {"action": action})
        return None

    async def _route(self, command: str) -> Reply | None:
        """Riconosce i comandi brevi. Restituisce None se serve il modello."""
        power = POWER.match(command)
        if power:
            on = power.group("action").lower().startswith("acc")
            return await self._tv("tv_power", {"action": "on" if on else "off"})

        mentions_tv = bool(TV_WORD.search(command))
        cleaned = _without_trailing_prep(_without_tv(command)) if mentions_tv else command

        if mentions_tv:
            bare_power = re.match(r"^(accendi|spegni)$", cleaned, re.IGNORECASE)
            if bare_power:
                on = bare_power.group(1).lower() == "accendi"
                return await self._tv("tv_power", {"action": "on" if on else "off"})
            app = APP_ON_TV.match(cleaned)
            if app:
                return await self._tv("tv_launch", {"app": app.group("app").strip()})

        if self.config.tv_host:
            reply = await self._tv_control(cleaned)
            if reply is not None:
                return reply

        match = OPEN.match(cleaned)
        if match:
            site = match.group("site").lower()
            if site in skills.media.SITES:
                skill = skills.get("open_site")
                return Reply(skill.run({"site": site}), "rules", skill.name)
            return None

        match = PLAY_SPOTIFY.match(cleaned) or PLAY.match(cleaned)
        if match:
            skill = skills.get("spotify_search")
            return Reply(skill.run({"query": match.group("query")}), "rules", skill.name)

        return None

    # --- modello locale -------------------------------------------------

    def _system_prompt(self) -> str:
        listed = ", ".join(skill.name for skill in skills.SKILLS.values())
        return SYSTEM_PROMPT.format(language=self.config.language, skills=listed)

    async def _ask_model(self, message: str) -> Reply:
        payload = {
            "model": self.config.llm_model,
            "stream": False,
            "messages": [
                {"role": "system", "content": self._system_prompt()},
                *self.history,
                {"role": "user", "content": message},
            ],
        }
        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                response = await client.post(f"{self.config.llm_base_url}/api/chat", json=payload)
                response.raise_for_status()
                content = response.json()["message"]["content"].strip()
            return Reply(content, "model")
        except (httpx.HTTPError, KeyError, ValueError):
            return Reply(
                "Il modello locale non risponde: avvia Ollama (`ollama serve`) "
                f"e assicurati che il modello «{self.config.llm_model}» sia scaricato. "
                "Nel frattempo funzionano i comandi rapidi, per esempio «apri YouTube».",
                "offline",
            )
