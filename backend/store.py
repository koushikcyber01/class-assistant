"""Tiny JSON-file storage (no database setup needed)."""
import json
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

DATA = Path(__file__).parent / "data"
REC_DIR = DATA / "recordings"
AUDIO_DIR = DATA / "audio"
for d in (REC_DIR, AUDIO_DIR):
    d.mkdir(parents=True, exist_ok=True)

_lock = threading.Lock()


def _path(rec_id: str) -> Path:
    return REC_DIR / f"{Path(rec_id).name}.json"


def save(rec: Dict[str, Any]) -> None:
    with _lock:
        _path(rec["id"]).write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")


def get(rec_id: str) -> Optional[Dict[str, Any]]:
    p = _path(rec_id)
    if not p.exists():
        return None
    with _lock:
        return json.loads(p.read_text(encoding="utf-8"))


def update(rec_id: str, **fields: Any) -> Dict[str, Any]:
    rec = get(rec_id)
    rec.update(fields)
    save(rec)
    return rec


def list_all() -> List[Dict[str, Any]]:
    with _lock:
        recs = [json.loads(p.read_text(encoding="utf-8")) for p in REC_DIR.glob("*.json")]
    return sorted(recs, key=lambda r: r["created_at"], reverse=True)


def find_by_client_id(client_id: str) -> Optional[Dict[str, Any]]:
    return next((r for r in list_all() if r.get("client_id") == client_id), None)


TASKS_FILE = DATA / "tasks.json"  # tasks added by hand that belong to no recording


def load_tasks() -> List[Dict[str, Any]]:
    with _lock:
        return json.loads(TASKS_FILE.read_text(encoding="utf-8")) if TASKS_FILE.exists() else []


def save_tasks(tasks: List[Dict[str, Any]]) -> None:
    with _lock:
        TASKS_FILE.write_text(json.dumps(tasks, ensure_ascii=False, indent=2), encoding="utf-8")
