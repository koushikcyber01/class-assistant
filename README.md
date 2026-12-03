# Study AI: Class Assistant

Study AI turns a recorded class into organized study material. Record a lecture in your browser and the app transcribes it, writes a summary with key points, extracts assignments and deadlines (with calendar export), and lets you ask questions about the lecture and your uploaded notes. It can also compare the lecture's main topics against online sources.

**Built with:** Python, FastAPI, Whisper speech-to-text, a large language model API, and a lightweight JavaScript frontend served by the same server.
## Screenshot
<img width="1912" height="980" alt="Screenshot 2026-12-03 201212" src="https://github.com/user-attachments/assets/425dbced-8514-41b7-acca-8b2f025e66cf" />
<img width="1917" height="938" alt="Screenshot 2026-12-03 201237" src="https://github.com/user-attachments/assets/fa952897-c0bb-4f74-a7c7-b44bb30159de" />
<img width="1916" height="946" alt="Screenshot 2026-12-03 201329" src="https://github.com/user-attachments/assets/f69f3887-a3ff-4f17-bab1-9ddc23edc5cc" />
<img width="1917" height="1027" alt="Screenshot 2026-12-03 201356" src="https://github.com/user-attachments/assets/836da658-d6ee-48fa-ac8d-e3352b346e65" />


## Features

- **Record or upload a class** and get an automatic transcript with timestamps
- **AI summary** with a generated title, key points, and main topics
- **Deadline detection** with calendar export (`.ics` file and Google Calendar links)
- **Ask questions** about a lecture and your own notes, with timestamped sources
- **Notes upload** (PDF, DOCX, TXT) to improve answers
- **Compare with online sources** using Wikipedia: matches, differences, and topics not covered
- **Task list** for to-dos that don't need a recording
- **Offline sync** endpoint for sending transcripts recorded without a connection

## Project structure

```
class-assistant/
├── backend/    FastAPI server: transcription, summaries, tasks, Q&A, comparison, sync
├── frontend/   Web app, served automatically by the backend
├── start.bat   One-click launcher for Windows
└── start.sh    One-click launcher for Mac / Linux
```

## Getting started

### Requirements

- Python 3.9 or newer ([download](https://www.python.org/downloads/); on Windows, tick **Add Python to PATH**)
- A free Groq API key from [console.groq.com/keys](https://console.groq.com/keys)

### Option 1: Quick start

1. Download or clone this repository.
2. **Windows:** double-click `start.bat`.
   **Mac / Linux:** open a terminal in the project folder and run `./start.sh`.
3. When asked, paste your Groq API key and press Enter.
4. Your browser opens the app. Keep the terminal window open while you use it.

The first start takes a few minutes while dependencies install. After that it starts in seconds. Your key is saved only in `backend/.env`, which is excluded from Git.

### Option 2: Manual setup

From the `backend/` folder:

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

Open `.env`, paste your key after `GROQ_API_KEY=`, then start the server:

```
uvicorn main:app --reload --port 8000
```

Open **http://localhost:8000**. Use `localhost`, because browsers only allow microphone access on localhost or HTTPS.

Interactive API docs are available at **http://localhost:8000/docs**.

## How to use it

1. **Log in** with a name and email. They are remembered in your browser. There is no password.
2. Click **Record class**, speak, then click **Stop**.
3. After about 10 to 30 seconds, the class appears with a title, summary, key points, and deadlines.
4. Use the tabs:
   - **Summary**: overview, tasks, and a question box
   - **Transcript**: full text with timestamps
   - **Ask**: questions answered with timestamp sources
   - **Notes**: upload PDF, DOCX, or TXT notes for better answers
   - **Compare**: check the lecture's topics against Wikipedia
5. **My tasks** in the sidebar holds tasks that aren't tied to a recording.

**If the microphone doesn't work:** open `http://localhost:8000/docs`, use `POST /recordings/text`, and paste the text from `backend/sample_lecture.txt`.

## Where each feature lives

| Feature | Location |
|---|---|
| Speech-to-text (Whisper) | `backend/ai.py` → `transcribe_audio` |
| Summary, key points, topics, deadlines | `backend/ai.py` → `analyze` |
| Question answering (lecture + notes) | `backend/ai.py` → `answer_question` |
| Compare with online sources | `backend/ai.py` → `compare_topics` |
| Calendar export | `backend/main.py` and `frontend/app.js` |
| Offline sync | `POST /sync` in `backend/main.py` |

## Offline sync API

When a connection is available again, send finished on-device transcripts:

```
POST /sync
{"items": [{"client_id": "<unique id>", "title": "", "transcript": "...", "recorded_at": "2026-12-01T10:00:00"}]}
```

Retrying is safe: the same `client_id` is never processed twice. Leave `title` empty and the AI will name the class. To queue raw audio instead, use `POST /recordings` with the form fields `audio` and `client_id`.

## Configuration

Copy `backend/.env.example` to `backend/.env`. Optional settings include using OpenAI instead of Groq, choosing different models, or running Whisper locally. See the comments in `.env.example`.

## Known limitations

- Speakers are labelled "Speaker" (no speaker separation yet).
- Recordings must be under 24 MB (about 1.5 hours at the app's recording quality).
- Scanned (image-only) PDFs cannot be read as notes.
- Online comparison uses Wikipedia, so very specific or local topics may return "no online source found".
- Login has no password and does not protect data, so run the app locally only.

## Security

Never commit your API key. Keep it in `backend/.env`, which is listed in `.gitignore`. If a key is ever exposed, delete it at the provider's dashboard and create a new one.

## Authors

- Koushik ([@koushikcyber01](https://github.com/koushikcyber01))

## License

Released under the [MIT License](LICENSE).
