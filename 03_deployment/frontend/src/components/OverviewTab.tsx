import { useState } from "react";
import { CameraOff, Lock, RefreshCw, Video } from "lucide-react";
import { api } from "../api";
import type { CameraConfig, MetricsResponse, StatsResponse } from "../types";

interface OverviewTabProps {
  stats: StatsResponse | null;
  cameras: CameraConfig[];
  metrics: MetricsResponse | null;
}

function CameraStreamCard({ camera }: { camera: CameraConfig }) {
  const [offline, setOffline] = useState(false);
  const [retryKey, setRetryKey] = useState(0);
  const modeLabel = camera.rtsp_url?.startsWith("ws") ? "Cloud" : "Local";

  return (
    <div className="overflow-hidden rounded-lg border border-[var(--border)] bg-[var(--surface)]">
      <div className="flex items-center justify-between gap-2 border-b border-[var(--border)] px-3.5 py-2.5">
        <div className="min-w-0">
          <h3 className="truncate text-sm font-semibold text-[var(--fg)]">{camera.name}</h3>
          <p className="font-mono text-xs text-[var(--fg-muted)]">{camera.camera_id}</p>
        </div>
        <div className="flex shrink-0 items-center gap-1.5">
          <span className="rounded border border-[var(--border)] bg-[var(--surface-muted)] px-2 py-0.5 font-mono text-[11px] text-[var(--fg-muted)]">
            {modeLabel}
          </span>
          <span className="inline-flex items-center gap-1 rounded border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-[11px] font-medium text-emerald-700 dark:text-emerald-400">
            <Lock className="h-3 w-3" />
            Face Blur Active · Zero Biometrics
          </span>
        </div>
      </div>

      <div className="relative aspect-video w-full bg-[var(--surface-muted)]">
        {!offline ? (
          <img
            key={retryKey}
            src={`${api.streamUrl(camera.camera_id)}?t=${retryKey}`}
            alt={`Live anonymized stream for ${camera.name}`}
            onError={() => setOffline(true)}
            className="h-full w-full object-contain"
          />
        ) : (
          <div className="flex h-full w-full flex-col items-center justify-center gap-2 p-6 text-center">
            <CameraOff className="h-7 w-7 text-[var(--fg-muted)]" />
            <p className="text-xs font-medium text-[var(--fg)]">Stream offline or awaiting frames</p>
            <p className="max-w-xs text-[11px] text-[var(--fg-muted)]">
              Start edge-worker on port 8001 or connect a Method 2 capture agent to resume live feed.
            </p>
            <button
              type="button"
              onClick={() => {
                setOffline(false);
                setRetryKey((k) => k + 1);
              }}
              className="mt-1 inline-flex items-center gap-1.5 rounded-md border border-[var(--border)] bg-[var(--surface)] px-2.5 py-1 text-xs font-medium text-[var(--fg)] hover:bg-[var(--surface-muted)]"
            >
              <RefreshCw className="h-3 w-3" />
              Reconnect Stream
            </button>
          </div>
        )}
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[var(--border)] px-3.5 py-2">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="text-[11px] font-medium text-[var(--fg-muted)]">Required PPE:</span>
          {camera.required_ppe.map((ppe) => (
            <span
              key={ppe}
              className="rounded border border-[var(--border)] bg-[var(--surface-muted)] px-2 py-0.5 font-mono text-[11px] text-[var(--fg)]"
            >
              {ppe}
            </span>
          ))}
        </div>
        {camera.target_fps != null && (
          <span className="font-mono text-[11px] tabular-nums text-[var(--fg-muted)]">
            Cap {camera.target_fps} FPS
          </span>
        )}
      </div>
    </div>
  );
}

export function OverviewTab({ stats, cameras, metrics }: OverviewTabProps) {
  const kpis = [
    {
      label: "Total Violations",
      value: stats ? String(stats.total_events) : "--",
      sub: "Persisted in SQLite WAL",
    },
    {
      label: "Unacknowledged",
      value: stats ? String(stats.active_unacknowledged) : "--",
      sub: "Pending supervisor triage",
      highlight: (stats?.active_unacknowledged ?? 0) > 0,
    },
    {
      label: "False-Positive Rate",
      value: stats ? `${stats.false_positive_rate_pct.toFixed(1)}%` : "--",
      sub: stats ? `${stats.false_positive_count} marked false positive` : "From triaged incidents",
    },
    {
      label: "Active Cameras",
      value: metrics ? `${metrics.active_streams} / ${cameras.length}` : String(cameras.length),
      sub: "Configured hazard bays",
    },
  ];

  return (
    <div className="space-y-6">
      <section aria-label="Key safety metrics" className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {kpis.map((kpi) => (
          <div
            key={kpi.label}
            className="rounded-lg border border-[var(--border)] bg-[var(--surface)] px-4 py-3.5"
          >
            <p className="text-xs font-medium text-[var(--fg-muted)]">{kpi.label}</p>
            <p
              className={`mt-1.5 font-mono text-2xl font-semibold tabular-nums ${
                kpi.highlight ? "text-red-600 dark:text-red-400" : "text-[var(--fg)]"
              }`}
            >
              {kpi.value}
            </p>
            <p className="mt-1 text-[11px] text-[var(--fg-muted)]">{kpi.sub}</p>
          </div>
        ))}
      </section>

      <section aria-label="Live camera feeds" className="space-y-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Video className="h-4 w-4 text-[var(--fg-muted)]" />
            <h2 className="text-sm font-semibold text-[var(--fg)]">Live Lab Camera Bays</h2>
          </div>
          <span className="font-mono text-xs text-[var(--fg-muted)]">
            {cameras.length} bay{cameras.length === 1 ? "" : "s"} registered
          </span>
        </div>

        {cameras.length === 0 ? (
          <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-8 text-center text-sm text-[var(--fg-muted)]">
            No cameras returned from <code className="font-mono">/api/cameras</code>. Verify Safety API is running.
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
            {cameras.map((cam) => (
              <CameraStreamCard key={cam.camera_id} camera={cam} />
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
