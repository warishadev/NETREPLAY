"""Scenario contract (schema v1).

A scenario says what happens to a topology during a run: which traffic is
measured and which failure or route change is injected, and when.
All times are seconds from run start (t0).

Types in v1:
  - link_failure  (MVP): link goes down, then after failover_delay_s the
                   backup routes are installed.
  - route_change  (second variant): scheduled route switch, no failure.
Congestion is a stretch goal and will be added as a new type in v1.1
(adding a type does not break existing files).
"""

from typing import Annotated, Literal, Union

from pydantic import Field, model_validator

from app.schemas.common import SCHEMA_VERSION, LinkId, NodeId, RouterRoute, StrictModel

# Baseline needs the 2 s warm-up plus a few seconds of measurement.
MIN_BASELINE_S = 8.0


class PingTraffic(StrictModel):
    src: NodeId
    dst: NodeId
    interval_s: float = Field(default=0.2, ge=0.2, le=1.0)


class IperfTraffic(StrictModel):
    client: NodeId
    server: NodeId
    interval_s: float = Field(default=1.0, ge=0.5, le=2.0)


class Traffic(StrictModel):
    ping: PingTraffic
    iperf: IperfTraffic

    @model_validator(mode="after")
    def _separate_pairs(self):
        if self.ping.src == self.ping.dst:
            raise ValueError("ping src and dst must be different hosts")
        if self.iperf.client == self.iperf.server:
            raise ValueError("iperf client and server must be different hosts")
        shared = {self.ping.src, self.ping.dst} & {self.iperf.client, self.iperf.server}
        if shared:
            raise ValueError(f"ping and iperf must use separate host pairs; shared: {sorted(shared)}")
        return self


class _ScenarioBase(StrictModel):
    schema_version: Literal["1.0"] = SCHEMA_VERSION
    name: str = Field(min_length=1, max_length=100)
    description: str | None = None
    duration_s: float = Field(default=30.0, ge=10, le=120)
    traffic: Traffic


class LinkFailureScenario(_ScenarioBase):
    type: Literal["link_failure"]
    target_link: LinkId
    failure_at_s: float = Field(default=10.0, ge=MIN_BASELINE_S)
    failover_delay_s: float = Field(default=2.0, ge=0, le=30)
    backup_routes: list[RouterRoute] = Field(min_length=1, max_length=16)
    restore_link_at_s: float | None = Field(
        default=None, description="Bring the link back up at this time; omit to keep it down"
    )

    @model_validator(mode="after")
    def _timing(self):
        switch_at = self.failure_at_s + self.failover_delay_s
        if switch_at >= self.duration_s:
            raise ValueError(
                f"route switch at {switch_at:g} s must happen before the run ends "
                f"({self.duration_s:g} s)"
            )
        if self.restore_link_at_s is not None and not (
            self.failure_at_s < self.restore_link_at_s < self.duration_s
        ):
            raise ValueError("restore_link_at_s must be after failure_at_s and before duration_s")
        return self


class RouteChangeScenario(_ScenarioBase):
    type: Literal["route_change"]
    change_at_s: float = Field(default=10.0, ge=MIN_BASELINE_S)
    route_changes: list[RouterRoute] = Field(min_length=1, max_length=16)

    @model_validator(mode="after")
    def _timing(self):
        if self.change_at_s >= self.duration_s:
            raise ValueError("change_at_s must be before duration_s")
        return self


Scenario = Annotated[
    Union[LinkFailureScenario, RouteChangeScenario], Field(discriminator="type")
]
