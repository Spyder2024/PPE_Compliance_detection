import { useState } from "react";
import { AlertTriangle, ArrowUpRight, Check, ImageOff, X } from "lucide-react";
import { api, formatTimestamp, formatViolationLabel } from "../api";
import type { SafetyEvent } from "../types";

interface AlertBannerProps {
  event: SafetyEvent;
  cameraName?: string;
  onAcknowledge: (eventId: string) => void;
  onViewInTriage: (event: SafetyEvent) => void;
  onDismiss: (eventId: string) => void;
  busy?: boolean;
}

export function AlertBanner({
  event,
  cameraName,
  onAcknowledge,
  onViewInTriage,
  onDismiss,
  busy,
}: AlertBannerProps) {
  const [imgFailed, setImgFailed] = useState(false);

  return (
    <aside
      role="alert"
      aria-live="assertive"
      className="fixed bottom-4 right-4 z-40 w-[calc(100vw-2rem)] max-w-md rounded-lg border border-danger/40 bg-surface shadow-lg"
    >
      <div className="flex items-start gap-3 p-3.5">
        {!imgFailed ? (
          <img
            src={api.evidenceUrl(event.snapshot_filename)}
            alt={`Blurred evidence for ${event.track_id}`}
            onError={() => setImgFailed(true)}
            className="h-14 w-20 shrink-0 rounded border border-danger/30 bg-surface-muted object-cover"
          />
        ) : (
          <div className="flex h-14 w-20 shrink-0 flex-col items-center justify-center rounded border border-border bg-surface-muted text-fg-muted">
            <ImageOff className="h-4 w-4" aria-hidden="true" />
            <span className="mt-0.5 text-[9px]">TTL Expired</span>
          </div>
        )}

        <div className="min-w-0 flex-1">
          <div className="flex items-center justify-between gap-2">
            <div className="flex flex-wrap items-center gap-1.5 text-xs">
              <span className="inline-flex items-center gap-1 font-semibold text-danger-fg">
                <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
                {event.severity}
              </span>
              <span className="rounded border border-danger/30 bg-danger/10 px-1.5 py-0.5 font-medium text-danger-fg">
                {formatViolationLabel(event.violation_type)}
              </span>
            </div>
            <button
              type="button"
              onClick={() => onDismiss(event.event_id)}
              className="touch-target inline-flex min-h-[32px] min-w-[32px] items-center justify-center rounded-md border border-border bg-surface text-fg-muted hover:text-fg"
              aria-label="Dismiss alert notification"
            >
              <X className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          </div>

          <p className="mt-1 truncate text-xs font-medium text-fg">
            {cameraName || event.camera_id}{" "}
            <span className="font-mono text-fg-muted">· {event.track_id}</span>
          </p>
          <p className="mt-0.5 font-mono text-[11px] tabular-nums text-fg-muted">
            {formatTimestamp(event.created_at)} · {event.duration_sec.toFixed(1)}s hysteresis ·{" "}
            {Math.round(event.confidence * 100)}% conf
          </p>

          <div className="mt-2.5 flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={busy}
              onClick={() => onAcknowledge(event.event_id)}
              className="touch-target inline-flex min-h-[34px] items-center gap-1.5 rounded-md bg-danger px-3 py-1.5 text-xs font-medium text-white transition-opacity hover:opacity-90 disabled:opacity-50"
            >
              <Check className="h-3.5 w-3.5" aria-hidden="true" />
              Acknowledge
            </button>
            <button
              type="button"
              onClick={() => onViewInTriage(event)}
              className="touch-target inline-flex min-h-[34px] items-center gap-1 rounded-md border border-border bg-surface-muted px-2.5 py-1.5 text-xs font-medium text-fg hover:bg-surface"
            >
              View in Triage
              <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          </div>
        </div>
      </div>
    </aside>
  );
}
