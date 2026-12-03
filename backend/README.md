# Backend

See `../README.md` for how to run everything.

Interactive API docs: http://localhost:8000/docs

Frontend routes: `GET /classes`, `GET /classes/{id}`, `POST /classes/{id}/notes`, `DELETE /classes/{id}/notes/{noteId}`,
`POST /classes/{id}/ask`, `POST /classes/{id}/compare`, `GET /classes/{id}/calendar.ics`, `POST /recordings` (form field `audio`).

Task routes: `POST /classes/{id}/tasks`, `DELETE /classes/{id}/tasks/{taskId}`, `GET|POST /tasks?email=`, `DELETE /tasks/{taskId}?email=`.

Other routes: `POST /recordings/text`, `GET /recordings`, `GET /recordings/{id}`, `POST /sync`, `GET /health`.
