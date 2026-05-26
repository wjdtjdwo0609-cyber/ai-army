@echo off
echo [SNS Auto-Poster] Installing dependencies...
pip install -r requirements.txt -q
echo [SNS Auto-Poster] Starting on http://localhost:8001
start http://localhost:8001
python app.py
pause
