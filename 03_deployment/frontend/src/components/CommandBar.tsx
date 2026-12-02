import { Bell, BellOff, Moon, ShieldCheck, Sun, Volume2, VolumeX } from "lucide-react";
import type { HealthResponse, MetricsResponse } from "../types";

interface CommandBarProps {
  wsConnected: boolean;
  health: HealthResponse | null;
  metrics: MetricsResponse | null;
  audioEnabled: boolean;
  onToggleAudio: () => void;
  desktopNotifyEnabled: boolean;
  onToggleDesktopNotify: () => void;
  theme: "dark" | "light";
  onToggleTheme: () => void;
}

function TelemetryItems({
  health,
  metrics,
}: {
  health: HealthResponse | null;
  metrics: MetricsResponse | null;
}) {
  const walOk = health?.db_journal_mode?.toLowerCase() === "wal";
  return (
    <>
      <span className="px-2.5">
        FPS{" "}
        <strong className="font-semibold text-fg">
          {metrics ? metrics.worker_fps.toFixed(1) : "--"}
        </strong>
      </span>
      <span className="px-2.5">
        INFER{" "}
        <strong className="font-semibold text-fg">
          {metrics ? `${metrics.inference_latency_ms.toFixed(1)}ms` : "--"}
        </strong>
      </span>
      <span className="px-2.5">
        VRAM{" "}
        <strong className="font-semibold text-fg">
          {metrics?.gpu_vram_used_mb != null
            ? `${metrics.gpu_vram_used_mb.toFixed(0)}MB`
            : "CPU"}
        </strong>
      </span>
      <span className="px-2.5">
        DB{" "}
        <strong className={walOk ? "font-semibold text-ok-fg" : "font-semibold text-warn-fg"}>
          {walOk ? "SQLite WAL" : health?.db_journal_mode?.toUpperCase() || "OFFLINE"}
        </strong>
      </span>
      <span className="px-2.5" title="Active YOLO model checkpoint and canonical class count">
        MODEL{" "}
        <strong className="font-semibold text-fg">
          {metrics?.model_name ? `${metrics.model_name} · ${metrics.num_classes ?? 10} cls` : "universal_best.pt · 10 cls"}
        </strong>
      </span>
    </>
  );
}

export function CommandBar({
  wsConnected,
  health,
  metrics,
  audioEnabled,
  onToggleAudio,
  desktopNotifyEnabled,
  onToggleDesktopNotify,
  theme,
  onToggleTheme,
}: CommandBarProps) {
  return (
    <header className="sticky top-0 z-30 border-b border-border bg-surface">
      <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-3 px-4 py-2.5 sm:px-6">
        <div className="flex items-center gap-3">
          <div className="flex h-8 w-8 items-center justify-center rounded-md border border-border bg-surface-muted text-accent">
            <ShieldCheck className="h-4 w-4" aria-hidden="true" />
          </div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-sm font-semibold tracking-tight text-fg sm:text-base">
              Manufacturing Lab PPE Console
            </h1>
            <span
              className={`inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 font-mono text-[11px] font-medium ${
                wsConnected
                  ? "border-ok/30 bg-ok/10 text-ok-fg"
                  : "border-warn/30 bg-warn/10 text-warn-fg"
              }`}
              title={
                wsConnected
                  ? "WebSocket /ws/events connected"
                  : "Attempting WebSocket reconnect"
              }
            >
              <span
                aria-hidden="true"
                className={`h-1.5 w-1.5 rounded-full ${
                  wsConnected ? "bg-ok" : "bg-warn motion-safe:animate-pulse"
                }`}
              />
              {wsConnected ? "LIVE" : "RECONNECTING"}
            </span>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 sm:gap-3">
          <div
            aria-label="Live edge worker telemetry"
            className="hidden items-center divide-x divide-border rounded-md border border-border bg-surface-muted px-1 py-1 font-mono text-xs tabular-nums text-fg-muted lg:flex"
          >
            <TelemetryItems health={health} metrics={metrics} />
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onToggleAudio}
              aria-pressed={audioEnabled}
              aria-label={audioEnabled ? "Disable audio alert chime" : "Enable audio alert chime"}
              className={`touch-target inline-flex min-h-[36px] items-center gap-1.5 rounded-md border px-2.5 py-1.5 text-xs font-medium transition-colors ${
                audioEnabled
                  ? "border-accent/40 bg-accent/10 text-accent"
                  : "border-border bg-surface text-fg-muted hover:text-fg"
              }`}
              title="Toggle offline Web Audio alert chime"
            >
              {audioEnabled ? (
                <Volume2 className="h-3.5 w-3.5" aria-hidden="true" />
              ) : (
                <VolumeX className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              <span className="hidden sm:inline">Alarm</span>
            </button>

            <button
              type="button"
              onClick={onToggleDesktopNotify}
              aria-pressed={desktopNotifyEnabled}
              aria-label={
                desktopNotifyEnabled
                  ? "Disable desktop notification popups"
                  : "Enable desktop notification popups"
              }
              className={`touch-target inline-flex min-h-[36px] items-center gap-1.5 rounded-md border px-2.5 py-1.5 text-xs font-medium transition-colors ${
                desktopNotifyEnabled
                  ? "border-accent/40 bg-accent/10 text-accent"
                  : "border-border bg-surface text-fg-muted hover:text-fg"
              }`}
              title="Toggle browser desktop notification popups"
            >
              {desktopNotifyEnabled ? (
                <Bell className="h-3.5 w-3.5" aria-hidden="true" />
              ) : (
                <BellOff className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              <span className="hidden sm:inline">Popups</span>
            </button>

            <button
              type="button"
              onClick={onToggleTheme}
              aria-pressed={theme === "dark"}
              aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}
              className="touch-target inline-flex min-h-[36px] min-w-[36px] items-center justify-center rounded-md border border-border bg-surface p-2 text-fg-muted transition-colors hover:text-fg"
              title={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}
            >
              {theme === "dark" ? (
                <Sun className="h-3.5 w-3.5" aria-hidden="true" />
              ) : (
                <Moon className="h-3.5 w-3.5" aria-hidden="true" />
              )}
            </button>
          </div>
        </div>
      </div>

      {/* Compact secondary telemetry strip for tablet & mobile (<1024px) */}
      <div
        aria-label="Live edge worker telemetry"
        className="flex flex-wrap items-center justify-center divide-x divide-border border-t border-border bg-surface-muted px-2 py-1 font-mono text-[11px] tabular-nums text-fg-muted lg:hidden"
      >
        <TelemetryItems health={health} metrics={metrics} />
      </div>
    </header>
  );
}
