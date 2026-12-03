"""All AI logic: speech-to-text, summary + action items, Q&A (RAG), topic comparison.

LLM calls go through the OpenAI-compatible SDK, so the same code works with
Groq (free, default), OpenAI, Gemini, etc. Just change the env variables.
"""
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests
from openai import OpenAI

LLM_API_KEY = os.getenv("LLM_API_KEY") or os.getenv("GROQ_API_KEY")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1")
LLM_MODEL = os.getenv("LLM_MODEL", "llama-3.3-70b-versatile")
STT_MODEL = os.getenv("STT_MODEL", "whisper-large-v3")

_client: Optional[OpenAI] = None


def client() -> OpenAI:
    global _client
    if _client is None:
        if not LLM_API_KEY:
            raise RuntimeError("No API key. Set GROQ_API_KEY (or LLM_API_KEY) in backend/.env")
        _client = OpenAI(api_key=LLM_API_KEY, base_url=LLM_BASE_URL)
    return _client


# ---------------------------------------------------------------- LLM helpers
def chat_text(system: str, user: str, temperature: float = 0.3) -> str:
    r = client().chat.completions.create(
        model=LLM_MODEL,
        temperature=temperature,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
    )
    return (r.choices[0].message.content or "").strip()


def chat_json(system: str, user: str) -> Dict[str, Any]:
    kwargs = dict(
        model=LLM_MODEL,
        temperature=0.2,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
    )
    try:
        r = client().chat.completions.create(response_format={"type": "json_object"}, **kwargs)
    except Exception:  # provider without JSON mode
        r = client().chat.completions.create(**kwargs)
    raw = (r.choices[0].message.content or "").strip()
    raw = re.sub(r"^```(?:json)?|```$", "", raw, flags=re.M).strip()
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", raw, re.S)
        if m:
            return json.loads(m.group(0))
        raise


def _get(obj: Any, key: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


# -------------------------------------------------------------- transcription
def text_to_segments(text: str, sentences_per_segment: int = 3) -> List[Dict[str, Any]]:
    """Turn plain text (e.g. offline on-device transcript) into transcript segments."""
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]
    segs = []
    for i in range(0, len(sents), sentences_per_segment):
        segs.append({"speaker": "Speaker", "start": None,
                     "text": " ".join(sents[i:i + sentences_per_segment])})
    return segs


def _local_whisper(path: str) -> List[Dict[str, Any]]:
    from faster_whisper import WhisperModel  # pip install faster-whisper

    model = WhisperModel(os.getenv("WHISPER_SIZE", "base"), compute_type="int8")
    segments, _ = model.transcribe(path)
    return [{"speaker": "Speaker", "start": round(s.start, 1), "text": s.text.strip()}
            for s in segments if s.text.strip()]


def transcribe_audio(path: str) -> List[Dict[str, Any]]:
    if os.getenv("USE_LOCAL_WHISPER") == "1" or not LLM_API_KEY:
        return _local_whisper(path)
    if os.path.getsize(path) > 24 * 1024 * 1024:
        raise RuntimeError("The recording is larger than 24 MB (transcription limit). Please record a shorter class.")
    with open(path, "rb") as f:
        r = client().audio.transcriptions.create(
            model=STT_MODEL, file=(Path(path).name, f.read()), response_format="verbose_json"
        )
    segs = _get(r, "segments") or []
    if not segs:
        return text_to_segments(_get(r, "text", "") or "")
    out = []
    for s in segs:
        t = (_get(s, "text", "") or "").strip()
        if t:
            out.append({"speaker": "Speaker", "start": round(float(_get(s, "start", 0) or 0), 1), "text": t})
    return out


# ------------------------------------------------------------------ utilities
def fmt_time(sec: Optional[float]) -> str:
    if sec is None:
        return ""
    sec = int(sec)
    return f"[{sec // 60:02d}:{sec % 60:02d}] "


def segments_to_text(segments: List[Dict[str, Any]]) -> str:
    return "\n".join(f"{fmt_time(s.get('start'))}{s['text']}" for s in segments)


def chunk_text(text: str, size: int = 12000) -> List[str]:
    chunks, cur = [], ""
    for line in text.split("\n"):
        if len(cur) + len(line) > size and cur:
            chunks.append(cur)
            cur = ""
        cur += line + "\n"
    if cur.strip():
        chunks.append(cur)
    return chunks or [""]


DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _dedupe(items: List[str]) -> List[str]:
    seen, out = set(), []
    for x in items:
        k = x.strip().lower()
        if k and k not in seen:
            seen.add(k)
            out.append(x.strip())
    return out


# ------------------------------------------------------ summary + action items
ANALYZE_SYSTEM = """You analyze class lectures and meetings.
Return ONLY valid JSON with these keys:
- "title": string, a short class title of at most 6 words, e.g. "DBMS: Unit 3 Normalization"
- "summary": string, 4-8 sentences
- "key_points": array of short strings
- "topics": array of 2-6 short topic names (good as Wikipedia search terms)
- "action_items": array of objects {"task": str, "due": "YYYY-MM-DD" or null, "owner": str, "source_quote": str}
Rules: include only action items that are actually stated (assignments, submissions, exams,
deadlines, things to prepare). Resolve relative dates like "next Friday" using the reference
date. owner defaults to "Students". Never invent information."""


def _analyze_chunk(text: str, ref_date: str) -> Dict[str, Any]:
    return chat_json(ANALYZE_SYSTEM, f"Reference date (when this was recorded): {ref_date}\n\nTRANSCRIPT:\n{text}")


def analyze(segments: List[Dict[str, Any]], recorded_at: str) -> Dict[str, Any]:
    ref_date = recorded_at[:10]
    chunks = chunk_text(segments_to_text(segments))
    parts = [_analyze_chunk(c, ref_date) for c in chunks]

    if len(parts) == 1:
        summary = str(parts[0].get("summary", ""))
    else:  # long recording: merge partial summaries
        summary = chat_text(
            "Combine these partial summaries of one lecture into one coherent summary of 5-8 sentences.",
            "\n\n".join(str(p.get("summary", "")) for p in parts),
        )

    key_points = _dedupe([str(k) for p in parts for k in (p.get("key_points") or [])])[:12]
    topics = _dedupe([str(t) for p in parts for t in (p.get("topics") or [])])[:6]

    actions, seen = [], set()
    for p in parts:
        for a in p.get("action_items") or []:
            task = str(a.get("task", "")).strip()
            if not task or task.lower() in seen:
                continue
            seen.add(task.lower())
            due = a.get("due")
            due = due if isinstance(due, str) and DATE_RE.match(due) else None
            actions.append({"task": task, "due": due,
                            "owner": str(a.get("owner") or "Students"),
                            "source_quote": str(a.get("source_quote") or "")})
    title = next((str(p.get("title")).strip() for p in parts if p.get("title")), "")[:80]
    return {"title": title, "summary": summary, "key_points": key_points, "topics": topics,
            "action_items": actions}


# -------------------------------------------------------- Q&A (simple RAG)
STOP = set("a an the is are was were of to in on at for and or what did does do say said about how why "
           "who when where which this that it me my tell explain teacher class lecture".split())


def _tokens(s: str) -> set:
    return {w for w in re.findall(r"[a-z0-9]+", s.lower()) if w not in STOP and (len(w) > 2 or w.isdigit())}


def retrieve(segments: List[Dict[str, Any]], query: str, k: int = 6, window: int = 4) -> List[Dict[str, Any]]:
    q = _tokens(query)
    if not q or not segments:
        return []
    scored = []
    for i in range(0, len(segments), max(1, window // 2)):
        group = segments[i:i + window]
        text = " ".join(g["text"] for g in group)
        score = len(q & _tokens(text))
        if score:
            # cite the first segment in the window that actually mentions the topic
            first = next((g for g in group if q & _tokens(g["text"])), group[0])
            scored.append((score, i, {"start": first.get("start"), "text": text}))
    scored.sort(key=lambda x: (-x[0], x[1]))
    top = sorted(scored[:k], key=lambda x: x[1])
    return [t[2] for t in top]


def format_context(chunks: List[Dict[str, Any]]) -> str:
    return "\n".join(f"{fmt_time(c.get('start'))}{c['text']}" for c in chunks)


def retrieve_notes(notes: List[Dict[str, Any]], query: str, k: int = 3, size: int = 700) -> List[Dict[str, Any]]:
    """Find the most relevant passages in the student's uploaded notes."""
    q = _tokens(query)
    if not q:
        return []
    scored = []
    for n in notes or []:
        groups, buf = [], ""
        for line in (ln.strip() for ln in (n.get("text") or "").split("\n")):
            if not line:
                continue
            if len(buf) + len(line) > size and buf:
                groups.append(buf)
                buf = ""
            buf += line + "\n"
        if buf.strip():
            groups.append(buf)
        for g in groups:
            score = len(q & _tokens(g))
            if score:
                scored.append((score, n.get("name", "note"), g.strip()))
    scored.sort(key=lambda x: -x[0])
    return [{"note": name, "text": g} for _, name, g in scored[:k]]


def source_line(c: Dict[str, Any]) -> str:
    """One readable line per source, as the frontend displays them."""
    text = re.sub(r"\s+", " ", c.get("text", "")).strip()
    if len(text) > 240:
        text = text[:237] + "..."
    if c.get("note"):
        return f"[note: {c['note']}] {text}"
    return f"{fmt_time(c.get('start'))}{text}".strip()


def answer_question(rec: Dict[str, Any], question: str,
                    history: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    recent = (history or [])[-6:]
    # include the previous question so follow-ups like "explain that again" still find excerpts
    previous = next((str(m.get("text", "")) for m in reversed(recent) if m.get("role") == "me"), "")
    query = f"{question} {previous}"
    chunks = retrieve(rec["transcript"], query)
    note_chunks = retrieve_notes(rec.get("notes") or [], query)
    context = format_context(chunks) or "(no matching lecture excerpts)"
    if note_chunks:
        context += "\n\nSTUDENT NOTES:\n" + "\n".join(f"[note: {c['note']}] {c['text']}" for c in note_chunks)
    points = "\n".join(f"- {k}" for k in rec.get("key_points") or [])
    tasks = [f"- {a['task']} (due {a.get('due') or 'not set'})" for a in rec.get("action_items") or []]
    tasks += [f"- {t['title']} (due {t.get('due') or 'not set'})" for t in rec.get("my_tasks") or []]
    chat = "\n".join(f"{'Student' if m.get('role') == 'me' else 'Assistant'}: {str(m.get('text', ''))[:1500]}"
                     for m in recent)
    answer = chat_text(
        "You are a study helper for ONE recorded class/meeting. Help the student understand the summary "
        "and answer their questions. Use the summary, key points, tasks, lecture excerpts and notes first, "
        "citing timestamps like [12:30] and notes like [note: name] when available. If they do not cover "
        "the question, say so, then help from general knowledge under the heading 'Not from your class:'. "
        "Never present general knowledge as something said in class. Be clear and concise. Plain text.",
        f"SUMMARY:\n{rec.get('summary', '')}\n\nKEY POINTS:\n{points}\n\nTASKS:\n" + "\n".join(tasks)
        + f"\n\nEXCERPTS:\n{context}\n\nEARLIER CHAT:\n{chat}\n\nQUESTION: {question}",
    )
    return {"answer": answer, "sources": chunks + note_chunks}


# ------------------------------------------- topic comparison with online data
UA = {"User-Agent": "ClassAssistant/1.0 (student competition project)"}
WIKI_API = "https://en.wikipedia.org/w/api.php"


def wiki_lookup(topic: str) -> Optional[Dict[str, str]]:
    s = requests.get(WIKI_API, headers=UA, timeout=10, params={
        "action": "query", "list": "search", "srsearch": topic, "format": "json", "srlimit": 1}).json()
    hits = s.get("query", {}).get("search", [])
    if not hits:
        return None
    title = hits[0]["title"]
    e = requests.get(WIKI_API, headers=UA, timeout=10, params={
        "action": "query", "prop": "extracts", "explaintext": 1, "exlimit": 1,
        "titles": title, "format": "json", "redirects": 1}).json()
    page = next(iter(e["query"]["pages"].values()))
    text = (page.get("extract") or "")[:4000]
    if not text:
        return None
    return {"title": title, "text": text, "url": "https://en.wikipedia.org/wiki/" + title.replace(" ", "_")}


COMPARE_SYSTEM = """You fact-check what a teacher/speaker said in class against an online source.
Return ONLY valid JSON: {"verdict": "match"|"partial"|"differs",
"explanation": str (2-3 sentences), "matches": [str], "differences": [str], "missing_points": [str]}
- matches: points in class that agree with the source
- differences: points where class and source disagree (quote both briefly)
- missing_points: important points in the source that the class did not cover
Only use the provided text. Do not invent facts."""


def _compare_one(topic: str, rec: Dict[str, Any]) -> Dict[str, Any]:
    base = {"topic": topic, "matches": [], "differences": [], "missing_points": [], "sources": []}
    try:
        src = wiki_lookup(topic)
        if not src:
            return {**base, "verdict": "not_found", "explanation": "No matching online source was found."}
        excerpt = format_context(retrieve(rec["transcript"], topic, k=4)) or rec.get("summary", "")
        out = chat_json(
            COMPARE_SYSTEM,
            f"TOPIC: {topic}\n\nWHAT THE CLASS SAID:\n{excerpt}\n\nCLASS SUMMARY:\n{rec.get('summary', '')}"
            f"\n\nONLINE SOURCE ({src['title']}):\n{src['text']}",
        )
        verdict = out.get("verdict") if out.get("verdict") in ("match", "partial", "differs") else "partial"
        return {"topic": topic, "verdict": verdict,
                "explanation": str(out.get("explanation", "")),
                "matches": [str(x) for x in out.get("matches") or []],
                "differences": [str(x) for x in out.get("differences") or []],
                "missing_points": [str(x) for x in out.get("missing_points") or []],
                "sources": [{"title": src["title"], "url": src["url"]}]}
    except Exception as e:  # one topic failing must not break the whole result
        return {**base, "verdict": "error", "explanation": f"Comparison failed: {e}"}


def compare_topics(rec: Dict[str, Any], topics: Optional[List[str]] = None) -> Dict[str, Any]:
    topics = (topics or rec.get("topics") or [])[:4]
    if not topics:
        raise ValueError("No topics to compare")
    with ThreadPoolExecutor(max_workers=4) as pool:
        items = list(pool.map(lambda t: _compare_one(t, rec), topics))
    brief = json.dumps([{k: i[k] for k in ("topic", "verdict", "explanation", "differences", "missing_points")}
                        for i in items])
    overall = chat_text(
        "Write a clear 3-5 sentence conclusion for a student: how accurate and complete was the class "
        "compared with online sources, what to double-check, and what to study further. Plain text.",
        brief,
    )
    return {"items": items, "overall": overall}
