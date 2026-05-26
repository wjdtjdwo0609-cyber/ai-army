#!/bin/bash
echo "[Novel Uploader] Installing dependencies..."
pip3 install -r requirements.txt -q 2>/dev/null
playwright install chromium 2>/dev/null
echo "[Novel Uploader] Starting on http://localhost:8002"
open http://localhost:8002 2>/dev/null &
python3 app.py
