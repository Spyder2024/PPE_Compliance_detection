"""Thin Monitoring Dashboard — Industrial Command Center (Zero ML / Zero OpenCV imports)."""

from __future__ import annotations

import os
from typing import Any

import httpx
import pandas as pd
import streamlit as st

try:
    import plotly.express as px
except ImportError:  # Graceful fallback if plotly is not installed in local dev venv
    px = None  # type: ignore[assignment]

BACKEND_URL = (
    os.environ.get("BACKEND_URL")
    or os.environ.get("SAFETY_API_URL")
    or "http://localhost:8000"
).rstrip("/")
EDGE_PREVIEW_URL = os.environ.get("EDGE_PREVIEW_URL", "http://localhost:8001").rstrip("/")
INTERNAL_API_KEY = os.environ.get("INTERNAL_API_KEY", "").strip()


def _auth_headers() -> dict[str, str]:
    return {"X-API-Key": INTERNAL_API_KEY} if INTERNAL_API_KEY else {}

st.set_page_config(
    page_title="Manufacturing Lab PPE Compliance Monitor",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# Restrained, high-contrast industrial Operate-mode styling
st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600;700&display=swap');

    html, body, [class*="css"] {
        font-family: 'IBM Plex Sans', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif;
        color: #0F172A;
        background-color: #F8FAFC;
    }
    .stApp {
        background-color: #F8FAFC;
    }
    .block-container {
        padding-top: 1.5rem;
        padding-bottom: 2.5rem;
        max-width: 1360px;
    }
    h1, h2, h3 {
        color: #0F172A;
        letter-spacing: -0.02em;
        font-weight: 600;
    }
    .kpi-grid {
        display: grid;
        grid-template-columns: repeat(4, minmax(0, 1fr));
        gap: 1rem;
        margin: 1rem 0 1.5rem 0;
    }
    .kpi-box {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 12px;
        padding: 1rem 1.25rem;
    }
    .kpi-label {
        font-size: 0.82rem;
        font-weight: 500;
        color: #475569;
        margin-bottom: 0.35rem;
    }
    .kpi-value {
        font-size: 1.75rem;
        font-weight: 700;
        color: #0F172A;
        font-variant-numeric: tabular-nums;
        line-height: 1.2;
    }
    .kpi-sub {
        font-size: 0.78rem;
        color: #64748B;
        margin-top: 0.25rem;
        font-variant-numeric: tabular-nums;
    }
    .surface-panel {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 12px;
        padding: 1rem 1.25rem;
        margin-bottom: 1rem;
    }
    .camera-preview-slot {
        background: #0F172A;
        color: #CBD5E1;
        border-radius: 8px;
        height: 170px;
        display: flex;
        flex-direction: column;
        align-items: center;
        justify-content: center;
        font-size: 0.85rem;
        margin: 0.75rem 0;
        border: 1px solid #1E293B;
    }
    .badge {
        display: inline-block;
        padding: 0.18rem 0.55rem;
        border-radius: 999px;
        font-size: 0.74rem;
        font-weight: 600;
        margin-right: 0.35rem;
        margin-bottom: 0.25rem;
        border: 1px solid transparent;
    }
    .badge-ok { background: #ECFDF5; color: #065F46; border-color: #A7F3D0; }
    .badge-warn { background: #FFFBEB; color: #92400E; border-color: #FDE68A; }
    .badge-crit { background: #FEF2F2; color: #991B1B; border-color: #FECACA; }
    .badge-info { background: #EFF6FF; color: #1E40AF; border-color: #BFDBFE; }
    .badge-neutral { background: #F1F5F9; color: #334155; border-color: #CBD5E1; }
    .telemetry-bar {
        background: #FFFFFF;
        border: 1px solid #E2E8F0;
        border-radius: 10px;
        padding: 0.75rem 1.1rem;
        display: flex;
        flex-wrap: wrap;
        gap: 1.5rem;
        align-items: center;
        font-size: 0.84rem;
        color: #334155;
        font-variant-numeric: tabular-nums;
        margin-top: 1rem;
    }
    .telemetry-item strong {
        color: #0F172A;
    }
    .tabular {
        font-variant-numeric: tabular-nums;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def _api_get(path: str, params: dict[str, Any] | None = None) -> Any:
    with httpx.Client(timeout=5.0) as client:
        resp = client.get(f"{BACKEND_URL}{path}", params=params)
        resp.raise_for_status()
        return resp.json()


def _api_patch(path: str, payload: dict[str, Any]) -> Any:
    with httpx.Client(timeout=5.0) as client:
        resp = client.patch(f"{BACKEND_URL}{path}", json=payload, headers=_auth_headers())
        resp.raise_for_status()
        return resp.json()


def _api_post(path: str, params: dict[str, Any] | None = None) -> Any:
    with httpx.Client(timeout=15.0) as client:
        resp = client.post(f"{BACKEND_URL}{path}", params=params, headers=_auth_headers())
        resp.raise_for_status()
        return resp.json()


def _fetch_csv_bytes(params: dict[str, Any] | None = None) -> bytes:
    with httpx.Client(timeout=10.0) as client:
        resp = client.get(f"{BACKEND_URL}/api/export/csv", params=params)
        resp.raise_for_status()
        return resp.content


def _status_badge_html(status: str) -> str:
    cls = {
        "NEW": "badge-crit",
        "ACKNOWLEDGED": "badge-info",
        "FALSE_POSITIVE": "badge-neutral",
        "RESOLVED": "badge-ok",
    }.get(status, "badge-neutral")
    return f'<span class="badge {cls}">{status}</span>'


def _severity_badge_html(severity: str) -> str:
    cls = {
        "CRITICAL": "badge-crit",
        "WARNING": "badge-warn",
        "INFO": "badge-info",
    }.get(severity, "badge-neutral")
    return f'<span class="badge {cls}">{severity}</span>'


# Header bar
hdr_left, hdr_right = st.columns([5, 1])
with hdr_left:
    st.title("Manufacturing Lab PPE Compliance Monitor")
with hdr_right:
    st.write("")
    if st.button("Refresh Data", use_container_width=True):
        st.rerun()

# Fetch core API state cleanly
try:
    health = _api_get("/health")
    metrics = _api_get("/metrics")
    stats = _api_get("/api/stats")
    cameras_resp = _api_get("/api/cameras")
    cameras: list[dict[str, Any]] = cameras_resp.get("cameras", [])
except Exception as exc:
    st.error(
        f"Safety API unreachable at {BACKEND_URL}. Verify the backend service is running "
        f"(`uvicorn app.main:app --port 8000`). Details: {exc}"
    )
    st.stop()

tab_overview, tab_triage, tab_analytics = st.tabs(
    ["Operations Overview", "Incident Triage Feed", "Compliance Analytics & Audit"]
)

# ---------------------------------------------------------------------------
# TAB 1: OPERATIONS OVERVIEW
# ---------------------------------------------------------------------------
with tab_overview:
    total_events = int(stats.get("total_events", 0))
    unack = int(stats.get("active_unacknowledged", 0))
    fp_rate = float(stats.get("false_positive_rate_pct", 0.0))
    active_cams = len(cameras)

    st.markdown(
        f"""
        <div class="kpi-grid">
            <div class="kpi-box">
                <div class="kpi-label">Total Violations</div>
                <div class="kpi-value">{total_events}</div>
                <div class="kpi-sub">Logged in SQLite WAL</div>
            </div>
            <div class="kpi-box">
                <div class="kpi-label">Unacknowledged Alerts</div>
                <div class="kpi-value">{unack}</div>
                <div class="kpi-sub">Awaiting safety officer triage</div>
            </div>
            <div class="kpi-box">
                <div class="kpi-label">False-Positive Rate</div>
                <div class="kpi-value">{fp_rate:.1f}%</div>
                <div class="kpi-sub">Marked via triage feed</div>
            </div>
            <div class="kpi-box">
                <div class="kpi-label">Configured Camera Bays</div>
                <div class="kpi-value">{active_cams}</div>
                <div class="kpi-sub">Active streams: {metrics.get("active_streams", 0)}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.subheader("Camera Stations & Required PPE Policy")
    if not cameras:
        st.info("No cameras configured in 03_deployment/configs/cameras.yaml.")
    else:
        cam_cols = st.columns(min(2, len(cameras)))
        for idx, cam in enumerate(cameras):
            with cam_cols[idx % len(cam_cols)]:
                ppe_badges = "".join(
                    f'<span class="badge badge-info">{item}</span>'
                    for item in cam.get("required_ppe", [])
                )
                cam_id = cam.get("camera_id", "unknown")
                cam_name = cam.get("name", cam_id)
                rtsp_url = cam.get("rtsp_url", "unset")
                target_fps = cam.get("target_fps", 4.0)
                cooldown = cam.get("cooldown_sec", 60)
                cam_events = stats.get("by_camera", {}).get(cam_id, 0)

                preview_src = f"{EDGE_PREVIEW_URL}/stream/{cam_id}"
                st.markdown(
                    f"""
                    <div class="surface-panel">
                        <div style="display:flex;justify-content:space-between;align-items:center;">
                            <strong style="font-size:1.02rem;color:#0F172A;">{cam_name}</strong>
                            <span class="badge badge-ok">{cam_id}</span>
                        </div>
                        <div class="camera-preview-slot" style="overflow:hidden;position:relative;">
                            <img src="{preview_src}" alt="Anonymized live preview for {cam_id}"
                                 style="width:100%;height:100%;object-fit:cover;display:block;"
                                 onerror="this.style.display='none';this.nextElementSibling.style.display='flex';" />
                            <div style="display:none;flex-direction:column;align-items:center;justify-content:center;padding:0.75rem;text-align:center;">
                                <div style="font-weight:600;color:#F8FAFC;">Edge Worker Preview Offline</div>
                                <div style="font-size:0.78rem;margin-top:4px;color:#94A3B8;">Stream: {preview_src} | RTSP: {rtsp_url}</div>
                            </div>
                        </div>
                        <div style="margin-bottom:0.45rem;">{ppe_badges}</div>
                        <div class="tabular" style="font-size:0.8rem;color:#475569;">
                            Target FPS: <strong>{target_fps}</strong> &nbsp;|&nbsp;
                            Cooldown: <strong>{cooldown}s</strong> &nbsp;|&nbsp;
                            Recorded Violations: <strong>{cam_events}</strong>
                        </div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

    # System Telemetry Bar
    api_state = "OK" if health.get("status") == "ok" else "DEGRADED"
    api_badge = "badge-ok" if api_state == "OK" else "badge-crit"
    vram_used = metrics.get("gpu_vram_used_mb")
    vram_total = metrics.get("gpu_vram_total_mb")
    vram_text = (
        f"{vram_used:.0f} / {vram_total:.0f} MB"
        if vram_used is not None and vram_total is not None
        else f"N/A ({metrics.get('telemetry_source', 'cpu-fallback')})"
    )

    st.markdown(
        f"""
        <div class="telemetry-bar">
            <span class="badge {api_badge}">API {api_state}</span>
            <span class="telemetry-item">SQLite Mode: <strong>{str(health.get("db_journal_mode", "")).upper()}</strong></span>
            <span class="telemetry-item">Worker FPS: <strong>{metrics.get("worker_fps", 0.0):.1f}</strong></span>
            <span class="telemetry-item">Inference Latency: <strong>{metrics.get("inference_latency_ms", 0.0):.1f} ms</strong></span>
            <span class="telemetry-item">Dropped Frames: <strong>{metrics.get("dropped_frames", 0)}</strong></span>
            <span class="telemetry-item">GPU VRAM: <strong>{vram_text}</strong></span>
            <span class="telemetry-item">WS Clients: <strong>{metrics.get("active_ws_connections", 0)}</strong></span>
        </div>
        """,
        unsafe_allow_html=True,
    )

# ---------------------------------------------------------------------------
# TAB 2: INCIDENT TRIAGE FEED
# ---------------------------------------------------------------------------
with tab_triage:
    st.subheader("Incident Triage Feed")

    f_col1, f_col2, f_col3, f_col4 = st.columns([2, 2, 2, 1])
    cam_options = ["ALL"] + [c.get("camera_id", "") for c in cameras if c.get("camera_id")]
    viol_options = ["ALL"] + sorted(stats.get("by_violation_type", {}).keys())
    status_options = ["ALL", "NEW", "ACKNOWLEDGED", "FALSE_POSITIVE", "RESOLVED"]

    with f_col1:
        sel_camera = st.selectbox("Camera", cam_options)
    with f_col2:
        sel_violation = st.selectbox("Violation Type", viol_options)
    with f_col3:
        sel_status = st.selectbox("Triage Status", status_options)
    with f_col4:
        sel_limit = st.number_input("Max rows", min_value=10, max_value=200, value=50, step=10)

    query_params: dict[str, Any] = {"limit": int(sel_limit)}
    if sel_camera != "ALL":
        query_params["camera_id"] = sel_camera
    if sel_violation != "ALL":
        query_params["violation_type"] = sel_violation
    if sel_status != "ALL":
        query_params["status"] = sel_status

    events: list[dict[str, Any]] = _api_get("/api/events", params=query_params)

    if not events:
        st.info("No incidents match the current filter criteria.")
    else:
        for ev in events:
            eid = ev["event_id"]
            with st.container(border=True):
                left_col, right_col = st.columns([3, 1.4])
                with left_col:
                    st.markdown(
                        f"**{ev['violation_type']}** &nbsp; "
                        f"{_severity_badge_html(ev['severity'])}"
                        f"{_status_badge_html(ev['status'])}",
                        unsafe_allow_html=True,
                    )
                    st.markdown(
                        f"<div class='tabular' style='font-size:0.86rem;color:#334155;margin:0.35rem 0;'>"
                        f"Event: <code>{eid}</code> &nbsp;|&nbsp; "
                        f"Camera: <strong>{ev['camera_id']}</strong> &nbsp;|&nbsp; "
                        f"Anonymous ID: <strong>{ev['track_id']}</strong> &nbsp;|&nbsp; "
                        f"Confidence: <strong>{ev['confidence']:.2f}</strong> &nbsp;|&nbsp; "
                        f"Duration: <strong>{ev['duration_sec']:.1f}s</strong>"
                        f"</div>"
                        f"<div class='tabular' style='font-size:0.8rem;color:#64748B;'>"
                        f"Timestamp (UTC): {ev['created_at']}"
                        f"</div>",
                        unsafe_allow_html=True,
                    )
                    btn1, btn2, _spacer = st.columns([1.2, 1.4, 2.4])
                    with btn1:
                        if st.button(
                            "Acknowledge",
                            key=f"ack_{eid}",
                            disabled=ev["status"] == "ACKNOWLEDGED",
                            use_container_width=True,
                        ):
                            _api_patch(f"/api/events/{eid}/triage", {"status": "ACKNOWLEDGED"})
                            st.rerun()
                    with btn2:
                        if st.button(
                            "Mark False Positive",
                            key=f"fp_{eid}",
                            disabled=ev["status"] == "FALSE_POSITIVE",
                            use_container_width=True,
                        ):
                            _api_patch(f"/api/events/{eid}/triage", {"status": "FALSE_POSITIVE"})
                            st.rerun()

                with right_col:
                    snap_name = ev.get("snapshot_filename", "")
                    snap_url = f"{BACKEND_URL}/api/evidence/{snap_name}"
                    try:
                        with httpx.Client(timeout=3.0) as client:
                            img_resp = client.get(snap_url)
                        if img_resp.status_code == 200:
                            st.image(
                                img_resp.content,
                                caption=f"Blurred snapshot ({snap_name})",
                                use_container_width=True,
                            )
                        else:
                            st.caption(f"Snapshot unavailable ({snap_name})")
                    except Exception:
                        st.caption(f"Snapshot unavailable ({snap_name})")

# ---------------------------------------------------------------------------
# TAB 3: COMPLIANCE ANALYTICS & AUDIT
# ---------------------------------------------------------------------------
with tab_analytics:
    st.subheader("Compliance Analytics & Shift Audit")

    chart_c1, chart_c2 = st.columns(2)
    by_viol = stats.get("by_violation_type", {})
    by_cam = stats.get("by_camera", {})
    hourly = stats.get("hourly_trend", [])

    with chart_c1:
        st.markdown("**Violations by PPE Type**")
        if by_viol:
            df_v = pd.DataFrame(
                [{"Violation Type": k, "Count": v} for k, v in by_viol.items()]
            )
            if px is not None:
                fig_v = px.bar(
                    df_v,
                    x="Violation Type",
                    y="Count",
                    color_discrete_sequence=["#1D4ED8"],
                )
                fig_v.update_layout(
                    margin=dict(l=10, r=10, t=10, b=10),
                    plot_bgcolor="#FFFFFF",
                    paper_bgcolor="#FFFFFF",
                    height=300,
                )
                st.plotly_chart(fig_v, use_container_width=True)
            else:
                st.bar_chart(df_v.set_index("Violation Type"))
        else:
            st.info("No violation data available yet.")

    with chart_c2:
        st.markdown("**Violations by Camera Bay**")
        if by_cam:
            df_c = pd.DataFrame(
                [{"Camera Bay": k, "Count": v} for k, v in by_cam.items()]
            )
            if px is not None:
                fig_c = px.bar(
                    df_c,
                    x="Camera Bay",
                    y="Count",
                    color_discrete_sequence=["#0F766E"],
                )
                fig_c.update_layout(
                    margin=dict(l=10, r=10, t=10, b=10),
                    plot_bgcolor="#FFFFFF",
                    paper_bgcolor="#FFFFFF",
                    height=300,
                )
                st.plotly_chart(fig_c, use_container_width=True)
            else:
                st.bar_chart(df_c.set_index("Camera Bay"))
        else:
            st.info("No camera distribution data available yet.")

    st.markdown("**Hourly Violation Trend (UTC)**")
    if hourly:
        df_h = pd.DataFrame(hourly)
        if px is not None:
            fig_h = px.line(
                df_h,
                x="hour",
                y="count",
                markers=True,
                color_discrete_sequence=["#0F172A"],
            )
            fig_h.update_layout(
                xaxis_title="Hour (UTC)",
                yaxis_title="Violations",
                margin=dict(l=10, r=10, t=10, b=10),
                plot_bgcolor="#FFFFFF",
                paper_bgcolor="#FFFFFF",
                height=260,
            )
            st.plotly_chart(fig_h, use_container_width=True)
        else:
            st.line_chart(df_h.set_index("hour"))
    else:
        st.info("No hourly trend data recorded yet.")

    st.divider()
    act_col1, act_col2 = st.columns([2, 1])
    with act_col1:
        if st.button("Generate Shift Audit Summary", type="primary"):
            st.session_state["shift_audit"] = _api_post("/api/audit/shift-summary")
    with act_col2:
        csv_data = _fetch_csv_bytes()
        st.download_button(
            "Export CSV Report",
            data=csv_data,
            file_name="ppe_safety_events.csv",
            mime="text/csv",
            use_container_width=True,
        )

    audit_report = st.session_state.get("shift_audit")
    if audit_report:
        with st.container(border=True):
            st.markdown(f"**Shift Audit Report — {audit_report['period']}** (Engine: `{audit_report['source']}`)")
            m1, m2, m3 = st.columns(3)
            m1.metric("Total Events", audit_report["total_events"])
            m2.metric("Top Violation", audit_report["top_violation"])
            m3.metric("Hotspot Camera", audit_report["hotspot_camera"])
            st.markdown("**Recommended Safety Actions**")
            for action in audit_report.get("recommended_actions", []):
                st.markdown(f"- {action}")
