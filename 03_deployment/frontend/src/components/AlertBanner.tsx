import { AlertTriangle, Check, X } from "lucide-react";
import { api, formatTimestamp, formatViolationLabel } from "../api";
import type { SafetyEvent } from "../types";

interface AlertBannerProps {
  event: SafetyEvent;
  onAcknowledge: (eventId: string) => void;
  onDismiss: () => void;
  busy?: boolean;
}

export function AlertBanner({ event, onAcknowledge, onDismiss, busy }: AlertBannerProps) {
  return (
    <div
      role="alert"
      className="border-b border-red-500/30 bg-red-500/10 text-[var(--fg)]"
    >
      <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-3 px-4 py-2.5 sm:px-6">
        <div className="flex items-center gap-3">
          <img
            src={api.evidenceUrl(event.snapshot_filename)}
            alt={`Blurred evidence for ${event.track_id}`}
            className="h-11 w-16 rounded border border-red-500/30 bg-[var(--surface-muted)] object-cover"
          />
          <div className="flex flex-col gap-0.5">
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="inline-flex items-center gap-1 font-semibold text-red-600 dark:text-red-400">
                <AlertTriangle className="h-3.5 w-3.5" />
                {event.severity}
              </span>
              <span className="rounded border border-red-500/30 bg-red-500/15 px-1.5 py-0.5 font-medium text-red-700 dark:text-red-300">
                {formatViolationLabel(event.violation_type)}
              </span>
              <span className="font-mono text-[var(--fg)]">{event.camera_id}</span>
              <span className="font-mono text-[var(--fg-muted)]">{event.track_id}</span>
              <span className="font-mono tabular-nums text-[var(--fg-muted)]">
                {formatTimestamp(event.created_at)}
              </span>
            </div>
            <p className="text-xs text-[var(--fg-muted)]">
              Confirmed after {event.duration_sec.toFixed(1)}s hysteresis ({Math.round(event.confidence * 100)}% conf) · Face anonymized before storage
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={busy}
            onClick={() => onAcknowledge(event.event_id)}
            className="inline-flex items-center gap-1.5 rounded-md bg-red-600 px-3 py-1.5 text-xs font-medium text-white transition-colors hover:bg-red-700 disabled:opacity-50"
          >
            <Check className="h-3.5 w-3.5" />
            Acknowledge
          </button>
          <button
            type="button"
            onClick={onDismiss}
            className="rounded-md border border-[var(--border)] bg-[var(--surface)] p-1.5 text-[var(--fg-muted)] hover:text-[var(--fg)]"
            aria-label="Dismiss alert banner"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>
    </div>
  );
}
