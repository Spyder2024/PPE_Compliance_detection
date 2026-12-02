export type EventStatus = "NEW" | "ACKNOWLEDGED" | "FALSE_POSITIVE" | "RESOLVED";
export type EventSeverity = "INFO" | "WARNING" | "CRITICAL";

export interface SafetyEvent {
  id: number | null;
  event_id: string;
  camera_id: string;
  track_id: string;
  violation_type: string;
  confidence: number;
  duration_sec: number;
  snapshot_filename: string;
  severity: EventSeverity;
  status: EventStatus;
  audit_summary: string | null;
  created_at: string;
  deduplicated?: boolean;
}

export interface CameraConfig {
  camera_id: string;
  name: string;
  rtsp_url?: string;
  target_fps?: number;
  required_ppe: string[];
  deployment_mode?: string;
  on_demand?: boolean;
}

export interface HealthResponse {
  status: "ok" | "degraded";
  db_journal_mode: string;
  db_writable: boolean;
  evidence_dir_writable: boolean;
  timestamp_utc: string;
}

export interface MetricsResponse {
  total_events: number;
  active_ws_connections: number;
  worker_fps: number;
  inference_latency_ms: number;
  dropped_frames: number;
  active_streams: number;
  model_name?: string | null;
  num_classes?: number | null;
  gpu_vram_used_mb: number | null;
  gpu_vram_total_mb: number | null;
  telemetry_source: string;
}

export interface StatsResponse {
  total_events: number;
  active_unacknowledged: number;
  false_positive_count: number;
  triaged_count: number;
  false_positive_rate_pct: number;
  by_violation_type: Record<string, number>;
  by_camera: Record<string, number>;
  by_severity: Record<string, number>;
  hourly_trend: Array<{ hour: string; count: number }>;
}

export interface ShiftAuditReport {
  period: string;
  total_events: number;
  top_violation: string;
  hotspot_camera: string;
  severity_breakdown: Record<string, number>;
  recommended_actions: string[];
  source: "deterministic" | "ollama";
  generated_at: string;
}
