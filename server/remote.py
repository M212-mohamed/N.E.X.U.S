"""Comandi per il secondo computer.

Due modi:
- diretto: il server manda il comando all'IP del secondo PC, dove gira il
  ricevitore (client/nexus_client.py --listen);
- in coda: il comando aspetta e il client (pagina /remote o Python) lo ritira.

Il secondo PC può solo aprire link http/https e mostrare notifiche: niente
tastiera, mouse, file o schermo.
"""

from __future__ import annotations

import socket
import threading
import uuid
from collections import deque
from typing import Any
from urllib.parse import urlparse

import httpx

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


def _host_for_url(host: str) -> str:
    if ":" in host and not host.startswith("["):
        return f"[{host}]"
    return host


def _local_ip_for(host: str, port: int) -> str:
    """IP di questo server sulla scheda di rete che porta al secondo PC."""
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    try:
        with socket.socket(family, socket.SOCK_DGRAM) as sock:
            sock.settimeout(1.0)
            sock.connect((host, port))
            ip = str(sock.getsockname()[0])
    except OSError:
        return ""
    if ":" in ip and not ip.startswith("["):
        return f"[{ip}]"
    return ip


def _absolute(url: str, host: str, port: int, server_port: int) -> str:
    """Trasforma un URL locale del server (es. /api/media/audio/x.m4a) in URL completo."""
    if urlparse(url).scheme in ("http", "https"):
        return url
    ip = _local_ip_for(host, port)
    if not ip:
        return url
    return f"http://{ip}:{server_port}/{url.lstrip('/')}"


async def send_direct(
    host: str,
    port: int,
    token: str,
    action: str,
    url: str = "",
    text: str = "",
    server_port: int = 3000,
    timeout: float = 6.0,
) -> dict[str, Any]:
    """Manda il comando al ricevitore acceso sul secondo PC."""
    target = f"http://{_host_for_url(host)}:{port}/command"
    payload = {
        "action": action,
        "url": _absolute(url, host, port, server_port) if action == "open_url" else "",
        "text": text,
    }
    headers = {"Content-Type": "application/json"}
    if token:
        headers["X-Nexus-Token"] = token
    try:
        async with httpx.AsyncClient(timeout=timeout, trust_env=False) as client:
            response = await client.post(target, json=payload, headers=headers)
    except httpx.TimeoutException:
        return {"ok": False, "error": f"il secondo PC non risponde su {host}:{port}"}
    except httpx.HTTPError:
        return {"ok": False, "error": f"secondo PC non raggiungibile su {host}:{port}"}
    try:
        data = response.json()
    except ValueError:
        data = {}
    if response.status_code == 401:
        return {
            "ok": False,
            "error": "token errato: usa lo stesso token nelle impostazioni e con --token",
        }
    if response.status_code >= 400 or not data.get("ok"):
        error = data.get("error") or f"il secondo PC ha risposto {response.status_code}"
        return {"ok": False, "error": str(error)}
    return {"ok": True, "message": str(data.get("message") or "fatto")}
