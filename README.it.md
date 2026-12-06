# N.E.X.U.S

**English:** [README.md](README.md)

> Un agente AI self-hosted per la casa. Gli parli, oppure gli dici cosa fare — gira sul tuo mini server.

N.E.X.U.S è un assistente voice-first che installi e gestisci tu, un po' come avere una Alexa personale, ma con il cervello su una macchina piccola in casa tua invece che in un datacenter. Ascolta il suo nome, capisce cosa chiedi e lo fa. Quando la voce non è comoda, gli scrivi da una pagina servita dalla stessa macchina.

```
"Nexus, apri Spotify e metti Ice Cube"
"Nexus, apri YouTube"
"Nexus, nella TV apri Netflix"
```

**Stato:** sviluppo iniziale. Costruito e provato: la chat locale, i comandi a regole, il tool calling, la voce in entrata e uscita, il controllo della TV LG. Mai provato su hardware reale: microfono, casse e la TV stessa.

---

## Perché

- **È tuo.** Nessun account, nessun abbonamento, nessun fornitore che decide cosa può fare il tuo assistente.
- **È privato.** Microfono, conversazione e modello restano tutti sul mini server.
- **Costa poco.** Basta una macchina piccola e senza schermo (mini PC, Raspberry Pi, un vecchio portatile).
- **Si estende.** Le nuove capacità sono piccole skill leggibili che aggiungi tu.

## Cosa fa

1. **Controllo vocale** — una wake word ("Nexus"), speech-to-text locale, un router delle intenzioni, una risposta parlata.
2. **Una chat web locale** — una pagina servita dallo stesso mini server, dove scrivi e l'agente risponde ed esegue.
3. **Azioni** — apre siti, cerca su Spotify e comanda una TV LG in rete: app, volume, riproduzione, accensione.

## Cosa puoi dirgli

| Dici | Cosa succede |
| --- | --- |
| `Nexus, apri YouTube` | Apre l'app YouTube sulla TV se configurata, altrimenti risponde con il link |
| `apri Netflix` / `apri Spotify` | Idem: app sulla TV, oppure URL su un server headless |
| `apri wikipedia.org` | Apre un sito qualsiasi: sul secondo PC, o il link se il server è headless |
| `apri Spotify e metti Ice Cube` | Scarica il brano sul server e lo riproduce nella chat |
| `metti qualcosa dei Pink Floyd` | Toglie il «qualcosa dei», trova «Pink Floyd» e lo riproduce |
| `cercami i Pink Floyd` | Con un modello con tool: chiama da solo la skill di playback |
| `nella TV apri Netflix` | Apre l'app sulla TV LG |
| `pausa` / `riprendi` / `avanti` / `stop` | Comanda il player della musica; senza musica in coda, la TV |
| `alza il volume` / `muto` | Volume della TV |
| `metti il volume a 30` / `volume 30` | Volume assoluto della TV |
| `abbassa il volume di 5` | Cinque scatti di volume |
| `canale successivo` / `canale 5` | Cambia canale sulla TV |
| `passa a HDMI 1` / `metti l'ingresso HDMI 2` | Cambia sorgente, ricavando l'id dall'elenco ingressi della TV |
| `accendi la TV` / `spegni la TV` | Wake-on-LAN e standby |
| `apri YouTube sul secondo pc` | Mette il comando in coda; il client su quel PC lo esegue |
| qualsiasi altra cosa | Il modello locale risponde, o chiama una skill se ce n'è una adatta |

## Funzioni

| Funzione | Descrizione | Stato |
| --- | --- | --- |
| Chat web locale | Interfaccia su `http://localhost:3000`, stesso agente del percorso vocale | ✅ v0.1 |
| Wake word | Ascolta in locale la parola "Nexus", nessun audio inviato fuori | ✅ v0.2 |
| Speech to text / text to speech | Modelli locali, la conversazione non lascia il server | ✅ STT + TTS |
| Intenzioni media | Apre siti (anche per dominio), cerca su Spotify e riproduce un brano nel browser (download sul server) | ✅ v0.4 — il download resta soggetto al blocco anti-bot di YouTube |
| Intenzioni TV | LG webOS: apri app, volume (anche assoluto e a scatti), canale successivo/precedente/numero, cambio ingresso (HDMI/AV), play/pausa, accendi/spegni | 🚧 fatto, mai provato su una TV vera |
| Richieste libere | Tutto ciò che non è un comando noto va al modello locale, che può chiamare le skill | 🚧 fatto, serve un modello con supporto ai tool |
| Skill | Piccoli moduli con nome, descrizione e funzione `run()` | 🚧 8 skill, registro pronto |
| Configurazione | Un file TOML: server, modello, voce, TV | 🚧 nessuna UI impostazioni |
| Cronologia conversazioni | Tenuta in locale per sessione | 🚧 solo in memoria |

## Come funziona

Il percorso vocale e la chat web condividono lo stesso nucleo: un router che trasforma una frase in un'azione.

```mermaid
flowchart LR
    Mic[Microfono] --> WW[Wake word]
    WW --> STT[Speech to text]
    STT --> Router{Router intenzioni}
    Chat[Chat web locale] --> Router
    Router -->|comando noto| Skills[Skill: media, TV]
    Router -->|richiesta libera| LLM[Modello locale + tool]
    LLM --> Skills
    Skills --> Result[Risultato]
    Result --> TTS[Text to speech]
    Result --> Web[Risposta nel browser]
    TTS --> Speaker[Cassa]
```

**Router delle intenzioni.** I comandi brevi e prevedibili ("apri X", "metti Y", "nella TV apri Z") passano da regole esplicite: rispondono subito e non dipendono da un modello linguistico. Tutto il resto va al modello locale.

**Tool calling.** Ogni skill è anche un tool per il modello, con uno schema JSON dei parametri. Il modello sceglie, il server esegue e rimanda il risultato, fino a tre giri. Le skill marcate `confirm=True` restano bloccate finché `allow_destructive` non è `true`.

**Headless per scelta.** Il server non ha un browser. Quindi «apri YouTube» apre l'app sulla TV se configurata, oppure risponde con il link: non dice mai di aver aperto qualcosa che non ha aperto.

## Stack

Quello che il codice usa oggi.

| Parte | Scelta | Perché |
| --- | --- | --- |
| Server | Python 3.12 + FastAPI | Un solo processo piccolo, API HTTP semplice, nessun build step |
| Speech to text | `faster-whisper` (`tiny`/`base`/`small`) | Gira offline su CPU |
| Text to speech | Piper (`it_IT-paola-medium`) | Leggero, abbastanza naturale per risposte brevi |
| Wake word | Confronto sulla trascrizione, con esempi nel prompt | Funziona con qualsiasi frase, nessun modello da addestrare |
| Modello locale | Ollama + Qwen3 (0.6b sul Celeron, 27B con più RAM), `/api/chat` nativo con `tools` | Tool calling nativo; thinking spento per la latenza vocale |
| Web UI | Una pagina HTML, JS puro | Niente da compilare, funziona da qualsiasi dispositivo in LAN |
| TV LG | `aiowebostv` (SSAP su WebSocket) | La stessa libreria che usa Home Assistant |
| Playback | `yt-dlp` | Trova l'audio e lo scarica una volta; il browser riproduce il file |
| Siti / media | `webbrowser` se esiste un display | Su una macchina headless l'agente dà il link |

## Hardware

- Un mini server sempre accesso, anche senza schermo: mini PC, Raspberry Pi 4/5, vecchio portatile, Debian.
- Per la voce: un microfono USB e una cassa (oppure usa il pulsante 🔊 e ascolti dal browser).
- Opzionale: una TV LG webOS sulla stessa rete, per i comandi TV.
- Modello: il config è tarato su un ASUS Celeron 2.0 GHz / 4 GB: `qwen3:0.6b`, 523 MB. Con più RAM puoi salire a `qwen3:8b` (5.2 GB) o `qwen3.8:27b` (~18 GB, ~24 GB di RAM).
- Su 4 GB: attiva 2 GB di swap e lascia un solo modello caricato (`OLLAMA_NUM_PARALLEL=1 OLLAMA_MAX_LOADED_MODELS=1`). Su un Celeron le risposte libere richiedono qualche secondo; i comandi rapidi restano istantanei.

## Per iniziare

Serve Python 3.11 o superiore.

```bash
git clone https://github.com/M212-mohamed/N.E.X.U.S.git
cd N.E.X.U.S
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp config/nexus.example.toml config/nexus.toml
uvicorn server.main:app --host 0.0.0.0 --port 3000
```

Apri `http://localhost:3000` (dagli altri dispositivi usa l'IP del server). I comandi brevi funzionano subito; per la conversazione libera serve il modello locale:

```bash
ollama pull qwen3:0.6b   # 523 MB: il massimo ragionevole su 4 GB di RAM
ollama serve
```

Per un modello più grande cambia `model` in `config/nexus.toml` (per esempio `qwen3:8b`) e scaricalo con `ollama pull`. Il timeout è già a 300 secondi e il "thinking" è spento, così la risposta vocale non aspetta il ragionamento.

Su 4 GB conviene anche uno swap da 2 GB:

```bash
sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile
sudo mkswap /swapfile && sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
```

### Voce (opzionale, sperimentale)

Il microfono è sul mini server, non nel browser:

```bash
pip install -r requirements-voice.txt
sudo apt install libportaudio2   # Debian, Ubuntu, Raspberry Pi OS
python -m voice.tts --download it_IT-paola-medium
```

```toml
[voice]
enabled = true
wake_word = "nexus"
stt_model = "tiny"
tts_enabled = true
tts_voice = "it_IT-paola-medium"
```

Riavvia e di' **«Nexus, apri YouTube»**. Al primo avvio scarica anche il modello vocale (circa 75 MB per `tiny`); dopo tutto funziona offline.

- **Wake word.** La frase viene cercata nella trascrizione, quindi non c'è nessun modello da addestrare. Whisper tende a scrivere «Nexus» come «Next»: al trascrittore vengono dati esempi di comandi e il matcher accetta gli errori tipici («nexos», «neksus», «next»). Con quel prompt già `tiny` scrive «Nexus, apri YouTube» correttamente.
- **Precisione e CPU.** `tiny` è il più veloce; `base` e `small` sono più precisi e più pesanti.
- **Riproduzione nel browser.** Il pulsante 🔊 fa parlare le risposte nel browser tramite `POST /api/voice/say`, comodo se il server non ha casse.
- **Senza microfono.** `POST /api/voice/simulate` con `{"text": "Nexus, apri YouTube"}` prova lo stesso percorso, e `/api/voice` spiega perché il microfono non è disponibile.

### TV (LG, opzionale)

Sulla TV attiva *Impostazioni → Generale → Dispositivi → Dispositivi esterni → TV On With Mobile* (modelli più vecchi: *LG Connect Apps*), poi accoppia una volta: la TV chiede conferma sullo schermo.

```bash
pip install -r requirements-tv.txt
python -m server.tvctl pair 192.168.1.50
```

Il comando stampa il blocco da incollare in `config/nexus.toml`:

```toml
[tv]
host = "192.168.1.50"
client_key = "…"
mac = "AA:BB:CC:DD:EE:FF"
```

Poi di' **«Nexus, nella TV apri Netflix»**, «pausa», «alza il volume», «spegni la TV». I nomi delle app vengono confrontati con la lista della TV, quindi YouTube, Prime Video e Spotify funzionano senza id scritti a mano; `python -m server.tvctl apps 192.168.1.50` li elenca.

Cosa la TV non può fare: aprire Netflix porta alla sua home (scegliere un titolo richiede il telecomando), e la riproduzione dentro un'app risponde solo ai comandi di trasporto. Con Spotify Free la riproduzione non è comandabile affatto.

### Playback (opzionale)

«Metti Ice Cube» scarica l'audio **sul server** e la chat lo riproduce con un piccolo player: il suono esce dal dispositivo che stai usando, che è quello che serve su una macchina senza casse.

```bash
pip install -r requirements-media.txt
```

```toml
[media]
enabled = true
cookies_file = ""     # solo se YouTube chiede un accesso
max_seconds = 900     # rifiuta brani più lunghi di 15 minuti
```

La prima richiesta di un brano lo scarica (qualche secondo, qualche MB) in `.cache/media/`, le successive lo riusano. `GET /api/media/audio/<file>` lo serve con supporto alle Range, quindi nella barra del player puoi spostarti.

- **YouTube può rifiutare.** Da un IP di datacenter risponde «Sign in to confirm you're not a bot». Da casa di solito funziona; quando non funziona l'agente lo dice e ripiega sulla ricerca Spotify, invece di fingere di riprodurre.
- Se il controllo continua, esporta i cookie del browser in un file e metti il percorso in `cookies_file`.
- I download sono per uso personale: controlla i termini di YouTube nel tuo paese.

Mentre un brano suona l'agente capisce **«pausa», «riprendi», «avanti», «indietro», «stop»**: i comandi cambiano lo stato del player sul server (`/api/media/state`, `/api/media/control`) e la pagina lo segue ogni due secondi. Quando non c'è musica, le stesse parole vanno alla TV se è configurata.

### Secondo computer (opzionale)

Il server non può aprire una finestra su un'altra macchina, quindi c'è un client piccolo — solo libreria standard, lo stesso file su Linux, Windows e macOS:

```bash
python client/nexus_client.py --server http://192.168.1.50:3000 --device pc2
```

Quel PC controlla il server ogni due secondi e apre quello che chiedi lì:

- `Nexus, apri YouTube sul secondo pc`
- `apri netflix sul pc`
- `metti Ice Cube sul secondo pc` — scarica sul server, riproduce su quel PC

In `config/nexus.toml` imposta il nome e, se vuoi, un token:

```toml
[remote]
name = "pc2"
token = ""   # se lo imposti, il client deve passare --token
```

Avvio automatico al login:

**Linux** — `~/.config/systemd/user/nexus-client.service`:

```ini
[Unit]
Description=N.E.X.U.S client
[Service]
ExecStart=/usr/bin/python3 %h/nexus_client.py --server http://192.168.1.50:3000 --device pc2
Restart=always
[Install]
WantedBy=default.target
```

`systemctl --user enable --now nexus-client`

**macOS** — `~/Library/LaunchAgents/com.nexus.client.plist`, con `ProgramArguments` che punta a python3 e allo script, poi `launchctl load -w ~/Library/LaunchAgents/com.nexus.client.plist`.

**Windows** — metti in `shell:startup` un collegamento a `pythonw.exe C:\nexus\nexus_client.py --server http://192.168.1.50:3000 --device pc2`, oppure crea un'attività in Task Scheduler «All'accensione».

Il client richiede Python 3.9+ e il server raggiungibile in LAN (porta 3000).

## Struttura del progetto

```
nexus/
├── server/
│   ├── main.py          API HTTP, rotte chat e voce
│   ├── agent.py         router delle intenzioni, tool calling, client del modello
│   ├── playback.py      ricerca e download audio, cache, /api/media/audio
│   ├── remote.py        code di comandi per dispositivo
│   ├── config.py        caricamento della config TOML
│   └── skills/          un modulo per capacità: media, tv (LG webOS)
├── voice/
│   ├── wakeword.py      trova «nexus» (e le varianti) nella trascrizione
│   ├── listener.py      ciclo del microfono: parlato, silenzio, agente
│   ├── stt.py           speech to text locale (faster-whisper)
│   ├── tts.py           voce in uscita locale (Piper)
│   └── pipeline.py      wake word → agente, condiviso con l'API
├── client/
│   └── nexus_client.py  gira sul secondo PC (Linux, Windows, macOS)
├── web/
│   └── index.html       interfaccia chat locale, senza build
├── config/
│   └── nexus.example.toml
├── requirements.txt
├── requirements-voice.txt
├── requirements-tv.txt
├── requirements-media.txt
└── README.md
```

## Roadmap

- **v0.1 — Scheletro.** ✅ Server, config, chat locale, comandi a regole.
- **v0.2 — Voce.** ✅ Wake word, STT, TTS, risposte parlate (microfono non ancora provato).
- **v0.3 — Azioni.** 🚧 TV LG fatta, playback fatto; tool calling funziona con un modello che lo supporta.
- **v0.4 — Estendibilità.** Formato delle skill documentato, skill di esempio, impostazioni nella web UI.
- **v0.5 — Tutorial.** Guida completa per chi parte da zero, più `docs/`.

## Contribuire

Idee, segnalazioni e skill sono benvenute. Apri una issue raccontando cosa vuoi che N.E.X.U.S faccia, oppure manda una pull request con una skill e una breve spiegazione di come provarla. Il progetto è sviluppato in pubblico: nella fase iniziale aspettati che le cose si muovano e si rompano.

## Licenza

MIT — vedi [LICENSE](LICENSE). © 2026 M212-mohamed
