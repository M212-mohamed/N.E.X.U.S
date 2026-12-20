"""Caricamento della configurazione: config/nexus.toml, con default sensati."""

from __future__ import annotations

import json
import os
import re
import tomllib
from dataclasses import dataclass, replace
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG_DIR = ROOT / "config"
EXAMPLE_PATH = CONFIG_DIR / "nexus.example.toml"


@dataclass(frozen=True)
class Config:
    host: str = "0.0.0.0"
    port: int = 3000
    llm_base_url: str = "http://localhost:11434"
    llm_model: str = "qwen3:1.7b"
    llm_think: bool = False
    llm_num_ctx: int = 4096
    llm_num_thread: int = 0
    llm_num_predict: int = 192
    llm_timeout: float = 300.0
    language: str = "it"
    voice_enabled: bool = False
    voice_device: str = ""
    wake_word: str = "nexus"
    stt_model: str = "tiny"
    stt_language: str = "it"
    stt_prompt: str = ""
    silence_seconds: float = 1.2
    max_utterance_seconds: float = 12.0
    energy_threshold: float = 0.012
    tts_enabled: bool = False
    tts_voice: str = "it_IT-riccardo-x_low"
    tts_speed: float = 1.0
    camera_enabled: bool = True
    camera_device: str = "/dev/video0"
    camera_width: int = 640
    camera_height: int = 480
    camera_fps: int = 8
    camera_record_fps: int = 15
    camera_max_record_seconds: int = 600
    weather_location: str = ""
    weather_timeout: float = 8.0
    allow_destructive: bool = False
    media_enabled: bool = True
    media_cookies: str = ""
    media_max_seconds: int = 900
    remote_name: str = "pc2"
    remote_host: str = ""
    remote_port: int = 8765
    remote_token: str = ""


def config_path() -> Path:
    """NEXUS_CONFIG ha la precedenza, poi config/nexus.toml, poi l'esempio."""
    override = os.environ.get("NEXUS_CONFIG")
    if override:
        return Path(override).expanduser()
    user_config = CONFIG_DIR / "nexus.toml"
    return user_config if user_config.exists() else EXAMPLE_PATH


def load_config(path: Path | None = None) -> Config:
    path = path or config_path()
    if not path.exists():
        return Config()

    data = tomllib.loads(path.read_text(encoding="utf-8"))
    server = data.get("server", {})
    llm = data.get("llm", {})
    voice = data.get("voice", {})
    camera = data.get("camera", {})
    weather = data.get("weather", {})
    media = data.get("media", {})
    remote = data.get("remote", {})
    default = Config()
    return Config(
        host=str(server.get("host", default.host)),
        port=int(server.get("port", default.port)),
        llm_base_url=str(llm.get("base_url", default.llm_base_url)).rstrip("/"),
        llm_model=str(llm.get("model", default.llm_model)),
        llm_think=bool(llm.get("think", default.llm_think)),
        llm_num_ctx=int(llm.get("num_ctx", default.llm_num_ctx)),
        llm_num_thread=int(llm.get("num_thread", default.llm_num_thread)),
        llm_num_predict=int(llm.get("num_predict", default.llm_num_predict)),
        llm_timeout=float(llm.get("timeout", default.llm_timeout)),
        language=str(llm.get("language", default.language)),
        voice_enabled=bool(voice.get("enabled", default.voice_enabled)),
        voice_device=str(voice.get("device", default.voice_device)).strip(),
        wake_word=str(voice.get("wake_word", default.wake_word)),
        stt_model=str(voice.get("stt_model", default.stt_model)),
        stt_language=str(voice.get("stt_language", default.stt_language)),
        stt_prompt=str(voice.get("stt_prompt", default.stt_prompt)),
        silence_seconds=float(voice.get("silence_seconds", default.silence_seconds)),
        max_utterance_seconds=float(
            voice.get("max_utterance_seconds", default.max_utterance_seconds)
        ),
        energy_threshold=float(voice.get("energy_threshold", default.energy_threshold)),
        tts_enabled=bool(voice.get("tts_enabled", default.tts_enabled)),
        tts_voice=str(voice.get("tts_voice", default.tts_voice)),
        tts_speed=float(voice.get("tts_speed", default.tts_speed)),
        camera_enabled=bool(camera.get("enabled", default.camera_enabled)),
        camera_device=str(camera.get("device", default.camera_device)),
        camera_width=int(camera.get("width", default.camera_width)),
        camera_height=int(camera.get("height", default.camera_height)),
        camera_fps=int(camera.get("fps", default.camera_fps)),
        camera_record_fps=int(camera.get("record_fps", default.camera_record_fps)),
        camera_max_record_seconds=int(
            camera.get("max_record_seconds", default.camera_max_record_seconds)
        ),
        weather_location=str(weather.get("location", default.weather_location)),
        weather_timeout=float(weather.get("timeout", default.weather_timeout)),
        allow_destructive=bool(data.get("agent", {}).get("allow_destructive", default.allow_destructive)),
        media_enabled=bool(media.get("enabled", default.media_enabled)),
        media_cookies=str(media.get("cookies_file", default.media_cookies)),
        media_max_seconds=int(media.get("max_seconds", default.media_max_seconds)),
        remote_name=str(remote.get("name", default.remote_name)),
        remote_host=str(remote.get("host", default.remote_host)).strip(),
        remote_port=int(remote.get("port", default.remote_port)),
        remote_token=str(remote.get("token", default.remote_token)),
    )


def user_config_path() -> Path:
    """Il file da scrivere quando si salvano le impostazioni."""
    override = os.environ.get("NEXUS_CONFIG")
    if override:
        return Path(override).expanduser()
    return CONFIG_DIR / "nexus.toml"


def remote_public(cfg: Config) -> dict[str, object]:
    """Stato del secondo PC da mostrare nella chat, senza rivelare il token."""
    return {
        "name": cfg.remote_name,
        "host": cfg.remote_host,
        "port": cfg.remote_port,
        "token_set": bool(cfg.remote_token),
        "mode": "direct" if cfg.remote_host else "queue",
    }


def _toml_string(value: str) -> str:
    return json.dumps(value, ensure_ascii=False)


def _set_remote_values(text: str, values: list[tuple[str, str]]) -> str:
    """Cambia solo le chiavi di [remote], lasciando intatto il resto del file."""
    lines = text.splitlines()
    out: list[str] = []
    section = ""
    remote_found = False
    seen: set[str] = set()

    def flush_missing() -> None:
        for key, rendered in values:
            if key not in seen:
                out.append(f"{key} = {rendered}")

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            if section == "remote":
                flush_missing()
            section = stripped[1:-1].strip()
            seen = set()
            if section == "remote":
                remote_found = True
            out.append(line)
            continue
        if section == "remote":
            for key, rendered in values:
                if re.match(rf"^{re.escape(key)}\s*=", stripped):
                    out.append(f"{key} = {rendered}")
                    seen.add(key)
                    break
            else:
                out.append(line)
        else:
            out.append(line)

    if section == "remote":
        flush_missing()
    if not remote_found:
        if out and out[-1].strip():
            out.append("")
        out.append("[remote]")
        for key, rendered in values:
            out.append(f"{key} = {rendered}")
    return "\n".join(out) + "\n"


def update_remote_settings(
    host: str,
    port: int = 8765,
    token: str = "",
    clear_token: bool = False,
    name: str | None = None,
) -> Config:
    """Aggiorna [remote] nel file di configurazione e restituisce la config nuova."""
    current = load_config()
    raw_input = host.strip()
    raw_host = raw_input
    if raw_host.startswith(("http://", "https://")):
        raw_host = raw_host.split("://", 1)[1]
    raw_host = raw_host.split("/", 1)[0].strip()
    if raw_input and not raw_host:
        raise ValueError("IP non valido: usa un indirizzo come 192.168.1.50")
    if raw_host:
        match = re.fullmatch(r"([^:\[\]]+):(\d+)", raw_host)
        if match:
            raw_host = match.group(1)
            port = int(match.group(2))
        elif raw_host.startswith("[") and raw_host.endswith("]"):
            raw_host = raw_host[1:-1]
        if ":" in raw_host:
            if raw_host.count(":") < 2 or not re.fullmatch(r"[0-9A-Fa-f:]+", raw_host):
                raise ValueError("IP non valido: usa un indirizzo come 192.168.1.50")
        elif not re.fullmatch(r"[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?", raw_host):
            raise ValueError("IP non valido: usa un indirizzo come 192.168.1.50")
    if not 1 <= int(port) <= 65535:
        raise ValueError("Porta non valida: usa un numero tra 1 e 65535.")
    new_token = "" if clear_token else (token.strip() or current.remote_token)
    new_name = (name or "").strip() or current.remote_name or "pc2"

    target = user_config_path()
    base = target if target.exists() else config_path()
    text = base.read_text(encoding="utf-8") if base.exists() else ""
    updated = _set_remote_values(
        text,
        [
            ("name", _toml_string(new_name)),
            ("host", _toml_string(raw_host)),
            ("port", str(int(port))),
            ("token", _toml_string(new_token)),
        ],
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_name(target.name + ".tmp")
    temp.write_text(updated, encoding="utf-8")
    temp.replace(target)
    return replace(
        current,
        remote_name=new_name,
        remote_host=raw_host,
        remote_port=int(port),
        remote_token=new_token,
    )
