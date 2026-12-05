"""Network validation that the JSON schema alone cannot do.

Topology checks (errors, a topology with any of these is not saved):
  - every node is reachable from every other node (connected graph)
  - no loops made only of switches (Mininet has no spanning tree, so a
    switch loop floods packets forever)
  - every static route's next hop and every host gateway is an address that
    actually exists on that link's network segment

Scenario checks:
  - errors: unknown nodes/links, traffic endpoints that are not hosts,
    route changes on non-routers, and missing forward or return paths
    between the traffic endpoints BEFORE the failure (the run would be
    meaningless)
  - warnings: paths that will not work AFTER the failure/route change.
    The run is still allowed: a scenario that does not recover is a valid
    experiment (see demo_scenario_one_way_backup.json), but the student is
    told beforehand.

Paths are checked with a small forwarding simulator that follows packets hop
by hop the way Linux does: directly connected networks, static routes
(longest prefix wins), host default gateways, and a cut link removing the
routes that used it.
"""

from ipaddress import IPv4Address, IPv4Interface, IPv4Network

from app.schemas.scenario import LinkFailureScenario, RouteChangeScenario
from app.schemas.topology import Topology

MAX_HOPS = 16


class ScenarioTopologyError(ValueError):
    """Raised with a list of human-readable problems."""

    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__("; ".join(problems))


class TopologyGraphError(ValueError):
    """The topology is well-formed JSON but not a working network."""

    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__("; ".join(problems))


# ---- graph checks ----------------------------------------------------------

def check_connected(topology: Topology) -> list[str]:
    """Every node reachable from the first one over links."""
    adj = {n.id: set() for n in topology.nodes}
    for l in topology.links:
        adj[l.node_a].add(l.node_b)
        adj[l.node_b].add(l.node_a)
    start = topology.nodes[0].id
    seen, stack = {start}, [start]
    while stack:
        for nb in adj[stack.pop()]:
            if nb not in seen:
                seen.add(nb)
                stack.append(nb)
    missing = [n.id for n in topology.nodes if n.id not in seen]
    if missing:
        return [f"the network is split: {', '.join(missing)} cannot be reached from {start}"]
    return []


def check_no_switch_cycles(topology: Topology) -> list[str]:
    """No loop made only of switch-to-switch links."""
    switches = {n.id for n in topology.nodes if n.type == "switch"}
    parent = {s: s for s in switches}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for l in topology.links:
        if l.node_a in switches and l.node_b in switches:
            ra, rb = find(l.node_a), find(l.node_b)
            if ra == rb:
                return [f"link {l.id} closes a loop made only of switches; Mininet switches have "
                        "no spanning tree, so packets would circle forever. Remove one switch link."]
            parent[ra] = rb
    return []


# ---- the forwarding model --------------------------------------------------

class _Net:
    """Interfaces, segments and routing tables for one state of the network."""

    def __init__(self, topology: Topology, down_links=(), route_changes=()):
        self.topo = topology
        down = set(down_links)
        self.down_intfs = set()
        self.owner = {}  # IPv4Address -> (node_id, intf_name)
        self.intfs = {}  # node_id -> [(intf_name, IPv4Interface)]
        for n in topology.nodes:
            for i in getattr(n, "interfaces", []):
                iface = IPv4Interface(i.ip)
                self.intfs.setdefault(n.id, []).append((i.name, iface))
                self.owner[iface.ip] = (n.id, i.name)

        # Layer-2 segments: union interfaces (and switches) joined by up links.
        parent = {}

        def find(x):
            parent.setdefault(x, x)
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        def elem(node_id, intf):
            return ("sw", node_id) if intf is None else ("if", intf)

        for l in topology.links:
            a, b = elem(l.node_a, l.intf_a), elem(l.node_b, l.intf_b)
            find(a), find(b)
            if l.id in down:
                for x in (l.intf_a, l.intf_b):
                    if x:
                        self.down_intfs.add(x)
                continue
            parent[find(a)] = find(b)
        self.segment = lambda intf: find(("if", intf))

        # Routing tables: (network, next_hop or None for connected, out intf)
        self.routes = {}
        for n in topology.nodes:
            table = []
            for name, iface in self.intfs.get(n.id, []):
                if name not in self.down_intfs:
                    table.append((iface.network, None, name))
            static = []
            if n.type == "host" and n.default_gateway:
                static.append((IPv4Network("0.0.0.0/0"), IPv4Address(n.default_gateway)))
            for r in getattr(n, "routes", []):
                static.append((IPv4Network(r.destination), IPv4Address(r.next_hop)))
            for rc in route_changes:  # `ip route replace`: same destination is replaced
                if rc.router == n.id:
                    dest = IPv4Network(rc.destination)
                    static = [s for s in static if s[0] != dest] + [(dest, IPv4Address(rc.next_hop))]
            for dest, hop in static:
                out = self._out_intf(n.id, hop)
                if out is not None:  # Linux drops routes whose next hop is not reachable
                    table.append((dest, hop, out))
            self.routes[n.id] = table

    def _out_intf(self, node_id, addr):
        for name, iface in self.intfs.get(node_id, []):
            if name not in self.down_intfs and addr in iface.network:
                return name
        return None

    def neighbour(self, out_intf, addr):
        """The node owning `addr` on the same segment as out_intf, or None."""
        hit = self.owner.get(addr)
        if hit is None or hit[1] in self.down_intfs:
            return None
        return hit[0] if self.segment(hit[1]) == self.segment(out_intf) else None

    def trace(self, src, dst):
        """Follow a packet from host `src` to host `dst`.

        Returns (path, None) on success or (path_so_far, reason) on failure.
        """
        dst_ip = IPv4Interface(self.topo.node(dst).interfaces[0].ip).ip
        path, node = [src], src
        for _ in range(MAX_HOPS):
            if node == dst:
                return path, None
            table = [r for r in self.routes[node] if dst_ip in r[0]]
            if not table:
                if self.topo.node(node).type == "host":
                    return path, f"{node} has no default gateway (or its gateway's link is down)"
                return path, f"{node} has no route to {dst_ip}"
            net, hop, out = max(table, key=lambda r: r[0].prefixlen)
            target = dst_ip if hop is None else hop
            nxt = self.neighbour(out, target)
            if nxt is None:
                if hop is None:
                    return path, f"{node} expects {dst_ip} on {net} but no node has it there"
                return path, f"{node}: next hop {hop} (route to {net}) is not reachable"
            if nxt in path:
                return path + [nxt], f"routing loop: {' → '.join(path + [nxt])}"
            if nxt != dst and self.topo.node(nxt).type == "host":
                return path + [nxt], f"{nxt} is a host and does not forward packets"
            path.append(nxt)
            node = nxt
        return path, f"more than {MAX_HOPS} hops"


def check_next_hops(topology: Topology) -> list[str]:
    """Every route next hop and host gateway exists on its segment."""
    net = _Net(topology)
    problems = []
    for n in topology.nodes:
        hops = []
        if n.type == "host" and n.default_gateway:
            hops.append(("default gateway", IPv4Address(n.default_gateway)))
        for r in getattr(n, "routes", []):
            hops.append((f"route to {r.destination}", IPv4Address(r.next_hop)))
        for label, hop in hops:
            out = net._out_intf(n.id, hop)
            if out is None or net.neighbour(out, hop) is None:
                problems.append(f"{n.id}: {label} uses {hop}, but no node on that link has this address")
    return problems


def validate_topology(topology: Topology) -> None:
    """Raise TopologyGraphError with every problem found."""
    problems = check_connected(topology) + check_no_switch_cycles(topology)
    if not problems:  # next-hop checks are only meaningful on a sane graph
        problems += check_next_hops(topology)
    if problems:
        raise TopologyGraphError(problems)


# ---- scenario checks -------------------------------------------------------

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
            problems.append(f"{label}: next hop {r.next_hop} is not directly connected to '{r.router}'")


def _pairs(scenario):
    t = scenario.traffic
    return [("ping", t.ping.src, t.ping.dst), ("iperf3", t.iperf.client, t.iperf.server)]


def check_traffic_paths(topology: Topology, scenario):
    """(errors, warnings) for forward and return paths before/after the event."""
    errors, warnings = [], []
    before = _Net(topology)
    for tool, a, b in _pairs(scenario):
        for x, y, way in ((a, b, "forward"), (b, a, "return")):
            path, why = before.trace(x, y)
            if why:
                errors.append(f"before the {'failure' if isinstance(scenario, LinkFailureScenario) else 'change'}, "
                              f"{tool} {way} path {x} → {y} does not work: {why}")

    if isinstance(scenario, LinkFailureScenario):
        after = _Net(topology, down_links=[scenario.target_link], route_changes=scenario.backup_routes)
        when = f"after link {scenario.target_link} fails and the backup routes are installed"
    elif isinstance(scenario, RouteChangeScenario):
        after = _Net(topology, route_changes=scenario.route_changes)
        when = "after the route change"
    else:
        return errors, warnings
    for tool, a, b in _pairs(scenario):
        for x, y, way in ((a, b, "forward"), (b, a, "return")):
            path, why = after.trace(x, y)
            if why:
                warnings.append(f"{when}, the {tool} {way} path {x} → {y} will not work ({why}), "
                                "so this run is expected not to recover")
    return errors, warnings


def trace_paths(topology: Topology, scenario):
    """Paths before and after, for display in the editor: {label: 'h1 → r1 → r2 → h2'}."""
    out = {}
    states = [("before", _Net(topology))]
    if isinstance(scenario, LinkFailureScenario):
        states.append(("after", _Net(topology, [scenario.target_link], scenario.backup_routes)))
    elif isinstance(scenario, RouteChangeScenario):
        states.append(("after", _Net(topology, route_changes=scenario.route_changes)))
    for label, net in states:
        for tool, a, b in _pairs(scenario):
            for x, y in ((a, b), (b, a)):
                path, why = net.trace(x, y)
                out[f"{label}: {x} → {y}"] = " → ".join(path) + (f"  ✗ {why}" if why else "")
    return out


def validate_scenario_for_topology(scenario, topology: Topology) -> list[str]:
    """Raise ScenarioTopologyError on errors; return warnings (may be empty)."""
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

    if problems:  # path checks need valid references
        raise ScenarioTopologyError(problems)

    errors, warnings = check_traffic_paths(topology, scenario)
    if errors:
        raise ScenarioTopologyError(errors)
    return warnings
