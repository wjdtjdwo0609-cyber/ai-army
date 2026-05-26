@echo off
echo [AI Army] Installing dependencies...
pip install -r requirements.txt -q 2>nul
C:\Python312\python.exe -m pip install -r requirements.txt -q 2>nul
echo [AI Army] Starting on http://localhost:8000
start http://localhost:8000
python -m uvicorn backend.api:app --host 0.0.0.0 --port 8000
pause
