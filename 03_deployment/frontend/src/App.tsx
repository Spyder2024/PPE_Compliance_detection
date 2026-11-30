import { useCallback, useEffect, useRef, useState } from "react";
import { BarChart3, ClipboardList, LayoutGrid } from "lucide-react";
import { api, formatViolationLabel, playAlertChime } from "./api";
import { AlertBanner } from "./components/AlertBanner";
import { AnalyticsTab } from "./components/AnalyticsTab";
import { CommandBar } from "./components/CommandBar";
import { OverviewTab } from "./components/OverviewTab";
import { TriageTab } from "./components/TriageTab";
import type {
  CameraConfig,
  EventStatus,
  HealthResponse,
  MetricsResponse,
  SafetyEvent,
  StatsResponse,
} from "./types";

type TabId = "overview" | "triage" | "analytics";

export function App() {
  const [activeTab, setActiveTab] = useState<TabId>("overview");
  const [theme, setTheme] = useState<"dark" | "light">(() =>
    localStorage.getItem("ppe_theme") === "light" ? "light" : "dark"
  );
  const [audioEnabled, setAudioEnabled] = useState<boolean>(
    () => localStorage.getItem("ppe_audio") !== "false"
  );
  const [desktopNotifyEnabled, setDesktopNotifyEnabled] = useState<boolean>(false);

  const [wsConnected, setWsConnected] = useState(false);
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [metrics, setMetrics] = useState<MetricsResponse | null>(null);
  const [stats, setStats] = useState<StatsResponse | null>(null);
  const [cameras, setCameras] = useState<CameraConfig[]>([]);
  const [events, setEvents] = useState<SafetyEvent[]>([]);
  const [bannerEvent, setBannerEvent] = useState<SafetyEvent | null>(null);
  const [busyEventId, setBusyEventId] = useState<string | null>(null);
  const [apiError, setApiError] = useState<string | null>(null);

  const audioRef = useRef(audioEnabled);
  const desktopRef = useRef(desktopNotifyEnabled);
  audioRef.current = audioEnabled;
  desktopRef.current = desktopNotifyEnabled;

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

  const refreshData = useCallback(async () => {
    try {
      const [h, m, s, c, ev] = await Promise.all([
        api.getHealth(),
        api.getMetrics(),
        api.getStats(),
        api.getCameras(),
        api.getEvents({ limit: 150 }),
      ]);
      setHealth(h);
      setMetrics(m);
      setStats(s);
      setCameras(c.cameras);
      setEvents(ev);
      setApiError(null);
      setBannerEvent((prev) => {
        if (prev && ev.some((e) => e.event_id === prev.event_id && e.status === "NEW")) {
          return prev;
        }
        return ev.find((e) => e.status === "NEW") ?? null;
      });
    } catch (err) {
      setApiError(err instanceof Error ? err.message : "Safety API unreachable");
    }
  }, []);

  // Initial load + 5s telemetry/data polling
  useEffect(() => {
    void refreshData();
    const id = window.setInterval(() => void refreshData(), 5000);
    return () => window.clearInterval(id);
  }, [refreshData]);

  // Real-time WebSocket /ws/events with exponential-backoff auto-reconnect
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
          setEvents((prev) => [incoming, ...prev.filter((e) => e.event_id !== incoming.event_id)].slice(0, 150));
          if (incoming.status === "NEW") {
            setBannerEvent(incoming);
            if (audioRef.current) {
              playAlertChime();
            }
            if (desktopRef.current && "Notification" in window && Notification.permission === "granted") {
              new Notification(`PPE Alert · ${incoming.camera_id}`, {
                body: `${formatViolationLabel(incoming.violation_type)} (${incoming.track_id})`,
              });
            }
          }
          void api.getStats().then(setStats).catch(() => {});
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
      ws?.close();
    };
  }, []);

  async function handleTriage(eventId: string, status: EventStatus) {
    setBusyEventId(eventId);
    try {
      const updated = await api.triageEvent(eventId, status);
      setEvents((prev) => prev.map((e) => (e.event_id === eventId ? updated : e)));
      if (bannerEvent?.event_id === eventId) {
        setBannerEvent(null);
      }
      const nextStats = await api.getStats();
      setStats(nextStats);
    } catch (err) {
      setApiError(err instanceof Error ? err.message : "Failed to update incident status");
    } finally {
      setBusyEventId(null);
    }
  }

  async function handleToggleDesktopNotify() {
    if (!("Notification" in window)) return;
    if (desktopNotifyEnabled) {
      setDesktopNotifyEnabled(false);
      return;
    }
    if (Notification.permission === "granted") {
      setDesktopNotifyEnabled(true);
      return;
    }
    const perm = await Notification.requestPermission();
    setDesktopNotifyEnabled(perm === "granted");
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
    <div className="min-h-screen bg-[var(--bg)] text-[var(--fg)]">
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

      {bannerEvent && (
        <AlertBanner
          event={bannerEvent}
          onAcknowledge={(id) => void handleTriage(id, "ACKNOWLEDGED")}
          onDismiss={() => setBannerEvent(null)}
          busy={busyEventId === bannerEvent.event_id}
        />
      )}

      <nav
        aria-label="Primary sections"
        className="border-b border-[var(--border)] bg-[var(--surface)]"
      >
        <div className="mx-auto flex max-w-[1440px] gap-1 overflow-x-auto px-4 sm:px-6">
          {tabs.map((tab) => {
            const Icon = tab.icon;
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => setActiveTab(tab.id)}
                className={`inline-flex shrink-0 items-center gap-2 border-b-2 px-3.5 py-2.5 text-xs font-medium transition-colors ${
                  active
                    ? "border-[var(--accent)] text-[var(--fg)]"
                    : "border-transparent text-[var(--fg-muted)] hover:text-[var(--fg)]"
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                {tab.label}
                {tab.badge != null && tab.badge > 0 && (
                  <span className="rounded-full bg-red-600 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-white">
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
          <div className="mb-4 rounded-lg border border-amber-500/30 bg-amber-500/10 px-4 py-2.5 text-xs text-amber-700 dark:text-amber-300">
            API connection warning: {apiError}. Retrying automatically every 5s.
          </div>
        )}

        {activeTab === "overview" && (
          <OverviewTab stats={stats} cameras={cameras} metrics={metrics} />
        )}
        {activeTab === "triage" && (
          <TriageTab
            events={events}
            cameras={cameras}
            onTriage={handleTriage}
            busyId={busyEventId}
          />
        )}
        {activeTab === "analytics" && <AnalyticsTab stats={stats} />}
      </main>
    </div>
  );
}

export default App;
