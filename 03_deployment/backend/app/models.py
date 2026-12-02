"""Strict Pydantic v2 schemas for PPE safety events, triage, shift audits, and observability."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

EventSeverity = Literal["INFO", "WARNING", "CRITICAL"]
EventStatus = Literal["NEW", "ACKNOWLEDGED", "FALSE_POSITIVE", "RESOLVED"]


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class EventCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str = Field(default_factory=lambda: f"evt_{uuid4().hex[:12]}", min_length=3, max_length=64)
    camera_id: str = Field(min_length=1, max_length=64)
    track_id: str = Field(min_length=1, max_length=64)
    violation_type: str = Field(min_length=1, max_length=64)
    confidence: float = Field(ge=0.0, le=1.0)
    duration_sec: float = Field(ge=0.0, le=86400.0)
    snapshot_filename: str = Field(min_length=1, max_length=255)
    severity: EventSeverity = "WARNING"
    created_at: str = Field(default_factory=_utc_now_iso)


class EventResponse(BaseModel):
    id: int | None = None
    event_id: str
    camera_id: str
    track_id: str
    violation_type: str
    confidence: float
    duration_sec: float
    snapshot_filename: str
    severity: EventSeverity
    status: EventStatus
    audit_summary: str | None = None
    created_at: str
    deduplicated: bool = False


class EventTriageUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: EventStatus
    audit_summary: str | None = Field(default=None, max_length=1000)


class BulkTriageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_ids: list[str] = Field(min_length=1, max_length=500)
    status: EventStatus
    audit_summary: str | None = Field(default=None, max_length=1000)


class DeleteEventsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_ids: list[str] = Field(default_factory=list, max_length=500)
    clear_all: bool = False


class ShiftAuditReport(BaseModel):
    period: str
    total_events: int = Field(ge=0)
    top_violation: str
    hotspot_camera: str
    severity_breakdown: dict[str, int]
    recommended_actions: list[str]
    source: Literal["deterministic", "ollama"] = "deterministic"
    generated_at: str = Field(default_factory=_utc_now_iso)


class WorkerTelemetryUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    fps: float = Field(ge=0.0, le=240.0)
    inference_latency_ms: float = Field(ge=0.0, le=60000.0)
    dropped_frames: int = Field(ge=0)
    active_streams: int = Field(ge=0, le=64)
    model_name: str | None = Field(default=None, max_length=128)
    num_classes: int | None = Field(default=None, ge=1, le=256)


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    db_journal_mode: str
    db_writable: bool
    evidence_dir_writable: bool
    timestamp_utc: str = Field(default_factory=_utc_now_iso)


class MetricsResponse(BaseModel):
    total_events: int
    active_ws_connections: int
    worker_fps: float
    inference_latency_ms: float
    dropped_frames: int
    active_streams: int
    model_name: str | None = None
    num_classes: int | None = None
    gpu_vram_used_mb: float | None = None
    gpu_vram_total_mb: float | None = None
    telemetry_source: str
