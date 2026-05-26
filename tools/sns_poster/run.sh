#!/bin/bash
echo "[SNS Poster] Installing dependencies..."
pip3 install -r requirements.txt -q 2>/dev/null
echo "[SNS Poster] Starting on http://localhost:8001"
open http://localhost:8001 2>/dev/null &
python3 app.py
