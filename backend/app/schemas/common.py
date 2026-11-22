"""Shared types and rules used by all NETREPLAY contracts (schema v1)."""

from ipaddress import IPv4Address, IPv4Interface, IPv4Network
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

SCHEMA_VERSION = "1.0"

# Fixed decisions from the project plan.
MAX_NODES = 12
NODE_ID_PATTERN = r"^[a-z0-9_-]{1,8}$"
# <node>-eth<N>: 8 + 4 + 3 = 15 characters max (Linux IFNAMSIZ limit is 15).
INTERFACE_PATTERN = r"^[a-z0-9_-]{1,8}-eth[0-9]{1,3}$"
LINK_ID_PATTERN = r"^[a-z0-9_-]{1,17}$"
MAX_INTERFACE_LEN = 15


class StrictModel(BaseModel):
    """Base for every contract model: unknown fields are rejected."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)


NodeId = Annotated[
    str,
    Field(pattern=NODE_ID_PATTERN, description="Node name, [a-z0-9_-]{1,8}"),
]

InterfaceName = Annotated[
    str,
    Field(
        pattern=INTERFACE_PATTERN,
        max_length=MAX_INTERFACE_LEN,
        description="Interface name '<node>-eth<N>', at most 15 characters",
    ),
]

LinkId = Annotated[
    str,
    Field(pattern=LINK_ID_PATTERN, description="Link id, [a-z0-9_-]{1,17}"),
]


def _check_ipv4_interface(value: str) -> str:
    """'10.0.1.1/24' style address with prefix length."""
    iface = IPv4Interface(value)  # raises ValueError on bad input
    if "/" not in value:
        raise ValueError("address must include a prefix length, e.g. 10.0.1.1/24")
    return str(iface)


def _check_ipv4_address(value: str) -> str:
    return str(IPv4Address(value))


def _check_ipv4_network(value: str) -> str:
    # strict=True rejects host bits set, e.g. 10.0.2.5/24
    return str(IPv4Network(value, strict=True))


IPv4WithPrefix = Annotated[
    str,
    AfterValidator(_check_ipv4_interface),
    Field(description="IPv4 address with prefix, e.g. 10.0.1.1/24"),
]
IPv4Addr = Annotated[
    str,
    AfterValidator(_check_ipv4_address),
    Field(description="IPv4 address, e.g. 10.0.12.2"),
]
IPv4Net = Annotated[
    str,
    AfterValidator(_check_ipv4_network),
    Field(description="IPv4 network, e.g. 10.0.2.0/24"),
]

# Seconds from run start (t0). Used by events, metrics and insights.
Seconds = Annotated[float, Field(ge=0, description="Seconds from run start (t0)")]


class Route(StrictModel):
    """A static route entry: on `router`, send `destination` via `next_hop`."""

    destination: IPv4Net
    next_hop: IPv4Addr


class RouterRoute(Route):
    """A route change applied to a specific router (scenarios, events)."""

    router: NodeId
