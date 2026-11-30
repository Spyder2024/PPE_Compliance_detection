import { useMemo, useState } from "react";
import { Check, Copy, Download, FileText, Loader2 } from "lucide-react";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api, formatLocalHour, formatViolationLabel } from "../api";
import type { ShiftAuditReport, StatsResponse } from "../types";
import type { TriageFilterPreset } from "./TriageTab";

interface AnalyticsTabProps {
  stats: StatsResponse | null;
  onDrillDown?: (preset: TriageFilterPreset) => void;
}

const TOOLTIP_STYLE = {
  contentStyle: {
    backgroundColor: "var(--surface)",
    borderColor: "var(--border)",
    color: "var(--fg)",
    fontSize: 12,
  },
  itemStyle: { color: "var(--fg)" },
  labelStyle: { color: "var(--fg-muted)" },
};

export function AnalyticsTab({ stats, onDrillDown }: AnalyticsTabProps) {
  const [audit, setAudit] = useState<ShiftAuditReport | null>(null);
  const [loadingAudit, setLoadingAudit] = useState(false);
  const [auditError, setAuditError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  const byPpeData = useMemo(
    () =>
      Object.entries(stats?.by_violation_type ?? {}).map(([raw, count]) => ({
        raw,
        name: formatViolationLabel(raw),
        count,
      })),
    [stats]
  );

  const byCamData = useMemo(
    () =>
      Object.entries(stats?.by_camera ?? {}).map(([camera, count]) => ({
        camera,
        count,
      })),
    [stats]
  );

  const hourlyData = useMemo(
    () =>
      (stats?.hourly_trend ?? []).map((item) => ({
        hour: formatLocalHour(item.hour),
        count: item.count,
      })),
    [stats]
  );

  async function handleGenerateAudit() {
    setLoadingAudit(true);
    setAuditError(null);
    try {
      const report = await api.generateShiftAudit("Last 8 Hours");
      setAudit(report);
    } catch (err) {
      setAuditError(err instanceof Error ? err.message : "Failed to generate shift audit");
    } finally {
      setLoadingAudit(false);
    }
  }

  async function handleCopyAudit() {
    if (!audit) return;
    const text = [
      `Shift Audit (${audit.period}) [${audit.source}]`,
      `Total Events: ${audit.total_events}`,
      `Top Violation: ${formatViolationLabel(audit.top_violation)}`,
      `Hotspot Bay: ${audit.hotspot_camera}`,
      `Recommended Actions:`,
      ...audit.recommended_actions.map((a) => `- ${a}`),
    ].join("\n");
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      // Clipboard unavailable in insecure context
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border bg-surface px-4 py-3">
        <div>
          <h2 className="text-sm font-semibold text-fg">Compliance Analytics & Shift Audit</h2>
          <p className="text-xs text-fg-muted">
            Aggregated directly from SQLite WAL telemetry (Last 8 Hours audit window) — zero biometric identifiers retained.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            disabled={loadingAudit}
            onClick={() => void handleGenerateAudit()}
            className="touch-target inline-flex min-h-[36px] items-center gap-1.5 rounded-md bg-accent px-3.5 py-1.5 text-xs font-semibold text-accent-fg transition-opacity hover:opacity-90 disabled:opacity-50"
          >
            {loadingAudit ? (
              <Loader2 className="h-3.5 w-3.5 motion-safe:animate-spin" aria-hidden="true" />
            ) : (
              <FileText className="h-3.5 w-3.5" aria-hidden="true" />
            )}
            Generate Shift Audit Summary
          </button>
          <a
            href={api.exportCsvUrl()}
            download="ppe_safety_events.csv"
            className="touch-target inline-flex min-h-[36px] items-center gap-1.5 rounded-md border border-border bg-surface px-3 py-1.5 text-xs font-medium text-fg hover:bg-surface-muted"
          >
            <Download className="h-3.5 w-3.5" aria-hidden="true" />
            Export CSV
          </a>
        </div>
      </div>

      {auditError && (
        <div
          role="alert"
          className="rounded-lg border border-danger/30 bg-danger/10 px-4 py-3 text-xs text-danger-fg"
        >
          {auditError}
        </div>
      )}

      {audit && (
        <section className="rounded-lg border border-border bg-surface p-4">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-3">
            <h3 className="text-sm font-semibold text-fg">Shift Audit Report ({audit.period})</h3>
            <div className="flex items-center gap-2">
              <span className="rounded border border-border bg-surface-muted px-2 py-0.5 font-mono text-[11px] text-fg-muted">
                source: {audit.source}
              </span>
              <button
                type="button"
                onClick={() => void handleCopyAudit()}
                className="inline-flex min-h-[30px] items-center gap-1 rounded border border-border bg-surface-muted px-2.5 py-1 text-[11px] font-medium text-fg hover:bg-surface"
              >
                {copied ? (
                  <Check className="h-3 w-3 text-ok-fg" aria-hidden="true" />
                ) : (
                  <Copy className="h-3 w-3" aria-hidden="true" />
                )}
                {copied ? "Copied" : "Copy Brief"}
              </button>
            </div>
          </div>
          <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div className="rounded border border-border bg-surface-muted p-3">
              <p className="text-[11px] text-fg-muted">Top Violation</p>
              <p className="mt-1 text-sm font-semibold text-fg">
                {formatViolationLabel(audit.top_violation)}
              </p>
            </div>
            <div className="rounded border border-border bg-surface-muted p-3">
              <p className="text-[11px] text-fg-muted">Hotspot Camera Bay</p>
              <p className="mt-1 font-mono text-sm font-semibold text-fg">{audit.hotspot_camera}</p>
            </div>
            <div className="rounded border border-border bg-surface-muted p-3">
              <p className="text-[11px] text-fg-muted">Severity Breakdown</p>
              <p className="mt-1 font-mono text-xs text-fg">
                {Object.entries(audit.severity_breakdown)
                  .map(([k, v]) => `${k}: ${v}`)
                  .join(" · ") || "None"}
              </p>
            </div>
          </div>
          {audit.recommended_actions.length > 0 && (
            <div className="mt-3">
              <p className="text-xs font-medium text-fg-muted">Recommended Safety Actions</p>
              <ul className="mt-1.5 list-disc space-y-1 pl-5 text-xs text-fg">
                {audit.recommended_actions.map((act, i) => (
                  <li key={i}>{act}</li>
                ))}
              </ul>
            </div>
          )}
        </section>
      )}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="rounded-lg border border-border bg-surface p-4">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-fg">Violations by PPE Category</h3>
            <span className="text-[11px] text-fg-muted">Click bar to filter triage</span>
          </div>
          <div className="h-64">
            {byPpeData.length === 0 ? (
              <div className="flex h-full items-center justify-center text-xs text-fg-muted">
                No violation data recorded yet.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={byPpeData}
                  layout="vertical"
                  margin={{ left: 20, right: 16, top: 4, bottom: 4 }}
                >
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                  <XAxis type="number" allowDecimals={false} tick={{ fill: "var(--fg-muted)", fontSize: 11 }} />
                  <YAxis type="category" dataKey="name" width={130} tick={{ fill: "var(--fg)", fontSize: 11 }} />
                  <Tooltip {...TOOLTIP_STYLE} />
                  <Bar
                    dataKey="count"
                    fill="var(--accent)"
                    radius={[0, 4, 4, 0]}
                    isAnimationActive={false}
                    className="cursor-pointer"
                    onClick={(data) => {
                      const raw = (data as { raw?: string })?.raw;
                      if (raw && onDrillDown) onDrillDown({ violation_type: raw });
                    }}
                  />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>

        <div className="rounded-lg border border-border bg-surface p-4">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-fg">Violations by Camera Bay</h3>
            <span className="text-[11px] text-fg-muted">Click bar to filter triage</span>
          </div>
          <div className="h-64">
            {byCamData.length === 0 ? (
              <div className="flex h-full items-center justify-center text-xs text-fg-muted">
                No camera breakdown available yet.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={byCamData} margin={{ left: 0, right: 16, top: 4, bottom: 4 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                  <XAxis dataKey="camera" tick={{ fill: "var(--fg)", fontSize: 11 }} />
                  <YAxis allowDecimals={false} tick={{ fill: "var(--fg-muted)", fontSize: 11 }} />
                  <Tooltip {...TOOLTIP_STYLE} />
                  <Bar
                    dataKey="count"
                    fill="var(--warn)"
                    radius={[4, 4, 0, 0]}
                    isAnimationActive={false}
                    className="cursor-pointer"
                    onClick={(data) => {
                      const cam = (data as { camera?: string })?.camera;
                      if (cam && onDrillDown) onDrillDown({ camera_id: cam });
                    }}
                  />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>
      </div>

      <div className="rounded-lg border border-border bg-surface p-4">
        <h3 className="mb-3 text-sm font-semibold text-fg">Hourly Violation Trend (Local Time)</h3>
        <div className="h-60">
          {hourlyData.length === 0 ? (
            <div className="flex h-full items-center justify-center text-xs text-fg-muted">
              No hourly trend data recorded yet.
            </div>
          ) : (
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={hourlyData} margin={{ left: 0, right: 16, top: 8, bottom: 4 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                <XAxis dataKey="hour" tick={{ fill: "var(--fg-muted)", fontSize: 11 }} />
                <YAxis allowDecimals={false} tick={{ fill: "var(--fg-muted)", fontSize: 11 }} />
                <Tooltip {...TOOLTIP_STYLE} />
                <Area
                  type="monotone"
                  dataKey="count"
                  stroke="var(--accent)"
                  fill="var(--accent)"
                  fillOpacity={0.18}
                  strokeWidth={2}
                  isAnimationActive={false}
                />
              </AreaChart>
            </ResponsiveContainer>
          )}
        </div>
      </div>
    </div>
  );
}

export default AnalyticsTab;
