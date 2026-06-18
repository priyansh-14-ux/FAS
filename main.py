import asyncio
import json
from datetime import date
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import HTMLResponse, FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import uvicorn
from fastapi.staticfiles import StaticFiles

from attendance_core import AttendanceSystem
import db

app = FastAPI(title="Face Attendance System")
app.mount("/static", StaticFiles(directory="."), name="static")
system = AttendanceSystem()
event_queue: asyncio.Queue = asyncio.Queue()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Serve static HTML pages ──────────────────────────────────────────────────
@app.get("/shared.css")
async def shared_css():
    return FileResponse("shared.css", media_type="text/css")
def _read(filename: str) -> str:
    with open(filename, "r", encoding="utf-8") as f:
        return f.read()


@app.get("/", response_class=HTMLResponse)
async def index():
    return _read("index.html")


@app.get("/session", response_class=HTMLResponse)
async def session_page():
    return _read("session.html")


@app.get("/register", response_class=HTMLResponse)
async def register_page():
    return _read("register.html")


@app.get("/directory", response_class=HTMLResponse)
async def directory_page():
    return _read("directory.html")


@app.get("/records", response_class=HTMLResponse)
async def records_page():
    return _read("records.html")


# ── Session Control ──────────────────────────────────────────────────────────

class SessionRequest(BaseModel):
    event: str = "SCAN"
    camera_index: int = 0


@app.post("/session/start")
async def start_session(req: SessionRequest):
    if system.is_session_running():
        raise HTTPException(400, "Session already running")
    loop = asyncio.get_running_loop()

    def on_marked(data):
        msg = json.dumps({
            "name": data["name"],
            "roll": data["roll"],
            "confidence": round(data["confidence"] * 100, 1),
            "event": data["event"],
            "time": date.today().strftime("%H:%M"),
        })
        loop.call_soon_threadsafe(event_queue.put_nowait, msg)

    system.start_session(event=req.event, camera_index=req.camera_index, on_marked=on_marked)
    return {"status": "started", "event": req.event}


@app.post("/session/stop")
async def stop_session():
    system.stop_session()
    return {"status": "stopped"}


@app.get("/session/status")
async def session_status():
    return {"running": system.is_session_running()}


# ── SSE Live Feed ────────────────────────────────────────────────────────────

@app.get("/events")
async def event_stream(request: Request):
    async def generator():
        yield "data: {\"type\":\"connected\"}\n\n"
        while True:
            if await request.is_disconnected():
                break
            try:
                data = await asyncio.wait_for(event_queue.get(), timeout=15)
                yield f"event: attendance\ndata: {data}\n\n"
            except asyncio.TimeoutError:
                yield ": heartbeat\n\n"
    return StreamingResponse(generator(), media_type="text/event-stream")


# ── Attendance Data ──────────────────────────────────────────────────────────

@app.get("/attendance/today")
async def get_today():
    records = system.attendance_today()
    return {"records": records, "count": len(records)}


@app.get("/attendance/range")
async def get_range(start: str, end: str, event: str = ""):
    records = system.attendance_range(start, end, event)
    return {"records": records, "count": len(records)}


@app.get("/attendance/download/all")
async def download_all():
    path = system.export_excel("attendance_all.xlsx")
    return FileResponse(str(path), filename="attendance_all.xlsx",
                        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@app.get("/attendance/download/today")
async def download_today():
    path = system.export_excel_today("attendance_today.xlsx")
    return FileResponse(str(path), filename="attendance_today.xlsx",
                        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


# ── Persons Directory ────────────────────────────────────────────────────────

class RegisterRequest(BaseModel):
    roll_no: str
    user_id: str
    name: str
    samples: int = 5
    camera_index: int = 0


@app.get("/persons")
async def list_persons():
    persons = system.list_persons()
    return {"persons": persons, "count": len(persons)}


@app.post("/persons/register")
async def register_person(req: RegisterRequest):
    # Run blocking camera capture in thread executor
    loop = asyncio.get_running_loop()
    ok = await loop.run_in_executor(
        None,
        lambda: system.register(req.roll_no, req.user_id, req.name, req.camera_index, req.samples)
    )
    if ok:
        return {"status": "registered", "name": req.name}
    raise HTTPException(500, "Failed to capture face. Check webcam.")


@app.delete("/persons/{roll_no}")
async def deactivate_person(roll_no: str):
    system.delete_person(roll_no)
    return {"status": "deactivated", "roll_no": roll_no}


# ── Backup ───────────────────────────────────────────────────────────────────

@app.post("/backup")
async def backup():
    path = system.backup()
    return {"status": "ok", "file": str(path)}


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=False)
