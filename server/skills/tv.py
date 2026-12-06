"""TV LG (webOS) controllata in rete: app, volume, media e accensione."""

from __future__ import annotations

import argparse
import asyncio
import sys
from contextlib import asynccontextmanager
from typing import Any

from .base import Skill

APP_LIST = "com.webos.applicationManager/listLaunchPoints"

MEDIA_ACTIONS = {
    "play": "play",
    "pause": "pause",
    "stop": "stop",
    "fast_forward": "fast_forward",
    "rewind": "rewind",
}


class TvUnavailable(RuntimeError):
    """La TV non è configurata, spenta o non raggiungibile."""


def match_app(name: str, apps: list[dict[str, Any]]) -> str | None:
    """Trova l'id di un'app dal titolo, senza conoscere gli id a memoria."""
    wanted = name.strip().lower()
    if not wanted:
        return None
    for app in apps:
        if str(app.get("title", "")).strip().lower() == wanted:
            return str(app.get("id"))
    for app in apps:
        if wanted in str(app.get("title", "")).lower():
            return str(app.get("id"))
    return None


class LgTv:
    def __init__(
        self,
        host: str,
        client_key: str = "",
        mac: str = "",
        timeout: float = 5.0,
    ) -> None:
        self.host = host.strip()
        self.client_key = client_key.strip()
        self.mac = mac.strip()
        self.timeout = timeout

    @property
    def configured(self) -> bool:
        return bool(self.host)

    def _needs_config(self) -> str:
        return (
            "La TV non è configurata: metti host e client_key in config/nexus.toml "
            "sotto [tv]. Per ottenerli: python -m server.skills.tv pair <ip-della-tv>"
        )

    async def _open(self):
        if not self.configured:
            raise TvUnavailable(self._needs_config())
        try:
            import aiohttp
            from aiowebostv import WebOsClient
        except ImportError as exc:
            raise TvUnavailable(
                "aiowebostv non installato: pip install -r requirements-tv.txt"
            ) from exc

        session = aiohttp.ClientSession()
        client = WebOsClient(
            self.host,
            self.client_key or None,
            connect_timeout=self.timeout,
            client_session=session,
        )
        try:
            await client.connect()
        except Exception as exc:
            await session.close()
            raise TvUnavailable(
                f"TV non raggiungibile su {self.host}: {exc}. "
                "Controlla che sia accesa e che «TV On With Mobile» / «LG Connect Apps» sia attivo."
            ) from exc
        return client, session

    @asynccontextmanager
    async def _connected(self):
        client, session = await self._open()
        try:
            yield client
        finally:
            try:
                await client.disconnect()
            except Exception:
                pass
            await session.close()

    async def launch(self, name: str) -> str:
        async with self._connected() as client:
            try:
                payload = await client.request(APP_LIST)
                apps = payload.get("launchPoints", [])
                app_id = match_app(name, apps)
                if app_id is None:
                    titles = sorted({str(app.get("title")) for app in apps if app.get("title")})
                    raise TvUnavailable(
                        f"«{name}» non è tra le app della TV. Disponibili: {', '.join(titles[:15])}"
                    )
                await client.launch_app(app_id)
                return f"Ho aperto {name} sulla TV."
            except TvUnavailable:
                raise
            except Exception as exc:
                raise TvUnavailable(f"la TV ha rifiutato il comando: {exc}") from exc

    async def media(self, action: str) -> str:
        method_name = MEDIA_ACTIONS.get(action)
        if method_name is None:
            raise TvUnavailable(f"comando media sconosciuto: {action}")
        async with self._connected() as client:
            try:
                await getattr(client, method_name)()
                return f"Comando «{action}» inviato alla TV."
            except Exception as exc:
                raise TvUnavailable(f"la TV ha rifiutato il comando: {exc}") from exc

    async def volume(self, action: str) -> str:
        async with self._connected() as client:
            try:
                if action == "up":
                    await client.volume_up()
                    return "Ho alzato il volume della TV."
                if action == "down":
                    await client.volume_down()
                    return "Ho abbassato il volume della TV."
                if action == "mute":
                    await client.set_mute(True)
                    return "TV in muto."
                if action == "unmute":
                    await client.set_mute(False)
                    return "Ho tolto il muto alla TV."
                raise TvUnavailable(f"comando volume sconosciuto: {action}")
            except TvUnavailable:
                raise
            except Exception as exc:
                raise TvUnavailable(f"la TV ha rifiutato il comando: {exc}") from exc

    async def power(self, action: str) -> str:
        if not self.configured:
            raise TvUnavailable(self._needs_config())

        if action == "on":
            try:
                import aiohttp
                from aiowebostv import WebOsClient
            except ImportError as exc:
                raise TvUnavailable(
                    "aiowebostv non installato: pip install -r requirements-tv.txt"
                ) from exc
            session = aiohttp.ClientSession()
            client = WebOsClient(
                self.host,
                self.client_key or None,
                connect_timeout=self.timeout,
                client_session=session,
            )
            try:
                await client.turn_on([self.mac] if self.mac else None)
            except Exception as exc:
                raise TvUnavailable(
                    f"Accensione non riuscita: {exc}. "
                    "Serve il MAC della TV e «TV On With Mobile» attivo."
                ) from exc
            finally:
                await session.close()
            return "Ho acceso la TV."

        async with self._connected() as client:
            try:
                await client.power_off()
                return "Ho spento la TV."
            except Exception as exc:
                raise TvUnavailable(f"la TV ha rifiutato il comando: {exc}") from exc


def controller() -> LgTv:
    from server.config import load_config

    config = load_config()
    return LgTv(config.tv_host, config.tv_client_key, config.tv_mac)


async def _run_launch(args: dict[str, Any]) -> str:
    return await controller().launch(str(args["app"]))


async def _run_media(args: dict[str, Any]) -> str:
    return await controller().media(str(args["action"]))


async def _run_volume(args: dict[str, Any]) -> str:
    return await controller().volume(str(args["action"]))


async def _run_power(args: dict[str, Any]) -> str:
    return await controller().power(str(args["action"]))


tv_launch = Skill(
    name="tv_launch",
    description="Apre un'app sulla TV LG (Netflix, YouTube, Spotify, Prime Video…).",
    run=_run_launch,
    parameters={
        "type": "object",
        "properties": {
            "app": {"type": "string", "description": "Nome dell'app, es. Netflix"}
        },
        "required": ["app"],
    },
)

tv_media = Skill(
    name="tv_media",
    description="Manda play, pausa, stop, avanti o indietro alla TV.",
    run=_run_media,
    parameters={
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": list(MEDIA_ACTIONS),
                "description": "Comando di trasporto",
            }
        },
        "required": ["action"],
    },
)

tv_volume = Skill(
    name="tv_volume",
    description="Alza, abbassa o mette in muto il volume della TV.",
    run=_run_volume,
    parameters={
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["up", "down", "mute", "unmute"],
                "description": "Azione sul volume",
            }
        },
        "required": ["action"],
    },
)

tv_power = Skill(
    name="tv_power",
    description="Accende o spegne la TV.",
    run=_run_power,
    parameters={
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["on", "off"],
                "description": "on per accendere, off per spegnere",
            }
        },
        "required": ["action"],
    },
)

TV_SKILLS = [tv_launch, tv_media, tv_volume, tv_power]


async def _pair(host: str) -> None:
    import aiohttp
    from aiowebostv import WebOsClient

    session = aiohttp.ClientSession()
    client = WebOsClient(host, None, connect_timeout=30, client_session=session)
    try:
        print(f"Connessione a {host}: conferma la richiesta sul televisore…")
        await client.connect()
        print()
        print("Aggiungi queste righe a config/nexus.toml:")
        print()
        print("[tv]")
        print(f'host = "{host}"')
        print(f'client_key = "{client.client_key}"')
        macs = list(client.mac_addresses.values()) if client.mac_addresses else []
        print(f'mac = "{macs[0] if macs else ""}"')
        await client.disconnect()
    finally:
        await session.close()


async def _list_apps(host: str) -> None:
    tv = LgTv(host)
    async with tv._connected() as client:
        payload = await client.request(APP_LIST)
        for app in sorted(payload.get("launchPoints", []), key=lambda a: str(a.get("title", ""))):
            print(f"{app.get('id'):40} {app.get('title')}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Comandi per la TV LG.")
    parser.add_argument("command", choices=["pair", "apps"])
    parser.add_argument("host", help="indirizzo IP della TV, es. 192.168.1.50")
    args = parser.parse_args(argv)

    if args.command == "pair":
        asyncio.run(_pair(args.host))
    else:
        asyncio.run(_list_apps(args.host))
    return 0


if __name__ == "__main__":
    sys.exit(main())
