# N.E.X.U.S

**English:** [README.md](README.md)

> Un agente AI self-hosted per la casa. Gli parli, oppure gli dici cosa fare — gira sul tuo mini server.

N.E.X.U.S è un assistente voice-first che installi e gestisci tu, un po' come avere una Alexa personale, ma con il cervello su una macchina piccola in casa tua invece che in un datacenter. Ascolta il suo nome, capisce cosa chiedi e lo fa. Quando la voce non è comoda, gli scrivi da una pagina servita dalla stessa macchina.

```
"Nexus, apri Spotify e metti Ice Cube"
"Nexus, apri YouTube"
"Nexus, metti qualcosa dei Pink Floyd"
"Nexus, che tempo fa a Milano?"
```

**Stato:** sviluppo iniziale. Costruito e provato: la chat locale, i comandi a regole, il tool calling, la voce in entrata e uscita, il playback, il meteo, l'installer con curl, il client per il secondo PC. Mai provato su hardware reale: microfono, casse, webcam e un secondo PC.

---

## Perché

- **È tuo.** Nessun account, nessun abbonamento, nessun fornitore che decide cosa può fare il tuo assistente.
- **È privato.** Microfono, conversazione e modello restano tutti sul mini server.
- **Costa poco.** Basta una macchina piccola e senza schermo (mini PC, Raspberry Pi, un vecchio portatile).
- **Si estende.** Le nuove capacità sono piccole skill leggibili che aggiungi tu.

## Cosa fa

1. **Controllo vocale** — una wake word ("Nexus"), speech-to-text locale, un router delle intenzioni, una risposta parlata.
2. **Una chat web locale** — una pagina servita dallo stesso mini server, dove scrivi e l'agente risponde ed esegue.
3. **Azioni** — apre siti, cerca e riproduce musica, e manda comandi al secondo PC.
4. **Fotocamera** — vista live, foto e registrazioni dalla webcam del mini server, nella chat.
5. **Data, ora e meteo** — «che giorno è?», «che ora è?», «che tempo fa a Milano?».

## Cosa puoi dirgli

| Dici | Cosa succede |
| --- | --- |
| `Nexus, apri YouTube` | Apre il sito nel browser se c'è un display, altrimenti risponde con il link |
| `apri Netflix` / `apri Spotify` | Idem: sito nel browser, oppure URL su un server headless |
| `apri wikipedia.org` | Apre un sito qualsiasi: sul secondo PC, o il link se il server è headless |
| `apri Spotify e metti Ice Cube` | Scarica il brano sul server e lo riproduce nella chat |
| `metti qualcosa dei Pink Floyd` | Toglie il «qualcosa dei», trova «Pink Floyd» e lo riproduce |
| `cercami i Pink Floyd` | Con un modello con tool: chiama da solo la skill di playback |
| `pausa` / `riprendi` / `avanti` / `stop` | Comanda il player della musica |
| `che giorno è` / `che ora è` | Data e ora locali del server, senza modello |
| `che tempo fa` / `che tempo fa a Milano` | Meteo attuale, oggi e domani; la città è in `[weather]` o nella frase |
| `apri YouTube sul secondo pc` | Mette il comando in coda; il client su quel PC lo esegue |
| qualsiasi altra cosa | Il modello locale risponde, o chiama una skill se ce n'è una adatta |

## Funzioni

| Funzione | Descrizione | Stato |
| --- | --- | --- |
| Installazione | Un comando `curl … \| bash`: progetto, dipendenze, voce, playback, config e modello | ✅ |
| Chat web locale | Interfaccia su `http://localhost:3000`, stesso agente del percorso vocale | ✅ v0.1 |
| Wake word | Ascolta in locale la parola "Nexus", nessun audio inviato fuori | ✅ v0.2 |
| Speech to text / text to speech | Modelli locali, la conversazione non lascia il server | ✅ STT + TTS |
| Intenzioni media | Apre siti (anche per dominio), cerca e riproduce un brano nel browser (download sul server) | ✅ v0.4 — il download resta soggetto al blocco anti-bot di YouTube |
| Coda e controlli del player | Pausa, riprendi, avanti, indietro e stop dalla chat e dalla voce | ✅ |
| Fotocamera | Diretta MJPEG, foto e registrazioni dalla webcam del server nella chat | ✅ costruita, mai provata su una webcam reale |
| Data, ora e meteo | Regole locali per giorno e ora; meteo attuale e previsioni da Open-Meteo | ✅ meteo provato dal vivo; la città si imposta in `[weather]` o nella frase |
| Secondo PC | Client Linux/Windows/macOS e coda di comandi sul server | ✅ costruito, mai provato su un secondo PC reale |
| Richieste libere | Tutto ciò che non è un comando noto va al modello locale, che può chiamare le skill | ✅ Ollama e `qwen3:1.7b` li installa lo script (con sudo) |
| Skill | Piccoli moduli con nome, descrizione e funzione `run()` | ✅ 4 skill, registro pronto |
| Configurazione | Un file TOML: server, modello, voce, camera, media | ✅ default già pronti; il file serve solo per personalizzare |
| Impostazioni nella UI | Il ⚙ cancella cronologia chat e cache audio quando decidi tu | ✅ |
| Cronologia conversazioni | Tenuta in locale, solo in memoria, cancellabile dalle impostazioni | ✅ |

## Come funziona

Il percorso vocale e la chat web condividono lo stesso nucleo: un router che trasforma una frase in un'azione.

```mermaid
flowchart LR
    Mic[Microfono] --> WW[Wake word]
    WW --> STT[Speech to text]
    STT --> Router{Router intenzioni}
    Chat[Chat web locale] --> Router
    Router -->|comando noto| Skills[Skill: media]
    Router -->|richiesta libera| LLM[Modello locale + tool]
    LLM --> Skills
    Skills --> Result[Risultato]
    Result --> TTS[Text to speech]
    Result --> Web[Risposta nel browser]
    TTS --> Speaker[Cassa]
```

**Router delle intenzioni.** I comandi brevi e prevedibili ("apri X", "metti Y", "apri X sul secondo pc") passano da regole esplicite: rispondono subito e non dipendono da un modello linguistico. Tutto il resto va al modello locale.

**Tool calling.** Ogni skill è anche un tool per il modello, con uno schema JSON dei parametri. Il modello sceglie, il server esegue e rimanda il risultato, fino a tre giri. Le skill marcate `confirm=True` restano bloccate finché `allow_destructive` non è `true`.

**Headless per scelta.** Il server non ha un browser. Quindi «apri YouTube» risponde con il link: non dice mai di aver aperto qualcosa che non ha aperto.

## Stack

Quello che il codice usa oggi.

| Parte | Scelta | Perché |
| --- | --- | --- |
| Server | Python 3.12 + FastAPI | Un solo processo piccolo, API HTTP semplice, nessun build step |
| Speech to text | `faster-whisper` (`tiny`/`base`/`small`) | Gira offline su CPU |
| Text to speech | Piper (`it_IT-riccardo-x_low`, voce maschile) | Leggero, gira offline su CPU |
| Wake word | Confronto sulla trascrizione, con esempi nel prompt | Funziona con qualsiasi frase, nessun modello da addestrare |
| Modello locale | Ollama + Qwen3 (1.7b sul Celeron, 27B con più RAM), `/api/chat` nativo con `tools` | Tool calling nativo; thinking spento per la latenza vocale |
| Web UI | Una pagina HTML, JS puro | Niente da compilare, funziona da qualsiasi dispositivo in LAN |
| Playback | `yt-dlp` | Trova l'audio e lo scarica una volta; il browser riproduce il file |
| Siti / media | `webbrowser` se esiste un display | Su una macchina headless l'agente dà il link |
| Fotocamera | ffmpeg + Video4Linux, stream MJPEG | Legge `/dev/video0` senza compilare OpenCV |
| Meteo | Open-Meteo (geocoding + previsioni) | Gratis per uso non commerciale, nessuna chiave |

## Hardware

- Un mini server sempre accesso, anche senza schermo: mini PC, Raspberry Pi 4/5, vecchio portatile, Debian.
- Per la voce: un microfono USB e una cassa (oppure usa il pulsante 🔊 e ascolti dal browser).
- Per la fotocamera: la webcam integrata del portatile o una USB (`/dev/video0`).
- Modello: il config è tarato su un ASUS Celeron 2.0 GHz / 4 GB: `qwen3:1.7b`, 1,4 GB. Con più RAM puoi salire a `qwen3:8b` (5.2 GB) o `qwen3.8:27b` (~18 GB, ~24 GB di RAM).
- Su 4 GB: attiva 2 GB di swap e lascia un solo modello caricato (`OLLAMA_NUM_PARALLEL=1 OLLAMA_MAX_LOADED_MODELS=1`). Su un Celeron le risposte libere richiedono qualche secondo; i comandi rapidi restano istantanei.

## Per iniziare

Serve Python 3.11 o superiore.

Un comando, senza clonare niente:

```bash
curl -fsSL https://raw.githubusercontent.com/M212-mohamed/N.E.X.U.S/main/install.sh | bash
```

### Tutorial: dalla prima installazione alla prima frase

1. **Installa.** Lancia il comando qui sopra. Crea `~/nexus` con venv, voce, playback e fotocamera; se ha sudo installa anche Ollama e il modello.
2. **Rientra.** Fai logout e login (o riavvia) una volta: i gruppi `audio` e `video` valgono solo per la nuova sessione.
3. **Avvia.** `nexus` mette in moto Ollama, l'audio della voce (se attiva) e il server. Se l'installer ha creato il servizio systemd, parte da solo (all'accensione se il linger è attivo); per provarlo subito: `systemctl --user start nexus`.
4. **Apri.** Sul server `http://localhost:3000`; dagli altri dispositivi `http://IP-DEL-SERVER:3000`. Non aprire il file `web/index.html` direttamente: la pagina parla con il server via HTTP e il server parla con Ollama. Per far aprire i siti sul secondo PC, usa `http://IP-DEL-SERVER:3000/remote` (vedi [Secondo computer](#secondo-computer-opzionale)).
5. **Controlla la voce.** In `config/nexus.toml` devono esserci `enabled = true` (ascolto) e `tts_enabled = true` (risposta ad alta voce). Se hai installato con la voce e il file l'ha creato l'installer, lo sono già; dopo una modifica riavvia con `systemctl --user restart nexus`.
6. **Parla.** Il microfono è quello del laptop ASUS, non del telefono. In alto, accanto al pulsante della fotocamera 📷, c'è il pulsante con il microfono: toccalo per accendere o spegnere l'ascolto. Dì «Nexus, che ore sono?» e fermati. Se dici solo «Nexus», risponde «Dimmi.» e hai 10 secondi per dire il comando. Whisper accetta anche «Next» e «Nexos»; la risposta esce dalle casse del laptop.
7. **Se non sente.** In alto nella chat compare **voce: in ascolto** con una barretta che si muove quando parli; se c'è un problema compare un riquadro rosso con il motivo. `curl -s http://localhost:3000/api/voice | python3 -m json.tool` mostra `state`, `device` (il microfono usato) e `last_heard`; i log del servizio sono in `journalctl --user -u nexus -n 50 --no-pager`. Trovi il resto nella sezione [Voce](#voce-opzionale-sperimentale).

Installa in `~/nexus` tutto quello che serve: progetto, venv, dipendenze di base, playback (yt-dlp + ffmpeg), voce (faster-whisper, Piper e la voce italiana), `config/nexus.toml` con la voce già attiva, il modello vocale, il gruppo audio (e quello video se c'è una webcam), Ollama e `qwen3:1.7b`. Dopo l'installazione serve un nuovo login per i gruppi audio e video. Se hai sudo chiede la password una volta sola per i pacchetti di sistema; senza permessi stampa i comandi esatti. Con la pipe le opzioni si passano così: `curl … | bash -s -- --no-voice` (`--no-media`, `--no-model`, `--no-ollama`, `--no-service`, `--dir`, `--ref`, vedi `--help`). Se `~/nexus` esiste già, lo stesso comando aggiorna codice e dipendenze e lascia `config/nexus.toml`, `data/`, `models/` e `.venv`.

Dopo l'installazione basta un comando:

```bash
nexus
```

Avvia Ollama, l'audio della voce (se attiva) e il server su `http://localhost:3000`; `Ctrl+C` lo ferma. Se la shell non trova `nexus`, il comando è in `~/.local/bin`: aggiungi quella cartella al `PATH` (o usa `~/nexus/nexus`).

#### Avvio automatico all'accensione

L'installer crea e abilita il servizio utente (salvo `--no-service`) e, se ha sudo, attiva il *linger*: così N.E.X.U.S parte anche senza login.

```bash
systemctl --user status nexus
systemctl --user is-enabled nexus
loginctl show-user "$USER" -p Linger
curl -s http://localhost:3000/api/health
```

Servono `enabled` e `Linger=yes`. Per provarlo subito: `systemctl --user start nexus`; per fermarlo: `systemctl --user stop nexus`; i log: `journalctl --user -u nexus -n 50 --no-pager`.

Se il servizio non è stato abilitato:

```bash
mkdir -p ~/.config/systemd/user
cp ~/nexus/systemd/nexus.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now nexus
sudo loginctl enable-linger "$USER"
```

L'unità usa `~/nexus`: se hai installato altrove, correggi `WorkingDirectory` ed `ExecStart`. Il servizio gira come utente, quindi dopo l'installazione serve un nuovo login per i gruppi `audio` e `video`.

#### Aggiornare

Dal terminale:

```bash
nexus update
```

Oppure dalla chat: **⚙ → Aggiorna ora**. L'aggiornamento riscarica il codice, aggiorna le dipendenze e lascia `config/nexus.toml`, `data/`, `models/` e `.venv`. Se il servizio systemd è attivo lo riavvia da solo. Il pulsante nella chat non può chiedere la password di `sudo`: per installare anche pacchetti di sistema usa `nexus update` dal terminale.

### A mano

```bash
git clone https://github.com/M212-mohamed/N.E.X.U.S.git
cd N.E.X.U.S
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp config/nexus.example.toml config/nexus.toml
uvicorn server.main:app --host 0.0.0.0 --port 3000
```

Apri `http://localhost:3000` (dagli altri dispositivi usa l'IP del server). L'ingranaggio ⚙ in alto apre le impostazioni: da lì cancelli cronologia e cache audio quando vuoi. I comandi brevi funzionano subito; per la conversazione libera serve il modello locale:

```bash
ollama pull qwen3:1.7b   # 1,4 GB: il massimo che sta comodo su 4 GB di RAM
ollama serve
```

Per un modello più grande cambia `model` in `config/nexus.toml` (per esempio `qwen3:8b`) e scaricalo con `ollama pull`. Il timeout è già a 300 secondi e il "thinking" è spento, così la risposta vocale non aspetta il ragionamento.

Su 4 GB conviene anche uno swap da 2 GB:

```bash
sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile
sudo mkswap /swapfile && sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
```

### Data, ora e meteo (pronto)

«Nexus, che giorno è?» e «Nexus, che ora è?» rispondono con l'orologio del server: nessun modello, nessuna rete.

«Che tempo fa?» usa `location`, oppure la città del fuso orario impostato quando hai installato Debian (`/etc/timezone`, per esempio `Europe/Rome` → Roma). «Che tempo fa a Milano?» la prende dalla frase.

```toml
[weather]
location = ""   # vuoto = fuso orario di Debian; impostala per una città più precisa
timeout = 8
```

Il meteo arriva da [Open-Meteo](https://open-meteo.com) (geocoding + previsioni): nessuna chiave, gratis per uso non commerciale. Serve la connessione a Internet; `httpx` è già installato.

Se non c'è né una città configurata né un fuso utile (per esempio il server è in UTC), la prima volta l'agente te la chiede: rispondi «sono di Roma» (o semplicemente «Roma» subito dopo la domanda) e la salva in `data/weather.json`. Per cambiarla più avanti: «sono di Napoli» oppure `location` nella config.

### Voce (opzionale, sperimentale)

Il microfono è sul mini server, non nel browser:

```bash
pip install -r requirements-voice.txt
sudo apt install libportaudio2   # Debian, Ubuntu, Raspberry Pi OS
python -m voice.tts --download it_IT-riccardo-x_low
```

```toml
[voice]
enabled = true
device = ""          # vuoto = microfono predefinito del sistema
wake_word = "nexus"
stt_model = "tiny"
tts_enabled = true
tts_voice = "it_IT-riccardo-x_low"
```

Con `device = ""` N.E.X.U.S usa il microfono predefinito; se non si apre, prova gli altri ingressi e le frequenze supportate. Puoi forzare un nome (anche parziale) o l'indice mostrato da `arecord -l`. Il nome del microfono in uso si vede in **⚙ → Voce e microfono** e in `GET /api/voice` (`device`).

Questi sono i valori che `install.sh` scrive in un `config/nexus.toml` nuovo; se il file esisteva già, mettili a mano.

La voce predefinita è maschile (Riccardo, 16 kHz). Se preferisci quella femminile, più naturale ma medium: `tts_voice = "it_IT-paola-medium"` e scaricala con `--download it_IT-paola-medium`.

Riavvia e di' **«Nexus, apri YouTube»**. Al primo avvio scarica anche il modello vocale (circa 75 MB per `tiny`); dopo tutto funziona offline.

- **Avvio unico.** `nexus` avvia Ollama, l'audio della voce (se attiva) e il server; il servizio systemd esegue lo stesso comando all'accensione.
- **Wake word e conversazione.** La frase viene cercata nella trascrizione, quindi non c'è nessun modello da addestrare. Whisper tende a scrivere «Nexus» come «Next»: al trascrittore vengono dati esempi neutri e il matcher accetta gli errori tipici («nexos», «neksus», «next»). Se dici solo «Nexus», risponde «Dimmi.» e aspetta il comando per 10 secondi. Dopo una risposta puoi continuare a parlare per 20 secondi senza ripetere «Nexus»: ogni frase va all'AI locale come in una conversazione normale. Gli esempi vocali non contengono comandi musicali, così Whisper non può far partire la musica da solo.
- **Parla con l'AI.** Le domande normali (per esempio «chi sei?», «cosa ne pensi di…», «spiegami…») vanno al modello locale Ollama, non a risposte fisse scritte in Python. Le regole rapidi restano solo per le azioni precise: ora, data, meteo, aprire siti, musica e secondo PC. Se Ollama non è attivo, la chat lo dice e suggerisce come avviarlo; le azioni rapide funzionano lo stesso.
- **Pulsante microfono.** Il pulsante accanto alla fotocamera accende e spegne l'ascolto senza riavviare (`POST /api/voice/toggle`). Con `enabled = true` nella config l'ascolto parte già acceso all'avvio; il pulsante lo spegne e lo riaccende quando vuoi. Se il microfono non parte, il pulsante resta acceso, il riquadro rosso mostra il motivo e N.E.X.U.S riprova ogni 5 secondi.
- **Microfono e diagnosi.** In alto la barretta accanto a «voce: in ascolto» mostra il volume che arriva dal microfono; se il microfono non parte, sotto l'intestazione compare il motivo dell'errore. `GET /api/voice` riporta `active`, `state`, `device`, `level` e `error`.
- **Precisione e CPU.** `tiny` è il più veloce; `base` e `small` sono più precisi e più pesanti.
- **Riproduzione nel browser.** Il pulsante 🔊 fa parlare le risposte nel browser tramite `POST /api/voice/say`, comodo se il server non ha casse.
- **Senza microfono.** `POST /api/voice/simulate` con `{"text": "Nexus, apri YouTube"}` prova lo stesso percorso, e `/api/voice` spiega perché il microfono non è disponibile.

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

Mentre un brano suona l'agente capisce **«pausa», «riprendi», «avanti», «indietro», «stop»**: i comandi cambiano lo stato del player sul server (`/api/media/state`, `/api/media/control`) e la pagina lo segue ogni due secondi.

### Fotocamera (opzionale)

La webcam del server si apre dalla chat con il pulsante 📷: vedi la diretta, con «Scatta foto» salvi il JPEG nei download del browser e con «Registra» registri un video. Le registrazioni restano sul server: le rivedi dal pannello e le elimini quando vuoi. Se manca qualcosa (per esempio `ffmpeg` o il permesso sulla webcam) nel pannello compare **Installa / ripara**: prova a sistemare da solo e, se serve la password, ti dice il comando da scrivere nel terminale.

```toml
[camera]
enabled = true
device = "/dev/video0"
width = 640        # risoluzione massima della diretta
height = 480
fps = 8            # frame al secondo: su un Celeron meglio non salire
record_fps = 15    # frame al secondo della registrazione
max_record_seconds = 600   # si ferma da sola dopo 10 minuti
```

ffmpeg legge il dispositivo Video4Linux; non serve OpenCV. Su Debian l'utente deve essere nel gruppo `video`:

```bash
sudo usermod -aG video $USER   # poi rifai il login
```

- Una sola diretta per volta: se la webcam è già aperta da un altro programma, la pagina lo dice invece di mostrare un riquadro nero.
- «Registra» salva un MP4 H.264 in `data/camera/`; mentre registri la diretta si ferma, perché la webcam non si apre due volte. Dieci minuti occupano circa 20–40 MB: elimina le registrazioni che non servono con ×.
- N.E.X.U.S mostra e salva foto e video, ma non li interpreta: per «Nexus, cosa vedi?» serve un modello di visione (per esempio `moondream`), che su 4 GB toglierebbe spazio a `qwen3:1.7b`.
- Diretta e registrazioni sono raggiungibili da chiunque sia sulla tua LAN, come la chat: non esporre la porta 3000 su Internet.

### Secondo computer (opzionale)

In tutti i modi N.E.X.U.S può solo aprire siti e musica su quel PC (e mandare una notifica): niente tastiera, mouse, file o schermo.

**Modo diretto con l'IP (impostazioni nella chat).** È quello in cui basta scrivere l'IP del secondo PC.

1. Sul secondo PC avvia il ricevitore (serve Python 3.9+):

   ```bash
   python client/nexus_client.py --listen
   ```

   Se vuoi un token, aggiungi `--token LA-TUA-PAROLA` e metti lo stesso valore nella chat. Se Windows chiede il permesso del firewall, consentilo per la rete privata. Tieni il programma aperto.
2. Sulla chat del server (`http://localhost:3000`) premi **⚙** e, nella sezione **Secondo PC**, scrivi l'**IP del secondo PC** (per esempio `192.168.1.50`). La porta va lasciata `8765`. Premi **Salva**: vale subito, senza riavviare.
3. Prova: `Nexus, apri YouTube sul secondo pc` oppure `metti Ice Cube sul secondo pc`.

L'IP del secondo PC è quello della rete di casa: su Linux si vede con `ip addr`, su Windows con `ipconfig` (voce IPv4). Se qualcosa non va, N.E.X.U.S lo dice (secondo PC non raggiungibile, token errato, porta chiusa). Non usare il ricevitore insieme alla pagina `/remote` o al client in coda per lo stesso PC.

**Modo in coda, senza installare niente:** dal secondo PC apri `http://IP-DEL-SERVER:3000/remote`, premi **Attiva** e lascia aperte la pagina e la finestra che si apre. N.E.X.U.S aprirà lì i siti. Servono un browser con i popup consentiti e la scheda sempre aperta; se hai impostato `[remote] token`, incollalo nella pagina. Questo modo si usa quando l'IP del secondo PC nelle impostazioni è vuoto. Per l'avvio automatico o per un PC senza browser c'è anche il client in coda — solo libreria standard, lo stesso file su Linux, Windows e macOS:

```bash
python client/nexus_client.py --server http://192.168.1.50:3000 --device pc2
```

Quel PC controlla il server ogni due secondi e apre quello che chiedi lì:

- `Nexus, apri YouTube sul secondo pc`
- `apri netflix sul pc`
- `metti Ice Cube sul secondo pc` — scarica sul server, riproduce su quel PC

In `config/nexus.toml` (oppure dalla chat, ⚙ → Secondo PC) ci sono nome, IP, porta e token:

```toml
[remote]
name = "pc2"
host = ""      # IP del secondo PC; vuoto = comandi in coda
port = 8765    # porta del ricevitore
token = ""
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
│   ├── camera.py        webcam: frame JPEG, diretta MJPEG e foto
│   ├── clock.py         data e ora locali in italiano
│   ├── weather.py       geocoding e previsioni da Open-Meteo
│   ├── remote.py        code di comandi per dispositivo
│   ├── config.py        caricamento della config TOML
│   └── skills/          un modulo per capacità: media
├── voice/
│   ├── wakeword.py      trova «nexus» (e le varianti) nella trascrizione
│   ├── listener.py      ciclo del microfono: parlato, silenzio, agente
│   ├── stt.py           speech to text locale (faster-whisper)
│   ├── tts.py           voce in uscita locale (Piper)
│   └── pipeline.py      wake word → agente, condiviso con l'API
├── client/
│   └── nexus_client.py  gira sul secondo PC (Linux, Windows, macOS)
├── web/
│   ├── index.html       interfaccia chat locale, senza build
│   ├── style.css        grafica rossa stile J.A.R.V.I.S.
│   └── app.js           chat, voce, fotocamera e impostazioni
├── config/
│   └── nexus.example.toml
├── systemd/
│   └── nexus.service    servizio utente per l'avvio automatico
├── install.sh
├── nexus                comando unico per avviare tutto
├── requirements.txt
├── requirements-voice.txt
├── requirements-media.txt
└── README.md
```

## Roadmap

- **v0.1 — Scheletro.** ✅ Server, config, chat locale, comandi a regole.
- **v0.2 — Voce.** ✅ Wake word, STT, TTS, risposte parlate (microfono non ancora provato).
- **v0.3 — Azioni.** ✅ Playback, coda e secondo PC fatti; Ollama e il modello per i tool li installa lo script.
- **v0.4 — Estendibilità.** 🚧 4 skill e impostazioni (solo dati) nella web UI; mancano formato documentato e skill di esempio.
- **v0.5 — Tutorial.** Guida completa per chi parte da zero, più `docs/`.

## Contribuire

Idee, segnalazioni e skill sono benvenute. Apri una issue raccontando cosa vuoi che N.E.X.U.S faccia, oppure manda una pull request con una skill e una breve spiegazione di come provarla. Il progetto è sviluppato in pubblico: nella fase iniziale aspettati che le cose si muovano e si rompano.

## Licenza

MIT — vedi [LICENSE](LICENSE). © 2026 M212-mohamed
