#!/bin/bash
echo "[AI Army] Installing dependencies..."
pip3 install -r requirements.txt -q 2>/dev/null
echo "[AI Army] Starting on http://localhost:8000"
open http://localhost:8000 2>/dev/null || xdg-open http://localhost:8000 2>/dev/null &
python3 -m uvicorn backend.api:app --host 0.0.0.0 --port 8000
