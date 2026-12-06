# N.E.X.U.S

**Italiano:** [README.it.md](README.it.md)

> A self-hosted AI agent for your home. Talk to it, or tell it what to do — it runs on your own mini server.

N.E.X.U.S is a voice-first assistant you install and run yourself, a bit like having your own Alexa, but the brain lives on a small machine in your house instead of a datacenter. It listens for its name, understands what you ask, and acts on it. If voice is not convenient, you can just open a local web page and type to it.

```
"Nexus, open Spotify and play Ice Cube"
"Nexus, open YouTube"
"Nexus, on the TV, open Netflix"
```

**Status:** early development. Working today: the local chat, the rule-based commands, and the wake word (pipeline tested; the microphone itself has not been run yet). The table below tracks each feature.

---

## Why

- **It is yours.** No account, no subscription, no vendor deciding what your assistant can do.
- **It is private.** The microphone, the conversation and the model all stay on your mini server.
- **It is cheap to run.** A small home server (mini PC, Raspberry Pi, old laptop) is enough.
- **It is extensible.** New abilities are small, readable skills you add yourself.

## What it does

N.E.X.U.S combines three things in one program:

1. **Voice control** — a wake word ("Nexus"), speech-to-text, an intent router, and a spoken reply.
2. **A local web chat** — a page served by the same mini server where you type what you want, and the agent answers and executes.
3. **Actions** — the agent does things on the machine and on the network: open applications, control playback, open a website, cast something to the TV.

## Planned features

Everything below is planned for the first releases. Nothing is implemented yet.

| Feature | Description | Status |
| --- | --- | --- |
| Local web chat | Chat UI served on `http://localhost:3000`, same agent as the voice path | ✅ v0.1 |
| Wake word | Listens locally for "Nexus", no audio sent anywhere | ✅ v0.2 |
| Speech to text / text to speech | Local models, so the conversation never leaves the server | ✅ STT + TTS |
| Media intents | Opens YouTube / Spotify / Netflix and searches Spotify; headless server returns the link, or opens the app on the TV | 🚧 partial |
| TV intents | LG webOS over the network: open apps, volume, mute, play/pause, power on/off | 🚧 built, not yet run against a TV |
| Free-form requests | Anything that is not a known command goes to the local LLM | 🚧 wired to Ollama, not run yet |
| Skills | Folder of small modules, each one teaching the agent a new action | 🚧 registry + 2 skills |
| Configuration | One config file: microphone, speakers, TV, model, enabled skills | 🚧 TOML only, no UI |
| Conversation history | Stored locally, readable and deletable from the web UI | 🚧 in memory only |

## How it works

The voice path and the web chat share the same core: an intent router that turns a sentence into an action.

```mermaid
flowchart LR
    Mic[Microphone] --> WW[Wake word]
    WW --> STT[Speech to text]
    STT --> Router{Intent router}
    Chat[Local web chat] --> Router
    Router -->|known command| Skills[Skills: apps, media, TV]
    Router -->|free-form| LLM[Local LLM]
    Skills --> Result[Result]
    LLM --> Result
    Result --> TTS[Text to speech]
    Result --> Web[Answer in the browser]
    TTS --> Speaker[Speaker]
```

**Intent router.** Short, predictable commands ("open X", "play Y", "on the TV open Z") are handled by explicit rules, so they answer instantly and never depend on a language model. Everything else is handed to the local model, which picks a skill or answers in words.

**Skills.** Each ability is a small module with a name, a description and an `execute()` function. The model sees the list of skills as its toolbox; the router calls the matching one directly.

## Proposed stack

> These are the defaults chosen to keep the whole thing runnable on one small machine. They are proposals and can change before the first release.

| Part | Proposal | Why |
| --- | --- | --- |
| Core server | Python 3.12 + FastAPI | Good libraries for audio and local models, single small process |
| Speech to text | `faster-whisper` | Fast on CPU, runs offline |
| Text to speech | Piper | Light and natural enough for short replies |
| Wake word | `openWakeWord` | Small and fully local |
| Local model | Ollama (any small instruct model) | Easy install, works on modest hardware |
| Web UI | Small single-page app served by FastAPI | No build step, works on any browser in the LAN |
| TV control | Chromecast and Android TV (ADB) | Covers the common "open Netflix on the TV" case |
| Media control | OS media keys / `playerctl`, optional Spotify Web API | Works without an account, better with one |

## Hardware

- A mini server always on: mini PC, Raspberry Pi 4/5, or an old laptop.
- A USB microphone (or a headset) and a speaker.
- Optional: a TV or Chromecast on the same network, for the TV commands.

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

Open `http://localhost:3000` in a browser (use the server's IP address from the other devices on your network).

Without a language model the short commands still work:

- `apri YouTube`, `apri Spotify`, `apri Netflix`
- `apri Spotify e metti Ice Cube` — opens the Spotify search for that artist

Free-form conversation needs a local model. Install [Ollama](https://ollama.com), then:

```bash
ollama pull llama3.2
ollama serve
```

The model and the rest of the setup live in `config/nexus.toml`.

The agent uses **tool calling**: the local model chooses one of the skills and the server executes it, so "metti qualcosa dei Pink Floyd" becomes a real Spotify search even without a matching rule. Skills marked as destructive stay blocked unless `allow_destructive = true` under `[agent]`. A model without tool support can still chat, but it cannot act.

**This server is headless by design.** There is no browser to open, so `apri YouTube` does not launch one: with an LG TV configured it opens the YouTube app on the TV, otherwise it answers with the link (`https://www.youtube.com`). It never claims to have opened something it did not.

### Voice (optional, experimental)

The microphone is on the mini server, not in the browser. Voice needs the optional extras plus the system audio library:

```bash
pip install -r requirements-voice.txt
sudo apt install libportaudio2   # Debian, Ubuntu, Raspberry Pi OS
```

Download the Italian voice once (about 60 MB), then enable voice and speech in `config/nexus.toml`:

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

Restart the server and say **"Nexus, apri YouTube"**: it opens the site and answers out loud. The first start also downloads the speech model (about 75 MB for `tiny`); after that everything is offline.

- **Wake word.** The phrase is looked for in the transcript, so there is no model to train. Whisper tends to write "Nexus" as "Next": the transcriber is primed with example commands and the matcher accepts the usual misspellings ("nexos", "neksus", "next"). With that prompt, `tiny` already gets "Nexus, apri YouTube" right.
- **Accuracy vs CPU.** `tiny` is the fastest; `base` and `small` are more accurate and heavier. Change `stt_model` if the microphone mishears you.
- **Browser playback.** The 🔊 button in the chat speaks replies in the browser through `POST /api/voice/say` — handy when the mini server has no speakers.
- **Without a microphone.** `POST /api/voice/simulate` with `{"text": "Nexus, apri YouTube"}` exercises the same path, and `/api/voice` reports why the microphone is unavailable instead of failing silently.

### TV (LG, optional)

An LG webOS TV on the same network can be driven directly. On the TV enable *Settings → General → Devices → External Devices → TV On With Mobile* (older models: *LG Connect Apps*), install the extra and pair once — the TV asks you to confirm on screen:

```bash
pip install -r requirements-tv.txt
python -m server.skills.tv pair 192.168.1.50
```

The command prints the block to paste into `config/nexus.toml`:

```toml
[tv]
host = "192.168.1.50"
client_key = "…"
mac = "AA:BB:CC:DD:EE:FF"
```

Then say **"Nexus, nella TV apri Netflix"**, or "pausa", "alza il volume", "spegni la TV". App names are matched against the TV's own list, so YouTube, Prime Video and Spotify work without hardcoded ids; `python -m server.skills.tv apps 192.168.1.50` lists them.

What the TV cannot do: opening Netflix lands on its home screen (picking a title needs the remote), and playback inside an app only reacts to the transport commands (play, pause, stop, fast forward, rewind).

A step-by-step tutorial written for people starting from zero is part of the goal of this project.

## Project structure

Planned layout; folders appear as the code lands.

```
nexus/
├── server/
│   ├── main.py          HTTP API and the local chat route
│   ├── agent.py         intent router + local model client
│   ├── config.py        config loading
│   └── skills/          one module per ability: media, tv (LG webOS)
├── voice/
│   ├── wakeword.py      finds "nexus" (and near misses) in the transcript
│   ├── listener.py      microphone loop: speech, silence, agent
│   ├── stt.py           local speech to text (faster-whisper)
│   ├── tts.py           local speech output (Piper)
│   └── pipeline.py      wake word → agent, shared with the API
├── web/
│   └── index.html       local chat interface, no build step
├── config/
│   └── nexus.example.toml
├── requirements.txt
├── requirements-voice.txt
├── requirements-tv.txt
└── README.it.md

Planned next: text to speech and `docs/` (setup guide and tutorial).
```

## Roadmap

- **v0.1 — Skeleton.** Server, config file, local web chat, rule-based commands.
- **v0.2 — Voice.** Wake word, speech to text, text to speech, spoken replies.
- **v0.3 — Actions.** Skills for applications, media playback and the TV.
- **v0.4 — Extensibility.** Skill format documented, example skills, settings in the web UI.
- **v0.5 — Tutorial.** Complete setup guide, written for people starting from zero.

## Contributing

Ideas, bug reports and skills are welcome. Open an issue describing what you want N.E.X.U.S to do, or send a pull request with a skill and a short explanation of how to test it. The project is developed in the open; expect things to move and break while it is early.

## License

MIT — see [LICENSE](LICENSE). © 2026 M212-mohamed
