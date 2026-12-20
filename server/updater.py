"""Aggiornamento di N.E.X.U.S: pulsante nella chat o comando «nexus update»."""

from __future__ import annotations

import shlex
import shutil
import subprocess
import time
from pathlib import Path

from .config import ROOT

DATA_DIR = ROOT / "data"
LOG_PATH = DATA_DIR / "update.log"
EXIT_PATH = DATA_DIR / "update.exit"
SCRIPT_PATH = DATA_DIR / "update.sh"
STALE_SECONDS = 1800  # 30 minuti: oltre, un log senza esito è considerato vecchio
LOG_LINES = 16


def _read_exit() -> int | None:
    try:
        text = EXIT_PATH.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    try:
        return int(text)
    except ValueError:
        return 1


def _log_tail() -> str:
    try:
        lines = LOG_PATH.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    return "\n".join(lines[-LOG_LINES:])


def service_active() -> bool:
    """Vero se il servizio systemd utente nexus è attivo."""
    if not shutil.which("systemctl"):
        return False
    try:
        result = subprocess.run(
            ["systemctl", "--user", "is-active", "--quiet", "nexus.service"],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=4,
            check=False,
        )
    except Exception:
        return False
    return result.returncode == 0


def status() -> dict[str, object]:
    code = _read_exit()
    done = code is not None
    running = False
    if not done and LOG_PATH.exists():
        try:
            running = time.time() - LOG_PATH.stat().st_mtime < STALE_SECONDS
        except OSError:
            running = False
    return {
        "running": running,
        "done": done,
        "ok": done and code == 0,
        "returncode": code,
        "log": _log_tail(),
        "service": service_active(),
    }


def _write_script(install: Path) -> None:
    """Script separato: aggiorna e scrive il codice di uscita in update.exit."""
    exit_file = shlex.quote(str(EXIT_PATH))
    log_file = shlex.quote(str(LOG_PATH))
    root = shlex.quote(str(ROOT))
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    lines = [
        "#!/usr/bin/env bash",
        f"exec >> {log_file} 2>&1",
        f'echo "[nexus] Aggiornamento avviato {stamp}."',
        f"cd {root} || {{ printf '1\\n' > {exit_file}; exit 1; }}",
        f"bash {shlex.quote(str(install))}",
        "rc=$?",
        'if [ "$rc" -eq 0 ]; then',
        '    echo "[nexus] Aggiornamento completato."',
        "else",
        '    echo "[nexus] Aggiornamento non riuscito (codice $rc)."',
        "fi",
        f"printf '%s\\n' \"$rc\" > {exit_file}",
        'exit "$rc"',
        "",
    ]
    SCRIPT_PATH.write_text("\n".join(lines), encoding="utf-8")


def start() -> dict[str, object]:
    """Avvia install.sh in background, fuori dal servizio nexus se possibile."""
    if status()["running"]:
        raise RuntimeError("Aggiornamento già in corso: aspetta che finisca.")
    install = ROOT / "install.sh"
    if not install.exists():
        raise RuntimeError(
            "install.sh non trovato: reinstalla N.E.X.U.S con il comando curl."
        )
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    EXIT_PATH.unlink(missing_ok=True)
    LOG_PATH.write_text("", encoding="utf-8")
    _write_script(install)

    service = service_active()
    started_via = "process"
    bash = shutil.which("bash") or "/bin/bash"
    if service and shutil.which("systemd-run"):
        # Un'unità separata non viene uccisa quando install.sh riavvia nexus.service.
        unit = f"nexus-update-{int(time.time())}"
        try:
            result = subprocess.run(
                [
                    "systemd-run",
                    "--user",
                    "--collect",
                    "--unit",
                    unit,
                    bash,
                    str(SCRIPT_PATH),
                ],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=10,
                check=False,
            )
            if result.returncode == 0:
                started_via = "systemd"
        except Exception:
            pass
    if started_via != "systemd":
        subprocess.Popen(
            [bash, str(SCRIPT_PATH)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
            close_fds=True,
        )
    return {"status": "started", "service": service, "via": started_via}
