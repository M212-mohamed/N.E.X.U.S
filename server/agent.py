"""Nucleo dell'agente: i comandi brevi passano da regole, il resto dal modello locale."""

from __future__ import annotations

import inspect
import json
import re
from dataclasses import dataclass
from typing import Any

import httpx

from . import playback, remote, skills
from .config import Config
from .skills.tv import TvUnavailable

WAKE = re.compile(r"^\s*(?:hey\s+|ok\s+)?n\.?e\.?x\.?u\.?s\b[\s,!:.]*", re.IGNORECASE)
OPEN = re.compile(r"^(?:apri|aprimi|open)\s+(?P<site>[\wàèéìòù.]+)\s*$", re.IGNORECASE)
PLAY_SPOTIFY = re.compile(
    r"^(?:apri|open)\s+spotify\s+e\s+(?:metti(?:\s+su)?|riproduci|play)\s+(?P<query>.+)$",
    re.IGNORECASE,
)
PLAY = re.compile(r"^(?:metti(?:\s+su)?|riproduci|play)\s+(?P<query>.+)$", re.IGNORECASE)
FILLER = re.compile(
    r"^(?:qualcosa\s+(?:di|dei|degli|delle|del)|un po'?\s+di|della musica\s+(?:di|dei)|"
    r"musica\s+(?:di|dei)|una canzone\s+(?:di|dei)|la canzone|il brano)\s+",
    re.IGNORECASE,
)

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
VOLUME_SET = re.compile(
    r"^(?:metti|porta|imposta)\s+(?:il\s+)?volume\s+(?:a|al)\s+(?P<level>\d{1,3})$"
    r"|^volume\s+(?P<bare>\d{1,3})$",
    re.IGNORECASE,
)
VOLUME_STEP = re.compile(
    r"^(?P<dir>alza|aumenta|abbassa|diminuisci)\s+(?:il\s+)?volume\s+di\s+(?P<steps>\d{1,2})$",
    re.IGNORECASE,
)
CHANNEL_STEP = re.compile(
    r"^(?:il\s+)?canale\s+(?P<dir>successivo|prossimo|precedente|prec)$", re.IGNORECASE
)
CHANNEL_NUM = re.compile(
    r"^(?:vai\s+al\s+|metti\s+(?:il\s+)?)?canale\s+(?P<num>\d{1,3})$", re.IGNORECASE
)
INPUT = re.compile(
    r"^(?:passa|vai|metti|porta|switch)\s+(?:su|a|ad|al|alla|all['’]?|nell['’]?)?\s*"
    r"(?:l['’]\s*)?(?:ingresso|sorgente|input)?\s*"
    r"(?P<src>hdmi\s*\d{1,2}|av\s*\d?|antenna|digitale|usb\s*\d?)$",
    re.IGNORECASE,
)
MUTE = re.compile(r"^(?:muto|silenzio|muta)$", re.IGNORECASE)
UNMUTE = re.compile(r"^(?:togli il muto|smuta)$", re.IGNORECASE)
TRAILING_PREP = re.compile(r"\s+(?:su|sul|sulla|sullo|in|nella|nel|alla|della)\s*$", re.IGNORECASE)
REMOTE_WORDS = re.compile(
    r"\b(?:sul|sullo|sulla|al|nel|nella)\s+(?:secondo\s+pc|altro\s+pc|pc|computer|portatile|laptop)\b"
    r"|\b(?:secondo|altro)\s+pc\b",
    re.IGNORECASE,
)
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
    "Hai delle azioni vere (tool): {skills}. Quando la richiesta corrisponde a una di "
    "queste azioni, chiama il tool invece di spiegare. "
    "Se non hai un tool adatto, dillo chiaramente invece di inventare. "
    "Il server è headless: non ha un browser da aprire."
)

OFFLINE = (
    "Il modello locale non risponde: avvia Ollama (`ollama serve`) "
    "e scarica il modello con `ollama pull {model}`. "
    "Nel frattempo funzionano i comandi rapidi, per esempio «apri YouTube»."
)


@dataclass
class Reply:
    text: str
    source: str  # "rules", "model" oppure "offline"
    skill: str | None = None
    audio: str | None = None


def _clean(text: str) -> str:
    return WAKE.sub("", text).strip()


def _without_tv(text: str) -> str:
    stripped = re.sub(r"\s+", " ", TV_WORD.sub(" ", text)).strip()
    return LEADING_PREP.sub("", stripped).strip()


def _without_trailing_prep(text: str) -> str:
    return TRAILING_PREP.sub("", text).strip()


def _tool_arguments(call: dict[str, Any]) -> dict[str, Any]:
    args = (call.get("function") or {}).get("arguments") or {}
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except ValueError:
            return {}
    return args if isinstance(args, dict) else {}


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

    def _mentions_remote(self, command: str) -> bool:
        if self.config.remote_name and re.search(
            rf"\b{re.escape(self.config.remote_name)}\b", command, re.IGNORECASE
        ):
            return True
        return bool(REMOTE_WORDS.search(command))

    def _without_remote(self, command: str) -> str:
        cleaned = REMOTE_WORDS.sub(" ", command)
        if self.config.remote_name:
            cleaned = re.sub(
                rf"\b{re.escape(self.config.remote_name)}\b", " ", cleaned, flags=re.IGNORECASE
            )
        return re.sub(r"\s+", " ", cleaned).strip()

    async def _remote_command(self, command: str) -> Reply | None:
        """Comandi destinati al secondo computer, eseguiti dal suo client."""
        if not self._mentions_remote(command):
            return None
        device = self.config.remote_name
        cleaned = _without_trailing_prep(self._without_remote(command))

        match = OPEN.match(cleaned)
        if match:
            resolved = skills.media.resolve_site(match.group("site"))
            if resolved is not None:
                label, url = resolved
                queued = remote.push(device, "open_url", url)
                return Reply(
                    f"Mandato {label} a {device} ({queued['queued']} in coda): si apre lì.",
                    "rules",
                    "remote_open",
                )

        match = PLAY_SPOTIFY.match(cleaned) or PLAY.match(cleaned)
        if match:
            query = FILLER.sub("", match.group("query")).strip() or match.group("query")
            try:
                track = await playback.prepare(
                    query, self.config.media_cookies, self.config.media_max_seconds
                )
            except playback.PlaybackUnavailable as exc:
                return Reply(str(exc), "rules")
            queued = remote.push(device, "open_url", str(track["url"]))
            return Reply(
                f"«{track['title']}» pronto: lo apro su {device} ({queued['queued']} in coda).",
                "rules",
                "remote_play",
            )

        return None

    async def _player_control(self, command: str) -> Reply | None:
        """Comandi per il player del browser, se c'è della musica in coda."""
        if not playback.active():
            return None
        action = None
        if re.match(r"^(?:pausa|metti in pausa)$", command, re.IGNORECASE):
            action = "pause"
        elif re.match(r"^(?:riprendi|riproduci|play)$", command, re.IGNORECASE):
            action = "play"
        elif re.match(r"^(?:avanti|next|prossimo|prossima)$", command, re.IGNORECASE):
            action = "next"
        elif re.match(r"^(?:indietro|previous|precedente)$", command, re.IGNORECASE):
            action = "previous"
        elif re.match(
            r"^(?:stop|ferma|ferma la musica|spegni la musica)$", command, re.IGNORECASE
        ):
            action = "stop"
        if action is None:
            return None
        try:
            return Reply(playback.control(action), "rules", "media_play")
        except playback.PlaybackUnavailable as exc:
            return Reply(str(exc), "rules", "media_play")

    async def _tv_control(self, command: str) -> Reply | None:
        source = INPUT.match(command)
        if source:
            wanted = re.sub(r"\s+", " ", source.group("src").strip())
            return await self._tv("tv_input", {"source": wanted})
        volume_set = VOLUME_SET.match(command)
        if volume_set:
            level = int(volume_set.group("level") or volume_set.group("bare"))
            return await self._tv("tv_volume", {"action": "set", "level": level})
        volume_step = VOLUME_STEP.match(command)
        if volume_step:
            direction = volume_step.group("dir").lower()
            action = "raise" if direction in ("alza", "aumenta") else "lower"
            steps = int(volume_step.group("steps"))
            return await self._tv("tv_volume", {"action": action, "steps": steps})
        channel_step = CHANNEL_STEP.match(command)
        if channel_step:
            action = "up" if channel_step.group("dir").lower() in ("successivo", "prossimo") else "down"
            return await self._tv("tv_channel", {"action": action})
        channel_num = CHANNEL_NUM.match(command)
        if channel_num:
            return await self._tv("tv_channel", {"action": "set", "channel": channel_num.group("num")})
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

    async def _open_site(self, site: str) -> Reply:
        resolved = skills.media.resolve_site(site)
        if resolved is None:
            return Reply(
                f"Non conosco «{site}»: dimmi un dominio, per esempio «apri wikipedia.org».",
                "rules",
            )
        label, url = resolved
        if skills.media.browser_available():
            return Reply(await self._call("open_site", {"site": site}), "rules", "open_site")
        # La TV apre le sue app, non i siti: vale solo per i nomi noti.
        if self.config.tv_host and site in skills.media.SITES:
            return await self._tv("tv_launch", {"app": label})
        return Reply(
            f"Il mini server è headless, quindi non ha un browser da aprire. "
            f"{label} → {url}",
            "rules",
        )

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

        reply = await self._remote_command(command)
        if reply is not None:
            return reply

        reply = await self._player_control(cleaned)
        if reply is not None:
            return reply

        # Volume e canale sono parole della TV: vanno riconosciute anche senza
        # host configurato, così la risposta è «TV non configurata» e non una
        # ricerca musicale o il modello. I tasti di trasporto (pausa/avanti)
        # restano legati al player e alla TV solo se questa è configurata.
        tv_only = any(
            pattern.match(cleaned)
            for pattern in (
                INPUT,
                VOLUME_SET,
                VOLUME_STEP,
                VOLUME_UP,
                VOLUME_DOWN,
                MUTE,
                UNMUTE,
                CHANNEL_STEP,
                CHANNEL_NUM,
            )
        )
        if self.config.tv_host or tv_only:
            reply = await self._tv_control(cleaned)
            if reply is not None:
                return reply

        match = OPEN.match(cleaned)
        if match:
            site = match.group("site").lower()
            if skills.media.resolve_site(site) is not None:
                return await self._open_site(site)
            return None

        match = PLAY_SPOTIFY.match(cleaned) or PLAY.match(cleaned)
        if match:
            query = FILLER.sub("", match.group("query")).strip() or match.group("query")
            if self.config.media_enabled:
                try:
                    result = await playback.prepare(
                        query, self.config.media_cookies, self.config.media_max_seconds
                    )
                    playback.start(result)
                    return Reply(
                        f"Riproduco «{result['title']}».",
                        "rules",
                        "media_play",
                        audio=result["url"],
                    )
                except playback.PlaybackUnavailable as exc:
                    fallback = await self._call("spotify_search", {"query": query})
                    return Reply(f"{exc} Intanto: {fallback}", "rules", "spotify_search")
            return Reply(
                await self._call("spotify_search", {"query": query}),
                "rules",
                "spotify_search",
            )

        return None

    # --- modello locale e tool calling ----------------------------------

    def _system_prompt(self) -> str:
        listed = ", ".join(skill.name for skill in skills.SKILLS.values())
        return SYSTEM_PROMPT.format(language=self.config.language, skills=listed)

    def _tools(self) -> list[dict[str, Any]]:
        return [
            {
                "type": "function",
                "function": {
                    "name": skill.name,
                    "description": skill.description,
                    "parameters": skill.parameters or {"type": "object", "properties": {}},
                },
            }
            for skill in skills.SKILLS.values()
        ]

    async def _ollama(self, messages: list[dict[str, Any]]) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.config.llm_model,
            "stream": False,
            "messages": messages,
            "tools": self._tools(),
            # Qwen ragiona prima di rispondere: per un assistente vocale la
            # latenza conta, quindi il thinking resta spento di default.
            "think": self.config.llm_think,
            "options": {
                "temperature": 0.3,
                "num_ctx": self.config.llm_num_ctx,
                # Risposte brevi: su un Celeron ogni token costa.
                "num_predict": self.config.llm_num_predict,
            },
        }
        if self.config.llm_num_thread > 0:
            payload["options"]["num_thread"] = self.config.llm_num_thread
        async with httpx.AsyncClient(timeout=self.config.llm_timeout) as client:
            response = await client.post(f"{self.config.llm_base_url}/api/chat", json=payload)
            response.raise_for_status()
            return response.json().get("message") or {}

    async def _execute_tool(self, call: dict[str, Any]) -> tuple[str, str]:
        function = call.get("function") or {}
        name = str(function.get("name", ""))
        skill = skills.get(name)
        if skill is None:
            return name, f"errore: la skill «{name}» non esiste"
        if skill.confirm and not self.config.allow_destructive:
            return name, (
                f"«{name}» richiede una conferma: imposta allow_destructive = true in config/nexus.toml"
            )
        try:
            result = skill.run(_tool_arguments(call))
            if inspect.isawaitable(result):
                result = await result
            return name, str(result)
        except Exception as exc:
            return name, f"errore in «{name}»: {exc}"

    async def _ask_model(self, message: str) -> Reply:
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": self._system_prompt()},
            *self.history,
            {"role": "user", "content": message},
        ]
        used: str | None = None
        try:
            data = await self._ollama(messages)
            for _ in range(3):
                calls = data.get("tool_calls") or []
                if not calls:
                    break
                messages.append(
                    {
                        "role": "assistant",
                        "content": data.get("content") or "",
                        "tool_calls": calls,
                    }
                )
                for call in calls:
                    name, result = await self._execute_tool(call)
                    used = used or name
                    messages.append({"role": "tool", "content": result, "tool_name": name})
                data = await self._ollama(messages)
            text = str(data.get("content") or "").strip()
            if not text and used:
                text = "Fatto."
            audio = None
            if used == "media_play":
                track = playback.last()
                audio = str(track["url"]) if track else None
            return Reply(text, "model", used, audio)
        except (httpx.HTTPError, KeyError, ValueError):
            return Reply(OFFLINE.format(model=self.config.llm_model), "offline")
