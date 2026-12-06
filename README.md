# N.E.X.U.S

**Italiano:** [README.it.md](README.it.md)

> A self-hosted AI agent for your home. Talk to it, or tell it what to do — it runs on your own mini server.

N.E.X.U.S is a voice-first assistant you install and run yourself, a bit like having your own Alexa, but the brain lives on a small machine in your house instead of a datacenter. It listens for its name, understands what you ask, and does it. If voice is not convenient, you type to it from a page served by the same machine.

```
"Nexus, apri Spotify e metti Ice Cube"
"Nexus, apri YouTube"
"Nexus, nella TV apri Netflix"
```

**Status:** early development. Built and exercised: the local chat, rule-based commands, tool calling, speech in and out, LG TV control. Not yet run on real hardware: microphone, speakers and the TV itself.

---

## Why

- **It is yours.** No account, no subscription, no vendor deciding what your assistant can do.
- **It is private.** The microphone, the conversation and the model all stay on your mini server.
- **It is cheap to run.** A small headless box (mini PC, Raspberry Pi, old laptop) is enough.
- **It is extensible.** New abilities are small, readable skills you add yourself.

## What it does

1. **Voice control** — a wake word ("Nexus"), local speech-to-text, an intent router, a spoken reply.
2. **A local web chat** — a page served by the same mini server, where you type and the agent answers and acts.
3. **Actions** — it opens sites, searches Spotify, and drives an LG TV over the network: apps, volume, playback, power.

## What you can say

| You say | What happens |
| --- | --- |
| `Nexus, apri YouTube` | Opens the YouTube app on the TV if configured, otherwise answers with the link |
| `apri Netflix` / `apri Spotify` | Same: TV app, or the URL on a headless server |
| `apri wikipedia.org` | Opens any site on the second PC, or gives the link on a headless server |
| `apri Spotify e metti Ice Cube` | Downloads the track on the server and plays it in the chat |
| `metti qualcosa dei Pink Floyd` | Strips the filler, finds "Pink Floyd" and plays it |
| `cercami i Pink Floyd` | With a model that supports tools: it calls the playback skill itself |
| `nella TV apri Netflix` | Opens the app on the LG TV |
| `pausa` / `riprendi` / `avanti` / `stop` | Controls the music player; with nothing playing, the TV |
| `alza il volume` / `muto` | TV volume |
| `metti il volume a 30` / `volume 30` | Absolute TV volume |
| `abbassa il volume di 5` | Five volume steps |
| `canale successivo` / `canale 5` | Changes the TV channel |
| `passa a HDMI 1` / `metti l'ingresso HDMI 2` | Switches source, resolving the id from the TV's own input list |
| `accendi la TV` / `spegni la TV` | Wake-on-LAN and standby |
| `apri YouTube sul secondo pc` | Queues the command; the client on that PC opens it |
| anything else | The local model replies, or calls a skill if one fits |

## Features

| Feature | Description | Status |
| --- | --- | --- |
| Local web chat | Chat UI on `http://localhost:3000`, same agent as the voice path | ✅ v0.1 |
| Wake word | Listens locally for "Nexus", no audio sent anywhere | ✅ v0.2 |
| Speech to text / text to speech | Local models, the conversation never leaves the server | ✅ STT + TTS |
| Media intents | Opens sites (domains too), searches Spotify and plays a track in the browser (server-side download) | ✅ v0.4 — downloads still subject to YouTube's anti-bot block |
| TV intents | LG webOS: open apps, volume (absolute and stepped), next/previous/number channel, input switching (HDMI/AV), play/pause, power on/off | 🚧 built, never run against a real TV |
| Free-form requests | Anything that is not a known command goes to the local model, which can call the skills | 🚧 built, needs a model with tool support |
| Skills | Small modules with a name, a description and a `run()` function | 🚧 8 skills, registry in place |
| Configuration | One TOML file: server, model, voice, TV | 🚧 no settings UI yet |
| Conversation history | Kept locally per session | 🚧 in memory only |

## How it works

The voice path and the web chat share the same core: a router that turns a sentence into an action.

```mermaid
flowchart LR
    Mic[Microphone] --> WW[Wake word]
    WW --> STT[Speech to text]
    STT --> Router{Intent router}
    Chat[Local web chat] --> Router
    Router -->|known command| Skills[Skills: media, TV]
    Router -->|free-form| LLM[Local model + tools]
    LLM --> Skills
    Skills --> Result[Result]
    Result --> TTS[Text to speech]
    Result --> Web[Answer in the browser]
    TTS --> Speaker[Speaker]
```

**Intent router.** Short, predictable commands ("apri X", "metti Y", "nella TV apri Z") are handled by explicit rules: instant, no language model needed. Everything else goes to the local model.

**Tool calling.** Every skill is also exposed to the model as a tool with a JSON schema. The model picks one, the server executes it and sends the result back, up to three rounds. Skills marked `confirm=True` stay blocked unless `allow_destructive = true`.

**Headless by design.** The server has no browser. `apri YouTube` therefore opens the TV app when a TV is configured, or answers with the link — it never claims to have opened something it did not.

## Stack

What the code uses today.

| Part | Choice | Why |
| --- | --- | --- |
| Server | Python 3.12 + FastAPI | One small process, simple HTTP API, no build step |
| Speech to text | `faster-whisper` (`tiny`/`base`/`small`) | Runs offline on CPU |
| Text to speech | Piper (`it_IT-paola-medium`) | Light, natural enough for short replies |
| Wake word | Matching on the transcript, primed with example commands | Works with any phrase, no model to train |
| Local model | Ollama + Qwen3 (0.6b on the Celeron, 27B with more RAM), native `/api/chat` with `tools` | Native tool calling; thinking off to keep voice latency low |
| Web UI | One HTML page, vanilla JS | Nothing to build, works from any device on the LAN |
| LG TV | `aiowebostv` (SSAP over WebSocket) | Same library Home Assistant uses |
| Playback | `yt-dlp` | Finds the audio and downloads it once; the browser plays the file |
| Sites / media | `webbrowser` when a display exists | On a headless box the agent gives the link instead |

## Hardware

- A mini server always on, headless is fine: mini PC, Raspberry Pi 4/5, old laptop, Debian.
- For voice: a USB microphone and a speaker (or use the 🔊 button and listen from the browser).
- Optional: an LG webOS TV on the same network, for the TV commands.
- Model: the config is tuned for an ASUS Celeron 2.0 GHz / 4 GB: `qwen3:0.6b`, 523 MB. With more RAM you can move up to `qwen3:8b` (5.2 GB) or `qwen3.8:27b` (~18 GB, ~24 GB RAM).
- On 4 GB: add 2 GB of swap and keep a single loaded model (`OLLAMA_NUM_PARALLEL=1 OLLAMA_MAX_LOADED_MODELS=1`). On a Celeron free-form answers take a few seconds; short commands stay instant.

## Getting started

Requires Python 3.11 or newer.

```bash
git clone https://github.com/M212-mohamed/N.E.X.U.S.git
cd N.E.X.U.S
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp config/nexus.example.toml config/nexus.toml
uvicorn server.main:app --host 0.0.0.0 --port 3000
```

Open `http://localhost:3000` (use the server's IP address from other devices on the network). The short commands work right away; free-form conversation needs the local model:

```bash
ollama pull qwen3:0.6b   # 523 MB: the reasonable ceiling on 4 GB of RAM
ollama serve
```

For a bigger model change `model` in `config/nexus.toml` (say `qwen3:8b`) and pull it. The timeout is already 300 seconds and thinking is off, so a spoken answer does not wait for reasoning.

On 4 GB, 2 GB of swap helps too:

```bash
sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile
sudo mkswap /swapfile && sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
```

### Voice (optional, experimental)

The microphone is on the mini server, not in the browser:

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

Restart and say **"Nexus, apri YouTube"**. The first start downloads the speech model too (about 75 MB for `tiny`); after that everything is offline.

- **Wake word.** The phrase is looked for in the transcript, so there is no model to train. Whisper tends to write "Nexus" as "Next": the transcriber is primed with example commands and the matcher accepts the usual misspellings ("nexos", "neksus", "next"). With that prompt `tiny` already transcribes "Nexus, apri YouTube" exactly.
- **Accuracy vs CPU.** `tiny` is fastest; `base` and `small` are more accurate and heavier.
- **Browser playback.** The 🔊 button plays replies in the browser through `POST /api/voice/say`, useful when the server has no speakers.
- **Without a microphone.** `POST /api/voice/simulate` with `{"text": "Nexus, apri YouTube"}` exercises the same path, and `/api/voice` says why the microphone is unavailable.

### TV (LG, optional)

On the TV enable *Settings → General → Devices → External Devices → TV On With Mobile* (older models: *LG Connect Apps*), then pair once — the TV asks you to confirm on screen:

```bash
pip install -r requirements-tv.txt
python -m server.tvctl pair 192.168.1.50
```

The command prints the block to paste into `config/nexus.toml`:

```toml
[tv]
host = "192.168.1.50"
client_key = "…"
mac = "AA:BB:CC:DD:EE:FF"
```

Then say **"Nexus, nella TV apri Netflix"**, "pausa", "alza il volume", "spegni la TV". App names are matched against the TV's own list, so YouTube, Prime Video and Spotify work without hardcoded ids; `python -m server.tvctl apps 192.168.1.50` lists them.

What the TV cannot do: opening Netflix lands on its home screen (picking a title needs the remote), and playback inside an app only reacts to transport commands. Spotify playback cannot be controlled at all without Premium.

### Playback (optional)

"Metti Ice Cube" downloads the audio **on the server** and the chat plays it with a small player — the sound comes out of the device you are using, which is what you want from a headless box.

```bash
pip install -r requirements-media.txt
```

```toml
[media]
enabled = true
cookies_file = ""     # only if YouTube asks for a login
max_seconds = 900     # refuse anything longer than 15 minutes
```

The first request for a track downloads it (a few seconds, a few MB) into `.cache/media/` and later requests reuse it. `GET /api/media/audio/<file>` serves it with Range support, so seeking in the player works.

- **YouTube may refuse.** From a datacenter IP it answers "Sign in to confirm you're not a bot". From a home connection it usually works; when it does not, the agent says so and falls back to the Spotify search instead of pretending to play.
- Export the browser cookies to a file and set `cookies_file` if the check keeps coming back.
- Downloads are for personal use: check YouTube's terms in your country.

While a track is playing the agent understands **`pausa`, `riprendi`, `avanti`, `indietro`, `stop`**: the commands change the player state on the server (`/api/media/state`, `/api/media/control`) and the page follows it every two seconds. When nothing is playing, the same words go to the TV if one is configured.

### Second computer (optional)

The server cannot open a window on another machine, so there is a small client — standard library only, the same file on Linux, Windows and macOS:

```bash
python client/nexus_client.py --server http://192.168.1.50:3000 --device pc2
```

That PC checks the server every two seconds and opens what you ask there:

- `Nexus, apri YouTube sul secondo pc`
- `apri netflix sul pc`
- `metti Ice Cube sul secondo pc` — downloads on the server, plays on that PC

In `config/nexus.toml` set the name and, if you want, a token:

```toml
[remote]
name = "pc2"
token = ""   # if set, the client must pass --token
```

Start it automatically at login:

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

**macOS** — `~/Library/LaunchAgents/com.nexus.client.plist`, with `ProgramArguments` pointing at python3 and the script, then `launchctl load -w ~/Library/LaunchAgents/com.nexus.client.plist`.

**Windows** — put a shortcut to `pythonw.exe C:\nexus\nexus_client.py --server http://192.168.1.50:3000 --device pc2` in `shell:startup`, or create a Task Scheduler job "At log on".

The client needs Python 3.9+ and the server reachable on the LAN (port 3000).

## Project structure

```
nexus/
├── server/
│   ├── main.py          HTTP API, chat and voice routes
│   ├── agent.py         intent router, tool calling, model client
│   ├── playback.py      audio search/download, cache, /api/media/audio
│   ├── remote.py        per-device command queues
│   ├── config.py        TOML config loading
│   └── skills/          one module per ability: media, tv (LG webOS)
├── voice/
│   ├── wakeword.py      finds "nexus" (and near misses) in the transcript
│   ├── listener.py      microphone loop: speech, silence, agent
│   ├── stt.py           local speech to text (faster-whisper)
│   ├── tts.py           local speech output (Piper)
│   └── pipeline.py      wake word → agent, shared with the API
├── client/
│   └── nexus_client.py  runs on the second PC (Linux, Windows, macOS)
├── web/
│   └── index.html       local chat interface, no build step
├── config/
│   └── nexus.example.toml
├── requirements.txt
├── requirements-voice.txt
├── requirements-tv.txt
├── requirements-media.txt
└── README.it.md
```

## Roadmap

- **v0.1 — Skeleton.** ✅ Server, config, local chat, rule-based commands.
- **v0.2 — Voice.** ✅ Wake word, STT, TTS, spoken replies (microphone not yet tested).
- **v0.3 — Actions.** 🚧 LG TV built, playback built; tool calling works with a model that supports it.
- **v0.4 — Extensibility.** Skill format documented, example skills, settings in the web UI.
- **v0.5 — Tutorial.** Complete setup guide, written for people starting from zero, plus `docs/`.

## Contributing

Ideas, bug reports and skills are welcome. Open an issue describing what you want N.E.X.U.S to do, or send a pull request with a skill and a short explanation of how to test it. The project is developed in the open; expect things to move and break while it is early.

## License

MIT — see [LICENSE](LICENSE). © 2026 M212-mohamed
