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

echo "== Web server settings"
SITE=/etc/nginx/sites-available/netreplay
if ! sudo grep -q "X-NetReplay-Public" "$SITE"; then
  # One-time switch from the password-protected version to the public one.
  sudo cp "$ROOT/deploy/cloud/nginx-netreplay.conf" "$SITE"
  sudo rm -f /etc/nginx/netreplay.htpasswd
  echo "Switched the site to public mode."
  if [ -d /etc/letsencrypt/live ]; then
    echo "HTTPS was set up before: run  bash deploy/cloud/enable-https.sh <your domain>  again."
  fi
fi
sudo nginx -t && sudo systemctl reload nginx

echo "== Restarting"
sudo systemctl restart netreplay
sleep 2
curl -fs http://127.0.0.1:8000/health && echo && echo "Updated."
