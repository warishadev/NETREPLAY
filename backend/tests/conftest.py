import os
import tempfile
from pathlib import Path

# Use a throwaway database and runs folder for every test session.
# Must be set before any `app.database` import.
_TMP = Path(tempfile.mkdtemp(prefix="netreplay-test-"))
os.environ.setdefault("NETREPLAY_DB", str(_TMP / "test.db"))
os.environ.setdefault("NETREPLAY_RUNS_DIR", str(_TMP / "runs"))
