@echo off
echo [Novel Uploader] Installing dependencies...
pip install -r requirements.txt -q
playwright install chromium 2>nul
echo [Novel Uploader] Starting on http://localhost:8002
start http://localhost:8002
python app.py
pause
