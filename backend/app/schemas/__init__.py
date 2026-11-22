"""Pydantic models for the shared NETREPLAY JSON contracts (schema v1).

The JSON Schema files in the repo-root `schemas/` folder are generated from
these models with `python -m scripts.export_schemas` (run from backend/).
Edit the models, not the generated files.
"""

from pydantic import TypeAdapter

from app.schemas.common import SCHEMA_VERSION
from app.schemas.results import RunResults
from app.schemas.scenario import LinkFailureScenario, RouteChangeScenario, Scenario
from app.schemas.topology import Topology

ScenarioAdapter = TypeAdapter(Scenario)

__all__ = [
    "SCHEMA_VERSION",
    "Topology",
    "Scenario",
    "ScenarioAdapter",
    "LinkFailureScenario",
    "RouteChangeScenario",
    "RunResults",
]
