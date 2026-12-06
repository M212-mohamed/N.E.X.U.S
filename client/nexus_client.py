"""Client per un secondo computer.

Gira uguale su Linux, Windows e macOS (solo libreria standard): interroga il
mini server, ritira i comandi e apre gli URL su questa macchina.

    python nexus_client.py --server http://192.168.1.50:3000 --device pc2
    python nexus_client.py --server http://192.168.1.50:3000 --once
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser

TOKEN_HEADER = "X-Nexus-Token"


def request(url: str, token: str, payload: dict | None = None) -> tuple[int, dict]:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, method="POST" if data else "GET")
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header(TOKEN_HEADER, token)
    try:
        with urllib.request.urlopen(req, timeout=15) as response:
            body = response.read().decode("utf-8") or "{}"
            return response.status, json.loads(body)
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8") or "{}"
        try:
            parsed = json.loads(body)
        except ValueError:
            parsed = {"detail": body}
        return exc.code, parsed


def handle(command: dict, server: str) -> tuple[bool, str]:
    action = command.get("action")
    text = str(command.get("text") or "")
    if action == "notify":
        print(f"[nexus] {text}")
        return True, ""

    url = urllib.parse.urljoin(server.rstrip("/") + "/", str(command.get("url") or ""))
    if action == "open_url" and url:
        print(f"[nexus] apro {url}")
        try:
            opened = webbrowser.open(url)
        except Exception as exc:  # browser assente o display mancante
            return False, str(exc)
        if not opened:
            print("[nexus] il browser non si è aperto; ecco il link:")
            print(url)
        return True, ""

    return False, f"comando sconosciuto: {action}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Client N.E.X.U.S per un altro computer.")
    parser.add_argument("--server", required=True, help="es. http://192.168.1.50:3000")
    parser.add_argument("--device", default="pc2", help="nome del dispositivo configurato nel server")
    parser.add_argument("--token", default="", help="token di [remote] se lo hai impostato")
    parser.add_argument("--interval", type=float, default=2.0, help="secondi tra un controllo e l'altro")
    parser.add_argument("--once", action="store_true", help="esegue un solo giro ed esce")
    args = parser.parse_args(argv)

    base = args.server.rstrip("/")
    print(f"[nexus] client per «{args.device}» su {base}")

    while True:
        try:
            status, command = request(
                f"{base}/api/remote/next?device={urllib.parse.quote(args.device)}", args.token
            )
            if status == 401:
                print("[nexus] token errato: controlla [remote] token")
                return 2
            if status == 204:
                if args.once:
                    print("[nexus] nessun comando in coda")
                    return 0
            elif status == 200 and command.get("id"):
                ok, error = handle(command, base)
                request(
                    f"{base}/api/remote/ack",
                    args.token,
                    {
                        "device": args.device,
                        "id": command["id"],
                        "ok": ok,
                        "error": error,
                    },
                )
                if args.once:
                    print("[nexus] comando eseguito")
                    return 0 if ok else 1
            else:
                print(f"[nexus] risposta inattesa dal server: {status} {command}")
                if args.once:
                    return 1
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            print(f"[nexus] server non raggiungibile: {exc}")
            if args.once:
                return 1

        time.sleep(max(args.interval, 0.5))


if __name__ == "__main__":
    sys.exit(main())
