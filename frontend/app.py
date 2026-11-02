import os
import sqlite3
from datetime import datetime
from pathlib import Path

import av
import cv2
import numpy as np
import pandas as pd
from PIL import Image
import requests
import streamlit as st
from streamlit_webrtc import RTCConfiguration, WebRtcMode, webrtc_streamer
from ultralytics import YOLO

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
    .instruction-box {
        background: #1e293b;
        border: 1px solid #475569;
        border-radius: 8px;
        padding: 1rem;
        margin-bottom: 1.2rem;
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

# Standard PPE Class ID constants from data.yaml
CLASS_HARDHAT = 0
CLASS_MASK = 1
CLASS_NO_HARDHAT = 2
CLASS_NO_MASK = 3
CLASS_NO_VEST = 4
CLASS_PERSON = 5
CLASS_VEST = 7

EXPLICIT_NEGATIVE_CLASSES = {
    "NO-Hardhat",
    "NO-Safety Vest",
    "NO-Mask"
}


# ---------------------------------------------------------------------------
# Step 2 & Caching: Model Caching with @st.cache_resource
# ---------------------------------------------------------------------------
@st.cache_resource
def load_yolo_model():
    """
    Loads and caches the local YOLO26 model weights for instant reuse across sessions.
    Checks for trained best.pt, falls back to root yolo26n.pt if not found.
    """
    project_root = Path(__file__).resolve().parent.parent
    trained_weights = (
        project_root / "training" / "ppe_compliance" / "yolo26_local_run" / "weights" / "best.pt"
    )
    fallback_weights = project_root / "yolo26n.pt"

    if trained_weights.exists():
        model_path = str(trained_weights)
        source = "Trained Model (best.pt)"
    elif fallback_weights.exists():
        model_path = str(fallback_weights)
        source = "Base Checkpoint (yolo26n.pt)"
    else:
        model_path = "yolo26n.pt"
        source = "Ultralytics Hub (yolo26n.pt)"

    model = YOLO(model_path)
    return model, model_path, source


# ---------------------------------------------------------------------------
# Step 3 Helper: Deductive PPE Overlap & Violation Logic
# ---------------------------------------------------------------------------
def check_box_overlap(person_box, item_box) -> bool:
    """
    Checks if an item box (Hardhat or Vest) overlaps with or is situated inside
    a Person's bounding box using centroid containment and area intersection.
    boxes format: [x1, y1, x2, y2]
    """
    px1, py1, px2, py2 = person_box
    ix1, iy1, ix2, iy2 = item_box

    # Check 1: Item centroid inside person box
    icx = (ix1 + ix2) / 2.0
    icy = (iy1 + iy2) / 2.0
    if px1 <= icx <= px2 and py1 <= icy <= py2:
        return True

    # Check 2: Intersection over Item Area
    x_left = max(px1, ix1)
    y_top = max(py1, iy1)
    x_right = min(px2, ix2)
    y_bottom = min(py2, iy2)

    if x_right > x_left and y_bottom > y_top:
        intersection = (x_right - x_left) * (y_bottom - y_top)
        item_area = max((ix2 - ix1) * (iy2 - iy1), 1.0)
        if (intersection / item_area) >= 0.25:
            return True

    return False


def evaluate_deductive_violations(boxes, names):
    """
    Step 3 Deductive Logic:
    For every detected Person (Class ID 5):
    - Verify if an overlapping Hardhat (Class ID 0) exists -> otherwise 'Missing Helmet Violation'
    - Verify if an overlapping Safety Vest (Class ID 7) exists -> otherwise 'Missing Vest Violation'
    Also incorporates explicit negative class detections (NO-Hardhat, NO-Safety Vest, NO-Mask).
    """
    if boxes is None or len(boxes) == 0:
        return [], []

    xyxy = boxes.xyxy.cpu().numpy()
    classes = boxes.cls.cpu().numpy().astype(int)
    confs = boxes.conf.cpu().numpy()

    person_entries = []
    hardhat_boxes = []
    vest_boxes = []
    raw_detections = []

    for box, cls_id, conf in zip(xyxy, classes, confs):
        cls_name = names.get(cls_id, str(cls_id))
        raw_detections.append({"box": box, "cls_id": cls_id, "name": cls_name, "conf": conf})

        if cls_id == CLASS_PERSON:
            person_entries.append(box)
        elif cls_id == CLASS_HARDHAT:
            hardhat_boxes.append(box)
        elif cls_id == CLASS_VEST:
            vest_boxes.append(box)

    violations = []
    person_status = []

    # Evaluate deductive compliance per person
    for idx, p_box in enumerate(person_entries, start=1):
        has_helmet = any(check_box_overlap(p_box, h_box) for h_box in hardhat_boxes)
        has_vest = any(check_box_overlap(p_box, v_box) for v_box in vest_boxes)

        missing_items = []
        if not has_helmet:
            missing_items.append("Missing Helmet Violation")
            violations.append({"type": "Missing Helmet Violation", "target": f"Person #{idx}", "box": p_box})
        if not has_vest:
            missing_items.append("Missing Vest Violation")
            violations.append({"type": "Missing Vest Violation", "target": f"Person #{idx}", "box": p_box})

        person_status.append({
            "Person": f"Person #{idx}",
            "Helmet Detected": "✅ Compliant" if has_helmet else "❌ Missing Helmet",
            "Safety Vest Detected": "✅ Compliant" if has_vest else "❌ Missing Vest",
            "Status": "⚠️ Non-Compliant" if missing_items else "✅ Fully Compliant",
            "Missing": ", ".join(missing_items) if missing_items else "None"
        })

    # Also capture standalone explicit negative classes (e.g. NO-Hardhat, NO-Safety Vest)
    for det in raw_detections:
        if det["name"] in EXPLICIT_NEGATIVE_CLASSES:
            violations.append({
                "type": f"Explicit Non-Compliance ({det['name']})",
                "target": "Detected Region",
                "box": det["box"]
            })

    return violations, person_status


# ---------------------------------------------------------------------------
# Database & Telemetry Fetching
# ---------------------------------------------------------------------------
def fetch_violations_data():
    """Fetch violation events from FastAPI backend or fallback to SQLite."""
    try:
        resp = requests.get(f"{BACKEND_URL}/api/violations?limit=100", timeout=2.0)
        if resp.status_code == 200:
            return resp.json(), "API (Live)"
    except Exception:
        pass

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
# Sidebar Navigation Menu & Step 2 Confidence Slider
# ---------------------------------------------------------------------------
model, model_path_str, model_source_name = load_yolo_model()

with st.sidebar:
    st.image("https://img.icons8.com/color/96/safety-helmet.png", width=64)
    st.title("PPE Command Center")
    st.markdown("Computer Vision & LangGraph Safety Auditing")
    st.divider()

    app_mode = st.radio(
        "Navigation Menu",
        ["Database Analytics", "Image Inference", "Live Webcam Inference"],
        index=0,
    )

    st.divider()
    st.subheader("Model Configuration")

    # Step 2: Dynamic confidence threshold slider (0.1 to 1.0, default 0.25)
    confidence_thresh = st.slider(
        "Confidence Threshold",
        min_value=0.10,
        max_value=1.00,
        value=0.25,
        step=0.05,
        help="Adjust YOLO prediction sensitivity. Lower for challenging or distant environments.",
    )

    st.caption(f"**Loaded Weights:** `{model_source_name}`")
    st.caption(f"**Backend Endpoint:** `{BACKEND_URL}`")
    st.caption(f"**Auditor Agent:** `LangGraph + Llama-3.2-3B`")


# ===========================================================================
# MODULE 1: Database Analytics (Existing Dashboard)
# ===========================================================================
if app_mode == "Database Analytics":
    st.markdown(
        '<div class="main-title">👷 PPE Safety Compliance Command Center</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="subtitle">Real-time edge telemetry, byte-track worker mapping, and generative OSHA safety audit logs</div>',
        unsafe_allow_html=True,
    )

    with st.sidebar:
        st.divider()
        auto_refresh = st.checkbox("Auto-refresh (5s)", value=False)
        if st.button("🔄 Refresh Data Now", use_container_width=True):
            st.rerun()

        if auto_refresh:
            import time
            time.sleep(5)
            st.rerun()

    violations_data, source_status = fetch_violations_data()

    total_violations = len(violations_data)
    if total_violations > 0:
        df = pd.DataFrame(violations_data)
        unique_workers = df["worker_id"].nunique()
        class_counts = df["violation"].value_counts()
        most_common_violation = class_counts.index[0] if not class_counts.empty else "N/A"
    else:
        df = pd.DataFrame(
            columns=["id", "worker_id", "violation", "timestamp", "audit_log", "created_at"]
        )
        unique_workers = 0
        most_common_violation = "None Detected"
        class_counts = pd.Series(dtype=int)

    col1, col2, col3, col4 = st.columns(4)
    with col1:
        st.metric(label="Total Violations Recorded", value=total_violations)
    with col2:
        st.metric(label="Most Common Missing PPE", value=most_common_violation)
    with col3:
        st.metric(label="Active Flagged Workers", value=unique_workers)
    with col4:
        st.metric(
            label="Telemetry Source",
            value=source_status,
            delta="Connected" if "Live" in source_status else "Local",
        )

    st.divider()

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
            worker_counts["Worker ID"] = worker_counts["Worker ID"].apply(
                lambda x: f"Worker #{x}"
            )
            worker_counts = worker_counts.set_index("Worker ID")
            st.bar_chart(worker_counts, color="#3b82f6", use_container_width=True)
        else:
            st.info("No PPE violation events recorded yet. Stream edge inference or run test detections.")

    with right_col:
        st.subheader("📜 Live Safety Compliance Audit Logs")
        st.caption("Auto-generated by LangGraph stateful agent powered by Llama-3.2-3B")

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
            st.markdown("</div>", unsafe_allow_html=True)
        else:
            st.write("Awaiting live breach events from edge inference...")


# ===========================================================================
# MODULE 2: Image Inference (Steps 1, 3, and 4)
# ===========================================================================
elif app_mode == "Image Inference":
    st.markdown(
        '<div class="main-title">📸 PPE Compliance Image Inference</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="subtitle">Upload static construction photos to evaluate safety compliance using deductive PPE verification</div>',
        unsafe_allow_html=True,
    )

    uploaded_file = st.file_uploader(
        "Choose an image for safety inspection...",
        type=["jpg", "jpeg", "png", "webp"],
        help="Supports JPG, JPEG, and PNG formats",
    )

    if uploaded_file is not None:
        # Step 1: Explicitly convert PIL image to RGB before NumPy array conversion
        pil_image = Image.open(uploaded_file).convert("RGB")
        img_rgb = np.array(pil_image)

        with st.spinner("Executing YOLO26 inference with deductive PPE analysis..."):
            # Pass dynamic confidence threshold to predict
            results = model.predict(img_rgb, conf=confidence_thresh, verbose=False)
            result = results[0]

            # Convert result.plot() (which returns BGR) back to RGB for Streamlit rendering
            annotated_bgr = result.plot()
            annotated_rgb = cv2.cvtColor(annotated_bgr, cv2.COLOR_BGR2RGB)

            # Step 3: Evaluate deductive violations (Person lacking Helmet or Vest)
            violations, person_status = evaluate_deductive_violations(result.boxes, result.names)

            # Draw visual highlight boxes and labels on annotated image for flagged violations
            for v in violations:
                if "box" in v:
                    bx1, by1, bx2, by2 = map(int, v["box"])
                    cv2.rectangle(annotated_rgb, (bx1, by1), (bx2, by2), (239, 68, 68), 3)
                    label_text = f"ALERT: {v['type']}"
                    (tw, th), _ = cv2.getTextSize(label_text, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 2)
                    cv2.rectangle(annotated_rgb, (bx1, max(0, by1 - 25)), (bx1 + tw + 10, by1), (239, 68, 68), -1)
                    cv2.putText(
                        annotated_rgb,
                        label_text,
                        (bx1 + 5, max(18, by1 - 6)),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.55,
                        (255, 255, 255),
                        2,
                        cv2.LINE_AA,
                    )

        # Step 4: Immediate notification popup based on deductive violations
        total_flagged_violations = len(violations)
        if total_flagged_violations > 0:
            st.error(
                f"🚨 SAFETY ALERT: {total_flagged_violations} PPE compliance violation(s) detected! "
                f"Immediate site intervention required.",
                icon="⚠️",
            )
        elif len(person_status) > 0:
            st.success(
                f"✅ COMPLIANCE VERIFIED: All {len(person_status)} detected worker(s) are wearing required Hardhats and Safety Vests!",
                icon="🛡️",
            )
        else:
            st.info("ℹ️ No personnel detected in this image at the selected confidence threshold.", icon="🔍")

        # Render Side-by-Side Comparison
        col_orig, col_annotated = st.columns(2)
        with col_orig:
            st.subheader("Original Image")
            st.image(pil_image, use_container_width=True)
        with col_annotated:
            st.subheader("Annotated Detections & Deductive Violations")
            st.image(annotated_rgb, use_container_width=True)

        st.divider()
        st.subheader("📋 Deductive Compliance Breakdown")

        # Step 4: Updated Metric Cards reflecting Deductive Logic
        mcol1, mcol2, mcol3, mcol4 = st.columns(4)
        with mcol1:
            st.metric("Personnel Detected", len(person_status))
        with mcol2:
            compliant_workers = sum(1 for p in person_status if "Fully Compliant" in p["Status"])
            st.metric("Fully Compliant Workers", compliant_workers)
        with mcol3:
            # Updated Violations Flagged metric card
            st.metric(
                "Violations Flagged",
                total_flagged_violations,
                delta=f"-{total_flagged_violations} Risks" if total_flagged_violations > 0 else "0 Risks",
                delta_color="inverse",
            )
        with mcol4:
            st.metric("Confidence Applied", f"{confidence_thresh:.0%}")

        if person_status:
            st.markdown("#### Worker PPE Audit Table")
            df_status = pd.DataFrame(person_status)
            st.dataframe(df_status, use_container_width=True)
        else:
            st.caption("No personnel instances located to audit.")


# ===========================================================================
# MODULE 3: Live Webcam Inference (Steps 1, 2, 3, and 4 via WebRTC)
# ===========================================================================
elif app_mode == "Live Webcam Inference":
    st.markdown(
        '<div class="main-title">📹 Live Browser Webcam Inference</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="subtitle">Stream video directly from your browser webcam through the cached YOLO26 model with deductive safety auditing</div>',
        unsafe_allow_html=True,
    )

    st.markdown(
        """
        <div class="instruction-box">
            <b>💡 Presentation Instructions:</b>
            <ul>
                <li>Click <b>START</b> below to grant camera access in your web browser.</li>
                <li>Incoming WebRTC frames are converted from <b>BGR to RGB</b> for inference, evaluated with deductive compliance logic (Hardhat + Safety Vest), and rendered back natively.</li>
                <li>If a worker is detected without a helmet or vest, a high-visibility red <b>VIOLATION</b> banner appears directly on their bounding box.</li>
            </ul>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Step 1 & 3: Frame processing callback with color pipeline and deductive overlay
    def video_frame_callback(frame: av.VideoFrame) -> av.VideoFrame:
        # Step 1: Convert incoming WebRTC frame to BGR numpy array
        img_bgr = frame.to_ndarray(format="bgr24")

        # Step 1: Explicitly convert BGR to RGB before passing to YOLO model
        img_rgb = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2RGB)

        # Step 2: Pass dynamic confidence threshold
        results = model.predict(img_rgb, conf=confidence_thresh, verbose=False)
        result = results[0]

        # result.plot() returns the base annotated BGR frame
        annotated_bgr = result.plot()

        # Step 3: Run deductive violation logic on real-time stream
        boxes = result.boxes
        if boxes is not None and len(boxes) > 0:
            violations, _ = evaluate_deductive_violations(boxes, result.names)

            # Draw prominent red warning badges for any detected deductive violations
            for v in violations:
                if "box" in v:
                    bx1, by1, bx2, by2 = map(int, v["box"])
                    # Draw bold red alert box
                    cv2.rectangle(annotated_bgr, (bx1, by1), (bx2, by2), (0, 0, 255), 3)
                    alert_text = f"! {v['type']}"
                    (tw, th), _ = cv2.getTextSize(alert_text, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)
                    cv2.rectangle(annotated_bgr, (bx1, max(0, by1 - 25)), (bx1 + tw + 10, by1), (0, 0, 255), -1)
                    cv2.putText(
                        annotated_bgr,
                        alert_text,
                        (bx1 + 5, max(18, by1 - 6)),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.6,
                        (255, 255, 255),
                        2,
                        cv2.LINE_AA,
                    )

        # Return frame in bgr24 format for WebRTC browser preview
        return av.VideoFrame.from_ndarray(annotated_bgr, format="bgr24")

    # WebRTC Streamer Component
    webrtc_streamer(
        key="ppe-webrtc-stream",
        mode=WebRtcMode.SENDRECV,
        rtc_configuration=RTCConfiguration(
            {"iceServers": [{"urls": ["stun:stun.l.google.com:19302"]}]}
        ),
        video_frame_callback=video_frame_callback,
        media_stream_constraints={"video": True, "audio": False},
        async_processing=True,
    )
