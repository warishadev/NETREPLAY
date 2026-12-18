#!/bin/bash
# NETREPLAY: set up a fresh Ubuntu cloud server (Azure for Students B1s, Oracle Cloud
# Always Free, or any Ubuntu 22.04/24.04 server with root access)
# with everything the VM has: real Mininet runs, the backend and the built frontend,
# served by nginx on port 80 behind a username and password.
#
# Run once, from the project folder, as the normal user (not root):
#     bash deploy/cloud/setup.sh
#
# Safe to run again: every step checks what is already done.

set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
USER_NAME="$(id -un)"
WEB_DIR=/var/www/netreplay
SERVICE=/etc/systemd/system/netreplay.service
SITE=/etc/nginx/sites-available/netreplay
HTPASSWD=/etc/nginx/netreplay.htpasswd

step() { printf '\n\033[1m== %s\033[0m\n' "$1"; }

if [ "$(id -u)" -eq 0 ]; then
  echo "Run this as your normal user (for example 'ubuntu'), not as root." >&2
  exit 1
fi

step "0/9 Memory"
# Small free servers (Azure B1s has 1 GB) need swap to build the frontend.
mem_mb="$(awk '/MemTotal/ {print int($2/1024)}' /proc/meminfo)"
if [ "$mem_mb" -lt 3000 ] && ! swapon --show | grep -q /swapfile; then
  echo "Only ${mem_mb} MB of memory: adding a 2 GB swap file."
  sudo fallocate -l 2G /swapfile || sudo dd if=/dev/zero of=/swapfile bs=1M count=2048
  sudo chmod 600 /swapfile
  sudo mkswap /swapfile >/dev/null
  sudo swapon /swapfile
  grep -q '^/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
fi
free -m | head -3

step "1/9 System packages"
sudo apt-get update -y
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y \
  git curl ca-certificates openssl python3-pip python3-venv \
  mininet openvswitch-switch iperf3 nginx

step "2/9 Open vSwitch"
if ! sudo modprobe openvswitch 2>/dev/null; then
  echo "Kernel module missing; installing the extra modules for this kernel."
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y "linux-modules-extra-$(uname -r)"
  sudo modprobe openvswitch
fi
sudo systemctl enable --now openvswitch-switch
sudo mn -c >/dev/null 2>&1 || true
echo "Quick Mininet test (2 hosts, ping, no controller):"
sudo mn --switch ovsbr --test pingall
sudo mn -c >/dev/null 2>&1 || true

step "3/9 Node.js (the frontend needs 20.19 or newer)"
need_node=1
if command -v node >/dev/null 2>&1; then
  v="$(node -v | sed 's/^v//')"; major="${v%%.*}"; rest="${v#*.}"; minor="${rest%%.*}"
  if [ "$major" -gt 20 ] || { [ "$major" -eq 20 ] && [ "$minor" -ge 19 ]; }; then need_node=0; fi
fi
if [ "$need_node" -eq 1 ]; then
  curl -fsSL https://deb.nodesource.com/setup_22.x | sudo -E bash -
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y nodejs
fi
node -v

step "4/9 Python environment"
cd "$ROOT"
[ -d venv ] || python3 -m venv venv
./venv/bin/pip install --upgrade pip >/dev/null
./venv/bin/pip install -r backend/requirements.txt

step "5/9 Let the backend start Mininet (sudoers rule)"
sh backend/scripts/install_sudoers.sh
sudo -k
sudo -n /usr/bin/mn -c >/dev/null 2>&1 && echo "OK: no password needed for mn -c"

step "6/9 Build the frontend"
cd "$ROOT/frontend"
if [ -f package-lock.json ]; then npm ci; else npm install; fi
VITE_API_URL=/api npm run build
sudo mkdir -p "$WEB_DIR"
sudo rm -rf "${WEB_DIR:?}"/*
sudo cp -r dist/. "$WEB_DIR"/

step "7/9 Backend service"
sudo tee "$SERVICE" >/dev/null <<EOF
[Unit]
Description=NETREPLAY backend (FastAPI)
After=network.target openvswitch-switch.service

[Service]
User=$USER_NAME
WorkingDirectory=$ROOT/backend
Environment=NETREPLAY_RUNNER=mininet
ExecStart=$ROOT/venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
Restart=on-failure

[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable netreplay
sudo systemctl restart netreplay

step "8/9 Web server with a password"
if [ ! -f "$HTPASSWD" ]; then
  echo "Choose the username and password people will type to open the site."
  read -r -p "Username: " SITE_USER
  while true; do
    read -r -s -p "Password: " P1; echo
    read -r -s -p "Password again: " P2; echo
    [ -n "$P1" ] && [ "$P1" = "$P2" ] && break
    echo "The passwords were empty or did not match; try again."
  done
  printf '%s:%s\n' "$SITE_USER" "$(openssl passwd -apr1 "$P1")" | sudo tee "$HTPASSWD" >/dev/null
  sudo chown root:www-data "$HTPASSWD"
  sudo chmod 640 "$HTPASSWD"
else
  echo "Password file already exists; keeping it. (Change it: deploy/cloud/set-password.sh)"
fi
sudo cp "$ROOT/deploy/cloud/nginx-netreplay.conf" "$SITE"
sudo ln -sf "$SITE" /etc/nginx/sites-enabled/netreplay
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t
sudo systemctl reload nginx

# Oracle's Ubuntu images block incoming web traffic in the server's own firewall.
for port in 80 443; do
  command -v iptables >/dev/null 2>&1 || break
  if ! sudo iptables -C INPUT -p tcp --dport "$port" -m state --state NEW -j ACCEPT 2>/dev/null; then
    sudo iptables -I INPUT 1 -p tcp --dport "$port" -m state --state NEW -j ACCEPT
  fi
done
if command -v netfilter-persistent >/dev/null 2>&1; then sudo netfilter-persistent save >/dev/null; fi

step "9/9 Demo data"
cd "$ROOT/backend"
for i in $(seq 1 20); do
  curl -fs http://127.0.0.1:8000/health >/dev/null && break
  sleep 1
done
curl -fs http://127.0.0.1:8000/health && echo
../venv/bin/python -m app.database.seed_sample
../venv/bin/python -m scripts.load_examples
../venv/bin/python -m scripts.import_demo_runs

IP="$(curl -fs https://api.ipify.org || echo '<your server IP>')"
printf '\n\033[1mDone.\033[0m Open http://%s in a browser and sign in with the username and password you chose.\n' "$IP"
echo "If the page does not load, open port 80 in the cloud console (see docs/cloud-deploy.md)."
