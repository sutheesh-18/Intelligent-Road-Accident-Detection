#!/usr/bin/env bash
# One-time setup for Linux/macOS (Python 3.13, Node 20/22).  Usage: bash scripts/setup_unix.sh
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -m venv venv && . venv/bin/activate
pip install --upgrade pip
if [ "$(uname)" = "Linux" ]; then pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu; else pip install torch torchvision; fi
pip install -r backend/requirements.txt
[ -f .env ] || { cp .env.example .env; echo "Created .env - edit SECRET_KEY and the default passwords!"; }
python scripts/download_models.py
(cd frontend && npm install)
echo "Done. Run scripts/run_backend.sh and scripts/run_frontend.sh"
