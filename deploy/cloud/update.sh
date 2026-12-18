#!/bin/bash
# NETREPLAY: bring the cloud server up to date after you push changes to GitHub.
# Run from the project folder:  bash deploy/cloud/update.sh
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"

echo "== Getting the latest code"
git pull

echo "== Backend packages"
./venv/bin/pip install -r backend/requirements.txt >/dev/null

echo "== Rebuilding the frontend"
cd frontend
if [ -f package-lock.json ]; then npm ci; else npm install; fi
VITE_API_URL=/api npm run build
sudo rm -rf /var/www/netreplay/*
sudo cp -r dist/. /var/www/netreplay/

echo "== Restarting"
sudo systemctl restart netreplay
sleep 2
curl -fs http://127.0.0.1:8000/health && echo && echo "Updated."
