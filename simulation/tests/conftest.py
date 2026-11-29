import sys
from pathlib import Path

# Make simulation/*.py importable as plain modules (builder, parsers, runner).
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
