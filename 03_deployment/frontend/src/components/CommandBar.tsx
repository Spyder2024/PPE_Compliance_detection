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
  const walOk = health?.db_journal_mode?.toLowerCase() === "wal";

  return (
    <header className="sticky top-0 z-30 border-b border-[var(--border)] bg-[var(--surface)]">
      <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-3 px-4 py-2.5 sm:px-6">
        <div className="flex items-center gap-3">
          <div className="flex h-8 w-8 items-center justify-center rounded-md border border-[var(--border)] bg-[var(--surface-muted)] text-[var(--accent)]">
            <ShieldCheck className="h-4 w-4" />
          </div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-sm font-semibold tracking-tight text-[var(--fg)] sm:text-base">
              Manufacturing Lab PPE Console
            </h1>
            <span
              className={`inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 font-mono text-[11px] font-medium ${
                wsConnected
                  ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-600 dark:text-emerald-400"
                  : "border-amber-500/30 bg-amber-500/10 text-amber-700 dark:text-amber-400"
              }`}
              title={wsConnected ? "WebSocket /ws/events connected" : "Attempting WebSocket reconnect"}
            >
              <span
                className={`h-1.5 w-1.5 rounded-full ${
                  wsConnected ? "bg-emerald-500" : "bg-amber-500 animate-pulse"
                }`}
              />
              {wsConnected ? "LIVE" : "RECONNECTING"}
            </span>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 sm:gap-3">
          <div className="hidden items-center divide-x divide-[var(--border)] rounded-md border border-[var(--border)] bg-[var(--surface-muted)] px-1 py-1 font-mono text-xs tabular-nums text-[var(--fg-muted)] lg:flex">
            <span className="px-2.5">
              FPS <strong className="font-semibold text-[var(--fg)]">{metrics ? metrics.worker_fps.toFixed(1) : "--"}</strong>
            </span>
            <span className="px-2.5">
              INFER <strong className="font-semibold text-[var(--fg)]">{metrics ? `${metrics.inference_latency_ms.toFixed(1)}ms` : "--"}</strong>
            </span>
            <span className="px-2.5">
              VRAM{" "}
              <strong className="font-semibold text-[var(--fg)]">
                {metrics?.gpu_vram_used_mb != null ? `${metrics.gpu_vram_used_mb.toFixed(0)}MB` : "CPU"}
              </strong>
            </span>
            <span className="px-2.5">
              DB{" "}
              <strong className={walOk ? "font-semibold text-emerald-600 dark:text-emerald-400" : "font-semibold text-amber-600 dark:text-amber-400"}>
                {walOk ? "SQLite WAL" : health?.db_journal_mode?.toUpperCase() || "OFFLINE"}
              </strong>
            </span>
          </div>

          <div className="flex items-center gap-1.5">
            <button
              type="button"
              onClick={onToggleAudio}
              className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1.5 text-xs font-medium transition-colors ${
                audioEnabled
                  ? "border-[var(--accent)]/40 bg-[var(--accent)]/10 text-[var(--accent)]"
                  : "border-[var(--border)] bg-[var(--surface)] text-[var(--fg-muted)] hover:text-[var(--fg)]"
              }`}
              title="Toggle offline Web Audio alert chime"
            >
              {audioEnabled ? <Volume2 className="h-3.5 w-3.5" /> : <VolumeX className="h-3.5 w-3.5" />}
              <span className="hidden sm:inline">Alarm</span>
            </button>

            <button
              type="button"
              onClick={onToggleDesktopNotify}
              className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1.5 text-xs font-medium transition-colors ${
                desktopNotifyEnabled
                  ? "border-[var(--accent)]/40 bg-[var(--accent)]/10 text-[var(--accent)]"
                  : "border-[var(--border)] bg-[var(--surface)] text-[var(--fg-muted)] hover:text-[var(--fg)]"
              }`}
              title="Toggle desktop notification popups"
            >
              {desktopNotifyEnabled ? <Bell className="h-3.5 w-3.5" /> : <BellOff className="h-3.5 w-3.5" />}
              <span className="hidden sm:inline">Popups</span>
            </button>

            <button
              type="button"
              onClick={onToggleTheme}
              className="inline-flex items-center justify-center rounded-md border border-[var(--border)] bg-[var(--surface)] p-1.5 text-[var(--fg-muted)] transition-colors hover:text-[var(--fg)]"
              title={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}
              aria-label="Toggle color theme"
            >
              {theme === "dark" ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
            </button>
          </div>
        </div>
      </div>
    </header>
  );
}
