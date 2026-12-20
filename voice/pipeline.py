"""Dalla frase trascritta alla risposta: wake word, poi l'agente."""

from __future__ import annotations

from server import agent as agent_module
from . import wakeword


async def command(agent: agent_module.Agent, text: str) -> dict[str, object]:
    """Esegue una frase senza wake word (usata subito dopo «Nexus» da solo)."""
    reply = await agent.chat(text)
    return {
        "matched": True,
        "heard": text,
        "command": text,
        "reply": reply.text,
        "source": reply.source,
    }


async def handle(agent: agent_module.Agent, text: str, wake: str = wakeword.WAKE) -> dict[str, object]:
    matched, command_text = wakeword.find(text, wake)
    if not matched:
        return {"matched": False, "heard": text, "command": "", "reply": "", "source": None}
    if not command_text:
        return {
            "matched": True,
            "heard": text,
            "command": "",
            "reply": "Dimmi.",
            "source": "rules",
        }
    reply = await agent.chat(command_text)
    return {
        "matched": True,
        "heard": text,
        "command": command_text,
        "reply": reply.text,
        "source": reply.source,
    }
