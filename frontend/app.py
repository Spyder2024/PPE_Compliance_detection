import os
import sqlite3
from datetime import datetime
from pathlib import Path
import pandas as pd
import requests
import streamlit as st

# ---------------------------------------------------------------------------
# Streamlit App Configuration & Styling
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="PPE Compliance Command Center",
    page_icon="🦺",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Custom CSS for modern industrial safety dashboard aesthetics
st.markdown(
    """
    <style>
    .main-title {
        font-size: 2.2rem;
        font-weight: 700;
        color: #f1f5f9;
        margin-bottom: 0.2rem;
    }
    .subtitle {
        color: #94a3b8;
        font-size: 1rem;
        margin-bottom: 1.5rem;
    }
    .metric-card {
        background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%);
        border: 1px solid #334155;
        border-radius: 10px;
        padding: 1.2rem;
        box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.3);
    }
    .audit-card {
        background-color: #1e293b;
        border-left: 4px solid #ef4444;
        border-radius: 6px;
        padding: 1rem 1.2rem;
        margin-bottom: 0.9rem;
        box-shadow: 0 2px 4px rgba(0,0,0,0.2);
    }
    .audit-header {
        display: flex;
        justify-content: space-between;
        align-items: center;
        margin-bottom: 0.4rem;
    }
    .badge-violation {
        background-color: #ef4444;
        color: white;
        padding: 0.2rem 0.6rem;
        border-radius: 4px;
        font-size: 0.8rem;
        font-weight: 600;
    }
    .badge-worker {
        background-color: #3b82f6;
        color: white;
        padding: 0.2rem 0.6rem;
        border-radius: 4px;
        font-size: 0.8rem;
        font-weight: 600;
    }
    .audit-timestamp {
        color: #94a3b8;
        font-size: 0.78rem;
    }
    .audit-body {
        color: #e2e8f0;
        font-size: 0.92rem;
        line-height: 1.5;
        margin-top: 0.3rem;
    }
    .scroll-container {
        max-height: 520px;
        overflow-y: auto;
        padding-right: 0.5rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8000")
FALLBACK_DB_PATH = os.getenv(
    "DB_PATH",
    str(Path(__file__).resolve().parent.parent / "backend" / "ppe_compliance.db"),
)


# ---------------------------------------------------------------------------
# Data Fetching (Backend API with direct SQLite Fallback)
# ---------------------------------------------------------------------------
def fetch_violations_data():
    """Fetch violation events from FastAPI backend or fallback to SQLite."""
    # Attempt 1: Fetch via FastAPI REST API
    try:
        resp = requests.get(f"{BACKEND_URL}/api/violations?limit=100", timeout=2.0)
        if resp.status_code == 200:
            return resp.json(), "API (Live)"
    except Exception:
        pass

    # Attempt 2: Fallback to direct SQLite read
    if os.path.exists(FALLBACK_DB_PATH):
        try:
            with sqlite3.connect(FALLBACK_DB_PATH) as conn:
                conn.row_factory = sqlite3.Row
                cur = conn.execute(
                    "SELECT id, worker_id, violation, timestamp, audit_log, created_at FROM violations ORDER BY id DESC LIMIT 100"
                )
                records = [dict(row) for row in cur.fetchall()]
                return records, "SQLite (Direct Fallback)"
        except Exception:
            pass

    return [], "Offline / No Data"


# ---------------------------------------------------------------------------
# Sidebar Controls
# ---------------------------------------------------------------------------
with st.sidebar:
    st.image("https://img.icons8.com/color/96/safety-helmet.png", width=64)
    st.title("PPE Monitor")
    st.markdown("Automated Vision & LangGraph Safety Auditing")
    st.divider()

    auto_refresh = st.checkbox("Auto-refresh (5s)", value=False)
    if st.button("🔄 Refresh Data Now", use_container_width=True):
        st.rerun()

    st.divider()
    st.markdown("### Deployment Info")
    st.caption(f"**Backend Endpoint:** `{BACKEND_URL}`")
    st.caption(f"**Model:** `YOLO26 Nano + ByteTrack`")
    st.caption(f"**Auditor:** `LangGraph + Ollama (Llama-3.2-3b)`")

    if auto_refresh:
        st.empty()
        import time
        time.sleep(5)
        st.rerun()


# ---------------------------------------------------------------------------
# Main Dashboard View
# ---------------------------------------------------------------------------
st.markdown('<div class="main-title">👷 PPE Safety Compliance Command Center</div>', unsafe_allow_html=True)
st.markdown('<div class="subtitle">Real-time edge telemetry, byte-track worker mapping, and generative OSHA safety audit logs</div>', unsafe_allow_html=True)

violations_data, source_status = fetch_violations_data()

# Compute Top-Level Metrics
total_violations = len(violations_data)
if total_violations > 0:
    df = pd.DataFrame(violations_data)
    unique_workers = df["worker_id"].nunique()
    class_counts = df["violation"].value_counts()
    most_common_violation = class_counts.index[0] if not class_counts.empty else "N/A"
else:
    df = pd.DataFrame(columns=["id", "worker_id", "violation", "timestamp", "audit_log", "created_at"])
    unique_workers = 0
    most_common_violation = "None Detected"
    class_counts = pd.Series(dtype=int)

# Top Metrics Row
col1, col2, col3, col4 = st.columns(4)
with col1:
    st.metric(label="Total Violations Recorded", value=total_violations, delta=None)
with col2:
    st.metric(label="Most Common Missing PPE", value=most_common_violation, delta=None)
with col3:
    st.metric(label="Active Flagged Workers", value=unique_workers, delta=None)
with col4:
    st.metric(label="Telemetry Source", value=source_status, delta="Connected" if "Live" in source_status else "Local")

st.divider()

# Charts & Live Feed Section
left_col, right_col = st.columns([1, 1.2])

with left_col:
    st.subheader("📊 Violations by PPE Category")
    if not class_counts.empty:
        chart_df = class_counts.reset_index()
        chart_df.columns = ["Violation Type", "Occurrences"]
        chart_df = chart_df.set_index("Violation Type")
        st.bar_chart(chart_df, color="#ef4444", use_container_width=True)

        st.subheader("👥 Violations by Tracked Worker")
        worker_counts = df["worker_id"].value_counts().reset_index()
        worker_counts.columns = ["Worker ID", "Count"]
        worker_counts["Worker ID"] = worker_counts["Worker ID"].apply(lambda x: f"Worker #{x}")
        worker_counts = worker_counts.set_index("Worker ID")
        st.bar_chart(worker_counts, color="#3b82f6", use_container_width=True)
    else:
        st.info("No PPE violation events recorded yet. Start edge inference to stream live detections.")

with right_col:
    st.subheader("📜 Live Safety Compliance Audit Logs")
    st.caption("Auto-generated by LangGraph stateful agent powered by Llama-3.2-3b")

    if violations_data:
        st.markdown('<div class="scroll-container">', unsafe_allow_html=True)
        for item in violations_data:
            w_id = item.get("worker_id", "Unknown")
            viol = item.get("violation", "Unknown")
            ts = item.get("timestamp", "")
            log_text = item.get("audit_log") or "Pending LangGraph audit synthesis..."

            st.markdown(
                f"""
                <div class="audit-card">
                    <div class="audit-header">
                        <div>
                            <span class="badge-worker">Worker #{w_id}</span>
                            <span class="badge-violation">{viol}</span>
                        </div>
                        <span class="audit-timestamp">{ts}</span>
                    </div>
                    <div class="audit-body">{log_text}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )
        st.markdown('</div>', unsafe_allow_html=True)
    else:
        st.write("Awaiting live breach events from edge inference...")
