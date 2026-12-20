# N.E.X.U.S

**Italiano:** [README.it.md](README.it.md)

> A self-hosted AI agent for your home. Talk to it, or tell it what to do — it runs on your own mini server.

N.E.X.U.S is a voice-first assistant you install and run yourself, a bit like having your own Alexa, but the brain lives on a small machine in your house instead of a datacenter. It listens for its name, understands what you ask, and does it. If voice is not convenient, you type to it from a page served by the same machine.

```
"Nexus, apri Spotify e metti Ice Cube"
"Nexus, apri YouTube"
"Nexus, metti qualcosa dei Pink Floyd"
"Nexus, che tempo fa a Milano?"
```

**Status:** early development. Built and exercised: the local chat, rule-based commands, tool calling, speech in and out, playback, weather, the curl installer, the second-PC client. Not yet run on real hardware: microphone, speakers, webcam and a second PC.

---

## Why

- **It is yours.** No account, no subscription, no vendor deciding what your assistant can do.
- **It is private.** The microphone, the conversation and the model all stay on your mini server.
- **It is cheap to run.** A small headless box (mini PC, Raspberry Pi, old laptop) is enough.
- **It is extensible.** New abilities are small, readable skills you add yourself.

## What it does

1. **Voice control** — a wake word ("Nexus"), local speech-to-text, an intent router, a spoken reply.
2. **A local web chat** — a page served by the same mini server, where you type and the agent answers and acts.
3. **Actions** — it opens sites, searches and plays music, and sends commands to the second PC.
4. **Camera** — live view, photos and recordings from the mini server's webcam, in the chat.
5. **Date, time and weather** — "che giorno è?", "che ora è?", "che tempo fa a Milano?".

## What you can say

| You say | What happens |
| --- | --- |
| `Nexus, apri YouTube` | Opens the site in the browser if a display exists, otherwise answers with the link |
| `apri Netflix` / `apri Spotify` | Same: site in the browser, or the URL on a headless server |
| `apri wikipedia.org` | Opens any site on the second PC, or gives the link on a headless server |
| `apri Spotify e metti Ice Cube` | Downloads the track on the server and plays it in the chat |
| `metti qualcosa dei Pink Floyd` | Strips the filler, finds "Pink Floyd" and plays it |
| `cercami i Pink Floyd` | With a model that supports tools: it calls the playback skill itself |
| `pausa` / `riprendi` / `avanti` / `stop` | Controls the music player |
| `che giorno è` / `che ora è` | Local date and time from the server, no model needed |
| `che tempo fa` / `che tempo fa a Milano` | Current weather and the forecast for today and tomorrow; city from `[weather]` or the sentence |
| `apri YouTube sul secondo pc` | Queues the command; the client on that PC opens it |
| anything else | The local model replies, or calls a skill if one fits |

## Features

| Feature | Description | Status |
| --- | --- | --- |
| Installation | One `curl … \| bash` command: project, dependencies, voice, playback, config and model | ✅ |
| Local web chat | Chat UI on `http://localhost:3000`, same agent as the voice path | ✅ v0.1 |
| Wake word | Listens locally for "Nexus", no audio sent anywhere | ✅ v0.2 |
| Speech to text / text to speech | Local models, the conversation never leaves the server | ✅ STT + TTS |
| Media intents | Opens sites (domains too), searches and plays a track in the browser (server-side download) | ✅ v0.4 — downloads still subject to YouTube's anti-bot block |
| Player queue and controls | Pause, resume, next, previous and stop from chat and voice | ✅ |
| Camera | MJPEG live view, photos and recordings from the server's webcam in the chat | ✅ built, never tried on a real webcam |
| Date, time and weather | Local rules for date and time; current weather and forecast from Open-Meteo | ✅ weather tested live; set the city in `[weather]` or in the sentence |
| Second PC | Client for Linux/Windows/macOS and a command queue on the server | ✅ built, never run on a real second PC |
| Free-form requests | Anything that is not a known command goes to the local model, which can call the skills | ✅ the installer sets up Ollama and `qwen3:1.7b` (with sudo) |
| Skills | Small modules with a name, a description and a `run()` function | ✅ 4 skills, registry in place |
| Configuration | One TOML file: server, model, voice, camera, media | ✅ defaults are ready; the file is only for customising |
| Settings in the UI | The ⚙ clears chat history and audio cache when you decide | ✅ |
| Conversation history | Kept locally, in memory only, cleared from the settings | ✅ |

## How it works

The voice path and the web chat share the same core: a router that turns a sentence into an action.

```mermaid
flowchart LR
    Mic[Microphone] --> WW[Wake word]
    WW --> STT[Speech to text]
    STT --> Router{Intent router}
    Chat[Local web chat] --> Router
    Router -->|known command| Skills[Skills: media]
    Router -->|free-form| LLM[Local model + tools]
    LLM --> Skills
    Skills --> Result[Result]
    Result --> TTS[Text to speech]
    Result --> Web[Answer in the browser]
    TTS --> Speaker[Speaker]
```

**Intent router.** Short, predictable commands ("apri X", "metti Y", "apri X sul secondo pc") are handled by explicit rules: instant, no language model needed. Everything else goes to the local model.

**Tool calling.** Every skill is also exposed to the model as a tool with a JSON schema. The model picks one, the server executes it and sends the result back, up to three rounds. Skills marked `confirm=True` stay blocked unless `allow_destructive = true`.

**Headless by design.** The server has no browser. `apri YouTube` therefore answers with the link — it never claims to have opened something it did not.

## Stack

What the code uses today.

| Part | Choice | Why |
| --- | --- | --- |
| Server | Python 3.12 + FastAPI | One small process, simple HTTP API, no build step |
| Speech to text | `faster-whisper` (`tiny`/`base`/`small`) | Runs offline on CPU |
| Text to speech | Piper (`it_IT-riccardo-x_low`, male voice) | Light, runs offline on CPU |
| Wake word | Matching on the transcript, primed with example commands | Works with any phrase, no model to train |
| Local model | Ollama + Qwen3 (1.7b on the Celeron, 27B with more RAM), native `/api/chat` with `tools` | Native tool calling; thinking off to keep voice latency low |
| Web UI | One HTML page, vanilla JS | Nothing to build, works from any device on the LAN |
| Playback | `yt-dlp` | Finds the audio and downloads it once; the browser plays the file |
| Sites / media | `webbrowser` when a display exists | On a headless box the agent gives the link instead |
| Camera | ffmpeg + Video4Linux, MJPEG stream | Reads `/dev/video0` without compiling OpenCV |
| Weather | Open-Meteo (geocoding + forecast) | Free for non-commercial use, no key to manage |

## Hardware

- A mini server always on, headless is fine: mini PC, Raspberry Pi 4/5, old laptop, Debian.
- For voice: a USB microphone and a speaker (or use the 🔊 button and listen from the browser).
- For the camera: the laptop's built-in webcam or a USB one (`/dev/video0`).
- Model: the config is tuned for an ASUS Celeron 2.0 GHz / 4 GB: `qwen3:1.7b`, 1.4 GB. With more RAM you can move up to `qwen3:8b` (5.2 GB) or `qwen3.8:27b` (~18 GB, ~24 GB RAM).
- On 4 GB: add 2 GB of swap and keep a single loaded model (`OLLAMA_NUM_PARALLEL=1 OLLAMA_MAX_LOADED_MODELS=1`). On a Celeron free-form answers take a few seconds; short commands stay instant.

## Getting started

Requires Python 3.11 or newer.

One command, no clone:

```bash
curl -fsSL https://raw.githubusercontent.com/M212-mohamed/N.E.X.U.S/main/install.sh | bash
```

### Tutorial: from install to first sentence

1. **Install.** Run the command above. It creates `~/nexus` with the venv, voice, playback and camera; when it has sudo it also installs Ollama and the model.
2. **Log back in.** Log out and in (or reboot) once: the `audio` and `video` groups only apply to a new session.
3. **Start.** `nexus` starts Ollama, the voice audio session (when enabled) and the server. If the installer set up the systemd service, it starts by itself (at boot when lingering is enabled); to try it now: `systemctl --user start nexus`.
4. **Open.** On the server `http://localhost:3000`; from other devices `http://SERVER-IP:3000`. Do not open the `web/index.html` file directly: the page talks to the server over HTTP and the server talks to Ollama. To have sites open on the second PC, use `http://SERVER-IP:3000/remote` (see [Second computer](#second-computer-optional)).
5. **Check voice.** `config/nexus.toml` needs `enabled = true` (listening) and `tts_enabled = true` (spoken replies). If you installed with voice and the installer created the file, they are already set; after a change restart with `systemctl --user restart nexus`.
6. **Speak.** The microphone is the ASUS laptop's, not your phone's. At the top, next to the camera button 📷, there is the microphone button: click it to turn listening on or off. Say "Nexus, che ore sono?" ("what time is it?") and pause. If you say only "Nexus", it replies "Dimmi." and gives you 10 seconds for the command. Whisper also accepts "Next" and "Nexos"; the reply comes out of the laptop speakers.
7. **If it does not hear you.** The header shows **voce: in ascolto** with a small bar that moves when you speak; if there is a problem a red box shows the reason. `curl -s http://localhost:3000/api/voice | python3 -m json.tool` shows `state`, `device` (the microphone in use) and `last_heard`; service logs are in `journalctl --user -u nexus -n 50 --no-pager`. The rest is in [Voice](#voice-optional-experimental).

It installs everything needed into `~/nexus`: the project, the venv, the base dependencies, playback (yt-dlp + ffmpeg), voice (faster-whisper, Piper and the Italian voice), `config/nexus.toml` with voice already enabled, the speech model, the audio group (and the video group when a webcam is present), Ollama and `qwen3:1.7b`. A new login is needed after the install for the audio and video groups. If sudo is available it asks for the password once for the system packages; without permissions it prints the exact commands. Through the pipe, pass options like this: `curl … | bash -s -- --no-voice` (`--no-media`, `--no-model`, `--no-ollama`, `--no-service`, `--dir`, `--ref`, see `--help`). If `~/nexus` already exists, the same command updates the code and dependencies and keeps `config/nexus.toml`, `data/`, `models/` and `.venv`.

After the install one command is enough:

```bash
nexus
```

It starts Ollama, the voice audio session (when enabled) and the server on `http://localhost:3000`; `Ctrl+C` stops it. If the shell cannot find `nexus`, the command lives in `~/.local/bin`: add that folder to `PATH` (or run `~/nexus/nexus`).

#### Automatic start at boot

The installer creates and enables the user service (unless `--no-service`) and, when it has sudo, enables *lingering*: N.E.X.U.S then starts even without a login.

```bash
systemctl --user status nexus
systemctl --user is-enabled nexus
loginctl show-user "$USER" -p Linger
curl -s http://localhost:3000/api/health
```

You need both `enabled` and `Linger=yes`. To try it now: `systemctl --user start nexus`; to stop it: `systemctl --user stop nexus`; logs: `journalctl --user -u nexus -n 50 --no-pager`.

If the service was not enabled:

```bash
mkdir -p ~/.config/systemd/user
cp ~/nexus/systemd/nexus.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now nexus
sudo loginctl enable-linger "$USER"
```

The unit assumes `~/nexus`: if you installed elsewhere, fix `WorkingDirectory` and `ExecStart`. The service runs as your user, so a new login is needed after the install for the `audio` and `video` groups.

#### Updating

From the terminal:

```bash
nexus update
```

Or from the chat: **⚙ → Aggiorna ora**. The update downloads the code again, upgrades the dependencies and keeps `config/nexus.toml`, `data/`, `models/` and `.venv`. When the systemd service is active it restarts it automatically. The chat button cannot ask for the `sudo` password: use `nexus update` from the terminal when system packages must be installed too.

### By hand

```bash
git clone https://github.com/M212-mohamed/N.E.X.U.S.git
cd N.E.X.U.S
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp config/nexus.example.toml config/nexus.toml
uvicorn server.main:app --host 0.0.0.0 --port 3000
```

Open `http://localhost:3000` (use the server's IP address from other devices on the network). The ⚙ button in the header opens the settings: from there you clear chat history and audio cache whenever you want. The short commands work right away; free-form conversation needs the local model:

```bash
ollama pull qwen3:1.7b   # 1.4 GB: the most that fits comfortably in 4 GB of RAM
ollama serve
```

For a bigger model change `model` in `config/nexus.toml` (say `qwen3:8b`) and pull it. The timeout is already 300 seconds and thinking is off, so a spoken answer does not wait for reasoning.

On 4 GB, 2 GB of swap helps too:

```bash
sudo fallocate -l 2G /swapfile && sudo chmod 600 /swapfile
sudo mkswap /swapfile && sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
```

### Date, time and weather (ready)

"Nexus, che giorno è?" and "Nexus, che ora è?" answer from the server clock: no model, no network.

"Che tempo fa?" uses `location`, or the city of the timezone chosen when you installed Debian (`/etc/timezone`, for example `Europe/Rome` → Rome). "Che tempo fa a Milano?" takes it from the sentence.

```toml
[weather]
location = ""   # empty = Debian timezone; set it for a more precise city
timeout = 8
```

Weather comes from [Open-Meteo](https://open-meteo.com) (geocoding + forecast): no API key, free for non-commercial use. It needs internet access; `httpx` is already installed.

If there is no configured city and no useful timezone (for example the server is on UTC), the agent asks the first time: answer "sono di Roma" (or simply "Roma" right after the question) and it saves the city in `data/weather.json`. To change it later: "sono di Napoli" or `location` in the config.

### Voice (optional, experimental)

The microphone is on the mini server, not in the browser:

```bash
pip install -r requirements-voice.txt
sudo apt install libportaudio2   # Debian, Ubuntu, Raspberry Pi OS
python -m voice.tts --download it_IT-riccardo-x_low
```

```toml
[voice]
enabled = true
device = ""          # empty = system default microphone
wake_word = "nexus"
stt_model = "tiny"
tts_enabled = true
tts_voice = "it_IT-riccardo-x_low"
```

With `device = ""` N.E.X.U.S uses the default microphone; if it cannot open it, it tries the other inputs and supported sample rates. You can force a name (even partial) or the index shown by `arecord -l`. The microphone in use is shown in **⚙ → Voce e microfono** and in `GET /api/voice` (`device`).

These are the values `install.sh` writes into a new `config/nexus.toml`; if the file already existed, set them by hand.

The default voice is male (Riccardo, 16 kHz). If you prefer the female one, more natural but medium quality: `tts_voice = "it_IT-paola-medium"`, downloaded with `--download it_IT-paola-medium`.

Restart and say **"Nexus, apri YouTube"**. The first start downloads the speech model too (about 75 MB for `tiny`); after that everything is offline.

- **One command.** `nexus` starts Ollama, the voice audio session (when enabled) and the server; the systemd service runs the same command at boot.
- **Wake word and conversation.** The phrase is looked for in the transcript, so there is no model to train. Whisper tends to write "Nexus" as "Next": the transcriber is primed with neutral examples and the matcher accepts the usual misspellings ("nexos", "neksus", "next"). If you say only "Nexus", it replies "Dimmi." and waits 10 seconds for the command. After a reply you can keep talking for 20 seconds without repeating "Nexus": each sentence goes to the local AI like a normal conversation. The voice examples do not contain music commands, so Whisper cannot start music on its own.
- **Talk with the AI.** Normal questions (for example "chi sei?", "what do you think of…", "explain…") go to the local Ollama model, not to fixed Python replies. The quick rules remain only for exact actions: time, date, weather, opening sites, music and the second PC. When Ollama is not running, the chat says so and how to start it; quick actions still work.
- **Microphone button.** The button next to the camera turns listening on and off without a restart (`POST /api/voice/toggle`). With `enabled = true` in the config, listening starts on at boot; the button turns it off and on whenever you want. If the microphone fails, the button stays on, the red box shows the reason and N.E.X.U.S retries every 5 seconds.
- **Microphone and diagnostics.** The bar next to "voce: in ascolto" shows the input level; if the microphone fails, a red box under the header shows the reason. `GET /api/voice` reports `active`, `state`, `device`, `level` and `error`.
- **Accuracy vs CPU.** `tiny` is fastest; `base` and `small` are more accurate and heavier.
- **Browser playback.** The 🔊 button plays replies in the browser through `POST /api/voice/say`, useful when the server has no speakers.
- **Without a microphone.** `POST /api/voice/simulate` with `{"text": "Nexus, apri YouTube"}` exercises the same path, and `/api/voice` says why the microphone is unavailable.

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

While a track is playing the agent understands **`pausa`, `riprendi`, `avanti`, `indietro`, `stop`**: the commands change the player state on the server (`/api/media/state`, `/api/media/control`) and the page follows it every two seconds.

### Camera (optional)

The server's webcam opens from the chat with the 📷 button: you see the live view, "Scatta foto" saves the JPEG to the browser's downloads, and "Registra" records a video. The recordings stay on the server: you replay and delete them from the panel. If something is missing (for example `ffmpeg` or permission on the webcam) the panel shows **Installa / ripara**: it tries to fix it and, when a password is needed, prints the command to run in the terminal.

```toml
[camera]
enabled = true
device = "/dev/video0"
width = 640        # maximum live resolution
height = 480
fps = 8            # frames per second: keep it low on a Celeron
record_fps = 15    # frames per second while recording
max_record_seconds = 600   # stops on its own after 10 minutes
```

ffmpeg reads the Video4Linux device; OpenCV is not needed. On Debian the user must be in the `video` group:

```bash
sudo usermod -aG video $USER   # then log in again
```

- One live stream at a time: if another program already holds the webcam, the page says so instead of showing a black box.
- "Registra" saves an H.264 MP4 in `data/camera/`; while recording the live view stops, because the webcam cannot be opened twice. Ten minutes take about 20–40 MB: delete the recordings you do not need with ×.
- N.E.X.U.S shows and saves photos and videos but does not interpret them: "Nexus, what do you see?" needs a vision model (for example `moondream`), which on 4 GB would take space away from `qwen3:1.7b`.
- The live view and the recordings are reachable by anyone on your LAN, like the chat: do not expose port 3000 to the internet.

### Second computer (optional)

In every mode N.E.X.U.S can only open sites and music on that PC (and send a notification): no keyboard, mouse, files or screen.

**Direct mode with the IP (settings in the chat).** This is the one where you only type the second PC's IP.

1. On the second PC start the receiver (needs Python 3.9+):

   ```bash
   python client/nexus_client.py --listen
   ```

   If you want a token, add `--token YOUR-WORD` and type the same value in the chat. If Windows asks for firewall permission, allow it for the private network. Keep the program running.
2. In the server chat (`http://localhost:3000`) press **⚙** and, in the **Secondo PC** section, type the **IP of the second PC** (for example `192.168.1.50`). Leave the port at `8765`. Press **Salva** (Save): it applies at once, no restart.
3. Try: `Nexus, apri YouTube sul secondo pc` or `metti Ice Cube sul secondo pc`.

The IP of the second PC is its address on the home network: on Linux see `ip addr`, on Windows `ipconfig` (IPv4 line). If something fails, N.E.X.U.S says so (second PC unreachable, wrong token, closed port). Do not run the receiver together with the `/remote` page or the queue client for the same PC.

**Queue mode, nothing to install:** on the second PC open `http://SERVER-IP:3000/remote`, press **Attiva**, and leave the page and the window it opens running. N.E.X.U.S will open sites there. You need a browser that allows popups and a tab that stays open; if you set `[remote] token`, paste it into the page. This mode is used when the second PC IP in the settings is empty. For automatic start or a PC without a browser there is also the queue client — standard library only, the same file on Linux, Windows and macOS:

```bash
python client/nexus_client.py --server http://192.168.1.50:3000 --device pc2
```

That PC checks the server every two seconds and opens what you ask there:

- `Nexus, apri YouTube sul secondo pc`
- `apri netflix sul pc`
- `metti Ice Cube sul secondo pc` — downloads on the server, plays on that PC

In `config/nexus.toml` (or from the chat, ⚙ → Secondo PC) there are name, IP, port and token:

```toml
[remote]
name = "pc2"
host = ""      # IP of the second PC; empty = queue mode
port = 8765    # receiver port
token = ""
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
│   ├── camera.py        webcam: JPEG frames, MJPEG live view and photos
│   ├── clock.py         local date and time in Italian
│   ├── weather.py       geocoding and forecast from Open-Meteo
│   ├── remote.py        per-device command queues
│   ├── config.py        TOML config loading
│   └── skills/          one module per ability: media
├── voice/
│   ├── wakeword.py      finds "nexus" (and near misses) in the transcript
│   ├── listener.py      microphone loop: speech, silence, agent
│   ├── stt.py           local speech to text (faster-whisper)
│   ├── tts.py           local speech output (Piper)
│   └── pipeline.py      wake word → agent, shared with the API
├── client/
│   └── nexus_client.py  runs on the second PC (Linux, Windows, macOS)
├── web/
│   ├── index.html       local chat interface, no build step
│   ├── style.css        red J.A.R.V.I.S.-style look
│   └── app.js           chat, voice, camera and settings
├── config/
│   └── nexus.example.toml
├── systemd/
│   └── nexus.service    user service for automatic start
├── install.sh
├── nexus                single command to start everything
├── requirements.txt
├── requirements-voice.txt
├── requirements-media.txt
└── README.it.md
```

## Roadmap

- **v0.1 — Skeleton.** ✅ Server, config, local chat, rule-based commands.
- **v0.2 — Voice.** ✅ Wake word, STT, TTS, spoken replies (microphone not yet tested).
- **v0.3 — Actions.** ✅ Playback, queue and the second PC done; the installer sets up Ollama and the tool-capable model.
- **v0.4 — Extensibility.** 🚧 4 skills and settings (data only) in the web UI; documented skill format and examples still missing.
- **v0.5 — Tutorial.** Complete setup guide, written for people starting from zero, plus `docs/`.

## Contributing

Ideas, bug reports and skills are welcome. Open an issue describing what you want N.E.X.U.S to do, or send a pull request with a skill and a short explanation of how to test it. The project is developed in the open; expect things to move and break while it is early.

## License

MIT — see [LICENSE](LICENSE). © 2026 M212-mohamed
