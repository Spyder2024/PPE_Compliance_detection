import type {
  CameraConfig,
  EventStatus,
  HealthResponse,
  MetricsResponse,
  SafetyEvent,
  ShiftAuditReport,
  StatsResponse,
} from "./types";

const API_KEY = (import.meta.env.VITE_INTERNAL_API_KEY || "").trim();

function mutatingHeaders(): HeadersInit {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (API_KEY) {
    headers["X-API-Key"] = API_KEY;
  }
  return headers;
}

async function fetchJson<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, init);
  if (!res.ok) {
    const detail = await res.text().catch(() => res.statusText);
    throw new Error(`HTTP ${res.status}: ${detail}`);
  }
  return (await res.json()) as T;
}

export const api = {
  getHealth: () => fetchJson<HealthResponse>("/health"),
  getMetrics: () => fetchJson<MetricsResponse>("/metrics"),
  getStats: () => fetchJson<StatsResponse>("/api/stats"),
  getCameras: () => fetchJson<{ cameras: CameraConfig[]; count: number }>("/api/cameras"),
  getEvents: (params: {
    camera_id?: string;
    violation_type?: string;
    status?: string;
    limit?: number;
  } = {}) => {
    const qs = new URLSearchParams();
    if (params.camera_id) qs.set("camera_id", params.camera_id);
    if (params.violation_type) qs.set("violation_type", params.violation_type);
    if (params.status && params.status !== "ALL") qs.set("status", params.status);
    qs.set("limit", String(params.limit ?? 150));
    return fetchJson<SafetyEvent[]>(`/api/events?${qs.toString()}`);
  },
  triageEvent: (eventId: string, status: EventStatus, auditSummary?: string) =>
    fetchJson<SafetyEvent>(`/api/events/${encodeURIComponent(eventId)}/triage`, {
      method: "PATCH",
      headers: mutatingHeaders(),
      body: JSON.stringify({ status, audit_summary: auditSummary ?? null }),
    }),
  bulkTriageEvents: (eventIds: string[], status: EventStatus, auditSummary?: string) =>
    fetchJson<{ updated_count: number; status: EventStatus }>("/api/events/bulk-triage", {
      method: "POST",
      headers: mutatingHeaders(),
      body: JSON.stringify({ event_ids: eventIds, status, audit_summary: auditSummary ?? null }),
    }),
  deleteEvents: (opts: { event_ids?: string[]; clear_all?: boolean }) =>
    fetchJson<{ deleted_count: number; removed_snapshots: number }>("/api/events/delete", {
      method: "POST",
      headers: mutatingHeaders(),
      body: JSON.stringify({
        event_ids: opts.event_ids ?? [],
        clear_all: Boolean(opts.clear_all),
      }),
    }),
  getCameraStatus: (cameraId: string) =>
    fetchJson<{
      camera_id: string;
      enabled: boolean;
      active: boolean;
      connected: boolean;
      streaming: boolean;
      error: string | null;
    }>(`/api/camera/${encodeURIComponent(cameraId)}/status`),
  toggleCamera: (cameraId: string, action?: "start" | "stop") => {
    const qs = action ? `?action=${encodeURIComponent(action)}` : "";
    return fetchJson<{
      camera_id: string;
      enabled: boolean;
      active: boolean;
      connected: boolean;
      error: string | null;
    }>(`/api/camera/${encodeURIComponent(cameraId)}/toggle${qs}`, {
      method: "POST",
      headers: mutatingHeaders(),
    });
  },
  generateShiftAudit: (period = "Last 8 Hours") =>
    fetchJson<ShiftAuditReport>(`/api/audit/shift-summary?period=${encodeURIComponent(period)}`, {
      method: "POST",
      headers: mutatingHeaders(),
    }),
  evidenceUrl: (filename: string) => `/api/evidence/${encodeURIComponent(filename)}`,
  streamUrl: (cameraId: string) => `/stream/${encodeURIComponent(cameraId)}`,
  exportCsvUrl: () => "/api/export/csv",
  eventsWebSocketUrl: () => {
    const proto = window.location.protocol === "https:" ? "wss:" : "ws:";
    return `${proto}//${window.location.host}/ws/events`;
  },
};

/** Offline dual-tone industrial alert chime synthesized via Web Audio API (no external audio files). */
export function playAlertChime(): void {
  try {
    const AudioCtx =
      window.AudioContext ||
      (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
    if (!AudioCtx) return;
    const ctx = new AudioCtx();
    const now = ctx.currentTime;

    const tones = [
      { freq: 880, start: 0, dur: 0.14 },
      { freq: 1174.66, start: 0.16, dur: 0.18 },
    ];
    for (const t of tones) {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = "sine";
      osc.frequency.setValueAtTime(t.freq, now + t.start);
      gain.gain.setValueAtTime(0.0001, now + t.start);
      gain.gain.exponentialRampToValueAtTime(0.14, now + t.start + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.0001, now + t.start + t.dur);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(now + t.start);
      osc.stop(now + t.start + t.dur + 0.02);
    }
    window.setTimeout(() => void ctx.close(), 500);
  } catch {
    // Ignore autoplay blocks prior to first user interaction
  }
}

export function formatViolationLabel(raw: string): string {
  return raw
    .replace(/^missing_/, "Missing ")
    .replace(/_/g, " ")
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

export function formatStatusLabel(status: EventStatus | "ALL"): string {
  switch (status) {
    case "ALL":
      return "All";
    case "NEW":
      return "New";
    case "ACKNOWLEDGED":
      return "Acknowledged";
    case "FALSE_POSITIVE":
      return "False Positive";
    case "RESOLVED":
      return "Resolved";
  }
}

export function formatTimestamp(iso: string): string {
  try {
    const d = new Date(iso);
    const datePart = d.toLocaleDateString([], { month: "short", day: "2-digit" });
    const timePart = d.toLocaleTimeString([], {
      hour12: false,
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
    });
    return `${datePart}, ${timePart}`;
  } catch {
    return iso;
  }
}

export function formatLocalHour(utcHourIso: string): string {
  try {
    const d = new Date(utcHourIso);
    if (Number.isNaN(d.getTime())) return utcHourIso.slice(11, 16);
    return d.toLocaleTimeString([], { hour12: false, hour: "2-digit", minute: "2-digit" });
  } catch {
    return utcHourIso.slice(11, 16);
  }
}
