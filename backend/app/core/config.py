"""Backend settings. Override with environment variables when needed."""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SIM_DIR = ROOT / "simulation"
RUNS_DIR = Path(os.environ.get("NETREPLAY_RUNS_DIR", ROOT / "data" / "runs"))

# "mininet" (real, needs the sudoers rule) or "fake" (no root; simulated
# network, real timing) for frontend work and quick checks.
RUNNER_MODE = os.environ.get("NETREPLAY_RUNNER", "mininet")

# Absolute paths: these must match /etc/sudoers.d/netreplay exactly.
SYSTEM_PYTHON = "/usr/bin/python3"
MN = "/usr/bin/mn"

# The runner stops itself after duration + 40 s; the backend waits a bit longer.
TIMEOUT_MARGIN_S = 60

CORS_ORIGINS = ["http://localhost:5173", "http://127.0.0.1:5173"]
