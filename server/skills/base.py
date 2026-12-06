"""Una skill è un'azione che l'agente sa fare: un nome, una descrizione, una funzione."""

from __future__ import annotations

from collections.abc import Awaitable
from dataclasses import dataclass
from typing import Any, Callable


@dataclass(frozen=True)
class Skill:
    name: str
    description: str
    run: Callable[[dict[str, Any]], str | Awaitable[str]]
