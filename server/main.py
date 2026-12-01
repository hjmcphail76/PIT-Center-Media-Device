import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from sheet import SheetWatcher
from timer import MatchTimer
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
timer = MatchTimer(150, on_tick=send_tick)


@app.post("/api/timer/start")
async def start_timer():
    await timer.start()
    return {"running": timer.running} #boolean to indicate if the timer is running


@app.post("/api/timer/stop")
async def stop_timer():
    await timer.stop()  # stops AND resets to the full duration
    return {"running": timer.running}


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
    await ws.send_text(make_message("timer_tick", {"remaining": timer.remaining}))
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