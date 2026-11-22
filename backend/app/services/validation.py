"""Validation that needs more than one document.

`validate_scenario_for_topology` is used when a scenario is created under
POST /topologies/{id}/scenarios and again before every run (the topology
may have been edited since).

The week-4 graph checks are stubs for now and only run when called.
"""

from ipaddress import IPv4Address

from app.schemas.scenario import LinkFailureScenario, RouteChangeScenario
from app.schemas.topology import Topology


class ScenarioTopologyError(ValueError):
    """Raised with a list of human-readable problems."""

    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__("; ".join(problems))


def _check_router_routes(topology: Topology, routes, label: str, problems: list[str]):
    for r in routes:
        node = topology.node(r.router)
        if node is None:
            problems.append(f"{label}: unknown router '{r.router}'")
            continue
        if node.type != "router":
            problems.append(f"{label}: '{r.router}' is a {node.type}, not a router")
            continue
        hop = IPv4Address(r.next_hop)
        if not any(hop in net for net in node.connected_networks()):
            problems.append(
                f"{label}: next hop {r.next_hop} is not directly connected to '{r.router}'"
            )


def validate_scenario_for_topology(scenario, topology: Topology) -> None:
    """Check every node/link a scenario refers to exists in its topology."""
    problems: list[str] = []

    endpoints = {
        "ping src": scenario.traffic.ping.src,
        "ping dst": scenario.traffic.ping.dst,
        "iperf client": scenario.traffic.iperf.client,
        "iperf server": scenario.traffic.iperf.server,
    }
    for role, node_id in endpoints.items():
        node = topology.node(node_id)
        if node is None:
            problems.append(f"{role}: unknown node '{node_id}'")
        elif node.type != "host":
            problems.append(f"{role}: '{node_id}' is a {node.type}, traffic endpoints must be hosts")

    if isinstance(scenario, LinkFailureScenario):
        if topology.link(scenario.target_link) is None:
            problems.append(f"target_link: unknown link '{scenario.target_link}'")
        _check_router_routes(topology, scenario.backup_routes, "backup_routes", problems)
    elif isinstance(scenario, RouteChangeScenario):
        _check_router_routes(topology, scenario.route_changes, "route_changes", problems)

    if problems:
        raise ScenarioTopologyError(problems)


# ---- Week 4 (plan: topology CRUD with validation) -------------------------

def check_connected(topology: Topology) -> list[str]:
    """TODO week 4: every node reachable from every other node."""
    return []


def check_no_switch_cycles(topology: Topology) -> list[str]:
    """TODO week 4: no loops made only of switches (no STP in Mininet)."""
    return []


def check_end_to_end_routes(topology: Topology, scenario) -> list[str]:
    """TODO week 4: forward and return paths exist between the traffic
    endpoints, before and after the backup routes are applied."""
    return []
