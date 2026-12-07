#!/usr/bin/env bash
# Installazione di N.E.X.U.S in un comando.
#
#   curl -fsSL https://raw.githubusercontent.com/M212-mohamed/N.E.X.U.S/main/install.sh | bash
#
# Con la pipe le opzioni si passano così: bash -s -- --voice --media
#   --dir DIR     cartella di installazione (default: ~/nexus)
#   --ref REF     branch o tag da scaricare (default: main)
#   --repo REPO   repository GitHub (default: M212-mohamed/N.E.X.U.S)
#   --voice       installa anche le dipendenze della voce
#   --media       installa anche le dipendenze del playback
#   --no-model    non scarica il modello Ollama
set -euo pipefail

REPO="M212-mohamed/N.E.X.U.S"
REF="main"
DIR="${HOME}/nexus"
WITH_VOICE=0
WITH_MEDIA=0
WITH_MODEL=1

usage() {
    cat <<'EOF'
Uso: install.sh [opzioni]
  --dir DIR     cartella di installazione (default: ~/nexus)
  --ref REF     branch o tag da scaricare (default: main)
  --repo REPO   repository GitHub (default: M212-mohamed/N.E.X.U.S)
  --voice       installa anche le dipendenze della voce
  --media       installa anche le dipendenze del playback
  --no-model    non scarica il modello Ollama
EOF
}

while [ $# -gt 0 ]; do
    case "$1" in
        --dir) DIR="${2:?manca il valore di --dir}"; shift 2 ;;
        --ref) REF="${2:?manca il valore di --ref}"; shift 2 ;;
        --repo) REPO="${2:?manca il valore di --repo}"; shift 2 ;;
        --voice) WITH_VOICE=1; shift ;;
        --media) WITH_MEDIA=1; shift ;;
        --no-model) WITH_MODEL=0; shift ;;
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

if [ -e "$DIR" ] && [ -n "$(ls -A "$DIR" 2>/dev/null)" ]; then
    echo "«$DIR» esiste e non è vuota: scegli un'altra cartella con --dir." >&2
    exit 1
fi
mkdir -p "$DIR"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

URL="https://github.com/${REPO}/archive/refs/heads/${REF}.tar.gz"
echo "Scarico ${REPO} (${REF})…"
curl -fL --retry 3 --retry-delay 2 -o "$TMP/src.tar.gz" "$URL"
tar -xzf "$TMP/src.tar.gz" -C "$TMP"
SRC="$(find "$TMP" -mindepth 1 -maxdepth 1 -type d | head -n 1)"
[ -n "$SRC" ] || {
    echo "Archivio non valido: estrazione vuota." >&2
    exit 1
}
cp -a "$SRC/." "$DIR/"

echo "Creo la venv e installo le dipendenze…"
python3 -m venv "$DIR/.venv"
"$DIR/.venv/bin/pip" install --quiet --disable-pip-version-check -r "$DIR/requirements.txt"
if [ "$WITH_VOICE" = 1 ]; then
    "$DIR/.venv/bin/pip" install --quiet --disable-pip-version-check -r "$DIR/requirements-voice.txt"
fi
if [ "$WITH_MEDIA" = 1 ]; then
    "$DIR/.venv/bin/pip" install --quiet --disable-pip-version-check -r "$DIR/requirements-media.txt"
fi

if [ ! -f "$DIR/config/nexus.toml" ]; then
    cp "$DIR/config/nexus.example.toml" "$DIR/config/nexus.toml"
fi

if [ "$WITH_MODEL" = 1 ]; then
    if command -v ollama >/dev/null 2>&1; then
        echo "Scarico il modello qwen3:1.7b…"
        ollama pull qwen3:1.7b || {
            echo "Pull non riuscito: avvia «ollama serve» e riprova con «ollama pull qwen3:1.7b»." >&2
        }
    else
        echo "Ollama non è installato: le richieste libere restano spente finché non lo installi."
        echo "  curl -fsSL https://ollama.com/install.sh | sh"
        echo "  ollama pull qwen3:1.7b"
    fi
fi

echo
echo "N.E.X.U.S è in $DIR"
echo "Avvio:  cd \"$DIR\" && .venv/bin/uvicorn server.main:app --host 0.0.0.0 --port 3000"
echo "Poi apri http://localhost:3000 (dagli altri dispositivi usa l'IP del server)."
if [ "$WITH_VOICE" = 0 ]; then
    echo "Voce e playback restano spenti: rilancia con --voice / --media, oppure installa da requirements-*.txt."
fi
