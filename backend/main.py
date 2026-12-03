"""Class Assistant: AI backend + frontend, served together (FastAPI).

Run:   uvicorn main:app --reload --port 8000
App:   http://localhost:8000          API docs: http://localhost:8000/docs
"""
import datetime as dt
import shutil
import traceback
import uuid
from pathlib import Path
from typing import List, Optional

from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")  # must run before importing ai (it reads env vars)

from fastapi import BackgroundTasks, FastAPI, File, Form, HTTPException, UploadFile  # noqa: E402
from fastapi.middleware.cors import CORSMiddleware  # noqa: E402
from fastapi.responses import Response  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from pydantic import BaseModel  # noqa: E402

import ai  # noqa: E402
import extract  # noqa: E402
import store  # noqa: E402

app = FastAPI(title="Class Assistant API", version="2.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

MAX_NOTE_BYTES = 10 * 1024 * 1024


# ------------------------------------------------------------------- helpers
def now_iso() -> str:
    return dt.datetime.now().replace(microsecond=0).isoformat()


def mmss(sec: Optional[float]) -> str:
    return "" if sec is None else f"{int(sec) // 60:02d}:{int(sec) % 60:02d}"


def new_record(title: str, client_id: Optional[str], recorded_at: Optional[str], source: str) -> dict:
    title = (title or "").strip()
    rec = {
        "id": "rec_" + uuid.uuid4().hex[:8],
        "client_id": client_id,
        "title": title or "New recording",
        "auto_title": not title,  # let the AI name it when the user gave no title
        "source": source,  # "audio" | "text" | "offline-sync"
        "status": "processing",  # processing | done | failed
        "stage": "queued",  # queued | transcribing | analyzing | done
        "created_at": now_iso(),
        "recorded_at": recorded_at or now_iso(),
        "transcript": [],
        "summary": "",
        "key_points": [],
        "topics": [],
        "action_items": [],
        "notes": [],
        "comparison": None,
        "error": None,
    }
    store.save(rec)
    return rec


def process(rec_id: str, audio_path: Optional[str] = None, text: Optional[str] = None) -> None:
    """Background pipeline: transcribe -> summarize / extract action items."""
    try:
        rec = store.get(rec_id)
        if audio_path:
            store.update(rec_id, stage="transcribing")
            segments = ai.transcribe_audio(audio_path)
            if not segments:
                raise RuntimeError("No speech was detected in the recording")
        else:
            segments = ai.text_to_segments(text or "")
            if not segments:
                raise RuntimeError("The transcript is empty")
        store.update(rec_id, transcript=segments, stage="analyzing")
        result = ai.analyze(segments, rec["recorded_at"])
        ai_title = result.pop("title", "")
        fields = dict(result, status="done", stage="done")
        if rec.get("auto_title") and ai_title:
            fields["title"] = ai_title
        store.update(rec_id, **fields)
    except Exception as e:  # noqa: BLE001
        traceback.print_exc()
        store.update(rec_id, status="failed", error=str(e))


def get_or_404(rec_id: str) -> dict:
    rec = store.get(rec_id)
    if not rec:
        raise HTTPException(404, "Recording not found")
    return rec


def require_done(rec: dict) -> dict:
    if rec["status"] == "failed":
        raise HTTPException(409, f"Processing failed: {rec.get('error') or 'unknown error'}")
    if rec["status"] != "done":
        raise HTTPException(409, f"Still processing ({rec['stage']}). Try again in a moment.")
    return rec


AUDIO_EXT = {"webm": ".webm", "ogg": ".ogg", "mp4": ".m4a", "m4a": ".m4a", "x-m4a": ".m4a", "wav": ".wav",
             "x-wav": ".wav", "wave": ".wav", "mpeg": ".mp3", "mp3": ".mp3", "aac": ".aac", "flac": ".flac"}


def audio_suffix(upload: UploadFile) -> str:
    """Browsers send audio as WebM/MP4 with no file extension, so go by content type."""
    sub = (upload.content_type or "").split(";")[0].strip().lower().split("/")[-1]
    if sub in AUDIO_EXT:
        return AUDIO_EXT[sub]
    return Path(upload.filename or "").suffix.lower() or ".webm"


def ics_escape(s: str) -> str:
    return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def all_tasks(rec: dict) -> list:
    """Tasks found by the AI plus the ones the student typed in."""
    mine = [{"task": t["title"], "due": t.get("due"), "owner": "Me"} for t in rec.get("my_tasks", [])]
    return rec["action_items"] + mine


def build_ics(rec: dict) -> tuple:
    events, n = [], 0
    for i, a in enumerate(all_tasks(rec)):
        if not a.get("due"):
            continue
        day = dt.date.fromisoformat(a["due"])
        n += 1
        events += [
            "BEGIN:VEVENT",
            f"UID:{rec['id']}-{i}@class-assistant",
            f"DTSTAMP:{dt.datetime.utcnow().strftime('%Y%m%dT%H%M%SZ')}",
            f"DTSTART;VALUE=DATE:{day.strftime('%Y%m%d')}",
            f"DTEND;VALUE=DATE:{(day + dt.timedelta(days=1)).strftime('%Y%m%d')}",
            f"SUMMARY:{ics_escape(a['task'])}",
            f"DESCRIPTION:{ics_escape('From: ' + rec['title'] + chr(10) + 'Owner: ' + a.get('owner', ''))}",
            "BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:Reminder", "TRIGGER:-P1D", "END:VALARM",
            "END:VEVENT",
        ]
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Class Assistant//EN", *events, "END:VCALENDAR"]
    return "\r\n".join(lines) + "\r\n", n


def ics_response(rec: dict) -> Response:
    content, n = build_ics(rec)
    if n == 0:
        raise HTTPException(404, "No action items with a due date")
    return Response(content, media_type="text/calendar",
                    headers={"Content-Disposition": f'attachment; filename="{rec["id"]}.ics"'})


def do_ask(rec_id: str, question: str, history: Optional[list] = None) -> dict:
    rec = require_done(get_or_404(rec_id))
    if not question.strip():
        raise HTTPException(400, "Empty question")
    try:
        return ai.answer_question(rec, question, history)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"AI error: {e}")


class CompareIn(BaseModel):
    topics: Optional[List[str]] = None
    force: bool = False


def do_compare(rec_id: str, body: Optional[CompareIn]) -> dict:
    body = body or CompareIn()
    rec = require_done(get_or_404(rec_id))
    if rec.get("comparison") and not body.force and not body.topics:
        return rec["comparison"]
    try:
        result = ai.compare_topics(rec, body.topics)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"AI error: {e}")
    store.update(rec_id, comparison=result)
    return result


class AskIn(BaseModel):
    question: str
    history: List[dict] = []  # earlier messages: {"role": "me"|"bot", "text": str}


class TaskIn(BaseModel):
    title: str
    due: Optional[dt.date] = None


# =========================================================================
#  Routes the frontend uses  (/classes ...)
# =========================================================================
def to_class(rec: dict) -> dict:
    return {
        "id": rec["id"],
        "title": rec["title"],
        "status": rec["status"],
        "stage": rec["stage"],
        "error": rec.get("error"),
        "summary": rec["summary"],
        "key_points": rec["key_points"],
        "topics": rec["topics"],
        "tasks": [{"title": a["task"], "due": a.get("due"), "owner": a.get("owner", "")}
                  for a in rec["action_items"]] + [dict(t, manual=True) for t in rec.get("my_tasks", [])],
        "transcript": [{"time": mmss(s.get("start")), "speaker": s.get("speaker", "Speaker"), "text": s["text"]}
                       for s in rec["transcript"]],
        "notes": rec.get("notes", []),
        "comparison": rec.get("comparison"),
    }


@app.get("/classes")
def list_classes():
    return [{"id": r["id"], "title": r["title"], "status": r["status"]}
            for r in store.list_all() if r["status"] != "failed"]


@app.get("/classes/{class_id}")
def get_class(class_id: str):
    return to_class(get_or_404(class_id))


@app.post("/classes/{class_id}/notes")
async def add_note(class_id: str, file: UploadFile = File(...)):
    get_or_404(class_id)
    data = await file.read()
    if len(data) > MAX_NOTE_BYTES:
        raise HTTPException(413, "File is larger than 10 MB")
    try:
        text = extract.extract_text(file.filename or "", data).strip()
    except ValueError as e:
        raise HTTPException(422, str(e))
    except Exception:  # noqa: BLE001
        raise HTTPException(422, "Could not read this file")
    if not text:
        raise HTTPException(422, "No text found in this file (scanned PDFs are not supported)")
    note = {"id": uuid.uuid4().hex[:8], "name": file.filename or "note", "text": text}
    rec = get_or_404(class_id)
    store.update(class_id, notes=rec.get("notes", []) + [note])
    return note


@app.delete("/classes/{class_id}/notes/{note_id}", status_code=204)
def delete_note(class_id: str, note_id: str):
    rec = get_or_404(class_id)
    store.update(class_id, notes=[n for n in rec.get("notes", []) if n["id"] != note_id])
    return Response(status_code=204)


def new_task(body: TaskIn) -> dict:
    title = body.title.strip()
    if not title:
        raise HTTPException(400, "Type a task name")
    return {"id": uuid.uuid4().hex[:8], "title": title[:200], "due": body.due.isoformat() if body.due else None}


# Tasks added by hand inside one class
@app.post("/classes/{class_id}/tasks")
def add_class_task(class_id: str, body: TaskIn):
    rec = get_or_404(class_id)
    task = new_task(body)
    store.update(class_id, my_tasks=rec.get("my_tasks", []) + [task])
    return task


@app.delete("/classes/{class_id}/tasks/{task_id}", status_code=204)
def delete_class_task(class_id: str, task_id: str):
    rec = get_or_404(class_id)
    store.update(class_id, my_tasks=[t for t in rec.get("my_tasks", []) if t["id"] != task_id])
    return Response(status_code=204)


# Personal tasks that need no recording. Filtered by login email (not a security boundary).
@app.get("/tasks")
def list_tasks(email: str):
    return [t for t in store.load_tasks() if t["email"] == email.lower()]


@app.post("/tasks")
def add_task(email: str, body: TaskIn):
    task = dict(new_task(body), email=email.lower())
    store.save_tasks(store.load_tasks() + [task])
    return task


@app.delete("/tasks/{task_id}", status_code=204)
def delete_task(task_id: str, email: str):
    store.save_tasks([t for t in store.load_tasks()
                      if not (t["id"] == task_id and t["email"] == email.lower())])
    return Response(status_code=204)


@app.post("/classes/{class_id}/ask")
def class_ask(class_id: str, body: AskIn):
    r = do_ask(class_id, body.question, body.history)
    return {"answer": r["answer"], "sources": [ai.source_line(s) for s in r["sources"]]}


@app.post("/classes/{class_id}/compare")
def class_compare(class_id: str, body: Optional[CompareIn] = None):
    return do_compare(class_id, body)


@app.get("/classes/{class_id}/calendar.ics")
def class_ics(class_id: str):
    return ics_response(require_done(get_or_404(class_id)))


# =========================================================================
#  Recording routes (frontend sends form field "audio"; "file" also works)
# =========================================================================
@app.get("/health")
def health():
    return {"ok": True, "llm_model": ai.LLM_MODEL, "has_key": bool(ai.LLM_API_KEY)}


@app.post("/recordings")
async def upload_recording(
    background: BackgroundTasks,
    audio: Optional[UploadFile] = File(None),
    file: Optional[UploadFile] = File(None),
    title: str = Form(""),
    client_id: Optional[str] = Form(None),
    recorded_at: Optional[str] = Form(None),
):
    """Upload audio (webm, mp3, wav, m4a...). Processing runs in the background; poll GET /classes/{id}."""
    upload = audio or file
    if upload is None:
        raise HTTPException(400, "Send the audio as form field 'audio'")
    if client_id and (existing := store.find_by_client_id(client_id)):
        return {"id": existing["id"], "status": existing["status"], "duplicate": True}
    rec = new_record(title, client_id, recorded_at, "audio")
    path = store.AUDIO_DIR / f"{rec['id']}{audio_suffix(upload)}"
    with open(path, "wb") as out:
        shutil.copyfileobj(upload.file, out)
    background.add_task(process, rec["id"], audio_path=str(path))
    return {"id": rec["id"], "status": "processing", "duplicate": False}


class TextIn(BaseModel):
    title: str = ""
    text: str
    client_id: Optional[str] = None
    recorded_at: Optional[str] = None


@app.post("/recordings/text")
def upload_text(body: TextIn, background: BackgroundTasks):
    """Create a class from a plain transcript (pasted text or an on-device transcript)."""
    if body.client_id and (existing := store.find_by_client_id(body.client_id)):
        return {"id": existing["id"], "status": existing["status"], "duplicate": True}
    rec = new_record(body.title, body.client_id, body.recorded_at, "text")
    background.add_task(process, rec["id"], text=body.text)
    return {"id": rec["id"], "status": "processing", "duplicate": False}


@app.get("/recordings")
def list_recordings():
    return [{k: r[k] for k in ("id", "title", "status", "stage", "created_at", "recorded_at", "topics")}
            | {"action_count": len(r["action_items"])} for r in store.list_all()]


@app.get("/recordings/{rec_id}")
def get_recording(rec_id: str):
    return get_or_404(rec_id)


@app.delete("/recordings/{rec_id}")
def delete_recording(rec_id: str):
    get_or_404(rec_id)
    store._path(rec_id).unlink(missing_ok=True)
    return {"deleted": rec_id}


@app.get("/recordings/{rec_id}/actions")
def get_actions(rec_id: str):
    return {"action_items": require_done(get_or_404(rec_id))["action_items"]}


@app.get("/recordings/{rec_id}/calendar.ics")
def download_ics(rec_id: str):
    return ics_response(require_done(get_or_404(rec_id)))


@app.post("/recordings/{rec_id}/calendar")
def add_to_calendar(rec_id: str):
    rec = require_done(get_or_404(rec_id))
    _, n = build_ics(rec)
    return {"events": n, "ics_url": f"/recordings/{rec_id}/calendar.ics",
            "skipped_no_date": len(all_tasks(rec)) - n}


@app.post("/recordings/{rec_id}/ask")
def ask(rec_id: str, body: AskIn):
    return do_ask(rec_id, body.question, body.history)


@app.post("/recordings/{rec_id}/compare")
def compare(rec_id: str, body: Optional[CompareIn] = None):
    return do_compare(rec_id, body)


class SyncItem(BaseModel):
    client_id: str
    title: str = ""
    transcript: str  # transcript produced on-device while offline
    recorded_at: Optional[str] = None


class SyncIn(BaseModel):
    items: List[SyncItem]


@app.post("/sync")
def sync(body: SyncIn, background: BackgroundTasks):
    """Offline mode calls this when the internet returns. Safe to retry (idempotent via client_id)."""
    results = []
    for it in body.items:
        existing = store.find_by_client_id(it.client_id)
        if existing:
            results.append({"client_id": it.client_id, "id": existing["id"],
                            "status": existing["status"], "duplicate": True})
            continue
        rec = new_record(it.title, it.client_id, it.recorded_at, "offline-sync")
        background.add_task(process, rec["id"], text=it.transcript)
        results.append({"client_id": it.client_id, "id": rec["id"], "status": "processing", "duplicate": False})
    return {"results": results}


# =========================================================================
#  Serve the frontend (must stay LAST so it never shadows an API route)
# =========================================================================
FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
if FRONTEND_DIR.is_dir():
    app.mount("/", StaticFiles(directory=str(FRONTEND_DIR), html=True), name="frontend")
