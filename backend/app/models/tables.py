from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, Float, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.session import Base


def utcnow():
    return datetime.now(timezone.utc)


class Topology(Base):
    __tablename__ = "topologies"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    topology_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    # Public server only: the visitor who made it (NULL = demo item, see app/core/access.py).
    owner: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)


class Scenario(Base):
    __tablename__ = "scenarios"

    id: Mapped[int] = mapped_column(primary_key=True)
    topology_id: Mapped[int] = mapped_column(
        ForeignKey("topologies.id"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    scenario_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    # Public server only: the visitor who made it (NULL = demo item, see app/core/access.py).
    owner: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)


class Run(Base):
    __tablename__ = "runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    scenario_id: Mapped[int] = mapped_column(
        ForeignKey("scenarios.id"), nullable=False
    )
    topology_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    scenario_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)
    # pending | running | completed | failed | cancelled | timeout
    status: Mapped[str] = mapped_column(String(20), default="pending")
    started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    # {"outcome": ..., "stats": {...Summary...}, "insights": [...]}
    summary: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    # NEW (schema v1): raw tool output kept with every run, per the plan.
    raw_ping: Mapped[str | None] = mapped_column(Text, nullable=True)
    raw_iperf: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Public server only: the visitor who made it (NULL = demo item, see app/core/access.py).
    owner: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)


class Event(Base):
    __tablename__ = "events"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("runs.id"), nullable=False)
    timestamp: Mapped[float] = mapped_column(Float)  # seconds from t0
    event_type: Mapped[str] = mapped_column(String(50), nullable=False)
    details: Mapped[dict | None] = mapped_column(JSON, nullable=True)


class Metric(Base):
    __tablename__ = "metrics"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("runs.id"), nullable=False)
    timestamp: Mapped[float] = mapped_column(Float)  # seconds from t0
    # NEW (schema v1): "ping" = one probe, "interval" = 1 s aggregate.
    kind: Mapped[str] = mapped_column(String(10), nullable=False, default="interval")
    latency: Mapped[float | None] = mapped_column(Float, nullable=True)  # ms
    throughput: Mapped[float | None] = mapped_column(Float, nullable=True)  # Mbit/s
    packet_loss: Mapped[float | None] = mapped_column(Float, nullable=True)  # percent
