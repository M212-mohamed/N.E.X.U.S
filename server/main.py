"""Server HTTP di N.E.X.U.S: API e chat web locale."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import playback, skills
from .agent import Agent
from .config import load_config
from voice import pipeline
from voice.tts import Speaker, TtsUnavailable

WEB_DIR = Path(__file__).resolve().parent.parent / "web"

config = load_config()
agent = Agent(config)
speaker = Speaker(config.tts_voice, config.tts_speed)


@asynccontextmanager
async def lifespan(app: FastAPI):
    listener = None
    if config.voice_enabled:
        from voice.listener import VoiceListener

        listener = VoiceListener(agent, config)
        listener.start()
    app.state.listener = listener
    try:
        yield
    finally:
        if listener is not None:
            listener.stop()


app = FastAPI(title="N.E.X.U.S", version="0.1.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


class VoiceIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


class MediaControlIn(BaseModel):
    action: str = Field(pattern="^(play|pause|resume|next|previous|stop)$")


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html")


@app.get("/api/health")
def health() -> dict[str, str]:
    return {
        "status": "ok",
        "version": app.version,
        "model": config.llm_model,
        "llm": config.llm_base_url,
    }


@app.get("/api/skills")
def list_skills() -> dict[str, list[dict[str, str]]]:
    return {
        "skills": [
            {"name": skill.name, "description": skill.description}
            for skill in skills.SKILLS.values()
        ]
    }


@app.post("/api/chat")
async def chat(body: ChatIn) -> dict[str, str | None]:
    reply = await agent.chat(body.message)
    return {
        "reply": reply.text,
        "source": reply.source,
        "skill": reply.skill,
        "audio": reply.audio,
    }


@app.get("/api/media/state")
def media_state() -> dict[str, object]:
    return playback.state()


@app.post("/api/media/control")
def media_control(body: MediaControlIn) -> dict[str, object]:
    try:
        message = playback.control(body.action)
    except playback.PlaybackUnavailable as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return {"message": message, "state": playback.state()}


@app.get("/api/media/audio/{name}")
def media_audio(name: str) -> FileResponse:
    path = playback.audio_path(name)
    if path is None:
        raise HTTPException(status_code=404, detail="file audio non trovato")
    return FileResponse(
        path,
        media_type=playback.media_type(path),
        headers={"Cache-Control": "private, max-age=3600"},
    )


@app.get("/api/voice")
def voice_status() -> dict[str, object]:
    listener = getattr(app.state, "listener", None)
    if listener is None:
        return {
            "enabled": config.voice_enabled,
            "state": "disabled" if not config.voice_enabled else "stopped",
            "wake_word": config.wake_word,
            "model": config.stt_model,
            "tts": config.tts_enabled,
            "tts_voice": config.tts_voice,
            "tts_error": "",
            "last_heard": "",
            "last_reply": "",
            "last_wake_at": "",
            "error": "",
        }
    return {"enabled": True, **listener.status()}


@app.post("/api/voice/simulate")
async def voice_simulate(body: VoiceIn) -> dict[str, object]:
    """Prova il percorso voce senza microfono, passando il testo trascritto."""
    return await pipeline.handle(agent, body.text, config.wake_word)


@app.post("/api/voice/say")
def voice_say(body: VoiceIn) -> Response:
    """Restituisce la frase come WAV: il browser la può riprodurre."""
    try:
        audio = speaker.wav_bytes(body.text)
    except TtsUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"errore di sintesi: {exc}") from exc
    return Response(
        content=audio,
        media_type="audio/wav",
        headers={"Cache-Control": "no-store"},
    )


@app.post("/api/reset")
def reset() -> dict[str, str]:
    agent.reset()
    return {"status": "ok"}
