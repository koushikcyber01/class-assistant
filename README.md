# Study AI - Class Assistant (full app)

## Easiest way to run it
1. Unzip the folder.
2. **Windows:** double-click `start.bat`. **Mac/Linux:** open a terminal in this folder and run `./start.sh`.
3. When it asks, paste your Groq API key (free at https://console.groq.com/keys) and press Enter.
4. Your browser opens the app. Keep the black window open while you use it.

The first start takes a few minutes (it installs what the app needs). After that it starts in seconds.
Your key is saved only in `backend/.env`. **Delete that file before you zip or submit the project.**

---

One server runs everything: the AI backend and the web app.

```
class-assistant/
├── backend/    FastAPI + AI (transcribe, summarize, tasks, Q&A, online comparison, offline sync)
└── frontend/   The web app (served automatically by the backend)
```

## Run it (5 minutes)

1. Get a free key: https://console.groq.com/keys
2. Open a terminal in `backend/`:

**Windows**
```
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```
**Mac / Linux**
```
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```
3. Open `.env` and paste your key after `GROQ_API_KEY=`
4. Start it:
```
uvicorn main:app --reload --port 8000
```
5. Open **http://localhost:8000** (use `localhost`: browsers only allow the microphone on localhost or https).

API docs for testing: http://localhost:8000/docs

## Login and tasks
- Log in with a name and email. They are remembered in this browser and shown in the sidebar. There is no password.
- **Summary** tab: ask questions in the bottom box and the answer appears on the same page. Add or remove your own tasks there.
- **My tasks** (sidebar): tasks that need no recording.
- Everyone using the same server sees the same classes.

## Demo flow for the judges
1. Click **Record class**, speak for 1-2 minutes (say a topic, an assignment and a date like "submit it by December 10th"), click **Stop**.
2. Wait ~10-30 s: the class appears with an AI title, **Summary**, key points and **deadlines** (Add to calendar / download .ics).
3. **Transcript** tab: timestamps.
4. **Ask** tab: "What did the teacher say about <topic>?" - answer with timestamp sources.
5. **Notes** tab: upload a PDF/DOCX/TXT of your notes; Ask now uses them too.
6. **Compare** tab: click *Compare with online sources* - the main topics are checked against Wikipedia with matches / differences / not covered + source links.

**Backup if the microphone fails:** send a transcript instead - open http://localhost:8000/docs, `POST /recordings/text`, paste the text from `backend/sample_lecture.txt`, then refresh the page.

## What each part does
| Feature | Where |
|---|---|
| Speech-to-text (Whisper) | `backend/ai.py` `transcribe_audio` |
| Summary, key points, topics, tasks + deadlines | `backend/ai.py` `analyze` |
| Ask questions (lecture + your notes) | `backend/ai.py` `answer_question` |
| Compare with online sources | `backend/ai.py` `compare_topics` -> **Compare** tab |
| Calendar (.ics + Google Calendar links) | `backend/main.py` + `frontend/app.js` |
| Offline sync endpoint | `POST /sync` (for the offline teammate) |

## For the offline teammate
When the connection returns, send finished on-device transcripts:
`POST /sync` with `{"items":[{"client_id":"<unique id>","title":"","transcript":"...","recorded_at":"2026-12-01T10:00:00"}]}`.
It is safe to retry: the same `client_id` is never processed twice. Leave `title` empty and the AI names the class.
If you queue raw audio instead: `POST /recordings` with form fields `audio` and `client_id`.

## Known limits (be honest in the pitch)
- Speakers are labelled "Speaker" (no speaker separation yet).
- Recordings must stay under 24 MB (about 1.5 hours at the app's recording quality).
- Scanned (image-only) PDFs can't be read as notes.
- Login has no password and does not protect data: run it locally. Keep your API key in `.env`, never commit it.
- Comparison uses Wikipedia, so very specific or local topics may show "no online source found".
