# N.E.X.U.S

**English:** [README.md](README.md)

> Un agente AI self-hosted per la casa. Gli parli, oppure gli dici cosa fare — gira sul tuo mini server.

N.E.X.U.S è un assistente voice-first che installi e gestisci tu, un po' come avere una Alexa personale, ma con il cervello su una macchina piccola in casa tua invece che in un datacenter. Ascolta il suo nome, capisce cosa chiedi e agisce. Quando la voce non è comoda, apri una pagina locale e gli scrivi.

```
"Nexus, apri Spotify e metti Ice Cube"
"Nexus, apri YouTube"
"Nexus, nella TV apri Netflix"
```

**Stato:** sviluppo iniziale. Funzionano oggi: la chat locale, i comandi a regole e la wake word (pipeline testata; il microfono vero non è ancora stato provato). La tabella qui sotto segue ogni funzione.

---

## Perché

- **È tuo.** Nessun account, nessun abbonamento, nessun fornitore che decide cosa può fare il tuo assistente.
- **È privato.** Microfono, conversazione e modello restano tutti sul mini server.
- **Costa poco.** Basta un piccolo server di casa (mini PC, Raspberry Pi, un vecchio portatile).
- **Si estende.** Le nuove capacità sono piccoli skill leggibili che aggiungi tu.

## Cosa fa

N.E.X.U.S mette insieme tre cose in un unico programma:

1. **Controllo vocale** — una wake word ("Nexus"), speech-to-text, un router delle intenzioni e una risposta parlata.
2. **Una chat web locale** — una pagina servita dallo stesso mini server, dove scrivi cosa vuoi e l'agente risponde ed esegue.
3. **Azioni** — l'agente fa cose sulla macchina e sulla rete: apre applicazioni, controlla la riproduzione, apre un sito, manda qualcosa alla TV.

## Funzioni previste

Tutto quello che segue è previsto per le prime release. Nulla è ancora implementato.

| Funzione | Descrizione | Stato |
| --- | --- | --- |
| Chat web locale | Interfaccia su `http://localhost:3000`, stesso agente del percorso vocale | ✅ v0.1 |
| Wake word | Ascolta in locale la parola "Nexus", nessun audio inviato fuori | ✅ v0.2 |
| Speech to text / text to speech | Modelli locali, la conversazione non lascia il server | ✅ STT + TTS |
| Intenzioni media | Apre YouTube / Spotify / Netflix e cerca su Spotify; su server headless dà il link o apre l'app sulla TV | 🚧 parziale |
| Intenzioni TV | LG webOS in rete: apri app, volume, muto, play/pausa, accendi/spegni | 🚧 fatto, non ancora provato su una TV |
| Richieste libere | Tutto ciò che non è un comando noto va al modello locale | 🚧 collegato a Ollama, non ancora provato |
| Skill | Cartella di piccoli moduli, ognuno insegna all'agente una nuova azione | 🚧 registro + 2 skill |
| Configurazione | Un file di config: microfono, casse, TV, modello, skill attive | 🚧 solo TOML, senza UI |
| Cronologia conversazioni | Salvata in locale, consultabile e cancellabile dalla web UI | 🚧 solo in memoria |

## Come funziona

Il percorso vocale e la chat web condividono lo stesso nucleo: un router delle intenzioni che trasforma una frase in un'azione.

```mermaid
flowchart LR
    Mic[Microfono] --> WW[Wake word]
    WW --> STT[Speech to text]
    STT --> Router{Router intenzioni}
    Chat[Chat web locale] --> Router
    Router -->|comando noto| Skills[Skill: app, media, TV]
    Router -->|richiesta libera| LLM[Modello locale]
    Skills --> Result[Risultato]
    LLM --> Result
    Result --> TTS[Text to speech]
    Result --> Web[Risposta nel browser]
    TTS --> Speaker[Cassa]
```

**Router delle intenzioni.** I comandi brevi e prevedibili ("apri X", "metti Y", "nella TV apri Z") passano da regole esplicite: rispondono subito e non dipendono da un modello linguistico. Tutto il resto va al modello locale, che sceglie una skill o risponde a parole.

**Skill.** Ogni capacità è un piccolo modulo con un nome, una descrizione e una funzione `execute()`. Il modello vede l'elenco delle skill come la sua cassetta degli attrezzi; il router chiama direttamente quella giusta.

## Stack proposto

> Sono le scelte fatte per tenere tutto in esecuzione su una sola macchina piccola. Sono proposte e possono cambiare prima della prima release.

| Parte | Proposta | Perché |
| --- | --- | --- |
| Server centrale | Python 3.12 + FastAPI | Buone librerie audio e per i modelli locali, un solo processo leggero |
| Speech to text | `faster-whisper` | Veloce su CPU, funziona offline |
| Text to speech | Piper | Leggero e abbastanza naturale per risposte brevi |
| Wake word | `openWakeWord` | Piccolo e completamente locale |
| Modello locale | Ollama (un piccolo modello instruct) | Installazione semplice, gira su hardware modesto |
| Web UI | Piccola single-page app servita da FastAPI | Nessun build step, funziona da qualsiasi browser in LAN |
| Controllo TV | Chromecast e Android TV (ADB) | Copre il caso comune "apri Netflix sulla TV" |
| Controllo media | Tasti multimedia del sistema / `playerctl`, Spotify Web API opzionale | Funziona senza account, meglio con l'account |

## Hardware

- Un mini server sempre accesso: mini PC, Raspberry Pi 4/5, o un vecchio portatile.
- Un microfono USB (o una cuffia) e una cassa.
- Opzionale: una TV o un Chromecast sulla stessa rete, per i comandi TV.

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

Apri `http://localhost:3000` nel browser (dagli altri dispositivi della rete usa l'indirizzo IP del server).

Senza modello linguistico funzionano già i comandi brevi:

- `apri YouTube`, `apri Spotify`, `apri Netflix`
- `apri Spotify e metti Ice Cube` — apre la ricerca di Spotify per quell'artista

Per la conversazione libera serve un modello locale. Installa [Ollama](https://ollama.com), poi:

```bash
ollama pull llama3.2
ollama serve
```

Modello e resto della configurazione stanno in `config/nexus.toml`.

L'agente usa il **tool calling**: il modello locale sceglie una delle skill e il server la esegue, quindi «metti qualcosa dei Pink Floyd» diventa una vera ricerca su Spotify anche senza una regola dedicata. Le skill marcate come pericolose restano bloccate finché non metti `allow_destructive = true` sotto `[agent]`. Un modello senza supporto ai tool può comunque chiacchierare, ma non agire.

**Il server è headless per scelta.** Non c'è un browser da aprire, quindi «apri YouTube» non ne lancia uno: con una TV LG configurata apre l'app YouTube sulla TV, altrimenti risponde con il link (`https://www.youtube.com`). Non dice mai di aver aperto qualcosa che non ha aperto.

### Voce (opzionale, sperimentale)

Il microfono è sul mini server, non nel browser. La voce richiede gli extra opzionali e la libreria audio di sistema:

```bash
pip install -r requirements-voice.txt
sudo apt install libportaudio2   # Debian, Ubuntu, Raspberry Pi OS
```

Scarica una volta la voce italiana (circa 60 MB), poi attiva voce e risposta parlata in `config/nexus.toml`:

```bash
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

Riavvia il server e di' **«Nexus, apri Spotify e metti Ice Cube»**: apre Spotify e risponde a voce. Al primo avvio scarica anche il modello vocale (circa 75 MB per `tiny`); dopo tutto funziona offline.

- **Wake word.** La frase viene cercata nella trascrizione, quindi non c'è nessun modello da addestrare. Whisper tende a scrivere «Nexus» come «Next»: al trascrittore vengono dati esempi di comandi e il matcher accetta gli errori tipici («nexos», «neksus», «next»). Con quel prompt già `tiny` scrive «Nexus, apri YouTube» correttamente.
- **Precisione e CPU.** `tiny` è il più veloce; `base` e `small` sono più precisi e più pesanti. Cambia `stt_model` se il microfono ti capisce male.
- **Riproduzione nel browser.** Il pulsante 🔊 nella chat fa parlare le risposte nel browser tramite `POST /api/voice/say`: comodo se il mini server non ha casse.
- **Senza microfono.** `POST /api/voice/simulate` con `{"text": "Nexus, apri YouTube"}` prova lo stesso percorso, e `/api/voice` spiega perché il microfono non è disponibile invece di fallire in silenzio.

### TV (LG, opzionale)

Una TV LG webOS sulla stessa rete si comanda direttamente. Sulla TV attiva *Impostazioni → Generale → Dispositivi → Dispositivi esterni → TV On With Mobile* (modelli più vecchi: *LG Connect Apps*), installa l'extra e accoppia una volta: la TV chiede conferma sullo schermo.

```bash
pip install -r requirements-tv.txt
python -m server.skills.tv pair 192.168.1.50
```

Il comando stampa il blocco da incollare in `config/nexus.toml`:

```toml
[tv]
host = "192.168.1.50"
client_key = "…"
mac = "AA:BB:CC:DD:EE:FF"
```

Poi di' **«Nexus, nella TV apri Netflix»**, oppure «pausa», «alza il volume», «spegni la TV». I nomi delle app vengono confrontati con la lista della TV, quindi YouTube, Prime Video e Spotify funzionano senza id scritti a mano; `python -m server.skills.tv apps 192.168.1.50` li elenca.

Cosa la TV non può fare: aprire Netflix porta alla sua home (scegliere un titolo richiede il telecomando), e la riproduzione dentro un'app risponde solo ai comandi di trasporto (play, pausa, stop, avanti, indietro).

Un tutorial passo passo pensato per chi parte da zero è parte dell'obiettivo del progetto.

## Struttura del progetto

Struttura prevista; le cartelle compaiono man mano che arriva il codice.

```
nexus/
├── server/
│   ├── main.py          API HTTP e rotta della chat locale
│   ├── agent.py         router delle intenzioni + client del modello
│   ├── config.py        caricamento della configurazione
│   └── skills/          un modulo per capacità: media, tv (LG webOS)
├── voice/
│   ├── wakeword.py      trova «nexus» (e le varianti) nella trascrizione
│   ├── listener.py      ciclo del microfono: parlato, silenzio, agente
│   ├── stt.py           speech to text locale (faster-whisper)
│   ├── tts.py           voce in uscita locale (Piper)
│   └── pipeline.py      wake word → agente, condiviso con l'API
├── web/
│   └── index.html       interfaccia chat locale, senza build
├── config/
│   └── nexus.example.toml
├── requirements.txt
├── requirements-voice.txt
├── requirements-tv.txt
└── README.md

In arrivo: text to speech e `docs/` (guida e tutorial).
```

## Roadmap

- **v0.1 — Scheletro.** Server, file di config, chat web locale, comandi a regole.
- **v0.2 — Voce.** Wake word, speech to text, text to speech, risposte parlate.
- **v0.3 — Azioni.** Skill per applicazioni, riproduzione media e TV.
- **v0.4 — Estendibilità.** Formato delle skill documentato, skill di esempio, impostazioni nella web UI.
- **v0.5 — Tutorial.** Guida completa all'installazione, scritta per chi parte da zero.

## Contribuire

Idee, segnalazioni e skill sono benvenute. Apri una issue raccontando cosa vuoi che N.E.X.U.S faccia, oppure manda una pull request con una skill e una breve spiegazione di come provarla. Il progetto è sviluppato in pubblico: nella fase iniziale aspettati che le cose si muovano e si rompano.

## Licenza

MIT — vedi [LICENSE](LICENSE). © 2026 M212-mohamed
