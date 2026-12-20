"""Server HTTP di N.E.X.U.S: API e chat web locale."""

from __future__ import annotations

import threading
from contextlib import asynccontextmanager
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import FileResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import camera, playback, remote, skills, updater
from .agent import Agent
from .config import load_config, remote_public, update_remote_settings
from voice import pipeline
from voice.tts import Speaker, TtsUnavailable

WEB_DIR = Path(__file__).resolve().parent.parent / "web"

config = load_config()
agent = Agent(config)
speaker = Speaker(config.tts_voice, config.tts_speed)
_voice_lock = threading.Lock()


def _listener_active(application: FastAPI) -> bool:
    listener = getattr(application.state, "listener", None)
    return listener is not None and listener.is_alive()


def _start_voice(application: FastAPI) -> None:
    if _listener_active(application):
        return
    from voice.listener import VoiceListener

    listener = VoiceListener(agent, config)
    application.state.listener = listener
    listener.start()


def _stop_voice(application: FastAPI) -> None:
    listener = getattr(application.state, "listener", None)
    application.state.listener = None
    if listener is not None:
        listener.stop()
        listener.join(timeout=2.0)


@asynccontextmanager
async def lifespan(application: FastAPI):
    application.state.listener = None
    if config.voice_enabled:
        _start_voice(application)
    try:
        yield
    finally:
        try:
            camera.stop_recording()
        except camera.CameraUnavailable:
            pass
        _stop_voice(application)


app = FastAPI(title="N.E.X.U.S", version="0.1.0", lifespan=lifespan)


@app.middleware("http")
async def no_cache_ui(request, call_next):
    """Pagina e API sempre fresche: il browser non tiene CSS/JS/HTML vecchi."""
    response = await call_next(request)
    path = request.url.path
    if path == "/" or path.startswith(("/static/", "/api/")):
        if "cache-control" not in response.headers:
            response.headers["Cache-Control"] = "no-store"
    return response


app.mount("/static", StaticFiles(directory=WEB_DIR), name="static")


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)


class VoiceIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


class MediaControlIn(BaseModel):
    action: str = Field(pattern="^(play|pause|resume|next|previous|stop)$")


class RemotePushIn(BaseModel):
    device: str = Field(min_length=1, max_length=64)
    action: str = Field(pattern="^(open_url|notify)$")
    url: str = ""
    text: str = ""


class RemoteAckIn(BaseModel):
    device: str = Field(min_length=1, max_length=64)
    id: str = Field(min_length=1, max_length=64)
    ok: bool = True
    error: str = ""


class RemoteConfigIn(BaseModel):
    host: str = ""
    port: int = 8765
    token: str = ""
    clear_token: bool = False


def _remote_token(token: str | None) -> None:
    if config.remote_token and token != config.remote_token:
        raise HTTPException(status_code=401, detail="token mancante o errato")


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html")


@app.get("/remote", include_in_schema=False)
def remote_page() -> FileResponse:
    return FileResponse(WEB_DIR / "remote.html")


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


@app.post("/api/remote/push")
def remote_push(
    body: RemotePushIn, x_nexus_token: str | None = Header(default=None)
) -> dict[str, object]:
    _remote_token(x_nexus_token)
    return remote.push(body.device, body.action, body.url, body.text)


@app.get("/api/remote/next", response_model=None)
def remote_next(
    device: str, x_nexus_token: str | None = Header(default=None)
) -> dict[str, object] | Response:
    _remote_token(x_nexus_token)
    item = remote.next_for(device)
    if item is None:
        return Response(status_code=204)
    return item


@app.post("/api/remote/ack")
def remote_ack(
    body: RemoteAckIn, x_nexus_token: str | None = Header(default=None)
) -> dict[str, str]:
    _remote_token(x_nexus_token)
    remote.acknowledge(body.device, body.id, body.ok, body.error)
    return {"status": "ok"}


@app.get("/api/remote/status")
def remote_status(
    device: str, x_nexus_token: str | None = Header(default=None)
) -> dict[str, object]:
    _remote_token(x_nexus_token)
    return remote.status(device)


@app.post("/api/remote/config")
def remote_config(body: RemoteConfigIn) -> dict[str, object]:
    global config
    try:
        updated = update_remote_settings(
            host=body.host,
            port=body.port,
            token=body.token,
            clear_token=body.clear_token,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    config = updated
    agent.config = updated
    return {"status": "ok", "remote": remote_public(updated)}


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


@app.get("/api/settings")
def settings_info() -> dict[str, object]:
    return {
        "model": config.llm_model,
        "media_enabled": config.media_enabled,
        "voice_enabled": config.voice_enabled,
        "history": len(agent.history),
        "cache": playback.cache_stats(),
        "remote": remote_public(config),
    }


@app.post("/api/media/clear")
def media_clear() -> dict[str, object]:
    return {"message": "Cache audio svuotata.", **playback.clear_cache()}


@app.get("/api/camera/status")
def camera_status() -> dict[str, object]:
    return camera.status(config)


@app.get("/api/camera/snapshot")
def camera_snapshot(download: bool = False) -> Response:
    try:
        image = camera.snapshot(config)
    except camera.CameraUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    headers = {"Cache-Control": "no-store"}
    if download:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        headers["Content-Disposition"] = f'attachment; filename="nexus-{stamp}.jpg"'
    return Response(content=image, media_type="image/jpeg", headers=headers)


@app.get("/api/camera/stream")
def camera_stream() -> StreamingResponse:
    issue = camera.problem(config)
    if issue:
        raise HTTPException(status_code=503, detail=issue)
    try:
        camera.reserve(config)
    except camera.CameraUnavailable as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    return StreamingResponse(
        camera.stream(config),
        media_type=f"multipart/x-mixed-replace; boundary={camera.BOUNDARY}",
        headers={"Cache-Control": "no-store"},
    )


@app.get("/api/camera/recordings")
def camera_recordings() -> dict[str, object]:
    return {"recordings": camera.recordings()}


@app.get("/api/camera/recordings/{name}")
def camera_recording(name: str) -> FileResponse:
    path = camera.recording_path(name)
    if path is None:
        raise HTTPException(status_code=404, detail="registrazione non trovata")
    return FileResponse(
        path,
        media_type="video/mp4",
        headers={"Cache-Control": "private, max-age=3600"},
    )


@app.delete("/api/camera/recordings/{name}")
def camera_recording_delete(name: str) -> dict[str, str]:
    try:
        message = camera.delete_recording(name)
    except camera.CameraUnavailable as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return {"message": message}


@app.post("/api/camera/record/start")
def camera_record_start() -> dict[str, object]:
    try:
        return camera.start_recording(config)
    except camera.CameraUnavailable as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.post("/api/camera/record/stop")
def camera_record_stop() -> dict[str, object]:
    try:
        return camera.stop_recording()
    except camera.CameraUnavailable as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.post("/api/camera/install")
def camera_install() -> dict[str, object]:
    return camera.install(config)


@app.post("/api/update")
def update_start() -> dict[str, object]:
    try:
        return updater.start()
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.get("/api/update/status")
def update_status() -> dict[str, object]:
    return updater.status()


@app.get("/api/voice")
def voice_status() -> dict[str, object]:
    listener = getattr(app.state, "listener", None)
    active = listener is not None and listener.is_alive()
    if listener is None:
        return {
            "enabled": config.voice_enabled,
            "active": False,
            "state": "disabled" if not config.voice_enabled else "stopped",
            "wake_word": config.wake_word,
            "model": config.stt_model,
            "tts": config.tts_enabled,
            "tts_voice": config.tts_voice,
            "tts_error": "",
            "last_heard": "",
            "last_reply": "",
            "last_wake_at": "",
            "device": "",
            "level": 0.0,
            "error": "",
        }
    return {"enabled": True, "active": active, **listener.status()}


@app.post("/api/voice/toggle")
def voice_toggle() -> dict[str, object]:
    """Accende o spegne il microfono su richiesta (pulsante nella chat)."""
    with _voice_lock:
        if _listener_active(app):
            _stop_voice(app)
        else:
            _start_voice(app)
    return voice_status()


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
