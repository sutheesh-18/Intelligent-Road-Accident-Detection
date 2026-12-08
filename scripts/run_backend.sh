#!/usr/bin/env bash
# Start the API (development, auto-reload).  Usage: scripts/run_backend.sh
cd "$(dirname "$0")/../backend" && exec python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
