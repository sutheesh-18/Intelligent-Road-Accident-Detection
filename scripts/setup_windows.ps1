# One-time setup for Windows 10/11 + Python 3.13 + Node.js 20/22. Run in PowerShell from the project root:
#   powershell -ExecutionPolicy Bypass -File .\scripts\setup_windows.ps1
$ErrorActionPreference = "Stop"
Set-Location "$PSScriptRoot\.."
python --version
if (-not (Test-Path venv)) { python -m venv venv }
& .\venv\Scripts\python.exe -m pip install --upgrade pip
# PyPI wheels for Windows are CPU-only -> small download, no GPU libraries needed
& .\venv\Scripts\python.exe -m pip install torch torchvision
& .\venv\Scripts\python.exe -m pip install -r backend\requirements.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env; Write-Host "Created .env - edit SECRET_KEY and the default passwords!" }
& .\venv\Scripts\python.exe scripts\download_models.py
Set-Location frontend
npm install
Write-Host "`nDone. Start with:  .\scripts\run_backend.ps1   and   .\scripts\run_frontend.ps1   then open http://localhost:5173"
