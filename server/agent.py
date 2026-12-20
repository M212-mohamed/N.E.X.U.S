"""Nucleo dell'agente: i comandi brevi passano da regole, il resto dal modello locale."""

from __future__ import annotations

import inspect
import json
import re
from dataclasses import dataclass
from typing import Any

import httpx

from . import playback, remote, skills, weather
from .clock import date_text, time_text
from .config import Config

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

MEDIA = re.compile(
    r"^(?P<action>metti in pausa|pausa|riprendi|riproduci|play|stop|ferma|avanti|indietro|next|previous)$",
    re.IGNORECASE,
)
DATE = re.compile(
    r"^(?:che\s+giorno\s+(?:è|e'|e|siamo)|che\s+data\s+(?:è|e'|e)|quanti\s+ne\s+abbiamo)"
    r"(?:\s+(?:oggi|adesso))?[\s?.!]*$",
    re.IGNORECASE,
)
TIME = re.compile(
    r"^(?:che\s+or[ae]\s+(?:è|e'|e|sono)|che\s+ore\s+sono|mi\s+dici\s+l'ora|"
    r"che\s+ora\s+abbiamo|ora\s+esatta)[\s?.!]*$",
    re.IGNORECASE,
)
CITY = re.compile(
    r"^(?:sono\s+di|sono\s+a|abito\s+a|vivo\s+a|mi\s+trovo\s+a|"
    r"la\s+mia\s+città\s+è)\s+(?P<city>.+?)[\s?.!]*$",
    re.IGNORECASE,
)
IDENTITY = re.compile(
    r"^(?:chi\s+sei(?:\s+tu)?|chi\s+è|chi\s+e|come\s+ti\s+chiami|"
    r"presentati|cosa\s+sei|cosa\s+sai\s+fare|che\s+cosa\s+sai\s+fare|"
    r"aiuto|help)[\s?.!]*$",
    re.IGNORECASE,
)
IDENTITY_REPLY = (
    "Sono N.E.X.U.S, il tuo assistente locale: lavoro sul mini server di casa e "
    "non mando i tuoi dati fuori. Posso chiacchierare con te, dire ora e meteo, "
    "riprodurre musica, usare la webcam e mandare comandi al secondo PC. "
    "Prova a chiedermi «che ore sono?» oppure «chi sei?»."
)
PLAY_INTENT = re.compile(
    r"\b(?:metti(?:\s+su)?|riproduci|play|ascolta(?:re)?|canzone|brano|"
    r"musica|album|artista|spotify)\b",
    re.IGNORECASE,
)
OPEN_INTENT = re.compile(
    r"\b(?:apri|aprimi|open|vai\s+su|mostra|sito|youtube|netflix|wikipedia|"
    r"github|gmail|twitch|raiplay|instagram|amazon|whatsapp)\b",
    re.IGNORECASE,
)
CITY_STOP = re.compile(
    r"^(?:che|come|quando|dove|perché|perche|cosa|chi|apri|metti|riproduci|"
    r"pausa|riprendi|stop|ferma|aiuto|grazie|cancella|mostra|sì|si|no|ok|"
    r"va\s+bene)\b",
    re.IGNORECASE,
)
WEATHER = re.compile(
    r"^(?:che\s+tempo\s+(?:fa|è|e'|e|c['’]è|ce\s+sta|farà)|"
    r"che\s+meteo\s+(?:fa|è|e'|e|c['’]è)|com['’]è\s+il\s+tempo|"
    r"(?:il\s+)?meteo|mi\s+dici\s+(?:il\s+)?meteo|le\s+previsioni|"
    r"che\s+temperatura\s+fa)"
    r"(?:\s+il\s+meteo)?"
    r"(?:\s+(?:oggi|adesso|ora|stasera|domani))?"
    r"(?:\s+(?:a|ad|in|per|su|di)\s+(?P<city>.+?))?"
    r"(?:\s+(?:oggi|adesso|ora|stasera|domani))?"
    r"[\s?.!]*$",
    re.IGNORECASE,
)
TRAILING_PREP = re.compile(r"\s+(?:su|sul|sulla|sullo|in|nella|nel|alla|della)\s*$", re.IGNORECASE)
REMOTE_WORDS = re.compile(
    r"\b(?:sul|sullo|sulla|al|nel|nella)\s+(?:secondo\s+pc|altro\s+pc|pc|computer|portatile|laptop)\b"
    r"|\b(?:secondo|altro)\s+pc\b",
    re.IGNORECASE,
)
SYSTEM_PROMPT = (
    "Sei N.E.X.U.S, un assistente self-hosted che gira su un mini server di casa. "
    "Rispondi in {language}, in modo breve e concreto. "
    "Hai delle azioni vere (tool): {skills}. Quando la richiesta corrisponde a una di "
    "queste azioni, chiama il tool invece di spiegare. "
    "Se non hai un tool adatto, dillo chiaramente invece di inventare. "
    "Non chiamare i tool della musica o dei siti se l'utente non li chiede. "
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


def _without_trailing_prep(text: str) -> str:
    return TRAILING_PREP.sub("", text).strip()


def _as_city(text: str) -> str | None:
    """La risposta alla domanda «di dove sei?»: «Roma», «sono di Roma», ecc."""
    match = CITY.match(text)
    if match:
        return match.group("city").strip()
    clean = text.strip(" .,!;:?")
    if not clean or len(clean.split()) > 4 or CITY_STOP.match(clean):
        return None
    return clean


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
        self.pending_city = False

    def reset(self) -> None:
        self.history.clear()
        self.pending_city = False

    async def chat(self, message: str) -> Reply:
        cleaned = _clean(message)
        reply = await self._city_answer(cleaned)
        if reply is None:
            reply = await self._route(cleaned)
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
            raise RuntimeError(f"skill «{skill_name}» mancante")
        result = skill.run(args)
        if inspect.isawaitable(result):
            result = await result
        return str(result)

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
        """Comandi destinati al secondo computer: diretti via IP o in coda."""
        if not self._mentions_remote(command):
            return None
        device = self.config.remote_name
        cleaned = _without_trailing_prep(self._without_remote(command))
        direct = bool(self.config.remote_host)

        async def send(action: str, url: str) -> tuple[bool, str]:
            if not direct:
                queued = remote.push(device, action, url)
                return True, f"{queued['queued']} in coda"
            result = await remote.send_direct(
                self.config.remote_host,
                self.config.remote_port,
                self.config.remote_token,
                action,
                url=url,
                server_port=self.config.port,
            )
            return bool(result.get("ok")), str(result.get("error") or result.get("message") or "")

        match = OPEN.match(cleaned)
        if match:
            resolved = skills.media.resolve_site(match.group("site"))
            if resolved is not None:
                label, url = resolved
                ok, detail = await send("open_url", url)
                if not direct:
                    return Reply(
                        f"Mandato {label} a {device} ({detail}): si apre lì.",
                        "rules",
                        "remote_open",
                    )
                if ok:
                    return Reply(
                        f"Fatto: {label} aperto su {device}.", "rules", "remote_open"
                    )
                return Reply(
                    f"Non riesco ad aprire {label} su {device}: {detail}.",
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
            ok, detail = await send("open_url", str(track["url"]))
            if not direct:
                return Reply(
                    f"«{track['title']}» pronto: lo apro su {device} ({detail}).",
                    "rules",
                    "remote_play",
                )
            if ok:
                return Reply(
                    f"«{track['title']}»: lo apro su {device}.", "rules", "remote_play"
                )
            return Reply(
                f"«{track['title']}» è pronto, ma non riesco a mandarlo a {device}: {detail}.",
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

    async def _city_answer(self, text: str) -> Reply | None:
        """Se abbiamo appena chiesto la città, la prossima frase può essere la risposta."""
        if not self.pending_city:
            return None
        city = _as_city(text)
        if city is None:
            self.pending_city = False
            return None
        return await self._city_reply(city)

    async def _city_reply(self, city: str) -> Reply:
        city = re.sub(
            r"\s+(?:per\s+favore|grazie)$", "", city, flags=re.IGNORECASE
        ).strip()
        try:
            text = await weather.report(city, self.config)
        except weather.WeatherUnavailable as exc:
            return Reply(f"{exc} Riprova con «sono di …».", "rules", "weather")
        self.pending_city = False
        weather.save_location(city)
        return Reply(text, "rules", "weather")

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
        return Reply(
            f"Il mini server è headless, quindi non ha un browser da aprire. "
            f"{label} → {url}",
            "rules",
        )

    async def _route(self, command: str) -> Reply | None:
        """Riconosce i comandi brevi. Restituisce None se serve il modello."""
        cleaned = command

        if IDENTITY.match(cleaned):
            return Reply(IDENTITY_REPLY, "rules", "identity")

        reply = await self._remote_command(command)
        if reply is not None:
            return reply

        reply = await self._player_control(cleaned)
        if reply is not None:
            return reply

        match = DATE.match(cleaned)
        if match:
            return Reply(date_text(), "rules", "clock")

        match = TIME.match(cleaned)
        if match:
            return Reply(time_text(), "rules", "clock")

        match = CITY.match(cleaned)
        if match:
            return await self._city_reply(match.group("city").strip())

        match = WEATHER.match(cleaned)
        if match:
            city = (match.group("city") or "").strip()
            city = re.sub(
                r"\s+(?:per\s+favore|grazie)$", "", city, flags=re.IGNORECASE
            ).strip()
            try:
                return Reply(
                    await weather.report(city, self.config), "rules", "weather"
                )
            except weather.CityMissing as exc:
                self.pending_city = True
                return Reply(str(exc), "rules", "weather")
            except weather.WeatherUnavailable as exc:
                return Reply(str(exc), "rules", "weather")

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

    async def _execute_tool(
        self, call: dict[str, Any], user_message: str = ""
    ) -> tuple[str, str]:
        function = call.get("function") or {}
        name = str(function.get("name", ""))
        skill = skills.get(name)
        if skill is None:
            return name, f"errore: la skill «{name}» non esiste"
        # Il modello piccolo a volte chiama un tool a caso: esegui solo se la richiesta c'entra.
        if name in {"media_play", "spotify_search"} and not PLAY_INTENT.search(user_message):
            return name, "non eseguito: l'utente non ha chiesto musica"
        if name == "open_site" and not OPEN_INTENT.search(user_message):
            return name, "non eseguito: l'utente non ha chiesto di aprire un sito"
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
                    name, result = await self._execute_tool(call, message)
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
