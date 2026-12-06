"""Comandi in coda per i client installati sugli altri computer.

Il server non può aprire una finestra su un'altra macchina: lascia il comando
in coda e il client su quel computer lo ritira e lo esegue.
"""

from __future__ import annotations

import threading
import uuid
from collections import deque
from typing import Any

MAX_QUEUE = 20
_queues: dict[str, deque[dict[str, Any]]] = {}
_last: dict[str, dict[str, Any]] = {}
_lock = threading.Lock()


def push(device: str, action: str, url: str = "", text: str = "") -> dict[str, Any]:
    item = {"id": uuid.uuid4().hex[:12], "action": action, "url": url, "text": text}
    with _lock:
        queue = _queues.setdefault(device, deque(maxlen=MAX_QUEUE))
        queue.append(item)
        depth = len(queue)
    return {"id": item["id"], "queued": depth}


def next_for(device: str) -> dict[str, Any] | None:
    with _lock:
        queue = _queues.get(device)
        if not queue:
            return None
        return queue.popleft()


def acknowledge(device: str, command_id: str, ok: bool, error: str = "") -> None:
    with _lock:
        _last[device] = {"id": command_id, "ok": ok, "error": error}


def status(device: str) -> dict[str, Any]:
    with _lock:
        return {
            "device": device,
            "queued": len(_queues.get(device, ())),
            "last": dict(_last.get(device, {})),
        }
