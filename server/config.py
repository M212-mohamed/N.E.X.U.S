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
    llm_model: str = "llama3.2"
    language: str = "it"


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
    default = Config()
    return Config(
        host=str(server.get("host", default.host)),
        port=int(server.get("port", default.port)),
        llm_base_url=str(llm.get("base_url", default.llm_base_url)).rstrip("/"),
        llm_model=str(llm.get("model", default.llm_model)),
        language=str(llm.get("language", default.language)),
    )
