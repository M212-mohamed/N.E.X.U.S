#!/usr/bin/env bash
# Installazione di N.E.X.U.S in un comando.
#
#   curl -fsSL https://raw.githubusercontent.com/M212-mohamed/N.E.X.U.S/main/install.sh | bash
#
# Con la pipe le opzioni si passano così: bash -s -- --no-voice
#   --dir DIR      cartella di installazione (default: ~/nexus)
#   --ref REF      branch o tag da scaricare (default: main)
#   --repo REPO    repository GitHub (default: M212-mohamed/N.E.X.U.S)
#   --no-voice     non installare la voce (faster-whisper, Piper, PortAudio)
#   --no-media     non installare il playback (yt-dlp, ffmpeg)
#   --no-model     non scaricare il modello Ollama
#   --no-ollama    non provare a installare Ollama
#   --no-service   non installare il servizio systemd utente
#   --agent-skills installa le skill per gli agenti di coding (npx)
#   --help         mostra questo aiuto
set -euo pipefail

REPO="M212-mohamed/N.E.X.U.S"
REF="main"
DIR="${HOME}/nexus"
WITH_VOICE=1
WITH_MEDIA=1
WITH_MODEL=1
WITH_OLLAMA=1
WITH_SERVICE=1
WITH_AGENT_SKILLS=0

usage() {
    cat <<'EOF'
Uso: install.sh [opzioni]
  --dir DIR      cartella di installazione (default: ~/nexus)
  --ref REF      branch o tag da scaricare (default: main)
  --repo REPO    repository GitHub (default: M212-mohamed/N.E.X.U.S)
  --no-voice     non installare la voce (faster-whisper, Piper, PortAudio)
  --no-media     non installare il playback (yt-dlp, ffmpeg)
  --no-model     non scaricare il modello Ollama
  --no-ollama    non provare a installare Ollama
  --no-service   non installare il servizio systemd utente
  --agent-skills installa le skill per gli agenti di coding (npx)
  --help         mostra questo aiuto
EOF
}

while [ $# -gt 0 ]; do
    case "$1" in
        --dir) DIR="${2:?manca il valore di --dir}"; shift 2 ;;
        --ref) REF="${2:?manca il valore di --ref}"; shift 2 ;;
        --repo) REPO="${2:?manca il valore di --repo}"; shift 2 ;;
        --no-voice) WITH_VOICE=0; shift ;;
        --no-media) WITH_MEDIA=0; shift ;;
        --no-model) WITH_MODEL=0; shift ;;
        --no-ollama) WITH_OLLAMA=0; shift ;;
        --no-service) WITH_SERVICE=0; shift ;;
        --agent-skills) WITH_AGENT_SKILLS=1; shift ;;
        -h|--help) usage; exit 0 ;;
        *) echo "opzione sconosciuta: $1 (prova --help)" >&2; exit 1 ;;
    esac
done

need() {
    command -v "$1" >/dev/null 2>&1 || {
        echo "Serve «$1»: installalo e riprova." >&2
        exit 1
    }
}
need curl
need tar
need python3
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)' || {
    echo "Serve Python 3.11 o superiore." >&2
    exit 1
}

# Root o sudo disponibile. Con un terminale interattivo chiede la password una
# volta sola (sudo legge da /dev/tty, quindi funziona anche con la pipe);
# senza terminale non blocca l'installazione e stampa i comandi.
SUDO=0
if [ "$(id -u)" = "0" ]; then
    SUDO=1
elif command -v sudo >/dev/null 2>&1; then
    if sudo -n true 2>/dev/null; then
        SUDO=1
    elif [ -t 1 ] && [ -r /dev/tty ]; then
        echo "Per ffmpeg, PortAudio e Ollama serve la password di sudo (una volta sola)."
        if sudo -v; then
            SUDO=1
        fi
    fi
fi

TARGET_USER="${SUDO_USER:-$(id -un)}"

as_root() {
    if [ "$(id -u)" = "0" ]; then
        "$@"
    elif [ "$SUDO" = 1 ]; then
        sudo "$@"
    else
        return 1
    fi
}

# Debian/Ubuntu: prova a installare i pacchetti di sistema, altrimenti spiega.
apt_install() {
    command -v apt-get >/dev/null 2>&1 || return 1
    as_root apt-get install -y "$@" >/dev/null 2>&1 && return 0
    as_root apt-get update >/dev/null 2>&1 || return 1
    as_root apt-get install -y "$@" >/dev/null 2>&1
}

warn_pkg() {
    echo "Pacchetto di sistema mancante: $*" >&2
    echo "  sudo apt-get install -y $*" >&2
}

UPDATING=0
if [ -e "$DIR" ] && [ -n "$(ls -A "$DIR" 2>/dev/null)" ]; then
    if [ -f "$DIR/server/main.py" ] && [ -f "$DIR/install.sh" ]; then
        UPDATING=1
    else
        echo "«$DIR» esiste e non è vuota: scegli un'altra cartella con --dir." >&2
        exit 1
    fi
fi
mkdir -p "$DIR"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

URL="https://github.com/${REPO}/archive/refs/heads/${REF}.tar.gz"
echo "Scarico ${REPO} (${REF})…"
if ! curl -fsSL --retry 3 --retry-delay 2 -o "$TMP/src.tar.gz" "$URL"; then
    URL="https://github.com/${REPO}/archive/refs/tags/${REF}.tar.gz"
    curl -fL --retry 3 --retry-delay 2 -o "$TMP/src.tar.gz" "$URL" || {
        echo "Non trovo $REPO ($REF): controlla il nome del branch o del tag." >&2
        exit 1
    }
fi
tar -xzf "$TMP/src.tar.gz" -C "$TMP"
SRC="$(find "$TMP" -mindepth 1 -maxdepth 1 -type d | head -n 1)"
[ -n "$SRC" ] || {
    echo "Archivio non valido: estrazione vuota." >&2
    exit 1
}
if [ "$UPDATING" = 1 ]; then
    echo "Aggiorno N.E.X.U.S in $DIR (config, dati e modelli restano)."
fi
cp -a "$SRC/." "$DIR/"

if [ ! -x "$DIR/.venv/bin/python" ]; then
    if ! python3 -c 'import venv, ensurepip' >/dev/null 2>&1; then
        echo "Installo python3-venv…"
        apt_install python3-venv || warn_pkg python3-venv
    fi
    echo "Creo la venv…"
    python3 -m venv "$DIR/.venv" || {
        echo "Non riesco a creare la venv: serve python3-venv (sudo apt install python3-venv)." >&2
        exit 1
    }
fi

echo "Installo le dipendenze di base…"
"$DIR/.venv/bin/pip" install --quiet --disable-pip-version-check -r "$DIR/requirements.txt"

if [ "$WITH_MEDIA" = 1 ]; then
    echo "Installo il playback (yt-dlp)…"
    "$DIR/.venv/bin/pip" install --quiet --disable-pip-version-check -r "$DIR/requirements-media.txt"
    if ! command -v ffmpeg >/dev/null 2>&1; then
        echo "Installo ffmpeg…"
        apt_install ffmpeg || warn_pkg ffmpeg
    fi
fi

if [ "$WITH_VOICE" = 1 ]; then
    echo "Installo la voce (faster-whisper, Piper, sounddevice)…"
    "$DIR/.venv/bin/pip" install --quiet --disable-pip-version-check -r "$DIR/requirements-voice.txt"
    if ! "$DIR/.venv/bin/python" -c 'import sounddevice' >/dev/null 2>&1; then
        echo "Installo PortAudio…"
        apt_install libportaudio2 || warn_pkg libportaudio2
        if ! "$DIR/.venv/bin/python" -c 'import sounddevice' >/dev/null 2>&1; then
            echo "sounddevice non trova PortAudio: la voce sul server resterà spenta." >&2
        fi
    fi
    if ! command -v arecord >/dev/null 2>&1; then
        echo "Installo alsa-utils (arecord, aplay, alsamixer)…"
        apt_install alsa-utils || warn_pkg alsa-utils
    fi
    if command -v arecord >/dev/null 2>&1; then
        if arecord -l 2>/dev/null | grep -q '^card '; then
            echo "Microfono: scheda audio rilevata."
        else
            echo "Microfono: nessuna scheda rilevata (arecord -l)." >&2
        fi
        if aplay -l 2>/dev/null | grep -q '^card '; then
            echo "Cassa: scheda audio rilevata."
        else
            echo "Cassa: nessuna scheda rilevata (aplay -l)." >&2
        fi
    fi
    if id -nG "$TARGET_USER" 2>/dev/null | grep -qw audio; then
        :
    elif as_root usermod -aG audio "$TARGET_USER" >/dev/null 2>&1; then
        echo "Aggiunto $TARGET_USER al gruppo audio: serve un nuovo login per usarlo."
    else
        echo "Aggiungi l'utente al gruppo audio: sudo usermod -aG audio $TARGET_USER (poi rilogin)."
    fi
    if [ ! -f "$DIR/models/piper/it_IT-riccardo-x_low.onnx" ]; then
        echo "Scarico la voce Piper it_IT-riccardo-x_low…"
        ( cd "$DIR" && .venv/bin/python -m voice.tts --download it_IT-riccardo-x_low ) || {
            echo "Voce Piper non scaricata: riprova con «python -m voice.tts --download»." >&2
        }
    fi
fi

# Fotocamera: ffmpeg legge la webcam (V4L2), la chat la mostra in diretta.
CAMERA=0
if ls /dev/video* >/dev/null 2>&1; then
    CAMERA=1
    echo "Fotocamera: dispositivo rilevato ($(ls /dev/video* | tr '\n' ' '))."
    if ! command -v ffmpeg >/dev/null 2>&1; then
        echo "Installo ffmpeg per la fotocamera…"
        apt_install ffmpeg || warn_pkg ffmpeg
    fi
    if id -nG "$TARGET_USER" 2>/dev/null | grep -qw video; then
        :
    elif as_root usermod -aG video "$TARGET_USER" >/dev/null 2>&1; then
        echo "Aggiunto $TARGET_USER al gruppo video: serve un nuovo login per la fotocamera."
    else
        echo "Aggiungi l'utente al gruppo video: sudo usermod -aG video $TARGET_USER (poi rilogin)."
    fi
else
    echo "Fotocamera: nessun /dev/video* (la chat mostrerà «fotocamera non disponibile»)."
fi

CONFIG_CREATED=0
if [ ! -f "$DIR/config/nexus.toml" ]; then
    cp "$DIR/config/nexus.example.toml" "$DIR/config/nexus.toml"
    CONFIG_CREATED=1
fi

if [ "$CONFIG_CREATED" = 1 ] && [ "$WITH_VOICE" = 1 ]; then
    python3 - "$DIR/config/nexus.toml" <<'PY'
import sys

path = sys.argv[1]
lines = open(path, encoding="utf-8").read().splitlines()
section = ""
out = []
for line in lines:
    stripped = line.strip()
    if stripped.startswith("[") and stripped.endswith("]"):
        section = stripped[1:-1]
    if section == "voice":
        if stripped == "enabled = false":
            line = "enabled = true"
        elif stripped == "tts_enabled = false":
            line = "tts_enabled = true"
    out.append(line)
open(path, "w", encoding="utf-8").write("\n".join(out) + "\n")
PY
fi

if [ "$WITH_VOICE" = 1 ] && [ -f "$DIR/config/nexus.toml" ]; then
    STT_MODEL="$(python3 - "$DIR/config/nexus.toml" <<'PY'
import sys, tomllib

try:
    data = tomllib.load(open(sys.argv[1], "rb"))
    print(data.get("voice", {}).get("stt_model", "tiny"))
except Exception:
    print("tiny")
PY
)"
    echo "Scarico il modello vocale $STT_MODEL…"
    ( cd "$DIR" && STT_MODEL="$STT_MODEL" .venv/bin/python -c 'import os; from faster_whisper import WhisperModel; WhisperModel(os.environ["STT_MODEL"], device="cpu", compute_type="int8")' ) || {
        echo "Modello vocale non scaricato: lo scaricherà al primo avvio." >&2
    }
fi

if [ "$WITH_OLLAMA" = 1 ] && ! command -v ollama >/dev/null 2>&1; then
    if as_root true 2>/dev/null; then
        echo "Installo Ollama…"
        curl -fsSL https://ollama.com/install.sh | as_root sh || {
            echo "Installazione di Ollama non riuscita: falla a mano con «curl -fsSL https://ollama.com/install.sh | sh»." >&2
        }
    else
        echo "Ollama non è installato: per installarlo servono root o sudo senza password."
        echo "  curl -fsSL https://ollama.com/install.sh | sh"
    fi
fi

if [ "$WITH_MODEL" = 1 ] && command -v ollama >/dev/null 2>&1; then
    echo "Scarico il modello qwen3:1.7b…"
    ollama pull qwen3:1.7b || {
        sleep 3
        ollama pull qwen3:1.7b || {
            echo "Pull non riuscito: avvia «ollama serve» e riprova con «ollama pull qwen3:1.7b»." >&2
        }
    }
fi

if [ "$WITH_AGENT_SKILLS" = 1 ]; then
    if ! command -v npx >/dev/null 2>&1; then
        echo "Installo Node.js e npm per npx…"
        apt_install nodejs npm || warn_pkg "nodejs npm"
    fi
    if command -v npx >/dev/null 2>&1; then
        echo "Installo le skill per gli agenti di coding…"
        npx --yes skills add jparkerweb/ai-assist-skills -g --all || {
            echo "Skill non installate: riprova con «npx skills add jparkerweb/ai-assist-skills -g --all»." >&2
        }
    else
        echo "npx non disponibile: installa Node.js e poi esegui:"
        echo "  npx skills add jparkerweb/ai-assist-skills -g --all"
    fi
fi

# Comando unico: `nexus` avvia Ollama, l'audio della voce e il server.
chmod +x "$DIR/nexus" 2>/dev/null || true
mkdir -p "$HOME/.local/bin"
ln -sf "$DIR/nexus" "$HOME/.local/bin/nexus"
case ":$PATH:" in
    *":$HOME/.local/bin:"*) ;;
    *)
        echo "Aggiungi ~/.local/bin al PATH per usare «nexus»:"
        echo "  export PATH=\"\$HOME/.local/bin:\$PATH\""
        ;;
esac

# Servizio systemd utente: parte all'accensione anche senza login (linger).
if [ "$WITH_SERVICE" = 1 ]; then
    UNIT_DIR="$HOME/.config/systemd/user"
    mkdir -p "$UNIT_DIR"
    python3 - "$DIR" "$UNIT_DIR/nexus.service" <<'PY'
import sys
from pathlib import Path

project, target = Path(sys.argv[1]), Path(sys.argv[2])
text = (project / "systemd" / "nexus.service").read_text(encoding="utf-8")
target.write_text(text.replace("%h/nexus", str(project)), encoding="utf-8")
PY
    if command -v systemctl >/dev/null 2>&1 \
        && systemctl --user daemon-reload >/dev/null 2>&1 \
        && systemctl --user enable nexus.service >/dev/null 2>&1; then
        echo "Servizio utente creato e abilitato. Per provarlo ora: systemctl --user start nexus"
    else
        echo "Servizio utente scritto in $UNIT_DIR/nexus.service."
        echo "Dopo il login: systemctl --user daemon-reload && systemctl --user enable --now nexus"
    fi
    if command -v loginctl >/dev/null 2>&1; then
        if loginctl show-user "$TARGET_USER" -p Linger 2>/dev/null | grep -q 'Linger=yes'; then
            echo "Linger già attivo: il servizio parte all'accensione senza login."
        elif as_root loginctl enable-linger "$TARGET_USER" >/dev/null 2>&1; then
            echo "Linger attivato: il servizio parte all'accensione senza login."
        else
            echo "Per l'avvio senza login: sudo loginctl enable-linger $TARGET_USER"
        fi
    fi
else
    echo "Servizio di avvio automatico non installato (--no-service)."
fi

if [ "$UPDATING" = 1 ] && command -v systemctl >/dev/null 2>&1; then
    if systemctl --user is-active --quiet nexus.service 2>/dev/null; then
        if systemctl --user restart nexus.service >/dev/null 2>&1; then
            echo "Servizio nexus riavviato con la nuova versione."
        fi
    fi
fi

echo
echo "N.E.X.U.S è in $DIR"
echo "Avvio:  nexus"
echo "Poi apri http://localhost:3000 (dagli altri dispositivi usa l'IP del server)."
if [ "$WITH_VOICE" = 1 ] && [ "$CONFIG_CREATED" = 1 ]; then
    echo "La voce è già attiva: di' «Nexus, …» davanti al microfono del server."
elif [ "$WITH_VOICE" = 1 ]; then
    echo "Voce installata: controlla enabled/tts_enabled in config/nexus.toml."
else
    echo "Voce non installata (--no-voice)."
fi
if [ "$CAMERA" = 1 ]; then
    echo "Fotocamera: apri la chat e premi 📷 per diretta, foto e registrazioni."
fi
