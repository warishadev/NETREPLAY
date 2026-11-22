"""Results contract (schema v1).

The shape of one finished run: events, metrics, summary and learning
insights. A's runner produces events, metrics and raw output; B's metrics
processor adds the summary, outcome and insights; C reads the whole thing.

Every `t` is seconds from run start (t0).

Metric rows mirror the `metrics` table:
  kind="ping"     one row per ping probe (every 0.2 s).
                  latency_ms = RTT, or null when the probe was lost;
                  packet_loss_pct = 0 or 100 for that probe.
  kind="interval" one row per 1 s interval ending at t.
                  throughput_mbps from iperf3, packet_loss_pct over the
                  pings in that second, latency_ms = mean RTT of the
                  received pings in that second (null if all lost).
"""

from typing import Literal

from pydantic import Field, model_validator

from app.schemas.common import SCHEMA_VERSION, RouterRoute, Seconds, StrictModel

EventType = Literal[
    "run_start",
    "link_down",
    "link_up",
    "route_switch",
    "recovery_detected",
    "congestion_start",
    "congestion_end",
    "run_end",
]
RunStatus = Literal["pending", "running", "completed", "failed", "cancelled", "timeout"]
Outcome = Literal["recovered", "not_recovered", "incomplete"]
InsightKind = Literal[
    "baseline",
    "failure",
    "route_switch",
    "recovery",
    "failed_recovery",
    "incomplete",
    "takeaway",
]
Concept = Literal["static_route", "failover_delay", "packet_loss", "throughput_drop"]


class Event(StrictModel):
    t: Seconds
    type: EventType
    details: dict = Field(default_factory=dict)

    @model_validator(mode="after")
    def _details_shape(self):
        if self.type in ("link_down", "link_up"):
            if not isinstance(self.details.get("link"), str):
                raise ValueError(f"{self.type} event needs details.link")
        elif self.type == "route_switch":
            # router, destination, next_hop (fixed decision in the plan)
            RouterRoute.model_validate(self.details)
        return self


class Metric(StrictModel):
    t: Seconds
    kind: Literal["ping", "interval"]
    latency_ms: float | None = Field(default=None, ge=0)
    throughput_mbps: float | None = Field(default=None, ge=0)
    packet_loss_pct: float | None = Field(default=None, ge=0, le=100)


class Summary(StrictModel):
    baseline_throughput_mbps: float | None = None
    avg_latency_ms: float | None = None
    max_latency_ms: float | None = None
    avg_throughput_mbps: float | None = None
    packet_loss_pct: float | None = None
    pings_sent: int | None = Field(default=None, ge=0)
    pings_lost: int | None = Field(default=None, ge=0)
    route_switch_delay_s: float | None = Field(
        default=None, description="first route_switch − link_down"
    )
    recovery_time_s: float | None = Field(
        default=None, description="recovery_detected − link_down"
    )
    throughput_recovery_time_s: float | None = Field(
        default=None,
        description="start of the first two consecutive 1 s intervals at ≥80% of baseline, − link_down",
    )


class Insight(StrictModel):
    t: Seconds
    kind: InsightKind
    text: str = Field(min_length=1, max_length=300)
    concept: Concept | None = None


class RawOutput(StrictModel):
    ping: str | None = None
    iperf: str | None = None


class RunResults(StrictModel):
    schema_version: Literal["1.0"] = SCHEMA_VERSION
    run_id: int | None = Field(default=None, description="Set by the backend once saved")
    status: RunStatus
    outcome: Outcome | None = Field(
        default=None, description="Set by the metrics processor; null until processed"
    )
    duration_s: float = Field(gt=0)
    events: list[Event] = Field(default_factory=list)
    metrics: list[Metric] = Field(default_factory=list)
    summary: Summary | None = None
    insights: list[Insight] = Field(default_factory=list)
    raw: RawOutput | None = None

    @model_validator(mode="after")
    def _consistency(self):
        limit = self.duration_s + 1.0  # allow a little overrun at shutdown
        for name, items in (("events", self.events), ("metrics", self.metrics), ("insights", self.insights)):
            ts = [x.t for x in items]
            if ts != sorted(ts):
                raise ValueError(f"{name} must be sorted by t")
            if ts and ts[-1] > limit:
                raise ValueError(f"{name} has t={ts[-1]} beyond duration_s={self.duration_s}")

        has_recovery_event = any(e.type == "recovery_detected" for e in self.events)
        kinds = {i.kind for i in self.insights}

        # Explanations must agree with measurements (deterministic insight rules).
        if self.outcome == "recovered":
            if not has_recovery_event:
                raise ValueError("outcome 'recovered' requires a recovery_detected event")
            if self.summary is None or self.summary.recovery_time_s is None:
                raise ValueError("outcome 'recovered' requires summary.recovery_time_s")
            if "failed_recovery" in kinds or "incomplete" in kinds:
                raise ValueError("a recovered run cannot have failed_recovery/incomplete insights")
        elif self.outcome == "not_recovered":
            if has_recovery_event:
                raise ValueError("outcome 'not_recovered' cannot have a recovery_detected event")
            if "recovery" in kinds:
                raise ValueError("outcome 'not_recovered' cannot have a recovery insight")
            if self.summary is not None and self.summary.recovery_time_s is not None:
                raise ValueError("outcome 'not_recovered' must have recovery_time_s = null")
        elif self.outcome == "incomplete":
            if kinds - {"incomplete"}:
                raise ValueError("an incomplete run may only have 'incomplete' insights")
        return self
