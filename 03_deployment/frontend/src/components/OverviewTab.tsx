import { useEffect, useRef, useState } from "react";
import { ArrowUpRight, Camera, CameraOff, Lock, RefreshCw, Square, Video } from "lucide-react";
import { api } from "../api";
import type { CameraConfig, MetricsResponse, StatsResponse } from "../types";

interface OverviewTabProps {
  stats: StatsResponse | null;
  cameras: CameraConfig[];
  metrics: MetricsResponse | null;
  initialLoading: boolean;
  unackByCamera: Record<string, number>;
  onJumpToTriage: (filter?: { camera_id?: string; status?: "NEW" | "ALL" }) => void;
}

function CameraStreamCard({
  camera,
  unackCount,
  onInspectCamera,
}: {
  camera: CameraConfig;
  unackCount: number;
  onInspectCamera: (cameraId: string) => void;
}) {
  const isOnDemand = Boolean(camera.on_demand);
  const [camEnabled, setCamEnabled] = useState(!isOnDemand);
  const [toggling, setToggling] = useState(false);
  const [camError, setCamError] = useState<string | null>(null);
  const [offline, setOffline] = useState(isOnDemand);
  const [streamNonce, setStreamNonce] = useState(0);
  const [errorRetries, setErrorRetries] = useState(0);
  const imgRef = useRef<HTMLImageElement | null>(null);
  const modeLabel = camera.rtsp_url?.startsWith("ws")
    ? "Cloud"
    : isOnDemand
      ? "Webcam"
      : "Local";

  useEffect(() => {
    if (!isOnDemand) return;
    let active = true;
    api
      .getCameraStatus(camera.camera_id)
      .then((res) => {
        if (!active) return;
        const isActive = Boolean(res.active ?? res.enabled);
        setCamEnabled(isActive);
        setCamError(res.error ?? null);
        setOffline(!isActive);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [camera.camera_id, isOnDemand]);

  async function handleToggleCamera() {
    setToggling(true);
    setCamError(null);
    try {
      const action = camEnabled ? "stop" : "start";
      const res = await api.toggleCamera(camera.camera_id, action);
      const isActive = Boolean(res.active ?? res.enabled);
      setCamEnabled(isActive);
      setCamError(res.error ?? null);
      if (isActive) {
        setErrorRetries(0);
        setOffline(false);
        setStreamNonce((n) => n + 1);
      } else {
        setOffline(true);
      }
    } catch (err) {
      setCamError(err instanceof Error ? err.message : "Failed to toggle camera");
    } finally {
      setToggling(false);
    }
  }

  function handleStreamError() {
    if (camEnabled && errorRetries < 3) {
      setErrorRetries((r) => r + 1);
      window.setTimeout(() => {
        setStreamNonce((n) => n + 1);
      }, 1200);
      return;
    }
    setOffline(true);
  }

  // Explicitly tear down Chromium multipart MJPEG socket on unmount or offline toggle
  useEffect(() => {
    const el = imgRef.current;
    return () => {
      if (el) {
        el.src = "";
      }
    };
  }, [offline, streamNonce]);

  return (
    <div className="overflow-hidden rounded-lg border border-border bg-surface">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-3.5 py-2.5">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <h3 className="truncate text-sm font-semibold text-fg">{camera.name}</h3>
            {unackCount > 0 && (
              <button
                type="button"
                onClick={() => onInspectCamera(camera.camera_id)}
                className="inline-flex items-center gap-1 rounded-full border border-danger/30 bg-danger/10 px-2 py-0.5 font-mono text-[11px] font-semibold text-danger-fg hover:bg-danger/20"
                title={`View ${unackCount} unacknowledged incident(s) for ${camera.name}`}
              >
                {unackCount} NEW
              </button>
            )}
          </div>
          <p className="font-mono text-xs text-fg-muted">{camera.camera_id}</p>
        </div>
        <div className="flex shrink-0 items-center gap-1.5">
          {isOnDemand && (
            <button
              type="button"
              disabled={toggling}
              onClick={() => void handleToggleCamera()}
              className={`touch-target inline-flex min-h-[30px] items-center gap-1.5 rounded border px-2.5 py-0.5 text-[11px] font-medium transition-colors disabled:opacity-50 ${
                camEnabled
                  ? "border-danger/40 bg-danger/10 text-danger-fg hover:bg-danger/20"
                  : "border-accent/40 bg-accent/10 text-accent hover:bg-accent/20"
              }`}
            >
              {camEnabled ? (
                <>
                  <Square className="h-3 w-3" aria-hidden="true" />
                  Stop Live Camera
                </>
              ) : (
                <>
                  <Camera className="h-3 w-3" aria-hidden="true" />
                  Start Live Camera
                </>
              )}
            </button>
          )}
          <span className="rounded border border-border bg-surface-muted px-2 py-0.5 font-mono text-[11px] text-fg-muted">
            {modeLabel}
          </span>
          <span className="inline-flex items-center gap-1 rounded border border-ok/30 bg-ok/10 px-2 py-0.5 text-[11px] font-medium text-ok-fg">
            <Lock className="h-3 w-3" aria-hidden="true" />
            <span className="sm:hidden">Face Blur</span>
            <span className="hidden sm:inline">Face Blur Active · Zero Biometrics</span>
          </span>
        </div>
      </div>

      <div className="relative aspect-video w-full bg-surface-muted">
        {!offline ? (
          <img
            ref={imgRef}
            key={streamNonce}
            src={`${api.streamUrl(camera.camera_id)}?t=${streamNonce}`}
            alt={`Live anonymized stream for ${camera.name}`}
            onError={handleStreamError}
            className="h-full w-full object-contain"
          />
        ) : (
          <div className="flex h-full w-full flex-col items-center justify-center gap-2 p-6 text-center">
            <CameraOff className="h-7 w-7 text-fg-muted" aria-hidden="true" />
            <p className="text-xs font-medium text-fg">
              {isOnDemand && !camEnabled
                ? "Webcam standby (device released)"
                : "Stream offline or awaiting frames"}
            </p>
            <p className="max-w-xs text-[11px] text-fg-muted">
              {camError
                ? camError
                : isOnDemand && !camEnabled
                  ? "Click Start Live Camera to open your PC webcam and run real-time PPE detection."
                  : "Start edge-worker on port 8001 or connect a Method 2 capture agent to resume live feed."}
            </p>
            {isOnDemand ? (
              <button
                type="button"
                disabled={toggling}
                onClick={() => void handleToggleCamera()}
                className="touch-target mt-1 inline-flex min-h-[36px] items-center gap-1.5 rounded-md border border-accent/40 bg-accent/10 px-3 py-1.5 text-xs font-medium text-accent hover:bg-accent/20 disabled:opacity-50"
              >
                <Camera className="h-3.5 w-3.5" aria-hidden="true" />
                {camEnabled ? "Reconnect Stream" : "Start Live Camera"}
              </button>
            ) : (
              <button
                type="button"
                onClick={() => {
                  setErrorRetries(0);
                  setOffline(false);
                  setStreamNonce((n) => n + 1);
                }}
                className="touch-target mt-1 inline-flex min-h-[36px] items-center gap-1.5 rounded-md border border-border bg-surface px-3 py-1.5 text-xs font-medium text-fg hover:bg-surface-muted"
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                Reconnect Stream
              </button>
            )}
          </div>
        )}
      </div>

      <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border px-3.5 py-2">
        <div className="flex flex-wrap items-center gap-1.5">
          <span className="text-[11px] font-medium text-fg-muted">Required PPE:</span>
          {camera.required_ppe.map((ppe) => (
            <span
              key={ppe}
              className="rounded border border-border bg-surface-muted px-2 py-0.5 font-mono text-[11px] text-fg"
            >
              {ppe}
            </span>
          ))}
        </div>
        {camera.target_fps != null && (
          <span className="font-mono text-[11px] tabular-nums text-fg-muted">
            Cap {camera.target_fps} FPS
          </span>
        )}
      </div>
    </div>
  );
}

export function OverviewTab({
  stats,
  cameras,
  metrics,
  initialLoading,
  unackByCamera,
  onJumpToTriage,
}: OverviewTabProps) {
  const unackCount = stats?.active_unacknowledged ?? 0;

  return (
    <div className="space-y-6">
      <section aria-label="Key safety metrics" className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <div className="rounded-lg border border-border bg-surface px-4 py-3.5">
          <p className="text-xs font-medium text-fg-muted">Total Violations</p>
          <p className="mt-1.5 font-mono text-2xl font-semibold tabular-nums text-fg">
            {initialLoading ? "—" : (stats?.total_events ?? 0)}
          </p>
          <p className="mt-1 text-[11px] text-fg-muted">Persisted in SQLite WAL</p>
        </div>

        <button
          type="button"
          onClick={() => onJumpToTriage({ status: "NEW" })}
          className={`group rounded-lg border px-4 py-3.5 text-left transition-colors ${
            unackCount > 0
              ? "border-danger/40 bg-danger/10 hover:bg-danger/15"
              : "border-border bg-surface hover:bg-surface-muted"
          }`}
        >
          <div className="flex items-center justify-between">
            <p className="text-xs font-medium text-fg-muted">Unacknowledged</p>
            <ArrowUpRight
              className="h-3.5 w-3.5 text-fg-muted transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5"
              aria-hidden="true"
            />
          </div>
          <p
            className={`mt-1.5 font-mono text-2xl font-semibold tabular-nums ${
              unackCount > 0 ? "text-danger-fg" : "text-fg"
            }`}
          >
            {initialLoading ? "—" : unackCount}
          </p>
          <p className="mt-1 text-[11px] text-fg-muted">
            {unackCount > 0 ? "Click to triage active queue" : "All clear · 0 pending"}
          </p>
        </button>

        <div className="rounded-lg border border-border bg-surface px-4 py-3.5">
          <p className="text-xs font-medium text-fg-muted">False-Positive Rate</p>
          <p className="mt-1.5 font-mono text-2xl font-semibold tabular-nums text-fg">
            {initialLoading ? "—" : `${(stats?.false_positive_rate_pct ?? 0).toFixed(1)}%`}
          </p>
          <p className="mt-1 text-[11px] text-fg-muted">
            {stats ? `${stats.false_positive_count} marked false positive` : "From triaged incidents"}
          </p>
        </div>

        <div className="rounded-lg border border-border bg-surface px-4 py-3.5">
          <p className="text-xs font-medium text-fg-muted">Active Cameras</p>
          <p className="mt-1.5 font-mono text-2xl font-semibold tabular-nums text-fg">
            {initialLoading
              ? "—"
              : metrics
                ? `${metrics.active_streams} / ${cameras.length}`
                : String(cameras.length)}
          </p>
          <p className="mt-1 text-[11px] text-fg-muted">Configured hazard bays</p>
        </div>
      </section>

      <section aria-label="Live camera feeds" className="space-y-3">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Video className="h-4 w-4 text-fg-muted" aria-hidden="true" />
            <h2 className="text-sm font-semibold text-fg">Live Lab Camera Bays</h2>
          </div>
          <span className="font-mono text-xs text-fg-muted">
            {cameras.length} bay{cameras.length === 1 ? "" : "s"} registered
          </span>
        </div>

        {initialLoading ? (
          <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
            {[0, 1].map((i) => (
              <div
                key={i}
                className="h-72 rounded-lg border border-border bg-surface p-4 motion-safe:animate-pulse"
              >
                <div className="h-4 w-40 rounded bg-surface-muted" />
                <div className="mt-3 h-48 rounded bg-surface-muted" />
              </div>
            ))}
          </div>
        ) : cameras.length === 0 ? (
          <div className="rounded-lg border border-border bg-surface p-8 text-center text-sm text-fg-muted">
            No cameras returned from <code className="font-mono">/api/cameras</code>. Verify Safety API is running.
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
            {cameras.map((cam) => (
              <CameraStreamCard
                key={cam.camera_id}
                camera={cam}
                unackCount={unackByCamera[cam.camera_id] ?? 0}
                onInspectCamera={(cid) => onJumpToTriage({ camera_id: cid, status: "NEW" })}
              />
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
