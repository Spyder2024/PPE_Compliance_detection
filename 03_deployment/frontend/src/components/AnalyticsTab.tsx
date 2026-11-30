import { useState } from "react";
import { Download, FileText, Loader2 } from "lucide-react";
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
import { api, formatViolationLabel } from "../api";
import type { ShiftAuditReport, StatsResponse } from "../types";

interface AnalyticsTabProps {
  stats: StatsResponse | null;
}

export function AnalyticsTab({ stats }: AnalyticsTabProps) {
  const [audit, setAudit] = useState<ShiftAuditReport | null>(null);
  const [loadingAudit, setLoadingAudit] = useState(false);
  const [auditError, setAuditError] = useState<string | null>(null);

  const byPpeData = Object.entries(stats?.by_violation_type ?? {}).map(([k, v]) => ({
    name: formatViolationLabel(k),
    count: v,
  }));

  const byCamData = Object.entries(stats?.by_camera ?? {}).map(([k, v]) => ({
    camera: k,
    count: v,
  }));

  const hourlyData = (stats?.hourly_trend ?? []).map((item) => ({
    hour: item.hour.slice(11, 16),
    count: item.count,
  }));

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

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[var(--border)] bg-[var(--surface)] px-4 py-3">
        <div>
          <h2 className="text-sm font-semibold text-[var(--fg)]">Compliance Analytics & Shift Audit</h2>
          <p className="text-xs text-[var(--fg-muted)]">
            Aggregated directly from SQLite WAL telemetry — zero biometric identifiers retained.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            type="button"
            disabled={loadingAudit}
            onClick={() => void handleGenerateAudit()}
            className="inline-flex items-center gap-1.5 rounded-md bg-[var(--accent)] px-3 py-1.5 text-xs font-medium text-white transition-opacity hover:opacity-90 disabled:opacity-50"
          >
            {loadingAudit ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <FileText className="h-3.5 w-3.5" />}
            Generate Shift Audit Summary
          </button>
          <a
            href={api.exportCsvUrl()}
            download="ppe_safety_events.csv"
            className="inline-flex items-center gap-1.5 rounded-md border border-[var(--border)] bg-[var(--surface)] px-3 py-1.5 text-xs font-medium text-[var(--fg)] hover:bg-[var(--surface-muted)]"
          >
            <Download className="h-3.5 w-3.5" />
            Export CSV
          </a>
        </div>
      </div>

      {auditError && (
        <div className="rounded-lg border border-red-500/30 bg-red-500/10 px-4 py-3 text-xs text-red-600 dark:text-red-400">
          {auditError}
        </div>
      )}

      {audit && (
        <section className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[var(--border)] pb-3">
            <h3 className="text-sm font-semibold text-[var(--fg)]">Shift Audit Report ({audit.period})</h3>
            <span className="rounded border border-[var(--border)] bg-[var(--surface-muted)] px-2 py-0.5 font-mono text-[11px] text-[var(--fg-muted)]">
              source: {audit.source}
            </span>
          </div>
          <div className="mt-3 grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div className="rounded border border-[var(--border)] bg-[var(--surface-muted)] p-3">
              <p className="text-[11px] text-[var(--fg-muted)]">Top Violation</p>
              <p className="mt-1 text-sm font-semibold text-[var(--fg)]">
                {formatViolationLabel(audit.top_violation)}
              </p>
            </div>
            <div className="rounded border border-[var(--border)] bg-[var(--surface-muted)] p-3">
              <p className="text-[11px] text-[var(--fg-muted)]">Hotspot Camera Bay</p>
              <p className="mt-1 font-mono text-sm font-semibold text-[var(--fg)]">{audit.hotspot_camera}</p>
            </div>
            <div className="rounded border border-[var(--border)] bg-[var(--surface-muted)] p-3">
              <p className="text-[11px] text-[var(--fg-muted)]">Severity Breakdown</p>
              <p className="mt-1 font-mono text-xs text-[var(--fg)]">
                {Object.entries(audit.severity_breakdown)
                  .map(([k, v]) => `${k}: ${v}`)
                  .join(" · ") || "None"}
              </p>
            </div>
          </div>
          {audit.recommended_actions.length > 0 && (
            <div className="mt-3">
              <p className="text-xs font-medium text-[var(--fg-muted)]">Recommended Safety Actions</p>
              <ul className="mt-1.5 list-disc space-y-1 pl-5 text-xs text-[var(--fg)]">
                {audit.recommended_actions.map((act, i) => (
                  <li key={i}>{act}</li>
                ))}
              </ul>
            </div>
          )}
        </section>
      )}

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4">
          <h3 className="mb-3 text-sm font-semibold text-[var(--fg)]">Violations by PPE Category</h3>
          <div className="h-64">
            {byPpeData.length === 0 ? (
              <div className="flex h-full items-center justify-center text-xs text-[var(--fg-muted)]">
                No violation data recorded yet.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={byPpeData} layout="vertical" margin={{ left: 20, right: 16, top: 4, bottom: 4 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                  <XAxis type="number" allowDecimals={false} tick={{ fill: "var(--fg-muted)", fontSize: 11 }} />
                  <YAxis type="category" dataKey="name" width={130} tick={{ fill: "var(--fg)", fontSize: 11 }} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "var(--surface)",
                      borderColor: "var(--border)",
                      color: "var(--fg)",
                      fontSize: 12,
                    }}
                  />
                  <Bar dataKey="count" fill="var(--accent)" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>

        <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4">
          <h3 className="mb-3 text-sm font-semibold text-[var(--fg)]">Violations by Camera Bay</h3>
          <div className="h-64">
            {byCamData.length === 0 ? (
              <div className="flex h-full items-center justify-center text-xs text-[var(--fg-muted)]">
                No camera breakdown available yet.
              </div>
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={byCamData} margin={{ left: 0, right: 16, top: 4, bottom: 4 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                  <XAxis dataKey="camera" tick={{ fill: "var(--fg)", fontSize: 11 }} />
                  <YAxis allowDecimals={false} tick={{ fill: "var(--fg-muted)", fontSize: 11 }} />
                  <Tooltip
                    contentStyle={{
                      backgroundColor: "var(--surface)",
                      borderColor: "var(--border)",
                      color: "var(--fg)",
                      fontSize: 12,
                    }}
                  />
                  <Bar dataKey="count" fill="var(--warn)" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>
      </div>

      <div className="rounded-lg border border-[var(--border)] bg-[var(--surface)] p-4">
        <h3 className="mb-3 text-sm font-semibold text-[var(--fg)]">Hourly Violation Trend (UTC)</h3>
        <div className="h-60">
          {hourlyData.length === 0 ? (
            <div className="flex h-full items-center justify-center text-xs text-[var(--fg-muted)]">
              No hourly trend data recorded yet.
            </div>
          ) : (
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={hourlyData} margin={{ left: 0, right: 16, top: 8, bottom: 4 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                <XAxis dataKey="hour" tick={{ fill: "var(--fg-muted)", fontSize: 11 }} />
                <YAxis allowDecimals={false} tick={{ fill: "var(--fg-muted)", fontSize: 11 }} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: "var(--surface)",
                    borderColor: "var(--border)",
                    color: "var(--fg)",
                    fontSize: 12,
                  }}
                />
                <Area
                  type="monotone"
                  dataKey="count"
                  stroke="var(--accent)"
                  fill="var(--accent)"
                  fillOpacity={0.18}
                  strokeWidth={2}
                />
              </AreaChart>
            </ResponsiveContainer>
          )}
        </div>
      </div>
    </div>
  );
}
