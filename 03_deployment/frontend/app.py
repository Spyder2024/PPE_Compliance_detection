"""Thin Monitoring Dashboard (Zero ML / Zero OpenCV imports — queries FastAPI only)."""

from __future__ import annotations

import os

import httpx
import pandas as pd
import streamlit as st

API_URL = os.environ.get("SAFETY_API_URL", "http://localhost:8000").rstrip("/")

st.set_page_config(page_title="Manufacturing Lab PPE Monitor", layout="wide")
st.title("Manufacturing Lab PPE Compliance Dashboard")

with st.sidebar:
    st.header("Controls")
    limit = st.slider("Max recent incidents", min_value=10, max_value=200, value=50, step=10)
    camera_filter = st.text_input("Camera ID filter (optional)", value="")
    if st.button("Refresh"):
        st.rerun()

try:
    with httpx.Client(timeout=5.0) as client:
        health = client.get(f"{API_URL}/health").json()
        metrics = client.get(f"{API_URL}/metrics").json()
        params = {"limit": limit}
        if camera_filter.strip():
            params["camera_id"] = camera_filter.strip()
        events = client.get(f"{API_URL}/events", params=params).json()
except Exception as exc:
    st.error(f"Cannot reach Safety API at {API_URL}: {exc}")
    st.stop()

col1, col2, col3 = st.columns(3)
col1.metric("API Status", health.get("status", "unknown").upper())
col2.metric("Total Violations", metrics.get("total_events", 0))
col3.metric("Active Cameras Reporting", len(metrics.get("events_by_camera", {})))

st.subheader("Incident Feed (Privacy-Blurred Snapshots)")
if not events:
    st.info("No PPE violation events recorded yet.")
else:
    df = pd.DataFrame(events)
    df["missing_ppe_str"] = df["missing_ppe"].apply(lambda x: ", ".join(x) if isinstance(x, list) else str(x))

    csv_bytes = df.drop(columns=["missing_ppe"], errors="ignore").to_csv(index=False).encode("utf-8")
    st.download_button("Export Incidents CSV", data=csv_bytes, file_name="ppe_incidents.csv", mime="text/csv")

    st.dataframe(
        df[["id", "timestamp_utc", "camera_id", "track_id", "missing_ppe_str", "confidence", "hysteresis_ratio"]],
        use_container_width=True,
    )

    st.subheader("Recent Evidence Snapshots")
    cols = st.columns(3)
    for idx, ev in enumerate(events[:9]):
        with cols[idx % 3]:
            snap_url = f"{API_URL}/evidence/{ev['snapshot_path']}"
            st.image(
                snap_url,
                caption=f"#{ev['id']} | {ev['camera_id']} | Track {ev['track_id']} | Missing: {', '.join(ev['missing_ppe'])}",
                use_container_width=True,
            )
