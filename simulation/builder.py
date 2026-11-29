"""Build a Mininet network from a NETREPLAY topology JSON (schema v1).

Uses only the Python standard library and Mininet, because Mininet must run
as root with the system Python (the backend venv does not have Mininet).

The JSON is assumed to be validated by the backend already. This module
does a few cheap sanity checks and then follows the file exactly:
  - interface names and IP addresses come from the JSON (never guessed)
  - routers are Linux hosts with IP forwarding on
  - switches are standalone OVS bridges (no OpenFlow controller needed)
  - link bandwidth/delay/loss are applied with TCLink

Open the demo network in the Mininet CLI:
    sudo python3 simulation/builder.py data/samples/demo_topology.json
"""

import json
import re
import sys
from pathlib import Path

from mininet.link import TCLink
from mininet.log import info, setLogLevel
from mininet.net import Mininet
from mininet.node import Node, OVSBridge

SCHEMA_VERSION = "1.0"
NAME_RE = re.compile(r"^[a-z0-9_-]{1,8}$")
INTF_RE = re.compile(r"^[a-z0-9_-]{1,8}-eth[0-9]{1,3}$")
MAX_NODES = 12


class LinuxRouter(Node):
    """A Mininet node that forwards IPv4 packets between its interfaces."""

    def config(self, **params):
        super().config(**params)
        self.cmd("sysctl -qw net.ipv4.ip_forward=1")
        # Reverse-path filtering can drop packets for a few ms while r1 and r2
        # switch routes one after the other; turn it off inside the router.
        self.cmd("sysctl -qw net.ipv4.conf.all.rp_filter=0")
        self.cmd("sysctl -qw net.ipv4.conf.default.rp_filter=0")

    def terminate(self):
        self.cmd("sysctl -qw net.ipv4.ip_forward=0")
        super().terminate()


def load_topology(path):
    return json.loads(Path(path).read_text())


def sanity_check(topo):
    """Refuse anything that could reach a shell or break interface naming."""
    if topo.get("schema_version") != SCHEMA_VERSION:
        raise ValueError(f"expected schema_version {SCHEMA_VERSION}")
    nodes = topo["nodes"]
    if len(nodes) > MAX_NODES:
        raise ValueError(f"at most {MAX_NODES} nodes")
    ids = set()
    for n in nodes:
        if not NAME_RE.match(n["id"]):
            raise ValueError(f"bad node id {n['id']!r}")
        if n["type"] not in ("host", "switch", "router"):
            raise ValueError(f"bad node type {n['type']!r}")
        ids.add(n["id"])
        for i in n.get("interfaces", []):
            if not INTF_RE.match(i["name"]) or not i["name"].startswith(n["id"] + "-eth"):
                raise ValueError(f"bad interface name {i['name']!r}")
    for l in topo["links"]:
        if l["node_a"] not in ids or l["node_b"] not in ids:
            raise ValueError(f"link {l['id']!r} references an unknown node")


QUEUE_MS = 20          # router buffer size, as time at the link rate
MIN_QUEUE_PACKETS = 10


def queue_packets(bandwidth_mbps):
    """Buffer of ~20 ms of data at the link rate (1500-byte packets).

    Mininet's default queue is huge (1000 packets); a saturating TCP flow then
    adds about half a second of queueing delay, which hides the path change
    in the latency measurements (bufferbloat).
    """
    return max(MIN_QUEUE_PACKETS, round(bandwidth_mbps * 1e6 * QUEUE_MS / 1000 / 8 / 1500))


def _link_params(link):
    """TCLink options from the JSON link (only the ones that are set)."""
    params = {}
    if link.get("bandwidth_mbps") is not None:
        params["bw"] = float(link["bandwidth_mbps"])
        params["max_queue_size"] = queue_packets(params["bw"])
    if link.get("delay_ms") is not None:
        params["delay"] = f"{link['delay_ms']}ms"
    if link.get("loss_pct"):
        params["loss"] = float(link["loss_pct"])
    return params


class Network:
    """A running NETREPLAY network: the Mininet object plus lookups by JSON id."""

    def __init__(self, topo):
        sanity_check(topo)
        self.topo = topo
        self.nodes_json = {n["id"]: n for n in topo["nodes"]}
        self.links = {}  # link id -> Mininet Link
        self.net = Mininet(
            topo=None,
            build=False,
            controller=None,
            switch=OVSBridge,
            link=TCLink,
            autoSetMacs=True,
        )
        self._add_nodes()
        self._add_links()

    # ---- construction ----
    def _add_nodes(self):
        for n in self.topo["nodes"]:
            if n["type"] == "switch":
                self.net.addSwitch(n["id"], failMode="standalone")
            elif n["type"] == "router":
                self.net.addHost(n["id"], cls=LinuxRouter, ip=None)
            else:
                self.net.addHost(n["id"], ip=None)

    def _add_links(self):
        for l in self.topo["links"]:
            kwargs = _link_params(l)
            if l.get("intf_a"):
                kwargs["intfName1"] = l["intf_a"]
            if l.get("intf_b"):
                kwargs["intfName2"] = l["intf_b"]
            self.links[l["id"]] = self.net.addLink(l["node_a"], l["node_b"], **kwargs)

    def _configure_addresses_and_routes(self):
        for n in self.topo["nodes"]:
            if n["type"] == "switch":
                continue
            node = self.net.get(n["id"])
            for i in n["interfaces"]:
                node.cmd(f"ip addr flush dev {i['name']}")
                node.cmd(f"ip addr add {i['ip']} dev {i['name']}")
                node.cmd(f"ip link set {i['name']} up")
            if n["type"] == "host" and n.get("default_gateway"):
                node.cmd(f"ip route replace default via {n['default_gateway']}")
            for r in n.get("routes", []):
                node.cmd(f"ip route replace {r['destination']} via {r['next_hop']}")

    # ---- lifecycle ----
    def start(self):
        self.net.start()
        self._configure_addresses_and_routes()
        return self

    def stop(self):
        self.net.stop()

    def __enter__(self):
        return self.start()

    def __exit__(self, *exc):
        self.stop()
        return False

    # ---- helpers used by scenario scripts ----
    def node(self, node_id):
        return self.net.get(node_id)

    def host_ip(self, node_id):
        """Address of a host's single interface, without the prefix length."""
        return self.nodes_json[node_id]["interfaces"][0]["ip"].split("/")[0]

    def set_link(self, link_id, up):
        """Bring both ends of a link down (cable cut) or back up."""
        link = self.links[link_id]
        state = "up" if up else "down"
        link.intf1.node.cmd(f"ip link set {link.intf1.name} {state}")
        link.intf2.node.cmd(f"ip link set {link.intf2.name} {state}")

    def set_route(self, router_id, destination, next_hop):
        """Install or replace a static route; returns the command output."""
        return self.node(router_id).cmd(
            f"ip route replace {destination} via {next_hop}"
        )


def main(argv):
    if len(argv) != 2:
        print("usage: sudo python3 simulation/builder.py <topology.json>")
        return 2
    from mininet.cli import CLI

    setLogLevel("info")
    topo = load_topology(argv[1])
    network = Network(topo)
    try:
        network.start()
        info(f"*** NETREPLAY topology '{topo['name']}' is up. Try: h1 ping -c 3 h2\n")
        CLI(network.net)
    finally:
        network.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
