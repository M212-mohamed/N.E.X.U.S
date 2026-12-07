"""Caricamento della configurazione: config/nexus.toml, con default sensati."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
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
    allow_destructive: bool = False
    media_enabled: bool = True
    media_cookies: str = ""
    media_max_seconds: int = 900
    remote_name: str = "pc2"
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
        allow_destructive=bool(data.get("agent", {}).get("allow_destructive", default.allow_destructive)),
        media_enabled=bool(media.get("enabled", default.media_enabled)),
        media_cookies=str(media.get("cookies_file", default.media_cookies)),
        media_max_seconds=int(media.get("max_seconds", default.media_max_seconds)),
        remote_name=str(remote.get("name", default.remote_name)),
        remote_token=str(remote.get("token", default.remote_token)),
    )
