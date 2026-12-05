# NETREPLAY: VM setup guide

How to set up NETREPLAY on a fresh Ubuntu VM, from nothing to a working demo.
Written from the real setup; every "if this happens" below happened to us.

Tested on Ubuntu with Python 3.14, Mininet 2.3, Open vSwitch 3.7, Node.js ≥ 20.19.

## 1. System packages

```bash
sudo apt update
sudo apt install -y git curl python3-pip python3-venv mininet openvswitch-switch iperf3 nodejs npm
```
When iperf3 asks whether to start a daemon automatically, answer **No**.

Check: `sudo mn --test pingall` → `0% dropped`. `node -v` → v20.19 or newer.

## 2. Get the code

```bash
cd ~
git clone https://github.com/warishadev/NETREPLAY.git
cd NETREPLAY
```
If you already have it: `cd ~/NETREPLAY && git pull`. If `git pull` says "no tracking
information": `git branch --set-upstream-to=origin/main main`.

## 3. Backend (Python)

```bash
cd ~/NETREPLAY
python3 -m venv venv
source venv/bin/activate          # needed in EVERY new terminal
pip install -r backend/requirements.txt
cd backend
python -m pytest -q               # all tests should pass
python -m app.database.seed_sample   # demo topology, scenario, sample run
```
The virtual environment lives at the project root (`~/NETREPLAY/venv`), not in `backend/`.

## 4. Let the backend start Mininet

Mininet needs root. This allows exactly two commands without a password (the runner and `mn -c`):
```bash
cd ~/NETREPLAY
sh backend/scripts/install_sudoers.sh
sudo -k; sudo -n /usr/bin/mn -c && echo "no password needed"
```

## 5. Frontend (React)

```bash
cd ~/NETREPLAY/frontend
npm install
echo "VITE_API_URL=http://127.0.0.1:8000" > .env
```
Files starting with a dot (`.env`, `.gitignore`) are dropped by GitHub's web upload; create them on the VM.

## 6. Start everything (two terminals)

**Terminal 1: backend**
```bash
cd ~/NETREPLAY && source venv/bin/activate && cd backend
uvicorn app.main:app --reload
```
**Terminal 2: frontend**
```bash
cd ~/NETREPLAY/frontend && npm run dev
```
Open **http://localhost:5173**. Keep both terminals open.

## 7. Load the demo data

In a third terminal (venv active, in `backend/`):
```bash
python -m scripts.load_examples        # three user-built example topologies
python -m scripts.import_demo_runs     # recorded demo runs (no Mininet needed)
```

## 8. Check the simulation directly (optional)

```bash
cd ~/NETREPLAY
sudo mn -c
sudo python3 simulation/test_paths.py     # primary path, failure, backup path: ALL PASSED
```
Mininet commands use `sudo python3` (system Python, where Mininet is installed), never the venv's `python`.

## If this happens…

| Symptom | Cause | Fix |
|---|---|---|
| `Command 'python' not found` / `No module named pytest` | venv not active | `source ~/NETREPLAY/venv/bin/activate` |
| `No module named 'scripts'` | wrong folder | run `python -m scripts.…` from `~/NETREPLAY/backend` |
| App says "Cannot reach the API" | backend not running, or the app is on port 5174 | start uvicorn; stop every `npm run dev` and start one, use the 5173 address it prints |
| Run fails: "sudo needs a password" | sudoers rule missing | step 4 |
| Run fails: `Permission denied: …/data/runs/run-N` | `data/runs` created by root (runner started by hand with sudo) | `sudo chown -R "$(id -un):$(id -gn)" ~/NETREPLAY/data/runs` |
| A run stays "running" for minutes | leftover Mininet processes | `sudo mn -c`, then restart uvicorn (interrupted runs are marked failed on startup) |
| `sch_htb: quantum of class … is big` | warning from 100 Mbps links | harmless, ignore |
| `curl: command not found` | not installed | `sudo apt install -y curl` |
| Mininet errors about existing interfaces / bridges | stale state from a crash | `sudo mn -c` |

## Before a demo

1. `sudo mn -c`
2. Start both terminals (step 6), open the app.
3. Run the demo scenario once (Topologies → demo-9node → "r1-r2 link failure" → Run) to warm up.
4. If Mininet misbehaves: the recorded demo runs (step 7) are already in the app; use them.
