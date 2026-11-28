"""Pydantic schemas for violation events, cameras, and shift audit records."""

from __future__ import annotations

from pydantic import BaseModel, Field


class EventCreate(BaseModel):
    camera_id: str
    track_id: int
    missing_ppe: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)
    hysteresis_ratio: float = Field(ge=0.0, le=1.0)
    snapshot_path: str
    timestamp_utc: str


class EventResponse(EventCreate):
    id: int


class CameraConfig(BaseModel):
    camera_id: str
    name: str
    rtsp_url: str
    target_fps: float
    cooldown_sec: float
    required_ppe: list[str]


class AuditRecord(BaseModel):
    id: int
    created_at_utc: str
    window_hours: int
    total_events: int
    summary_text: str
