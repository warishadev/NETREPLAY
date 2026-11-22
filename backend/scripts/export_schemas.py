"""Generate the shared JSON Schema files from the Pydantic models.

Run from backend/ with the venv active:
    python -m scripts.export_schemas          # write files
    python -m scripts.export_schemas --check  # fail if files are out of date

Output goes to the repo-root schemas/ folder, for A (simulation) and
C (frontend). Cross-field rules (e.g. "link references an existing node")
live only in the Pydantic models; the JSON Schema covers shapes, types,
name patterns and ranges.
"""

import json
import sys
from pathlib import Path

from app.schemas import RunResults, ScenarioAdapter, Topology

OUT_DIR = Path(__file__).resolve().parents[2] / "schemas"

SCHEMAS = {
    "topology.schema.json": (Topology.model_json_schema(), "NETREPLAY topology"),
    "scenario.schema.json": (ScenarioAdapter.json_schema(), "NETREPLAY scenario"),
    "results.schema.json": (RunResults.model_json_schema(), "NETREPLAY run results"),
}


def render(schema: dict, title: str) -> str:
    doc = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$comment": "Generated from backend/app/schemas by scripts/export_schemas.py. Do not edit by hand.",
        "title": title,
        "version": "1.0",
        **{k: v for k, v in schema.items() if k != "title"},
    }
    return json.dumps(doc, indent=2, ensure_ascii=False) + "\n"


def main() -> int:
    check = "--check" in sys.argv
    OUT_DIR.mkdir(exist_ok=True)
    stale = []
    for filename, (schema, title) in SCHEMAS.items():
        path = OUT_DIR / filename
        text = render(schema, title)
        if check:
            if not path.exists() or path.read_text() != text:
                stale.append(filename)
        else:
            path.write_text(text)
            print("wrote", path)
    if stale:
        print("out of date:", ", ".join(stale), "- run python -m scripts.export_schemas")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
