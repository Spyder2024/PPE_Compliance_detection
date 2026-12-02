import { lazy, Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { BarChart3, ClipboardList, LayoutGrid, RefreshCw } from "lucide-react";
import { api, formatStatusLabel, formatViolationLabel, playAlertChime } from "./api";
import { AlertBanner } from "./components/AlertBanner";
import { CommandBar } from "./components/CommandBar";
import { OverviewTab } from "./components/OverviewTab";
import { TriageTab, type TriageFilterPreset } from "./components/TriageTab";
import type {
  CameraConfig,
  EventStatus,
  HealthResponse,
  MetricsResponse,
  SafetyEvent,
  StatsResponse,
} from "./types";

const AnalyticsTab = lazy(() => import("./components/AnalyticsTab"));

type TabId = "overview" | "triage" | "analytics";
const TAB_ORDER: TabId[] = ["overview", "triage", "analytics"];

export function App() {
  const [activeTab, setActiveTab] = useState<TabId>("overview");
  const [theme, setTheme] = useState<"dark" | "light">(() =>
    localStorage.getItem("ppe_theme") === "light" ? "light" : "dark"
  );
  const [audioEnabled, setAudioEnabled] = useState<boolean>(
    () => localStorage.getItem("ppe_audio") !== "false"
  );
  const [desktopNotifyEnabled, setDesktopNotifyEnabled] = useState<boolean>(false);

  const [initialLoading, setInitialLoading] = useState(true);
  const [wsConnected, setWsConnected] = useState(false);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [metrics, setMetrics] = useState<MetricsResponse | null>(null);
  const [stats, setStats] = useState<StatsResponse | null>(null);
  const [cameras, setCameras] = useState<CameraConfig[]>([]);
  const [events, setEvents] = useState<SafetyEvent[]>([]);
  const [bannerEvent, setBannerEvent] = useState<SafetyEvent | null>(null);
  const [triagePreset, setTriagePreset] = useState<TriageFilterPreset | null>(null);
  const [busyEventId, setBusyEventId] = useState<string | null>(null);
  const [apiError, setApiError] = useState<string | null>(null);
  const [toastMessage, setToastMessage] = useState<string | null>(null);

  const dismissedIdsRef = useRef<Set<string>>(new Set());
  const audioRef = useRef(audioEnabled);
  const desktopRef = useRef(desktopNotifyEnabled);
  const wsConnectedRef = useRef(wsConnected);
  const statsDebounceRef = useRef<number | null>(null);
  const toastTimerRef = useRef<number | null>(null);

  audioRef.current = audioEnabled;
  desktopRef.current = desktopNotifyEnabled;
  wsConnectedRef.current = wsConnected;

  const showToast = useCallback((msg: string) => {
    setToastMessage(msg);
    if (toastTimerRef.current !== null) window.clearTimeout(toastTimerRef.current);
    toastTimerRef.current = window.setTimeout(() => setToastMessage(null), 3500);
  }, []);

  useEffect(() => {
    const root = document.documentElement;
    if (theme === "dark") {
      root.classList.add("dark");
    } else {
      root.classList.remove("dark");
    }
    localStorage.setItem("ppe_theme", theme);
  }, [theme]);

  useEffect(() => {
    localStorage.setItem("ppe_audio", String(audioEnabled));
  }, [audioEnabled]);

  const fetchCameras = useCallback(async () => {
    const c = await api.getCameras();
    setCameras(c.cameras);
  }, []);

  const fetchTelemetryOnly = useCallback(async () => {
    try {
      const [h, m] = await Promise.all([api.getHealth(), api.getMetrics()]);
      setHealth(h);
      setMetrics(m);
      setApiError(null);
    } catch (err) {
      setApiError(err instanceof Error ? err.message : "Safety API unreachable");
    }
  }, []);

  const fetchFullSnapshot = useCallback(
    async (includeCameras = false) => {
      try {
        const [h, m, s, ev] = await Promise.all([
          api.getHealth(),
          api.getMetrics(),
          api.getStats(),
          api.getEvents({ limit: 150 }),
        ]);
        if (includeCameras) {
          await fetchCameras();
        }
        setHealth(h);
        setMetrics(m);
        setStats(s);
        setEvents(ev);
        setApiError(null);
        // Only promote a NEW event that has NOT been dismissed by the operator
        setBannerEvent((prev) => {
          if (
            prev &&
            !dismissedIdsRef.current.has(prev.event_id) &&
            ev.some((e) => e.event_id === prev.event_id && e.status === "NEW")
          ) {
            return prev;
          }
          return ev.find((e) => e.status === "NEW" && !dismissedIdsRef.current.has(e.event_id)) ?? null;
        });
      } catch (err) {
        setApiError(err instanceof Error ? err.message : "Safety API unreachable");
      } finally {
        setInitialLoading(false);
      }
    },
    [fetchCameras]
  );

  // Initial load (once with /api/cameras), then smart polling:
  // - Every 5s: lightweight /health + /metrics when WS is live, full poll only when WS is down
  // - Every 30s: background reconciliation of events + stats
  useEffect(() => {
    void fetchFullSnapshot(true);
    let tick = 0;
    const id = window.setInterval(() => {
      tick += 1;
      if (!wsConnectedRef.current || tick % 6 === 0) {
        void fetchFullSnapshot(false);
      } else {
        void fetchTelemetryOnly();
      }
    }, 5000);
    return () => window.clearInterval(id);
  }, [fetchFullSnapshot, fetchTelemetryOnly]);

  // Real-time WebSocket /ws/events with exponential-backoff reconnect & debounced stats refresh
  useEffect(() => {
    let closed = false;
    let ws: WebSocket | null = null;
    let backoffMs = 1000;
    let reconnectTimer: number | null = null;

    function connect() {
      if (closed) return;
      try {
        ws = new WebSocket(api.eventsWebSocketUrl());
      } catch {
        scheduleReconnect();
        return;
      }

      ws.onopen = () => {
        setWsConnected(true);
        backoffMs = 1000;
      };

      ws.onmessage = (msg) => {
        try {
          const incoming = JSON.parse(msg.data) as SafetyEvent;
          if (!incoming.event_id) return;
          setEvents((prev) =>
            [incoming, ...prev.filter((e) => e.event_id !== incoming.event_id)].slice(0, 150)
          );
          if (incoming.status === "NEW" && !dismissedIdsRef.current.has(incoming.event_id)) {
            setBannerEvent(incoming);
            if (audioRef.current) {
              playAlertChime();
            }
            if (
              desktopRef.current &&
              "Notification" in window &&
              Notification.permission === "granted"
            ) {
              new Notification(`PPE Alert · ${incoming.camera_id}`, {
                body: `${formatViolationLabel(incoming.violation_type)} (${incoming.track_id})`,
              });
            }
          }
          if (statsDebounceRef.current !== null) window.clearTimeout(statsDebounceRef.current);
          statsDebounceRef.current = window.setTimeout(() => {
            void api.getStats().then(setStats).catch(() => {});
          }, 400);
        } catch {
          // Ignore non-JSON heartbeat frames
        }
      };

      ws.onclose = () => {
        setWsConnected(false);
        scheduleReconnect();
      };

      ws.onerror = () => {
        ws?.close();
      };
    }

    function scheduleReconnect() {
      if (closed) return;
      reconnectTimer = window.setTimeout(() => {
        backoffMs = Math.min(15000, backoffMs * 2);
        connect();
      }, backoffMs);
    }

    connect();
    return () => {
      closed = true;
      if (reconnectTimer !== null) window.clearTimeout(reconnectTimer);
      if (statsDebounceRef.current !== null) window.clearTimeout(statsDebounceRef.current);
      ws?.close();
    };
  }, []);

  // Global tab hotkeys (1, 2, 3) when not typing in an input
  useEffect(() => {
    function onKeyDown(e: KeyboardEvent) {
      const t = e.target as HTMLElement | null;
      if (t && (t.tagName === "INPUT" || t.tagName === "SELECT" || t.tagName === "TEXTAREA")) return;
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      if (e.key === "1") setActiveTab("overview");
      else if (e.key === "2") setActiveTab("triage");
      else if (e.key === "3") setActiveTab("analytics");
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, []);

  const cameraNameMap = useMemo(() => {
    const m: Record<string, string> = {};
    for (const c of cameras) m[c.camera_id] = c.name;
    return m;
  }, [cameras]);

  const unackByCamera = useMemo(() => {
    const counts: Record<string, number> = {};
    for (const ev of events) {
      if (ev.status === "NEW") {
        counts[ev.camera_id] = (counts[ev.camera_id] ?? 0) + 1;
      }
    }
    return counts;
  }, [events]);

  async function handleTriage(eventId: string, status: EventStatus, auditSummary?: string) {
    setBusyEventId(eventId);
    try {
      const updated = await api.triageEvent(eventId, status, auditSummary);
      setEvents((prev) => prev.map((e) => (e.event_id === eventId ? updated : e)));
      dismissedIdsRef.current.add(eventId);
      if (bannerEvent?.event_id === eventId) {
        setBannerEvent(null);
      }
      const nextStats = await api.getStats();
      setStats(nextStats);
      showToast(`Incident marked ${formatStatusLabel(status)}`);
    } catch (err) {
      setApiError(err instanceof Error ? err.message : "Failed to update incident status");
    } finally {
      setBusyEventId(null);
    }
  }

  async function handleBulkTriage(eventIds: string[], status: EventStatus, auditSummary?: string) {
    setBusyEventId("bulk");
    try {
      await api.bulkTriageEvents(eventIds, status, auditSummary);
      const idSet = new Set(eventIds);
      for (const id of eventIds) dismissedIdsRef.current.add(id);
      setEvents((prev) =>
        prev.map((e) =>
          idSet.has(e.event_id)
            ? { ...e, status, audit_summary: auditSummary ?? e.audit_summary }
            : e
        )
      );
      if (bannerEvent && idSet.has(bannerEvent.event_id)) {
        setBannerEvent(null);
      }
      await fetchFullSnapshot(false);
      showToast(`Updated ${eventIds.length} incident(s) to ${formatStatusLabel(status)}`);
    } catch (err) {
      setApiError(err instanceof Error ? err.message : "Bulk triage failed");
    } finally {
      setBusyEventId(null);
    }
  }

  async function handleDeleteSelected(eventIds: string[]) {
    setBusyEventId("bulk-delete");
    try {
      const res = await api.deleteEvents({ event_ids: eventIds });
      const idSet = new Set(eventIds);
      if (bannerEvent && idSet.has(bannerEvent.event_id)) {
        setBannerEvent(null);
      }
      await fetchFullSnapshot(false);
      showToast(`Deleted ${res.deleted_count} incident(s)`);
    } catch (err) {
      setApiError(err instanceof Error ? err.message : "Failed to delete selected incidents");
    } finally {
      setBusyEventId(null);
    }
  }

  async function handleClearAll() {
    setBusyEventId("clear-all");
    try {
      const res = await api.deleteEvents({ clear_all: true });
      setBannerEvent(null);
      await fetchFullSnapshot(false);
      showToast(`Cleared ${res.deleted_count} incident(s)`);
    } catch (err) {
      setApiError(err instanceof Error ? err.message : "Failed to clear incidents");
    } finally {
      setBusyEventId(null);
    }
  }

  function handleDismissBanner(eventId: string) {
    dismissedIdsRef.current.add(eventId);
    setBannerEvent(null);
  }

  function jumpToTriage(preset?: TriageFilterPreset) {
    if (preset) setTriagePreset(preset);
    setActiveTab("triage");
  }

  async function handleToggleDesktopNotify() {
    if (!("Notification" in window)) {
      showToast("Desktop notifications are not supported by this browser.");
      return;
    }
    if (desktopNotifyEnabled) {
      setDesktopNotifyEnabled(false);
      return;
    }
    if (Notification.permission === "granted") {
      setDesktopNotifyEnabled(true);
      return;
    }
    const perm = await Notification.requestPermission();
    if (perm === "granted") {
      setDesktopNotifyEnabled(true);
    } else {
      showToast("Browser blocked notification permission.");
    }
  }

  function handleTabKeyDown(e: React.KeyboardEvent<HTMLButtonElement>, idx: number) {
    if (e.key === "ArrowRight") {
      e.preventDefault();
      setActiveTab(TAB_ORDER[(idx + 1) % TAB_ORDER.length]);
    } else if (e.key === "ArrowLeft") {
      e.preventDefault();
      setActiveTab(TAB_ORDER[(idx - 1 + TAB_ORDER.length) % TAB_ORDER.length]);
    } else if (e.key === "Home") {
      e.preventDefault();
      setActiveTab(TAB_ORDER[0]);
    } else if (e.key === "End") {
      e.preventDefault();
      setActiveTab(TAB_ORDER[TAB_ORDER.length - 1]);
    }
  }

  const tabs: Array<{ id: TabId; label: string; icon: typeof LayoutGrid; badge?: number }> = [
    { id: "overview", label: "Operations Overview", icon: LayoutGrid },
    {
      id: "triage",
      label: "Incident Triage Feed",
      icon: ClipboardList,
      badge: stats?.active_unacknowledged || undefined,
    },
    { id: "analytics", label: "Compliance Analytics & Audit", icon: BarChart3 },
  ];

  return (
    <div className="min-h-screen bg-bg text-fg">
      <CommandBar
        wsConnected={wsConnected}
        health={health}
        metrics={metrics}
        audioEnabled={audioEnabled}
        onToggleAudio={() => setAudioEnabled((v) => !v)}
        desktopNotifyEnabled={desktopNotifyEnabled}
        onToggleDesktopNotify={() => void handleToggleDesktopNotify()}
        theme={theme}
        onToggleTheme={() => setTheme((t) => (t === "dark" ? "light" : "dark"))}
      />

      <nav aria-label="Primary sections" className="border-b border-border bg-surface">
        <div
          role="tablist"
          aria-label="Dashboard views"
          className="mx-auto flex max-w-[1440px] gap-1 overflow-x-auto px-4 sm:px-6"
        >
          {tabs.map((tab, idx) => {
            const Icon = tab.icon;
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                id={`tab-${tab.id}`}
                role="tab"
                type="button"
                aria-selected={active}
                aria-controls={`panel-${tab.id}`}
                tabIndex={active ? 0 : -1}
                onKeyDown={(e) => handleTabKeyDown(e, idx)}
                onClick={() => setActiveTab(tab.id)}
                className={`touch-target inline-flex min-h-[42px] shrink-0 items-center gap-2 border-b-2 px-3.5 py-2.5 text-xs font-medium transition-colors ${
                  active
                    ? "border-accent text-fg"
                    : "border-transparent text-fg-muted hover:text-fg"
                }`}
              >
                <Icon className="h-3.5 w-3.5" aria-hidden="true" />
                {tab.label}
                {tab.badge != null && tab.badge > 0 && (
                  <span className="rounded-full bg-danger px-1.5 py-0.5 font-mono text-[10px] font-semibold text-white">
                    {tab.badge}
                  </span>
                )}
              </button>
            );
          })}
        </div>
      </nav>

      <main className="mx-auto max-w-[1440px] px-4 py-5 sm:px-6">
        {apiError && (
          <div
            role="status"
            aria-live="polite"
            className="mb-4 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-warn/30 bg-warn/10 px-4 py-2.5 text-xs text-warn-fg"
          >
            <span>API connection warning: {apiError}. Retrying automatically.</span>
            <button
              type="button"
              onClick={() => void fetchFullSnapshot(true)}
              className="inline-flex min-h-[30px] items-center gap-1 rounded border border-warn/40 bg-surface px-2.5 py-1 text-xs font-medium text-fg hover:bg-surface-muted"
            >
              <RefreshCw className="h-3 w-3" aria-hidden="true" />
              Retry Now
            </button>
          </div>
        )}

        <div
          id={`panel-${activeTab}`}
          role="tabpanel"
          aria-labelledby={`tab-${activeTab}`}
        >
          {activeTab === "overview" && (
            <OverviewTab
              stats={stats}
              cameras={cameras}
              metrics={metrics}
              initialLoading={initialLoading}
              unackByCamera={unackByCamera}
              onJumpToTriage={jumpToTriage}
            />
          )}
          {activeTab === "triage" && (
            <TriageTab
              events={events}
              cameras={cameras}
              initialLoading={initialLoading}
              filterPreset={triagePreset}
              onClearPreset={() => setTriagePreset(null)}
              onTriage={handleTriage}
              onBulkTriage={handleBulkTriage}
              onDeleteSelected={handleDeleteSelected}
              onClearAll={handleClearAll}
              busyId={busyEventId}
            />
          )}
          {activeTab === "analytics" && (
            <Suspense
              fallback={
                <div className="rounded-lg border border-border bg-surface p-8 text-center text-xs text-fg-muted">
                  Loading analytics charts...
                </div>
              }
            >
              <AnalyticsTab stats={stats} onDrillDown={jumpToTriage} />
            </Suspense>
          )}
        </div>
      </main>

      {bannerEvent && (
        <AlertBanner
          event={bannerEvent}
          cameraName={cameraNameMap[bannerEvent.camera_id]}
          onAcknowledge={(id) => void handleTriage(id, "ACKNOWLEDGED")}
          onViewInTriage={(ev) => {
            handleDismissBanner(ev.event_id);
            jumpToTriage({ camera_id: ev.camera_id, status: "NEW" });
          }}
          onDismiss={handleDismissBanner}
          busy={busyEventId === bannerEvent.event_id}
        />
      )}

      {/* Accessible live-region toast for triage & action confirmations */}
      <div
        role="status"
        aria-live="polite"
        className="pointer-events-none fixed bottom-4 left-4 z-40"
      >
        {toastMessage && (
          <div className="rounded-md border border-border bg-surface px-3.5 py-2 text-xs font-medium text-fg shadow-md">
            {toastMessage}
          </div>
        )}
      </div>
    </div>
  );
}

export default App;
