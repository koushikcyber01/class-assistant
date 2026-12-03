# Study AI

## Run the frontend
    python -m http.server 5500
Open http://localhost:5500. With `API_URL` empty in `config.js`, it runs on demo data.
To use the backend, set `API_URL`, e.g. "http://localhost:8000".

## How it fits together
    Browser (index.html + app.js)
          |  api.js
          v
    Backend --> speech-to-text + speaker separation
            --> LLM (summary, tasks, answers)
            --> database (classes, notes)

## API the frontend expects
All responses are JSON. IDs are strings.

| Method | Path | Send | Return |
|---|---|---|---|
| GET | /classes | - | `[{id, title}]` |
| GET | /classes/{id} | - | Class |
| POST | /classes/{id}/notes | form-data `file` | any JSON |
| DELETE | /classes/{id}/notes/{noteId} | - | 204 |
| POST | /classes/{id}/ask | `{question}` | `{answer, sources: [string]}` |
| POST | /recordings | form-data `audio` | `{id}` of the new class |

Class:

    {
      "id": "1",
      "title": "DBMS: Unit 3",
      "summary": "...",
      "tasks": [{"title": "Unit 3 test", "due": "2026-12-10"}],
      "transcript": [{"time": "00:02", "speaker": "Teacher", "text": "..."}],
      "notes": [{"id": "n1", "name": "unit3.txt", "text": "..."}]
    }

`due` is YYYY-MM-DD or null. Arrays are empty, not missing.

## Backend notes
- Allow CORS from http://localhost:5500.
- Extract text from PDF and DOCX uploads.
- The recording format depends on the browser (often WebM). Check the content type.
- Keep API keys on the server only.
- Login is name and email only (no password). Run it locally.

## Added when connecting the backend
- `config.js` now points at the server that serves the page (open http://localhost:8000). `?demo` forces demo mode, `?api=URL` points elsewhere.
- Class objects also carry `status` ("processing"|"done"|"failed"), `key_points`, `topics` and `comparison`.
- New tab **Compare**: `POST /classes/{id}/compare` with `{force: bool}` returns
  `{overall, items:[{topic, verdict, explanation, matches[], differences[], missing_points[], sources[{title,url}]}]}`.
- `GET /classes/{id}/calendar.ics` downloads all deadlines for any calendar app.
- `uploadRecording` waits (polls) until the server has finished processing.
