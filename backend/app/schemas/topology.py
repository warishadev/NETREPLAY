"""Topology contract (schema v1).

A topology is a list of nodes (hosts, switches, routers) and the links
between them. Interface names and IP addresses are written explicitly so
the Mininet builder never has to guess them.

Checks done here are structural (names, references, sizes). Graph checks
such as connectivity, switch-level cycles and end-to-end routes are done
in app.services.validation (week 4).
"""

from ipaddress import IPv4Address, IPv4Interface
from typing import Annotated, Literal, Union

from pydantic import Field, model_validator

from app.schemas.common import (
    MAX_NODES,
    SCHEMA_VERSION,
    InterfaceName,
    IPv4Addr,
    IPv4WithPrefix,
    LinkId,
    NodeId,
    Route,
    StrictModel,
)


class Interface(StrictModel):
    name: InterfaceName
    ip: IPv4WithPrefix


class _NodeBase(StrictModel):
    id: NodeId
    label: str | None = Field(default=None, max_length=40, description="Display name only")

    @model_validator(mode="after")
    def _interfaces_belong_to_node(self):
        prefix = f"{self.id}-eth"
        for iface in getattr(self, "interfaces", []):
            if not iface.name.startswith(prefix):
                raise ValueError(
                    f"interface '{iface.name}' must be named '{prefix}<N>' for node '{self.id}'"
                )
        names = [i.name for i in getattr(self, "interfaces", [])]
        if len(names) != len(set(names)):
            raise ValueError(f"node '{self.id}' has duplicate interface names")
        return self


class Host(_NodeBase):
    type: Literal["host"]
    interfaces: list[Interface] = Field(min_length=1, max_length=1)
    default_gateway: IPv4Addr | None = None

    @model_validator(mode="after")
    def _gateway_in_subnet(self):
        if self.default_gateway is not None:
            net = IPv4Interface(self.interfaces[0].ip).network
            if IPv4Address(self.default_gateway) not in net:
                raise ValueError(
                    f"host '{self.id}': default_gateway {self.default_gateway} is not in {net}"
                )
        return self


class Switch(_NodeBase):
    type: Literal["switch"]


class Router(_NodeBase):
    type: Literal["router"]
    interfaces: list[Interface] = Field(min_length=1, max_length=8)
    routes: list[Route] = Field(default_factory=list, max_length=32)

    def connected_networks(self):
        return [IPv4Interface(i.ip).network for i in self.interfaces]

    @model_validator(mode="after")
    def _next_hops_directly_connected(self):
        nets = self.connected_networks()
        for r in self.routes:
            hop = IPv4Address(r.next_hop)
            if not any(hop in n for n in nets):
                raise ValueError(
                    f"router '{self.id}': next hop {r.next_hop} for {r.destination} "
                    "is not on any directly connected subnet"
                )
        return self


Node = Annotated[Union[Host, Switch, Router], Field(discriminator="type")]


class Link(StrictModel):
    """A link between two nodes.

    `intf_a` / `intf_b` name the interface on a host or router end and must
    be left out for a switch end (Mininet names switch ports itself).
    Link properties are applied with Mininet's TCLink; omitted means
    unshaped.
    """

    id: LinkId
    node_a: NodeId
    intf_a: InterfaceName | None = None
    node_b: NodeId
    intf_b: InterfaceName | None = None
    bandwidth_mbps: float | None = Field(default=None, gt=0, le=1000)
    delay_ms: float | None = Field(default=None, ge=0, le=1000)
    loss_pct: float | None = Field(default=None, ge=0, le=100)


class Topology(StrictModel):
    schema_version: Literal["1.0"] = SCHEMA_VERSION
    name: str = Field(min_length=1, max_length=100)
    description: str | None = None
    nodes: list[Node] = Field(min_length=2, max_length=MAX_NODES)
    links: list[Link] = Field(min_length=1, max_length=32)

    # ---- helpers used by services and the builder ----
    def node(self, node_id: str):
        return next((n for n in self.nodes if n.id == node_id), None)

    def link(self, link_id: str):
        return next((l for l in self.links if l.id == link_id), None)

    def nodes_of_type(self, node_type: str):
        return [n for n in self.nodes if n.type == node_type]

    @model_validator(mode="after")
    def _cross_references(self):
        ids = [n.id for n in self.nodes]
        dupes = {i for i in ids if ids.count(i) > 1}
        if dupes:
            raise ValueError(f"duplicate node ids: {sorted(dupes)}")

        link_ids = [l.id for l in self.links]
        dupes = {i for i in link_ids if link_ids.count(i) > 1}
        if dupes:
            raise ValueError(f"duplicate link ids: {sorted(dupes)}")

        all_ips = [
            IPv4Interface(i.ip).ip
            for n in self.nodes
            for i in getattr(n, "interfaces", [])
        ]
        dupes = {str(a) for a in all_ips if all_ips.count(a) > 1}
        if dupes:
            raise ValueError(f"duplicate IP addresses: {sorted(dupes)}")

        by_id = {n.id: n for n in self.nodes}
        used_interfaces: set[str] = set()

        for link in self.links:
            if link.node_a == link.node_b:
                raise ValueError(f"link '{link.id}' connects '{link.node_a}' to itself")
            for node_id, intf in ((link.node_a, link.intf_a), (link.node_b, link.intf_b)):
                node = by_id.get(node_id)
                if node is None:
                    raise ValueError(f"link '{link.id}' references unknown node '{node_id}'")
                if node.type == "switch":
                    if intf is not None:
                        raise ValueError(
                            f"link '{link.id}': leave the interface out for switch '{node_id}'"
                        )
                    continue
                if intf is None:
                    raise ValueError(
                        f"link '{link.id}': interface required for {node.type} '{node_id}'"
                    )
                if intf not in {i.name for i in node.interfaces}:
                    raise ValueError(
                        f"link '{link.id}': '{node_id}' has no interface '{intf}'"
                    )
                if intf in used_interfaces:
                    raise ValueError(f"interface '{intf}' is used by more than one link")
                used_interfaces.add(intf)

        # Every host/router interface must be attached to exactly one link.
        for n in self.nodes:
            for i in getattr(n, "interfaces", []):
                if i.name not in used_interfaces:
                    raise ValueError(f"interface '{i.name}' is not attached to any link")

        # Two IP ends of a direct link must share a subnet.
        for link in self.links:
            a, b = by_id[link.node_a], by_id[link.node_b]
            if a.type == "switch" or b.type == "switch":
                continue
            ia = next(i for i in a.interfaces if i.name == link.intf_a)
            ib = next(i for i in b.interfaces if i.name == link.intf_b)
            if IPv4Interface(ia.ip).network != IPv4Interface(ib.ip).network:
                raise ValueError(
                    f"link '{link.id}': {ia.ip} and {ib.ip} are not in the same subnet"
                )
        return self
