import { useMemo, useState } from "react";
import { Check, CheckCircle2, Eye, Filter, Slash, X } from "lucide-react";
import { api, formatTimestamp, formatViolationLabel } from "../api";
import type { CameraConfig, EventStatus, SafetyEvent } from "../types";

interface TriageTabProps {
  events: SafetyEvent[];
  cameras: CameraConfig[];
  onTriage: (eventId: string, status: EventStatus) => Promise<void>;
  busyId: string | null;
}

const STATUS_OPTIONS: Array<"ALL" | EventStatus> = [
  "ALL",
  "NEW",
  "ACKNOWLEDGED",
  "FALSE_POSITIVE",
  "RESOLVED",
];

function statusStyle(status: EventStatus): string {
  switch (status) {
    case "NEW":
      return "border-red-500/30 bg-red-500/10 text-red-700 dark:text-red-400";
    case "ACKNOWLEDGED":
      return "border-amber-500/30 bg-amber-500/10 text-amber-700 dark:text-amber-400";
    case "FALSE_POSITIVE":
      return "border-[var(--border)] bg-[var(--surface-muted)] text-[var(--fg-muted)]";
    case "RESOLVED":
      return "border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-400";
  }
}

export function TriageTab({ events, cameras, onTriage, busyId }: TriageTabProps) {
  const [cameraFilter, setCameraFilter] = useState("ALL");
  const [violationFilter, setViolationFilter] = useState("ALL");
  const [statusFilter, setStatusFilter] = useState<"ALL" | EventStatus>("ALL");
  const [lightboxEvent, setLightboxEvent] = useState<SafetyEvent | null>(null);

  const violationTypes = useMemo(() => {
    return Array.from(new Set(events.map((e) => e.violation_type))).sort();
  }, [events]);

  const filtered = useMemo(() => {
    return events.filter((ev) => {
      if (cameraFilter !== "ALL" && ev.camera_id !== cameraFilter) return false;
      if (violationFilter !== "ALL" && ev.violation_type !== violationFilter) return false;
      if (statusFilter !== "ALL" && ev.status !== statusFilter) return false;
      return true;
    });
  }, [events, cameraFilter, violationFilter, statusFilter]);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[var(--border)] bg-[var(--surface)] px-4 py-3">
        <div className="flex flex-wrap items-center gap-2.5">
          <span className="inline-flex items-center gap-1.5 text-xs font-medium text-[var(--fg-muted)]">
            <Filter className="h-3.5 w-3.5" />
            Filters
          </span>

          <select
            aria-label="Filter by camera"
            value={cameraFilter}
            onChange={(e) => setCameraFilter(e.target.value)}
            className="rounded-md border border-[var(--border)] bg-[var(--surface-muted)] px-2.5 py-1.5 text-xs text-[var(--fg)]"
          >
            <option value="ALL">All Cameras</option>
            {cameras.map((c) => (
              <option key={c.camera_id} value={c.camera_id}>
                {c.camera_id}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by violation type"
            value={violationFilter}
            onChange={(e) => setViolationFilter(e.target.value)}
            className="rounded-md border border-[var(--border)] bg-[var(--surface-muted)] px-2.5 py-1.5 text-xs text-[var(--fg)]"
          >
            <option value="ALL">All Violations</option>
            {violationTypes.map((vt) => (
              <option key={vt} value={vt}>
                {formatViolationLabel(vt)}
              </option>
            ))}
          </select>

          <div className="flex flex-wrap items-center gap-1">
            {STATUS_OPTIONS.map((st) => (
              <button
                key={st}
                type="button"
                onClick={() => setStatusFilter(st)}
                className={`rounded-md border px-2 py-1 font-mono text-[11px] font-medium transition-colors ${
                  statusFilter === st
                    ? "border-[var(--accent)] bg-[var(--accent)]/15 text-[var(--accent)]"
                    : "border-[var(--border)] bg-[var(--surface)] text-[var(--fg-muted)] hover:text-[var(--fg)]"
                }`}
              >
                {st}
              </button>
            ))}
          </div>
        </div>

        <span className="font-mono text-xs tabular-nums text-[var(--fg-muted)]">
          Showing {filtered.length} of {events.length}
        </span>
      </div>

      <div className="overflow-x-auto rounded-lg border border-[var(--border)] bg-[var(--surface)]">
        <table className="w-full border-collapse text-left text-xs">
          <thead>
            <tr className="border-b border-[var(--border)] bg-[var(--surface-muted)] text-[11px] font-semibold uppercase tracking-wide text-[var(--fg-muted)]">
              <th className="px-3.5 py-2.5">Evidence</th>
              <th className="px-3.5 py-2.5">Time / Camera</th>
              <th className="px-3.5 py-2.5">Track ID</th>
              <th className="px-3.5 py-2.5">Violation</th>
              <th className="px-3.5 py-2.5">Conf / Dur</th>
              <th className="px-3.5 py-2.5">Status</th>
              <th className="px-3.5 py-2.5 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-[var(--border)]">
            {filtered.length === 0 ? (
              <tr>
                <td colSpan={7} className="px-4 py-10 text-center text-sm text-[var(--fg-muted)]">
                  No incidents match the active filters.
                </td>
              </tr>
            ) : (
              filtered.map((ev) => {
                const isBusy = busyId === ev.event_id;
                return (
                  <tr key={ev.event_id} className="hover:bg-[var(--surface-muted)]/60">
                    <td className="px-3.5 py-2.5">
                      <button
                        type="button"
                        onClick={() => setLightboxEvent(ev)}
                        className="group relative block h-12 w-20 overflow-hidden rounded border border-[var(--border)] bg-[var(--surface-muted)]"
                        title="Open blurred evidence snapshot"
                      >
                        <img
                          src={api.evidenceUrl(ev.snapshot_filename)}
                          alt={`Blurred snapshot ${ev.event_id}`}
                          className="h-full w-full object-cover"
                          loading="lazy"
                        />
                        <span className="absolute inset-0 flex items-center justify-center bg-black/40 opacity-0 transition-opacity group-hover:opacity-100">
                          <Eye className="h-4 w-4 text-white" />
                        </span>
                      </button>
                    </td>
                    <td className="px-3.5 py-2.5">
                      <div className="font-mono tabular-nums text-[var(--fg)]">{formatTimestamp(ev.created_at)}</div>
                      <div className="font-mono text-[11px] text-[var(--fg-muted)]">{ev.camera_id}</div>
                    </td>
                    <td className="px-3.5 py-2.5 font-mono text-[var(--fg)]">{ev.track_id}</td>
                    <td className="px-3.5 py-2.5">
                      <div className="font-medium text-[var(--fg)]">{formatViolationLabel(ev.violation_type)}</div>
                      <span
                        className={`font-mono text-[10px] font-semibold ${
                          ev.severity === "CRITICAL"
                            ? "text-red-600 dark:text-red-400"
                            : "text-amber-600 dark:text-amber-400"
                        }`}
                      >
                        {ev.severity}
                      </span>
                    </td>
                    <td className="px-3.5 py-2.5 font-mono tabular-nums text-[var(--fg-muted)]">
                      <div>{Math.round(ev.confidence * 100)}%</div>
                      <div className="text-[11px]">{ev.duration_sec.toFixed(1)}s</div>
                    </td>
                    <td className="px-3.5 py-2.5">
                      <span className={`inline-block rounded border px-2 py-0.5 font-mono text-[11px] font-medium ${statusStyle(ev.status)}`}>
                        {ev.status}
                      </span>
                    </td>
                    <td className="px-3.5 py-2.5 text-right">
                      <div className="inline-flex items-center justify-end gap-1.5">
                        <button
                          type="button"
                          disabled={isBusy || ev.status === "ACKNOWLEDGED"}
                          onClick={() => void onTriage(ev.event_id, "ACKNOWLEDGED")}
                          className="inline-flex items-center gap-1 rounded border border-[var(--border)] bg-[var(--surface)] px-2 py-1 text-[11px] font-medium text-[var(--fg)] hover:bg-[var(--surface-muted)] disabled:opacity-40"
                          title="Acknowledge incident"
                        >
                          <Check className="h-3 w-3" />
                          Ack
                        </button>
                        <button
                          type="button"
                          disabled={isBusy || ev.status === "FALSE_POSITIVE"}
                          onClick={() => void onTriage(ev.event_id, "FALSE_POSITIVE")}
                          className="inline-flex items-center gap-1 rounded border border-[var(--border)] bg-[var(--surface)] px-2 py-1 text-[11px] font-medium text-[var(--fg-muted)] hover:text-[var(--fg)] disabled:opacity-40"
                          title="Mark false positive"
                        >
                          <Slash className="h-3 w-3" />
                          FP
                        </button>
                        <button
                          type="button"
                          disabled={isBusy || ev.status === "RESOLVED"}
                          onClick={() => void onTriage(ev.event_id, "RESOLVED")}
                          className="inline-flex items-center gap-1 rounded border border-emerald-500/30 bg-emerald-500/10 px-2 py-1 text-[11px] font-medium text-emerald-700 hover:bg-emerald-500/20 disabled:opacity-40 dark:text-emerald-400"
                          title="Resolve incident"
                        >
                          <CheckCircle2 className="h-3 w-3" />
                          Resolve
                        </button>
                      </div>
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>

      {lightboxEvent && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4"
          onClick={() => setLightboxEvent(null)}
        >
          <div
            className="w-full max-w-2xl overflow-hidden rounded-lg border border-[var(--border)] bg-[var(--surface)]"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between border-b border-[var(--border)] px-4 py-3">
              <div>
                <h3 className="text-sm font-semibold text-[var(--fg)]">
                  {formatViolationLabel(lightboxEvent.violation_type)} · {lightboxEvent.camera_id}
                </h3>
                <p className="font-mono text-xs text-[var(--fg-muted)]">
                  {lightboxEvent.event_id} · {lightboxEvent.track_id} · Pre-write face blur applied
                </p>
              </div>
              <button
                type="button"
                onClick={() => setLightboxEvent(null)}
                className="rounded-md border border-[var(--border)] p-1.5 text-[var(--fg-muted)] hover:text-[var(--fg)]"
                aria-label="Close evidence preview"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="bg-[var(--surface-muted)] p-3">
              <img
                src={api.evidenceUrl(lightboxEvent.snapshot_filename)}
                alt={`Blurred evidence ${lightboxEvent.event_id}`}
                className="max-h-[70vh] w-full rounded object-contain"
              />
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
