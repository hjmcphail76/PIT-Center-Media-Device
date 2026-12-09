import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import uvicorn
import ha_rest_api
from sheet import SheetWatcher
import timer # type: ignore
from state import AppState, FllView

# The api interfaces between the python backend (tracks the match timer, system
# state, and makes REST calls to HA Green for hardware interfacing)

FRONTEND = Path(__file__).resolve().parent.parent / "frontend"

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Code before `yield` runs once at server startup, code after it at shutdown.
    # (`sheet` is created further down; this only runs after the whole file loads.)
    sheet.start()
    yield
    await sheet.stop()


app = FastAPI(lifespan=lifespan)
state = AppState()
clients: set[WebSocket] = set()


# Every message to the browsers is an "envelope": {"type": ..., "data": ...}.
# The page reads "type" to decide which handler gets "data".
def make_message(msg_type: str, data) -> str:
    return json.dumps({"type": msg_type, "data": data})


async def send_all(msg_type: str, data):
    text = make_message(msg_type, data)
    for ws in list(clients):
        try:
            await ws.send_text(text)
        except Exception:
            clients.discard(ws)


async def broadcast():
    """Send the full app state to every client."""
    await send_all("state", state.model_dump())


class ModeRequest(BaseModel):
    mode: Literal["splash", "fll-comp", "ftc-comp", "frc-comp"] = "splash"


@app.get("/api/status")
async def get_status():
    return state


@app.post("/api/mode")
async def set_mode(req: ModeRequest):
    state.mode = req.mode
    await broadcast()
    return state


# Maps the channel name to a PreSonus mixer channel.
# TODO: replace these placeholder numbers with the real channel numbers.
AUDIO_CHANNELS = {"mic": 1, "music": 2}
AUDIO_FADE_RATE = 10


async def fade_channel(setting: str, percent: float) -> None:
    """Fade a mixer channel to `percent` (0-100) through Home Assistant.
    Raises a 502 if Home Assistant can't be reached or rejects the call.
    We're already inside FastAPI's event loop, so we await directly."""
    result = await ha_rest_api.call_ha_script(
        "presonus_fade_channel",
        {
            "channel": AUDIO_CHANNELS[setting],
            "percent": percent,
            "rate": AUDIO_FADE_RATE,
        },
    )
    if not result["success"]:
        print(f"Error setting {setting} volume: {result['error']}")
        raise HTTPException(status_code=502, detail=result["error"])


def music_target(music) -> int:
    """The level the music should be at right now."""
    return music.low if music.ducked else music.high


def mic_target(mic) -> int:
    return 0 if mic.muted else mic.level


# In every route below the hardware is updated FIRST. If Home Assistant fails,
# the saved state is left alone, so the screen never claims something that
# didn't actually happen.

class MusicRangeRequest(BaseModel):
    low: int
    high: int


@app.post("/api/audio/music-range")
async def set_music_range(req: MusicRangeRequest):
    """Save the music Low/High presets. If that changes the level currently in
    effect (e.g. you moved High while not ducked), fade to the new level."""
    if not 0 <= req.low <= req.high <= 100:
        raise HTTPException(status_code=400, detail="Need 0 <= low <= high <= 100")
    music = state.audio.music
    new = music.model_copy(update={"low": req.low, "high": req.high})
    if music_target(new) != music_target(music):
        await fade_channel("music", music_target(new))
    state.audio.music = new
    await broadcast()
    return state


class DuckRequest(BaseModel):
    ducked: bool


@app.post("/api/audio/set-audio-duck")
async def set_audio_duck(req: DuckRequest):
    """Duck the music down to Low, or bring it back up to High."""
    new = state.audio.music.model_copy(update={"ducked": req.ducked})
    await fade_channel("music", music_target(new))
    state.audio.music = new
    await broadcast()
    return state


class MicLevelRequest(BaseModel):
    level: int


@app.post("/api/audio/mic-level")
async def set_mic_level(req: MicLevelRequest):
    if not 0 <= req.level <= 100:
        raise HTTPException(status_code=400, detail="Volume must be between 0 and 100")
    new = state.audio.mic.model_copy(update={"level": req.level})
    if not new.muted:
        await fade_channel("mic", new.level)
    state.audio.mic = new
    await broadcast()
    return state


class MicMuteRequest(BaseModel):
    muted: bool


@app.post("/api/audio/mic-mute")
async def set_mic_mute(req: MicMuteRequest):
    """Mute fades the mic to 0; unmute fades it back to its saved level."""
    new = state.audio.mic.model_copy(update={"muted": req.muted})
    await fade_channel("mic", mic_target(new))
    state.audio.mic = new
    await broadcast()
    return state


# The original direct-volume route (not used by the page right now).
@app.post("/api/set-audio-channel-volume")
async def set_audio_volume(request: Request):
    data = await request.json()

    setting = data.get("setting")
    if setting not in AUDIO_CHANNELS:
        raise HTTPException(status_code=400, detail="Invalid setting")

    try:
        level = float(data.get("level", 0))
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="Volume must be a number")

    if not 0 <= level <= 100:
        raise HTTPException(status_code=400, detail="Volume must be between 0 and 100")

    await fade_channel(setting, level)
    return {"ok": True, "setting": setting, "level": level}


# ---- FLL screen: spreadsheet vs timer ---------------------------------

class FllViewRequest(BaseModel):
    view: FllView


@app.post("/api/fll-view")
async def set_fll_view(req: FllViewRequest):
    state.fll_view = req.view #update global state, then broadcast to all clients
    await broadcast()
    return state


async def send_tick(remaining: int):
    await send_all("timer_tick", {"remaining": remaining})


# The timer calls send_tick every time the displayed second changes.
match_timer = timer.MatchTimer(150, on_tick=send_tick)

@app.post("/api/timer/start")
async def start_timer():
    await match_timer.start()
    return {"running": match_timer.running}


@app.post("/api/timer/stop")
async def stop_timer():
    await match_timer.stop()  # stops AND resets to the full duration
    return {"running": match_timer.running}


# ---- Google Sheet -----------------------------------------------------

SHEET_ID = "1-5mJThqLC2_LXCNhgMTEwih_DBoSA6o5JmMCGTPGM5Y"
SHEET_GID = "258163317"
SHEET_URL = (
    f"https://docs.google.com/spreadsheets/d/{SHEET_ID}/gviz/tq"
    f"?tqx=out:csv&gid={SHEET_GID}"
)
SHEET_POLL_SECONDS = 5


async def send_sheet(rows):
    await send_all("sheet", {"rows": rows})

# Checks the sheet every few seconds and calls send_sheet only when it changed.
sheet = SheetWatcher(SHEET_URL, SHEET_POLL_SECONDS, on_change=send_sheet)


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    await ws.accept()
    clients.add(ws)
    await ws.send_text(make_message("state", state.model_dump()))
    # Also send the current time, so a page that connects mid-match isn't stale.
    await ws.send_text(make_message("timer_tick", {"remaining": match_timer.remaining}))
    await ws.send_text(make_message("sheet", {"rows": sheet.rows}))
    try:
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        # Runs on any exit, so a dead socket never lingers in the set
        clients.discard(ws)


# Static frontends. Keep these AFTER all the routes above.
# html=True serves index.html when the folder URL is requested.
app.mount("/display", StaticFiles(directory=FRONTEND / "display", html=True), name="display")
app.mount("/control", StaticFiles(directory=FRONTEND / "control", html=True), name="control")


if __name__ == "__main__":
    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)