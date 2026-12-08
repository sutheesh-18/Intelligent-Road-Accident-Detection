# Start the API (development, auto-reload). Run from anywhere:  .\scripts\run_backend.ps1
Set-Location "$PSScriptRoot\..\backend"
& "$PSScriptRoot\..\venv\Scripts\python.exe" -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
