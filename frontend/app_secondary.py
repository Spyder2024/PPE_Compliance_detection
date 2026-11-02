"""
====================================================================================
PPE Compliance Monitoring - Secondary Dashboard (Ultralytics Model: weights/best.pt)
====================================================================================
Run independently or concurrently alongside the primary dashboard:
  Primary Dashboard:    streamlit run frontend/app.py --server.port 8501
  Secondary Dashboard:  streamlit run frontend/app_secondary.py --server.port 8502
====================================================================================
"""

import os
from pathlib import Path
from typing import Dict, List, Set, Tuple

import av
import cv2
import numpy as np
import pandas as pd
from PIL import Image
import streamlit as st
from streamlit_webrtc import (
    RTCConfiguration,
    VideoProcessorBase,
    WebRtcMode,
    webrtc_streamer,
)
from ultralytics import YOLO

# ---------------------------------------------------------------------------
# Streamlit Page Setup & Premium Styling
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="PPE Secondary Inspector | Ultralytics 11-Class",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
    .sec-title {
        font-size: 2.1rem;
        font-weight: 700;
        color: #f8fafc;
        margin-bottom: 0.2rem;
    }
    .sec-subtitle {
        color: #94a3b8;
        font-size: 1rem;
        margin-bottom: 1.5rem;
    }
    .metric-box {
        background: linear-gradient(135deg, #0f172a 0%, #1e293b 100%);
        border: 1px solid #334155;
        border-radius: 10px;
        padding: 1.1rem;
        box-shadow: 0 4px 6px -1px rgba(0, 0, 0, 0.4);
    }
    .badge-compliant {
        background-color: #10b981;
        color: white;
        padding: 0.2rem 0.6rem;
        border-radius: 4px;
        font-size: 0.8rem;
        font-weight: 600;
    }
    .badge-violation {
        background-color: #ef4444;
        color: white;
        padding: 0.2rem 0.6rem;
        border-radius: 4px;
        font-size: 0.8rem;
        font-weight: 600;
    }
    .badge-deductive {
        background-color: #f59e0b;
        color: white;
        padding: 0.2rem 0.6rem;
        border-radius: 4px;
        font-size: 0.8rem;
        font-weight: 600;
    }
    .status-card-ok {
        background: #064e3b;
        border-left: 5px solid #10b981;
        padding: 0.8rem 1rem;
        border-radius: 6px;
        color: #ecfdf5;
        font-weight: 600;
        margin-top: 0.8rem;
    }
    .status-card-alert {
        background: #7f1d1d;
        border-left: 5px solid #ef4444;
        padding: 0.8rem 1rem;
        border-radius: 6px;
        color: #fef2f2;
        font-weight: 600;
        margin-top: 0.8rem;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

# ---------------------------------------------------------------------------
# 11-Class Ontology Definition & Category Sets
# ---------------------------------------------------------------------------
COMPLIANT_CLASSES: Set[str] = {"helmet", "vest", "gloves", "boots", "goggles"}
DIRECT_VIOLATIONS: Set[str] = {"no_helmet", "no_goggle", "no_gloves", "no_boots"}
ANCHOR_CLASSES: Set[str] = {"Person", "person"}
NEUTRAL_CLASSES: Set[str] = {"none"}

# Mapping for filter keys
ALL_VIOLATION_FILTERS = [
    "no_helmet",
    "no_vest",
    "no_gloves",
    "no_boots",
    "no_goggle",
]


# ---------------------------------------------------------------------------
# Step 1: Model Loading & Caching (@st.cache_resource)
# ---------------------------------------------------------------------------
@st.cache_resource
def load_secondary_yolo_model() -> Tuple[YOLO, str, Dict[int, str]]:
    """
    Loads and caches the 11-class Ultralytics model weights.
    Searches weights/ultralytics_best.pt, weights/best.pt, and root fallbacks.
    """
    project_root = Path(__file__).resolve().parent.parent

    candidate_paths = [
        project_root / "weights" / "ultralytics_best.pt",
        project_root / "weights" / "best.pt",
        project_root / "models" / "ultralytics_best.pt",
        project_root / "runs" / "detect" / "ppe_compliance" / "yolo26_local_run" / "weights" / "best.pt",
        project_root / "yolo26n.pt",
    ]

    resolved_path = None
    for p in candidate_paths:
        if p.exists():
            resolved_path = str(p)
            break

    if resolved_path is None:
        resolved_path = "yolo26n.pt"

    model = YOLO(resolved_path)
    class_names = model.names
    return model, resolved_path, class_names


# ---------------------------------------------------------------------------
# Spatial Deductive Checking Helper
# ---------------------------------------------------------------------------
def check_bounding_box_overlap(person_box, gear_box) -> bool:
    """
    Determines whether a gear box intersects with or lies inside a Person box
    using centroid containment and area intersection ratio.
    """
    px1, py1, px2, py2 = person_box
    gx1, gy1, gx2, gy2 = gear_box

    # Check 1: Centroid containment
    gcx = (gx1 + gx2) / 2.0
    gcy = (gy1 + gy2) / 2.0
    if px1 <= gcx <= px2 and py1 <= gcy <= py2:
        return True

    # Check 2: Intersection over gear area
    x_left = max(px1, gx1)
    y_top = max(py1, gy1)
    x_right = min(px2, gx2)
    y_bottom = min(py2, gy2)

    if x_right > x_left and y_bottom > y_top:
        intersection = (x_right - x_left) * (y_bottom - y_top)
        gear_area = max((gx2 - gx1) * (gy2 - gy1), 1.0)
        if (intersection / gear_area) >= 0.25:
            return True

    return False


def evaluate_detections(boxes, names, allowed_filter_set: Set[str]):
    """
    Computes:
    - Total detections
    - Compliant equipment count
    - Direct violation count
    - Deductive missing helmet / missing vest checks on Person boxes
    """
    if boxes is None or len(boxes) == 0:
        return {
            "total_detections": 0,
            "compliant_count": 0,
            "direct_violation_count": 0,
            "deductive_violation_count": 0,
            "violations_list": [],
            "person_audits": [],
            "raw_records": [],
        }

    xyxy = boxes.xyxy.cpu().numpy()
    classes = boxes.cls.cpu().numpy().astype(int)
    confs = boxes.conf.cpu().numpy()

    person_boxes = []
    helmet_boxes = []
    vest_boxes = []

    compliant_count = 0
    direct_violation_count = 0
    violations_list = []
    raw_records = []

    for box, cls_id, conf in zip(xyxy, classes, confs):
        cls_name = names.get(cls_id, str(cls_id)).strip()
        raw_records.append({"box": box, "class": cls_name, "confidence": float(conf)})

        if cls_name in ANCHOR_CLASSES:
            person_boxes.append(box)
        elif cls_name == "helmet":
            helmet_boxes.append(box)
            compliant_count += 1
        elif cls_name == "vest":
            vest_boxes.append(box)
            compliant_count += 1
        elif cls_name in COMPLIANT_CLASSES:
            compliant_count += 1
        elif cls_name in DIRECT_VIOLATIONS:
            direct_violation_count += 1
            if cls_name in allowed_filter_set:
                violations_list.append({
                    "type": f"Direct: {cls_name}",
                    "filter_key": cls_name,
                    "target": "Direct Detection",
                    "box": box,
                    "conf": conf,
                })

    # Deductive Check per Person
    person_audits = []
    deductive_violation_count = 0

    for idx, p_box in enumerate(person_boxes, start=1):
        has_helmet = any(check_bounding_box_overlap(p_box, h_box) for h_box in helmet_boxes)
        has_vest = any(check_bounding_box_overlap(p_box, v_box) for v_box in vest_boxes)

        missing = []
        if not has_helmet and "no_helmet" in allowed_filter_set:
            missing.append("Missing Helmet (Deductive)")
            violations_list.append({
                "type": "Missing Helmet (Deductive)",
                "filter_key": "no_helmet",
                "target": f"Worker #{idx}",
                "box": p_box,
                "conf": 1.0,
            })
            deductive_violation_count += 1

        if not has_vest and "no_vest" in allowed_filter_set:
            missing.append("Missing Vest (Deductive)")
            violations_list.append({
                "type": "Missing Vest (Deductive)",
                "filter_key": "no_vest",
                "target": f"Worker #{idx}",
                "box": p_box,
                "conf": 1.0,
            })
            deductive_violation_count += 1

        person_audits.append({
            "Worker": f"Worker #{idx}",
            "Helmet Attached": "✅ Detected" if has_helmet else "❌ Missing",
            "Vest Attached": "✅ Detected" if has_vest else "❌ Missing",
            "Status": "⚠️ Flagged" if missing else "✅ Compliant",
            "Violations": ", ".join(missing) if missing else "None",
        })

    return {
        "total_detections": len(raw_records),
        "compliant_count": compliant_count,
        "direct_violation_count": direct_violation_count,
        "deductive_violation_count": deductive_violation_count,
        "violations_list": violations_list,
        "person_audits": person_audits,
        "raw_records": raw_records,
    }


# ---------------------------------------------------------------------------
# Sidebar Controls
# ---------------------------------------------------------------------------
model, model_path_str, model_classes = load_secondary_yolo_model()

with st.sidebar:
    st.image("https://img.icons8.com/color/96/safety-hat.png", width=60)
    st.title("Secondary Inspector")
    st.caption("Ultralytics 11-Class Dedicated Dashboard")
    st.divider()

    nav_mode = st.radio(
        "Navigation Menu",
        ["Image Inference", "Live Webcam Inference", "Model Metadata & Analytics"],
        index=0,
    )

    st.divider()
    st.subheader("Inference Hyperparameters")

    conf_thresh = st.slider(
        "Confidence Threshold",
        min_value=0.05,
        max_value=1.00,
        value=0.25,
        step=0.05,
        help="Adjust detection sensitivity.",
    )

    iou_thresh = st.slider(
        "IoU / NMS Threshold",
        min_value=0.10,
        max_value=0.70,
        value=0.45,
        step=0.05,
        help="Non-Maximum Suppression overlap threshold.",
    )

    st.divider()
    st.subheader("Violation Alert Filters")
    selected_filters = st.multiselect(
        "Active Violation Categories",
        options=ALL_VIOLATION_FILTERS,
        default=ALL_VIOLATION_FILTERS,
        help="Enable/disable specific compliance alert types.",
    )
    active_filter_set = set(selected_filters)

    st.caption(f"**Loaded Weights:** `{Path(model_path_str).name}`")
    st.caption(f"**Total Classes:** `{len(model_classes)}`")


# ===========================================================================
# VIEW 1: Image Upload Inference Module
# ===========================================================================
if nav_mode == "Image Inference":
    st.markdown(
        '<div class="sec-title">📸 Secondary Model Image Inference</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="sec-subtitle">Evaluate static inspection photographs using the 11-class Ultralytics model with dual direct & deductive safety verification</div>',
        unsafe_allow_html=True,
    )

    uploaded_file = st.file_uploader(
        "Select jobsite image...",
        type=["jpg", "jpeg", "png"],
        help="Upload JPG, JPEG, or PNG format images",
    )

    if uploaded_file is not None:
        # Step 3: Explicit RGB conversion using PIL before NumPy array conversion
        pil_img = Image.open(uploaded_file).convert("RGB")
        img_np = np.array(pil_img)

        with st.spinner("Executing Ultralytics inference..."):
            results = model.predict(
                source=img_np,
                conf=conf_thresh,
                iou=iou_thresh,
                verbose=False,
            )
            result = results[0]

            # Extract base plotted frame
            annotated_bgr = result.plot()
            annotated_rgb = cv2.cvtColor(annotated_bgr, cv2.COLOR_BGR2RGB)

            # Evaluate Detections & Deductive Violations
            eval_data = evaluate_detections(result.boxes, result.names, active_filter_set)

            # Render custom warning boxes for deductive and filtered direct violations
            for v in eval_data["violations_list"]:
                if "box" in v:
                    bx1, by1, bx2, by2 = map(int, v["box"])
                    cv2.rectangle(annotated_rgb, (bx1, by1), (bx2, by2), (239, 68, 68), 3)
                    v_label = f"VIOLATION: {v['type']}"
                    (tw, th), _ = cv2.getTextSize(v_label, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 2)
                    cv2.rectangle(
                        annotated_rgb,
                        (bx1, max(0, by1 - 25)),
                        (bx1 + tw + 10, by1),
                        (239, 68, 68),
                        -1,
                    )
                    cv2.putText(
                        annotated_rgb,
                        v_label,
                        (bx1 + 5, max(18, by1 - 6)),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.55,
                        (255, 255, 255),
                        2,
                        cv2.LINE_AA,
                    )

        # Trigger Immediate Visual Alerts
        total_active_violations = len(eval_data["violations_list"])
        if total_active_violations > 0:
            st.error(
                f"🚨 SAFETY AUDIT ALERT: {total_active_violations} active violation(s) flagged on site! Immediate corrective action required.",
                icon="⚠️",
            )
            for v in eval_data["violations_list"]:
                st.warning(f"• **{v['type']}** detected on `{v['target']}` (Filter: `{v['filter_key']}`)")
        else:
            st.success(
                "✅ ALL PERSONNEL COMPLIANT: No active PPE violations detected under currently enabled filters.",
                icon="🛡️",
            )

        # Side-by-Side Images
        col1, col2 = st.columns(2)
        with col1:
            st.subheader("Original Image")
            st.image(pil_img, use_container_width=True)
        with col2:
            st.subheader("Annotated Detections & Violations")
            st.image(annotated_rgb, use_container_width=True)

        st.divider()

        # Metrics Row
        m1, m2, m3, m4 = st.columns(4)
        with m1:
            st.metric("Total Detections", eval_data["total_detections"])
        with m2:
            st.metric("Compliant Equipment Items", eval_data["compliant_count"])
        with m3:
            st.metric("Direct Violations", eval_data["direct_violation_count"])
        with m4:
            st.metric("Deductive Unattributed Violations", eval_data["deductive_violation_count"])

        # Detailed Tables
        if eval_data["person_audits"]:
            st.markdown("### 👷 Worker-Level Deductive Audit")
            st.dataframe(pd.DataFrame(eval_data["person_audits"]), use_container_width=True)

        if eval_data["raw_records"]:
            st.markdown("### 📋 All Detected Entities")
            raw_display = [
                {
                    "Class": r["class"],
                    "Confidence": f"{r['confidence']:.2%}",
                    "Category": (
                        "Compliant Gear" if r["class"] in COMPLIANT_CLASSES
                        else "Direct Violation" if r["class"] in DIRECT_VIOLATIONS
                        else "Worker Entity" if r["class"] in ANCHOR_CLASSES
                        else "Neutral / None"
                    ),
                }
                for r in eval_data["raw_records"]
            ]
            st.dataframe(pd.DataFrame(raw_display), use_container_width=True)


# ===========================================================================
# VIEW 2: Live Webcam Inference Module (VideoProcessorBase)
# ===========================================================================
elif nav_mode == "Live Webcam Inference":
    st.markdown(
        '<div class="sec-title">📹 Real-Time WebRTC Webcam Inference</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="sec-subtitle">In-browser live video stream running Ultralytics 11-class inference with real-time deductive safety overlays</div>',
        unsafe_allow_html=True,
    )

    st.markdown(
        """
        <div style="background:#1e293b; border:1px solid #334155; padding:1rem; border-radius:8px; margin-bottom:1.2rem;">
            <b>Instructions:</b>
            <ul>
                <li>Press <b>START</b> to initiate video streaming from your local webcam over WebRTC.</li>
                <li>Frames are processed strictly in RGB space in memory, without writing to disk.</li>
                <li>Real-time violation overlays and status indicators update continuously below.</li>
            </ul>
        </div>
        """,
        unsafe_allow_html=True,
    )

    class SecondaryVideoProcessor(VideoProcessorBase):
        """
        VideoProcessorBase implementation converting av.VideoFrame to RGB,
        executing in-memory YOLO inference, and returning annotated RGB frames.
        """

        def __init__(self):
            self.model: YOLO = model
            self.conf_thresh: float = conf_thresh
            self.iou_thresh: float = iou_thresh
            self.filter_set: Set[str] = active_filter_set
            self.has_active_violations: bool = False
            self.active_violation_count: int = 0

        def update_settings(self, conf: float, iou: float, filters: Set[str]):
            self.conf_thresh = conf
            self.iou_thresh = iou
            self.filter_set = filters

        def recv(self, frame: av.VideoFrame) -> av.VideoFrame:
            # Step 4: Convert av.VideoFrame to an RGB NumPy array
            img_rgb = frame.to_ndarray(format="rgb24")

            # Run inference in-memory
            results = self.model.predict(
                source=img_rgb,
                conf=self.conf_thresh,
                iou=self.iou_thresh,
                verbose=False,
            )
            result = results[0]

            # Base annotated frame (convert BGR output from plot to RGB)
            annotated_bgr = result.plot()
            annotated_rgb = cv2.cvtColor(annotated_bgr, cv2.COLOR_BGR2RGB)

            # Deductive & Direct Violations Check
            eval_res = evaluate_detections(result.boxes, result.names, self.filter_set)
            viols = eval_res["violations_list"]

            self.active_violation_count = len(viols)
            self.has_active_violations = self.active_violation_count > 0

            # Draw visual alert badges for flagged violations
            for v in viols:
                if "box" in v:
                    bx1, by1, bx2, by2 = map(int, v["box"])
                    cv2.rectangle(annotated_rgb, (bx1, by1), (bx2, by2), (239, 68, 68), 3)
                    tag = f"! {v['type']}"
                    (tw, th), _ = cv2.getTextSize(tag, cv2.FONT_HERSHEY_SIMPLEX, 0.6, 2)
                    cv2.rectangle(
                        annotated_rgb,
                        (bx1, max(0, by1 - 25)),
                        (bx1 + tw + 10, by1),
                        (239, 68, 68),
                        -1,
                    )
                    cv2.putText(
                        annotated_rgb,
                        tag,
                        (bx1 + 5, max(18, by1 - 6)),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.6,
                        (255, 255, 255),
                        2,
                        cv2.LINE_AA,
                    )

            # Return processed frame in format="rgb24"
            return av.VideoFrame.from_ndarray(annotated_rgb, format="rgb24")

    ctx = webrtc_streamer(
        key="secondary-webrtc-stream",
        mode=WebRtcMode.SENDRECV,
        video_processor_factory=SecondaryVideoProcessor,
        rtc_configuration=RTCConfiguration(
            {"iceServers": [{"urls": ["stun:stun.l.google.com:19302"]}]}
        ),
        media_stream_constraints={"video": True, "audio": False},
        async_processing=True,
    )

    if ctx.video_processor:
        ctx.video_processor.update_settings(conf_thresh, iou_thresh, active_filter_set)

        # Real-time status indicators below the feed
        st.divider()
        st.subheader("Live Stream Compliance Status")
        if ctx.video_processor.has_active_violations:
            st.markdown(
                f'<div class="status-card-alert">🚨 ACTIVE STREAM ALERT: {ctx.video_processor.active_violation_count} non-compliant violation(s) detected in real-time camera view!</div>',
                unsafe_allow_html=True,
            )
        else:
            st.markdown(
                '<div class="status-card-ok">🟢 ALL CLEAR: No safety violations detected in the active video stream.</div>',
                unsafe_allow_html=True,
            )


# ===========================================================================
# VIEW 3: Model Metadata & Analytics
# ===========================================================================
elif nav_mode == "Model Metadata & Analytics":
    st.markdown(
        '<div class="sec-title">📊 Model Metadata & Class Architecture</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="sec-subtitle">Comprehensive structural specifications and ontology mapping of the active Ultralytics weights</div>',
        unsafe_allow_html=True,
    )

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        st.metric("Total Classes", len(model_classes))
    with c2:
        st.metric("Compliant Equipment Classes", len(COMPLIANT_CLASSES))
    with c3:
        st.metric("Direct Violation Classes", len(DIRECT_VIOLATIONS))
    with c4:
        st.metric("Weight File Size", f"{os.path.getsize(model_path_str) / 1024 / 1024:.2f} MB")

    st.divider()

    st.subheader("🏷️ Complete 11-Class Ontology Registry")
    class_rows = []
    for cid, cname in model_classes.items():
        if cname in COMPLIANT_CLASSES:
            role = "✅ Compliant PPE"
            desc = "Mandatory or recommended personal protective item."
        elif cname in DIRECT_VIOLATIONS:
            role = "⚠️ Direct Violation"
            desc = "Explicit negative safety state flagged immediately."
        elif cname in ANCHOR_CLASSES:
            role = "👤 Anchor Entity"
            desc = "Human subject used for deductive intersection checks."
        else:
            role = "⚪ Neutral / Background"
            desc = "Non-protective entity or background class."

        class_rows.append({
            "Class ID": cid,
            "Class Identifier": cname,
            "Classification Role": role,
            "Functional Description": desc,
        })

    st.dataframe(pd.DataFrame(class_rows), use_container_width=True)

    st.divider()
    st.subheader("⚙️ Deployment Architecture Specifications")
    st.markdown(
        f"""
        - **Model Weight Path:** `{model_path_str}`
        - **Decoupled Execution:** Runs independently from primary dashboard on port `8502`.
        - **Hardware Device:** `{model.device}`
        - **Deductive Checking Logic:** Person bounding boxes missing spatial overlap with `helmet` or `vest` are flagged dynamically.
        - **Concurrency Command:** `streamlit run frontend/app_secondary.py --server.port 8502`
        """
    )
