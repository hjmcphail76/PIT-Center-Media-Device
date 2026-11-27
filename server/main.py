from pathlib import Path
from typing import Literal

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from state import AppState

# The api interfaces between the python backend (tracks the match timer, system
# state, and makes REST calls to HA Green for hardware interfacing)

FRONTEND = Path(__file__).resolve().parent.parent / "frontend"

app = FastAPI()
state = AppState()
clients: set[WebSocket] = set()


async def broadcast():
    data = state.model_dump_json()
    for ws in list(clients):
        try:
            await ws.send_text(data)
        except Exception:
            clients.discard(ws)


class ModeRequest(BaseModel):
    # Fixed: there was a missing comma between "ftc-comp" and "frc-comp"
    mode: Literal["splash", "fll-comp", "ftc-comp", "frc-comp"] = "splash"


@app.get("/api/status")
async def get_status():
    return state


@app.post("/api/mode")
async def set_mode(req: ModeRequest):
    state.mode = req.mode
    await broadcast()
    return state


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    await ws.accept()
    clients.add(ws)
    await ws.send_text(state.model_dump_json())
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