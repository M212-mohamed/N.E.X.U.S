"""Dalla frase trascritta alla risposta: wake word, poi l'agente."""

from __future__ import annotations

from server import agent as agent_module
from . import wakeword


async def handle(agent: agent_module.Agent, text: str, wake: str = wakeword.WAKE) -> dict[str, object]:
    matched, command = wakeword.find(text, wake)
    if not matched:
        return {"matched": False, "heard": text, "command": "", "reply": "", "source": None}
    if not command:
        return {
            "matched": True,
            "heard": text,
            "command": "",
            "reply": "Dimmi.",
            "source": "rules",
        }
    reply = await agent.chat(command)
    return {
        "matched": True,
        "heard": text,
        "command": command,
        "reply": reply.text,
        "source": reply.source,
    }
