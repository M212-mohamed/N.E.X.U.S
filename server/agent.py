"""Nucleo dell'agente: i comandi brevi passano da regole, il resto dal modello locale."""

from __future__ import annotations

import re
from dataclasses import dataclass

import httpx

from . import skills
from .config import Config

WAKE = re.compile(r"^\s*(?:hey\s+|ok\s+)?n\.?e\.?x\.?u\.?s\b[\s,!:.]*", re.IGNORECASE)
OPEN = re.compile(r"^(?:apri|aprimi|open)\s+(?P<site>[\wàèéìòù]+)\s*$", re.IGNORECASE)
PLAY_SPOTIFY = re.compile(
    r"^(?:apri|open)\s+spotify\s+e\s+(?:metti(?:\s+su)?|riproduci|play)\s+(?P<query>.+)$",
    re.IGNORECASE,
)
PLAY = re.compile(r"^(?:metti(?:\s+su)?|riproduci|play)\s+(?P<query>.+)$", re.IGNORECASE)
TV = re.compile(r"\b(?:tv|tele\b|televisore|televisione)\b", re.IGNORECASE)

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


def route(text: str) -> Reply | None:
    """Riconosce i comandi brevi. Restituisce None se serve il modello."""
    command = _clean(text)

    match = OPEN.match(command)
    if match:
        site = match.group("site").lower()
        if site in skills.media.SITES:
            skill = skills.get("open_site")
            return Reply(skill.run({"site": site}), "rules", skill.name)
        return None

    match = PLAY_SPOTIFY.match(command) or PLAY.match(command)
    if match:
        skill = skills.get("spotify_search")
        return Reply(skill.run({"query": match.group("query")}), "rules", skill.name)

    if TV.search(command) and re.search(
        r"\b(?:apri|open|metti(?:\s+su)?|riproduci|play)\b", command, re.IGNORECASE
    ):
        return Reply(
            "Il controllo della TV non è ancora collegato: arriva con la v0.3. "
            "Per ora posso aprire YouTube, Spotify e Netflix sul server.",
            "rules",
        )

    return None


class Agent:
    def __init__(self, config: Config) -> None:
        self.config = config
        self.history: list[dict[str, str]] = []

    def reset(self) -> None:
        self.history.clear()

    async def chat(self, message: str) -> Reply:
        reply = route(message)
        if reply is None:
            reply = await self._ask_model(message)
        self.history.append({"role": "user", "content": message})
        self.history.append({"role": "assistant", "content": reply.text})
        del self.history[:-20]
        return reply

    def _system_prompt(self) -> str:
        listed = ", ".join(skill.name for skill in skills.SKILLS.values())
        return SYSTEM_PROMPT.format(language=self.config.language, skills=listed)

    async def _ask_model(self, message: str) -> Reply:
        payload = {
            "model": self.config.llm_model,
            "stream": False,
            "messages": [{"role": "system", "content": self._system_prompt()}, *self.history, {"role": "user", "content": message}],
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
