"""Client e ricevitore per un secondo computer.

Due modi, solo libreria standard, uguali su Linux, Windows e macOS:

  In coda: il client interroga il server e ritira i comandi.
    python nexus_client.py --server http://192.168.1.50:3000 --device pc2

  In ascolto: il server manda i comandi a questo IP; non serve indicare il server.
    python nexus_client.py --listen --device pc2 --token LA-TUA-PAROLA

Il ricevitore accetta solo due azioni: aprire un link http/https e una notifica.
Niente tastiera, mouse, file o schermo.
"""

from __future__ import annotations

import argparse
import hmac
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

TOKEN_HEADER = "X-Nexus-Token"
MAX_BODY = 64 * 1024
ALLOWED_ACTIONS = ("open_url", "notify")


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


def valid_url(url: str) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("URL non valido: servono http:// o https://")
    return url


def open_link(url: str) -> tuple[bool, str]:
    print(f"[nexus] apro {url}", flush=True)
    try:
        opened = webbrowser.open(url)
    except Exception as exc:  # browser assente o display mancante
        return False, f"errore aprendo il browser: {exc}"
    if not opened:
        return False, f"nessun browser disponibile; apri il link: {url}"
    return True, "aperto"


def handle(command: dict, server: str) -> tuple[bool, str]:
    action = command.get("action")
    text = str(command.get("text") or "")
    if action == "notify":
        print(f"[nexus] {text}", flush=True)
        return True, ""
    if action != "open_url":
        return False, f"comando sconosciuto: {action}"

    raw = str(command.get("url") or "")
    if not raw:
        return False, "URL mancante"
    url = raw if urlparse(raw).scheme in ("http", "https") else urllib.parse.urljoin(
        server.rstrip("/") + "/", raw
    )
    try:
        url = valid_url(url)
    except ValueError as exc:
        return False, str(exc)
    return open_link(url)


def make_handler(device: str, token: str):
    class Handler(BaseHTTPRequestHandler):
        server_version = "NexusReceiver/0.1"

        def _send(self, status: int, payload: dict) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _authorized(self) -> bool:
            if not token:
                return True
            received = self.headers.get(TOKEN_HEADER, "")
            return hmac.compare_digest(received, token)

        def do_GET(self) -> None:  # noqa: N802
            if urlparse(self.path).path != "/ping":
                self._send(404, {"ok": False, "error": "percorso non trovato"})
                return
            self._send(200, {"ok": True, "name": device, "actions": list(ALLOWED_ACTIONS)})

        def do_POST(self) -> None:  # noqa: N802
            if urlparse(self.path).path != "/command":
                self._send(404, {"ok": False, "error": "percorso non trovato"})
                return
            if not self._authorized():
                self._send(401, {"ok": False, "error": "token mancante o errato"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                length = 0
            if length <= 0 or length > MAX_BODY:
                self._send(400, {"ok": False, "error": "richiesta vuota o troppo grande"})
                return
            try:
                command = json.loads(self.rfile.read(length).decode("utf-8"))
            except (UnicodeDecodeError, ValueError):
                self._send(400, {"ok": False, "error": "JSON non valido"})
                return
            if not isinstance(command, dict):
                self._send(400, {"ok": False, "error": "comando non valido"})
                return

            action = command.get("action")
            if action == "open_url":
                try:
                    url = valid_url(str(command.get("url") or ""))
                except ValueError as exc:
                    self._send(400, {"ok": False, "error": str(exc)})
                    return
                ok, message = open_link(url)
                print(f"[nexus] {device}: {message}", flush=True)
                if ok:
                    self._send(200, {"ok": True, "message": "aperto"})
                else:
                    self._send(502, {"ok": False, "error": message})
            elif action == "notify":
                text = str(command.get("text") or "").strip()
                print(f"[nexus] {device}: notifica: {text}", flush=True)
                self._send(200, {"ok": True, "message": "notifica mostrata"})
            else:
                self._send(400, {"ok": False, "error": f"azione non ammessa: {action}"})

        def log_message(self, format: str, *args: object) -> None:
            # Log essenziale: quello utile lo stampa open_link/do_POST.
            return

    return Handler


def listen(device: str, host: str, port: int, token: str) -> int:
    if not 1 <= port <= 65535:
        print("[nexus] porta non valida: usa un numero tra 1 e 65535.", file=sys.stderr)
        return 2
    try:
        httpd = ThreadingHTTPServer((host, port), make_handler(device, token))
    except OSError as exc:
        print(f"[nexus] non riesco ad aprire la porta {port}: {exc}", file=sys.stderr)
        return 1
    print(f"[nexus] ricevitore «{device}» in ascolto su {host}:{port}", flush=True)
    print(
        "[nexus] comandi ammessi: apri link http/https e notifica. Nient'altro.",
        flush=True,
    )
    if token:
        print("[nexus] token richiesto: deve essere uguale a quello nelle impostazioni.", flush=True)
    else:
        print(
            "[nexus] attenzione: nessun token. Chiunque sia sulla rete può mandare questi comandi.",
            flush=True,
        )
    print(
        "[nexus] se Windows chiede il permesso del firewall, consentilo per la rete privata.",
        flush=True,
    )
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\n[nexus] ricevitore fermo.", flush=True)
    finally:
        httpd.server_close()
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Client o ricevitore N.E.X.U.S per un altro computer."
    )
    parser.add_argument("--listen", action="store_true", help="ricevitore: aspetta i comandi dal server su questo PC")
    parser.add_argument("--server", default="", help="modo in coda: es. http://192.168.1.50:3000")
    parser.add_argument("--device", default="pc2", help="nome del dispositivo configurato nel server")
    parser.add_argument("--token", default="", help="token di [remote] se lo hai impostato")
    parser.add_argument("--host", default="0.0.0.0", help="indirizzo di ascolto del ricevitore (default: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8765, help="porta del ricevitore (default: 8765)")
    parser.add_argument("--interval", type=float, default=2.0, help="secondi tra un controllo e l'altro (modo in coda)")
    parser.add_argument("--once", action="store_true", help="modo in coda: esegue un solo giro ed esce")
    args = parser.parse_args(argv)

    if args.listen:
        return listen(args.device, args.host, args.port, args.token)
    if not args.server:
        parser.error("serve --server URL (modo in coda) oppure --listen (ricevitore)")

    base = args.server.rstrip("/")
    print(f"[nexus] client per «{args.device}» su {base} (modo in coda)")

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
                    print(f"[nexus] comando eseguito: {error or 'ok'}")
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
