import { useEffect, useMemo, useRef, useState } from "react";
import {
  Check,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Eye,
  Filter,
  ImageOff,
  RotateCcw,
  Search,
  Slash,
  Trash2,
  X,
} from "lucide-react";
import {
  api,
  formatStatusLabel,
  formatTimestamp,
  formatViolationLabel,
} from "../api";
import type { CameraConfig, EventSeverity, EventStatus, SafetyEvent } from "../types";

export interface TriageFilterPreset {
  camera_id?: string;
  violation_type?: string;
  status?: "ALL" | EventStatus;
}

interface TriageTabProps {
  events: SafetyEvent[];
  cameras: CameraConfig[];
  initialLoading: boolean;
  filterPreset?: TriageFilterPreset | null;
  onClearPreset?: () => void;
  onTriage: (eventId: string, status: EventStatus, auditSummary?: string) => Promise<void>;
  onBulkTriage: (eventIds: string[], status: EventStatus, auditSummary?: string) => Promise<void>;
  onDeleteSelected: (eventIds: string[]) => Promise<void>;
  onClearAll: () => Promise<void>;
  busyId: string | null;
}

const STATUS_OPTIONS: Array<"ALL" | EventStatus> = [
  "ALL",
  "NEW",
  "ACKNOWLEDGED",
  "FALSE_POSITIVE",
  "RESOLVED",
];

const FP_REASONS = ["Glare / Reflection", "Brief Occlusion", "Outside Hazard ROI", "Wrong Class"];

function statusStyle(status: EventStatus): string {
  switch (status) {
    case "NEW":
      return "border-danger/30 bg-danger/10 text-danger-fg";
    case "ACKNOWLEDGED":
      return "border-warn/30 bg-warn/10 text-warn-fg";
    case "FALSE_POSITIVE":
      return "border-border bg-surface-muted text-fg-muted";
    case "RESOLVED":
      return "border-ok/30 bg-ok/10 text-ok-fg";
  }
}

function severityStyle(severity: EventSeverity): string {
  switch (severity) {
    case "CRITICAL":
      return "text-danger-fg";
    case "WARNING":
      return "text-warn-fg";
    case "INFO":
      return "text-info-fg";
  }
}

function EvidenceThumb({
  filename,
  alt,
  className,
}: {
  filename: string;
  alt: string;
  className: string;
}) {
  const [failed, setFailed] = useState(false);
  if (failed) {
    return (
      <div
        className={`flex flex-col items-center justify-center bg-surface-muted text-fg-muted ${className}`}
      >
        <ImageOff className="h-4 w-4" aria-hidden="true" />
        <span className="mt-0.5 text-[9px]">TTL Expired</span>
      </div>
    );
  }
  return (
    <img
      src={api.evidenceUrl(filename)}
      alt={alt}
      loading="lazy"
      onError={() => setFailed(true)}
      className={className}
    />
  );
}

export function TriageTab({
  events,
  cameras,
  initialLoading,
  filterPreset,
  onClearPreset,
  onTriage,
  onBulkTriage,
  onDeleteSelected,
  onClearAll,
  busyId,
}: TriageTabProps) {
  const [cameraFilter, setCameraFilter] = useState("ALL");
  const [violationFilter, setViolationFilter] = useState("ALL");
  const [statusFilter, setStatusFilter] = useState<"ALL" | EventStatus>("ALL");
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [focusedIndex, setFocusedIndex] = useState<number>(-1);
  const [lightboxId, setLightboxId] = useState<string | null>(null);
  const [fpReason, setFpReason] = useState("");

  const closeBtnRef = useRef<HTMLButtonElement | null>(null);
  const lastTriggerRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    if (!filterPreset) return;
    if (filterPreset.camera_id) setCameraFilter(filterPreset.camera_id);
    if (filterPreset.violation_type) setViolationFilter(filterPreset.violation_type);
    if (filterPreset.status) setStatusFilter(filterPreset.status);
    onClearPreset?.();
  }, [filterPreset, onClearPreset]);

  const cameraNameMap = useMemo(() => {
    const m: Record<string, string> = {};
    for (const c of cameras) m[c.camera_id] = c.name;
    return m;
  }, [cameras]);

  const violationTypes = useMemo(
    () => Array.from(new Set(events.map((e) => e.violation_type))).sort(),
    [events]
  );

  const filtered = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    return events.filter((ev) => {
      if (cameraFilter !== "ALL" && ev.camera_id !== cameraFilter) return false;
      if (violationFilter !== "ALL" && ev.violation_type !== violationFilter) return false;
      if (statusFilter !== "ALL" && ev.status !== statusFilter) return false;
      if (
        q &&
        !ev.track_id.toLowerCase().includes(q) &&
        !ev.event_id.toLowerCase().includes(q) &&
        !ev.camera_id.toLowerCase().includes(q)
      ) {
        return false;
      }
      return true;
    });
  }, [events, cameraFilter, violationFilter, statusFilter, searchQuery]);

  const lightboxIndex = useMemo(
    () => (lightboxId ? filtered.findIndex((e) => e.event_id === lightboxId) : -1),
    [filtered, lightboxId]
  );
  const lightboxEvent = lightboxIndex >= 0 ? filtered[lightboxIndex] : null;

  const hasActiveFilters =
    cameraFilter !== "ALL" ||
    violationFilter !== "ALL" ||
    statusFilter !== "ALL" ||
    searchQuery.trim() !== "";

  function resetFilters() {
    setCameraFilter("ALL");
    setViolationFilter("ALL");
    setStatusFilter("ALL");
    setSearchQuery("");
  }

  function openLightbox(ev: SafetyEvent, trigger?: HTMLElement | null) {
    lastTriggerRef.current = trigger ?? (document.activeElement as HTMLElement | null);
    setFpReason("");
    setLightboxId(ev.event_id);
  }

  function closeLightbox() {
    setLightboxId(null);
    window.setTimeout(() => lastTriggerRef.current?.focus(), 0);
  }

  // Move focus into dialog when lightbox opens
  useEffect(() => {
    if (lightboxEvent) {
      closeBtnRef.current?.focus();
    }
  }, [lightboxEvent?.event_id]);

  // Keyboard shortcuts: Esc closes modal; J/K navigate; Enter opens lightbox; A/F/R triage
  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      const target = e.target as HTMLElement | null;
      if (
        target &&
        (target.tagName === "INPUT" ||
          target.tagName === "SELECT" ||
          target.tagName === "TEXTAREA")
      ) {
        if (e.key === "Escape" && lightboxEvent) {
          e.preventDefault();
          closeLightbox();
        }
        return;
      }

      if (lightboxEvent) {
        if (e.key === "Escape") {
          e.preventDefault();
          closeLightbox();
        } else if (e.key === "ArrowLeft" && lightboxIndex > 0) {
          e.preventDefault();
          setLightboxId(filtered[lightboxIndex - 1].event_id);
        } else if (e.key === "ArrowRight" && lightboxIndex < filtered.length - 1) {
          e.preventDefault();
          setLightboxId(filtered[lightboxIndex + 1].event_id);
        } else if (e.key.toLowerCase() === "a") {
          e.preventDefault();
          void onTriage(lightboxEvent.event_id, "ACKNOWLEDGED");
        } else if (e.key.toLowerCase() === "f") {
          e.preventDefault();
          void onTriage(lightboxEvent.event_id, "FALSE_POSITIVE", fpReason || undefined);
        } else if (e.key.toLowerCase() === "r") {
          e.preventDefault();
          void onTriage(lightboxEvent.event_id, "RESOLVED");
        }
        return;
      }

      if (filtered.length === 0) return;
      if (e.key.toLowerCase() === "j") {
        e.preventDefault();
        setFocusedIndex((i) => Math.min(filtered.length - 1, i + 1));
      } else if (e.key.toLowerCase() === "k") {
        e.preventDefault();
        setFocusedIndex((i) => Math.max(0, i - 1));
      } else if (e.key === "Enter" && focusedIndex >= 0 && filtered[focusedIndex]) {
        e.preventDefault();
        openLightbox(filtered[focusedIndex]);
      } else if (focusedIndex >= 0 && filtered[focusedIndex]) {
        const ev = filtered[focusedIndex];
        if (e.key.toLowerCase() === "a") {
          e.preventDefault();
          void onTriage(ev.event_id, "ACKNOWLEDGED");
        } else if (e.key.toLowerCase() === "f") {
          e.preventDefault();
          void onTriage(ev.event_id, "FALSE_POSITIVE");
        } else if (e.key.toLowerCase() === "r") {
          e.preventDefault();
          void onTriage(ev.event_id, "RESOLVED");
        }
      }
    }

    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [filtered, focusedIndex, lightboxEvent, lightboxIndex, fpReason, onTriage]);

  function toggleSelect(eventId: string) {
    setSelectedIds((prev) => {
      const next = new Set(prev);
      if (next.has(eventId)) next.delete(eventId);
      else next.add(eventId);
      return next;
    });
  }

  function toggleSelectAll() {
    if (selectedIds.size === filtered.length && filtered.length > 0) {
      setSelectedIds(new Set());
    } else {
      setSelectedIds(new Set(filtered.map((e) => e.event_id)));
    }
  }

  async function runBulk(status: EventStatus) {
    const ids = Array.from(selectedIds);
    if (ids.length === 0) return;
    await onBulkTriage(ids, status);
    setSelectedIds(new Set());
  }

  async function runBulkDelete() {
    const ids = Array.from(selectedIds);
    if (ids.length === 0) return;
    await onDeleteSelected(ids);
    setSelectedIds(new Set());
  }

  async function runClearAll() {
    if (events.length === 0) return;
    if (!window.confirm(`Delete all ${events.length} violation incident(s) and snapshots?`)) {
      return;
    }
    await onClearAll();
    setSelectedIds(new Set());
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-surface px-4 py-3">
        <div className="flex flex-wrap items-center gap-2">
          <span className="inline-flex items-center gap-1.5 text-xs font-medium text-fg-muted">
            <Filter className="h-3.5 w-3.5" aria-hidden="true" />
            Filters
          </span>

          <div className="relative">
            <Search
              className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-fg-muted"
              aria-hidden="true"
            />
            <input
              type="search"
              aria-label="Search by Track ID or Event ID"
              placeholder="Track ID..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="min-h-[36px] w-36 rounded-md border border-border bg-surface-muted pl-8 pr-2.5 text-xs text-fg placeholder:text-fg-muted"
            />
          </div>

          <select
            aria-label="Filter by camera"
            value={cameraFilter}
            onChange={(e) => setCameraFilter(e.target.value)}
            className="min-h-[36px] rounded-md border border-border bg-surface-muted px-2.5 py-1.5 text-xs text-fg"
          >
            <option value="ALL">All Cameras</option>
            {cameras.map((c) => (
              <option key={c.camera_id} value={c.camera_id}>
                {c.name}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter by violation type"
            value={violationFilter}
            onChange={(e) => setViolationFilter(e.target.value)}
            className="min-h-[36px] rounded-md border border-border bg-surface-muted px-2.5 py-1.5 text-xs text-fg"
          >
            <option value="ALL">All Violations</option>
            {violationTypes.map((vt) => (
              <option key={vt} value={vt}>
                {formatViolationLabel(vt)}
              </option>
            ))}
          </select>

          <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="Filter by status">
            {STATUS_OPTIONS.map((st) => (
              <button
                key={st}
                type="button"
                aria-pressed={statusFilter === st}
                onClick={() => setStatusFilter(st)}
                className={`touch-target min-h-[36px] rounded-md border px-2.5 py-1 text-xs font-medium transition-colors ${
                  statusFilter === st
                    ? "border-accent bg-accent/15 text-accent"
                    : "border-border bg-surface text-fg-muted hover:text-fg"
                }`}
              >
                {formatStatusLabel(st)}
              </button>
            ))}
          </div>

          {hasActiveFilters && (
            <button
              type="button"
              onClick={resetFilters}
              className="touch-target inline-flex min-h-[36px] items-center gap-1 rounded-md border border-border bg-surface px-2.5 py-1 text-xs font-medium text-fg-muted hover:text-fg"
            >
              <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
              Reset
            </button>
          )}
        </div>

        <div className="flex items-center gap-3 font-mono text-xs tabular-nums text-fg-muted">
          <span className="hidden xl:inline text-[11px]">
            Keys: J/K nav · Enter view · A/F/R triage
          </span>
          <span>
            {filtered.length} / {events.length}
          </span>
          {events.length > 0 && (
            <button
              type="button"
              disabled={busyId !== null}
              onClick={() => void runClearAll()}
              className="touch-target inline-flex min-h-[32px] items-center gap-1 rounded-md border border-danger/30 bg-danger/10 px-2.5 py-1 font-sans text-xs font-medium text-danger-fg hover:bg-danger/20 disabled:opacity-40"
              title="Clear all stored incidents before a demo"
            >
              <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
              Clear All
            </button>
          )}
        </div>
      </div>

      {selectedIds.size > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-accent/40 bg-accent/10 px-4 py-2.5 text-xs">
          <span className="font-medium text-fg">
            <strong className="font-mono tabular-nums">{selectedIds.size}</strong> incident
            {selectedIds.size === 1 ? "" : "s"} selected
          </span>
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={busyId !== null}
              onClick={() => void runBulk("ACKNOWLEDGED")}
              className="min-h-[34px] rounded-md border border-border bg-surface px-3 py-1 text-xs font-medium text-fg hover:bg-surface-muted disabled:opacity-40"
            >
              Acknowledge Selected
            </button>
            <button
              type="button"
              disabled={busyId !== null}
              onClick={() => void runBulk("FALSE_POSITIVE")}
              className="min-h-[34px] rounded-md border border-border bg-surface px-3 py-1 text-xs font-medium text-fg hover:bg-surface-muted disabled:opacity-40"
            >
              Mark False Positive
            </button>
            <button
              type="button"
              disabled={busyId !== null}
              onClick={() => void runBulk("RESOLVED")}
              className="min-h-[34px] rounded-md border border-ok/30 bg-ok/10 px-3 py-1 text-xs font-medium text-ok-fg hover:bg-ok/20 disabled:opacity-40"
            >
              Resolve
            </button>
            <button
              type="button"
              disabled={busyId !== null}
              onClick={() => void runBulkDelete()}
              className="inline-flex min-h-[34px] items-center gap-1 rounded-md border border-danger/30 bg-danger/10 px-3 py-1 text-xs font-medium text-danger-fg hover:bg-danger/20 disabled:opacity-40"
            >
              <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
              Delete Selected
            </button>
            <button
              type="button"
              onClick={() => setSelectedIds(new Set())}
              className="min-h-[34px] rounded-md px-2 text-xs text-fg-muted hover:text-fg"
            >
              Clear Selection
            </button>
          </div>
        </div>
      )}

      {/* Mobile stacked incident cards (<768px) */}
      <div className="space-y-3 md:hidden">
        {initialLoading ? (
          <div className="h-32 rounded-lg border border-border bg-surface p-4 motion-safe:animate-pulse" />
        ) : filtered.length === 0 ? (
          <div className="rounded-lg border border-border bg-surface px-4 py-10 text-center text-sm text-fg-muted">
            No incidents match the active filters.
          </div>
        ) : (
          filtered.map((ev) => {
            const isBusy = busyId === ev.event_id;
            return (
              <div
                key={ev.event_id}
                className="rounded-lg border border-border bg-surface p-3.5"
              >
                <div className="flex items-start gap-3">
                  <button
                    type="button"
                    onClick={(e) => openLightbox(ev, e.currentTarget)}
                    aria-label={`Inspect blurred evidence for ${ev.track_id}`}
                    className="h-16 w-24 shrink-0 overflow-hidden rounded border border-border bg-surface-muted"
                  >
                    <EvidenceThumb
                      filename={ev.snapshot_filename}
                      alt={`Blurred snapshot ${ev.event_id}`}
                      className="h-full w-full object-cover"
                    />
                  </button>
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate text-xs font-semibold text-fg">
                        {formatViolationLabel(ev.violation_type)}
                      </span>
                      <span
                        className={`shrink-0 rounded border px-1.5 py-0.5 font-mono text-[10px] font-medium ${statusStyle(
                          ev.status
                        )}`}
                      >
                        {formatStatusLabel(ev.status)}
                      </span>
                    </div>
                    <p className="mt-0.5 text-xs text-fg-muted">
                      {cameraNameMap[ev.camera_id] || ev.camera_id} ·{" "}
                      <span className="font-mono">{ev.track_id}</span>
                    </p>
                    <p className="mt-0.5 font-mono text-[11px] tabular-nums text-fg-muted">
                      {formatTimestamp(ev.created_at)} · {Math.round(ev.confidence * 100)}% ·{" "}
                      {ev.duration_sec.toFixed(1)}s
                    </p>
                  </div>
                </div>
                <div className="mt-3 flex flex-wrap gap-2">
                  <button
                    type="button"
                    disabled={isBusy || ev.status === "ACKNOWLEDGED"}
                    onClick={() => void onTriage(ev.event_id, "ACKNOWLEDGED")}
                    className="touch-target flex-1 rounded-md border border-border bg-surface-muted px-2.5 py-2 text-xs font-medium text-fg disabled:opacity-40"
                  >
                    Acknowledge
                  </button>
                  <button
                    type="button"
                    disabled={isBusy || ev.status === "FALSE_POSITIVE"}
                    onClick={() => void onTriage(ev.event_id, "FALSE_POSITIVE")}
                    className="touch-target flex-1 rounded-md border border-border bg-surface px-2.5 py-2 text-xs font-medium text-fg-muted disabled:opacity-40"
                  >
                    False Positive
                  </button>
                  <button
                    type="button"
                    disabled={isBusy || ev.status === "RESOLVED"}
                    onClick={() => void onTriage(ev.event_id, "RESOLVED")}
                    className="touch-target flex-1 rounded-md border border-ok/30 bg-ok/10 px-2.5 py-2 text-xs font-medium text-ok-fg disabled:opacity-40"
                  >
                    Resolve
                  </button>
                </div>
              </div>
            );
          })
        )}
      </div>

      {/* Desktop incident table (>=768px) */}
      <div className="hidden overflow-x-auto rounded-lg border border-border bg-surface md:block">
        <table className="w-full border-collapse text-left text-xs">
          <thead>
            <tr className="border-b border-border bg-surface-muted text-[11px] font-semibold uppercase tracking-wide text-fg-muted">
              <th scope="col" className="w-10 px-3 py-2.5">
                <input
                  type="checkbox"
                  aria-label="Select all filtered incidents"
                  checked={filtered.length > 0 && selectedIds.size === filtered.length}
                  onChange={toggleSelectAll}
                  className="h-4 w-4 rounded border-border accent-accent"
                />
              </th>
              <th scope="col" className="px-3 py-2.5">Evidence</th>
              <th scope="col" className="px-3 py-2.5">Timestamp & Bay</th>
              <th scope="col" className="px-3 py-2.5">Track ID</th>
              <th scope="col" className="px-3 py-2.5">Violation</th>
              <th scope="col" className="px-3 py-2.5">Confidence / Duration</th>
              <th scope="col" className="px-3 py-2.5">Status</th>
              <th scope="col" className="px-3 py-2.5 text-right">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {initialLoading ? (
              <tr>
                <td colSpan={8} className="px-4 py-10 text-center text-sm text-fg-muted">
                  Loading incident feed...
                </td>
              </tr>
            ) : filtered.length === 0 ? (
              <tr>
                <td colSpan={8} className="px-4 py-10 text-center text-sm text-fg-muted">
                  No incidents match the active filters.
                </td>
              </tr>
            ) : (
              filtered.map((ev, idx) => {
                const isBusy = busyId === ev.event_id;
                const isFocused = idx === focusedIndex;
                return (
                  <tr
                    key={ev.event_id}
                    onClick={() => setFocusedIndex(idx)}
                    className={`transition-colors hover:bg-surface-muted/60 ${
                      isFocused ? "bg-accent/10" : ""
                    }`}
                  >
                    <td className="px-3 py-2.5">
                      <input
                        type="checkbox"
                        aria-label={`Select incident ${ev.event_id}`}
                        checked={selectedIds.has(ev.event_id)}
                        onChange={() => toggleSelect(ev.event_id)}
                        onClick={(e) => e.stopPropagation()}
                        className="h-4 w-4 rounded border-border accent-accent"
                      />
                    </td>
                    <td className="px-3 py-2.5">
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          openLightbox(ev, e.currentTarget);
                        }}
                        aria-label={`Inspect blurred snapshot for ${ev.track_id}`}
                        className="group relative block h-12 w-20 overflow-hidden rounded border border-border bg-surface-muted"
                      >
                        <EvidenceThumb
                          filename={ev.snapshot_filename}
                          alt={`Blurred snapshot ${ev.event_id}`}
                          className="h-full w-full object-cover"
                        />
                        <span className="absolute inset-0 flex items-center justify-center bg-black/45 opacity-0 transition-opacity group-hover:opacity-100">
                          <Eye className="h-4 w-4 text-white" aria-hidden="true" />
                        </span>
                      </button>
                    </td>
                    <td className="px-3 py-2.5">
                      <div className="font-mono tabular-nums text-fg">
                        {formatTimestamp(ev.created_at)}
                      </div>
                      <div className="text-[11px] text-fg-muted">
                        {cameraNameMap[ev.camera_id] || ev.camera_id}
                      </div>
                    </td>
                    <td className="px-3 py-2.5 font-mono text-fg">{ev.track_id}</td>
                    <td className="px-3 py-2.5">
                      <div className="font-medium text-fg">
                        {formatViolationLabel(ev.violation_type)}
                      </div>
                      <span className={`font-mono text-[10px] font-semibold ${severityStyle(ev.severity)}`}>
                        {ev.severity}
                      </span>
                    </td>
                    <td className="px-3 py-2.5 font-mono tabular-nums text-fg-muted">
                      <div>{Math.round(ev.confidence * 100)}%</div>
                      <div className="text-[11px]">{ev.duration_sec.toFixed(1)}s</div>
                    </td>
                    <td className="px-3 py-2.5">
                      <span
                        className={`inline-block rounded border px-2 py-0.5 font-mono text-[11px] font-medium ${statusStyle(
                          ev.status
                        )}`}
                      >
                        {formatStatusLabel(ev.status)}
                      </span>
                    </td>
                    <td className="px-3 py-2.5 text-right">
                      <div className="inline-flex items-center justify-end gap-2">
                        <button
                          type="button"
                          disabled={isBusy || ev.status === "ACKNOWLEDGED"}
                          onClick={(e) => {
                            e.stopPropagation();
                            void onTriage(ev.event_id, "ACKNOWLEDGED");
                          }}
                          className="inline-flex min-h-[32px] items-center gap-1 rounded border border-accent/40 bg-accent/10 px-2.5 py-1 text-[11px] font-medium text-accent hover:bg-accent/15 disabled:opacity-40"
                          aria-label={`Acknowledge incident ${ev.event_id}`}
                        >
                          <Check className="h-3 w-3" aria-hidden="true" />
                          Acknowledge
                        </button>
                        <button
                          type="button"
                          disabled={isBusy || ev.status === "FALSE_POSITIVE"}
                          onClick={(e) => {
                            e.stopPropagation();
                            void onTriage(ev.event_id, "FALSE_POSITIVE");
                          }}
                          className="inline-flex min-h-[32px] items-center gap-1 rounded border border-border bg-surface px-2.5 py-1 text-[11px] font-medium text-fg-muted hover:text-fg disabled:opacity-40"
                          aria-label={`Mark incident ${ev.event_id} as false positive`}
                        >
                          <Slash className="h-3 w-3" aria-hidden="true" />
                          False Positive
                        </button>
                        <button
                          type="button"
                          disabled={isBusy || ev.status === "RESOLVED"}
                          onClick={(e) => {
                            e.stopPropagation();
                            void onTriage(ev.event_id, "RESOLVED");
                          }}
                          className="inline-flex min-h-[32px] items-center gap-1 rounded border border-ok/30 bg-ok/10 px-2.5 py-1 text-[11px] font-medium text-ok-fg hover:bg-ok/20 disabled:opacity-40"
                          aria-label={`Resolve incident ${ev.event_id}`}
                        >
                          <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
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

      {/* Accessible Evidence Lightbox Dialog with inline triage + FP reason + Prev/Next */}
      {lightboxEvent && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4"
          onClick={closeLightbox}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="lightbox-title"
            className="w-full max-w-3xl overflow-hidden rounded-lg border border-border bg-surface"
            onClick={(e) => e.stopPropagation()}
          >
            <div className="flex items-center justify-between gap-3 border-b border-border px-4 py-3">
              <div className="min-w-0">
                <h3 id="lightbox-title" className="truncate text-sm font-semibold text-fg">
                  {formatViolationLabel(lightboxEvent.violation_type)} ·{" "}
                  {cameraNameMap[lightboxEvent.camera_id] || lightboxEvent.camera_id}
                </h3>
                <p className="font-mono text-xs text-fg-muted">
                  {lightboxEvent.event_id} · {lightboxEvent.track_id} ·{" "}
                  {formatTimestamp(lightboxEvent.created_at)} · Pre-write face blur applied
                </p>
              </div>

              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  disabled={lightboxIndex <= 0}
                  onClick={() => setLightboxId(filtered[lightboxIndex - 1].event_id)}
                  aria-label="Previous incident"
                  className="touch-target inline-flex min-h-[36px] min-w-[36px] items-center justify-center rounded-md border border-border bg-surface text-fg-muted hover:text-fg disabled:opacity-35"
                >
                  <ChevronLeft className="h-4 w-4" aria-hidden="true" />
                </button>
                <button
                  type="button"
                  disabled={lightboxIndex >= filtered.length - 1}
                  onClick={() => setLightboxId(filtered[lightboxIndex + 1].event_id)}
                  aria-label="Next incident"
                  className="touch-target inline-flex min-h-[36px] min-w-[36px] items-center justify-center rounded-md border border-border bg-surface text-fg-muted hover:text-fg disabled:opacity-35"
                >
                  <ChevronRight className="h-4 w-4" aria-hidden="true" />
                </button>
                <button
                  ref={closeBtnRef}
                  type="button"
                  onClick={closeLightbox}
                  className="touch-target inline-flex min-h-[36px] min-w-[36px] items-center justify-center rounded-md border border-border bg-surface text-fg-muted hover:text-fg"
                  aria-label="Close evidence preview (Escape)"
                >
                  <X className="h-4 w-4" aria-hidden="true" />
                </button>
              </div>
            </div>

            <div className="bg-surface-muted p-3">
              <EvidenceThumb
                filename={lightboxEvent.snapshot_filename}
                alt={`Blurred evidence ${lightboxEvent.event_id}`}
                className="max-h-[55vh] w-full rounded object-contain"
              />
            </div>

            <div className="space-y-3 border-t border-border bg-surface px-4 py-3">
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="text-[11px] font-medium text-fg-muted">Optional FP Reason:</span>
                {FP_REASONS.map((reason) => (
                  <button
                    key={reason}
                    type="button"
                    aria-pressed={fpReason === reason}
                    onClick={() => setFpReason((r) => (r === reason ? "" : reason))}
                    className={`min-h-[28px] rounded border px-2 py-0.5 text-[11px] transition-colors ${
                      fpReason === reason
                        ? "border-accent bg-accent/15 text-accent"
                        : "border-border bg-surface-muted text-fg-muted hover:text-fg"
                    }`}
                  >
                    {reason}
                  </button>
                ))}
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2">
                <span
                  className={`rounded border px-2 py-1 font-mono text-xs font-medium ${statusStyle(
                    lightboxEvent.status
                  )}`}
                >
                  Current: {formatStatusLabel(lightboxEvent.status)}
                </span>

                <div className="flex flex-wrap items-center gap-2">
                  <button
                    type="button"
                    disabled={busyId === lightboxEvent.event_id}
                    onClick={() => void onTriage(lightboxEvent.event_id, "ACKNOWLEDGED")}
                    className="touch-target inline-flex min-h-[36px] items-center gap-1.5 rounded-md border border-accent/40 bg-accent/10 px-3 py-1.5 text-xs font-medium text-accent hover:bg-accent/15 disabled:opacity-40"
                  >
                    <Check className="h-3.5 w-3.5" aria-hidden="true" />
                    Acknowledge (A)
                  </button>
                  <button
                    type="button"
                    disabled={busyId === lightboxEvent.event_id}
                    onClick={() =>
                      void onTriage(
                        lightboxEvent.event_id,
                        "FALSE_POSITIVE",
                        fpReason || undefined
                      )
                    }
                    className="touch-target inline-flex min-h-[36px] items-center gap-1.5 rounded-md border border-border bg-surface-muted px-3 py-1.5 text-xs font-medium text-fg hover:bg-surface disabled:opacity-40"
                  >
                    <Slash className="h-3.5 w-3.5" aria-hidden="true" />
                    False Positive (F)
                  </button>
                  <button
                    type="button"
                    disabled={busyId === lightboxEvent.event_id}
                    onClick={() => void onTriage(lightboxEvent.event_id, "RESOLVED")}
                    className="touch-target inline-flex min-h-[36px] items-center gap-1.5 rounded-md border border-ok/30 bg-ok/10 px-3 py-1.5 text-xs font-medium text-ok-fg hover:bg-ok/20 disabled:opacity-40"
                  >
                    <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                    Resolve (R)
                  </button>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
