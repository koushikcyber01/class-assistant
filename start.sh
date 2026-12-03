#!/bin/bash
cd "$(dirname "$0")/backend"

if [ ! -d venv ]; then
  echo "Setting things up for the first time. This can take a few minutes..."
  python3 -m venv venv || { echo "Python 3 was not found. Install it from https://www.python.org/downloads/"; exit 1; }
fi
source venv/bin/activate
pip install -q -r requirements.txt || { echo "Installing the requirements failed. Check your internet connection."; exit 1; }

if [ ! -f .env ]; then
  echo
  read -p "Paste your Groq API key here and press Enter: " KEY
  echo "GROQ_API_KEY=$KEY" > .env
fi

echo
echo "Starting Study AI. Your browser will open in a few seconds. Press Ctrl+C to stop."
( sleep 4; (open http://localhost:8000 || xdg-open http://localhost:8000) >/dev/null 2>&1 ) &
python -m uvicorn main:app --port 8000
