import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
import cv2
import requests
import torch
from ultralytics import YOLO

# Backend webhook endpoint
VIOLATIONS_API_URL = "http://localhost:8000/api/violations"

# Negative PPE classes to monitor based on data.yaml ontology
NEGATIVE_CLASSES = {
    "NO-Hardhat",
    "NO-Safety Vest",
    "NO-Mask"
}

# Consecutive frame threshold to confirm violation
VIOLATION_FRAME_THRESHOLD = 15

# Thread pool executor for asynchronous non-blocking POST requests
http_executor = ThreadPoolExecutor(max_workers=4)


def dispatch_violation_alert(worker_id: int, violation_type: str, timestamp: str):
    """
    Asynchronously send violation event payload to FastAPI backend.
    Exception handling ensures the edge video loop never crashes if backend is down.
    """
    payload = {
        "worker_id": worker_id,
        "violation": violation_type,
        "timestamp": timestamp
    }
    try:
        response = requests.post(VIOLATIONS_API_URL, json=payload, timeout=2.0)
        if response.status_code in (200, 201, 202):
            print(f"[ALERT SENT] Worker {worker_id}: {violation_type} at {timestamp}")
        else:
            print(f"[ALERT WARN] Backend returned status {response.status_code} for Worker {worker_id}")
    except requests.RequestException as exc:
        print(f"[ALERT FAILED] Backend unreachable for Worker {worker_id} ({violation_type}): {exc}")


def is_inside_box(inner_box, outer_box):
    """
    Determine if inner box center point lies inside outer box.
    boxes are in [x1, y1, x2, y2] format.
    """
    ix1, iy1, ix2, iy2 = inner_box
    ox1, oy1, ox2, oy2 = outer_box
    cx = (ix1 + ix2) / 2.0
    cy = (iy1 + iy2) / 2.0
    return ox1 <= cx <= ox2 and oy1 <= cy <= oy2


def resolve_model_weights():
    """
    Resolve best.pt weights from training run with fallback to yolo26n.pt.
    """
    project_root = Path(__file__).resolve().parent.parent
    trained_weights = project_root / "training" / "ppe_compliance" / "yolo26_local_run" / "weights" / "best.pt"
    fallback_weights = project_root / "yolo26n.pt"

    if trained_weights.exists():
        print(f"[MODEL] Loading trained weights: {trained_weights}")
        return str(trained_weights)
    elif fallback_weights.exists():
        print(f"[MODEL] Trained weights not found. Falling back to base model: {fallback_weights}")
        return str(fallback_weights)
    else:
        print("[MODEL] Using default yolo26n.pt")
        return "yolo26n.pt"


def main():
    parser = argparse.ArgumentParser(description="Phase 3: Real-Time PPE Edge Inference with ByteTrack")
    parser.add_argument("--source", type=str, default="0", help="Video source: camera index (0) or path to video file")
    parser.add_argument("--conf", type=float, default=0.35, help="Confidence threshold")
    args = parser.parse_args()

    # Hardware target: Force GPU execution on RTX 3050 (device=0) if available
    device = 0 if torch.cuda.is_available() else "cpu"
    print(f"[HARDWARE] Inference device set to: {device} (CUDA Available: {torch.cuda.is_available()})")

    # Load YOLO26 model
    weights_path = resolve_model_weights()
    model = YOLO(weights_path)

    # Initialize video capture (in-memory processing, no disk writes)
    src = int(args.source) if args.source.isdigit() else args.source
    cap = cv2.VideoCapture(src)

    if not cap.isOpened():
        raise RuntimeError(f"Failed to open video source: {args.source}")

    print("[STREAM] Video stream initialized. Press 'q' to exit.")

    # Stateful violation tracker:
    # structure: { worker_id: { violation_name: {"count": int, "triggered": bool} } }
    violation_tracker = {}

    while cap.isOpened():
        ret, frame = cap.read()
        if not ret:
            print("[STREAM] End of video stream or failed to read frame.")
            break

        # Process inference using ByteTrack tracking with NMS-free YOLO26 execution
        results = model.track(
            source=frame,
            persist=True,
            tracker="bytetrack.yaml",
            device=device,
            conf=args.conf,
            verbose=False
        )

        current_frame_detections = []
        active_persons = {}  # worker_id -> box [x1, y1, x2, y2]

        if results and len(results) > 0:
            result = results[0]
            boxes = result.boxes
            names = result.names

            if boxes is not None and len(boxes) > 0:
                xyxy = boxes.xyxy.cpu().numpy()
                classes = boxes.cls.cpu().numpy().astype(int)
                confs = boxes.conf.cpu().numpy()
                track_ids = boxes.id.cpu().numpy().astype(int) if boxes.id is not None else [None] * len(boxes)

                # Step 1: Collect tracked persons (workers)
                for box, cls_idx, track_id in zip(xyxy, classes, track_ids):
                    cls_name = names.get(cls_idx, str(cls_idx))
                    if cls_name == "Person" and track_id is not None:
                        active_persons[track_id] = box

                # Step 2: Associate detections and negative PPE classes
                for box, cls_idx, conf, track_id in zip(xyxy, classes, confs, track_ids):
                    cls_name = names.get(cls_idx, str(cls_idx))
                    x1, y1, x2, y2 = map(int, box)

                    # Determine associated worker_id
                    associated_worker = None
                    if cls_name == "Person" and track_id is not None:
                        associated_worker = track_id
                    else:
                        # Match negative PPE box to enclosing Person box
                        for p_id, p_box in active_persons.items():
                            if is_inside_box(box, p_box):
                                associated_worker = p_id
                                break

                    current_frame_detections.append({
                        "box": (x1, y1, x2, y2),
                        "class": cls_name,
                        "conf": conf,
                        "worker_id": associated_worker
                    })

        # Step 3: Update temporal violation tracker per active worker
        active_worker_violations = {}
        for det in current_frame_detections:
            w_id = det["worker_id"]
            c_name = det["class"]
            if w_id is not None and c_name in NEGATIVE_CLASSES:
                if w_id not in active_worker_violations:
                    active_worker_violations[w_id] = set()
                active_worker_violations[w_id].add(c_name)

        # Update stateful violation logic with rolling 15-frame counter
        for w_id in list(active_persons.keys()):
            if w_id not in violation_tracker:
                violation_tracker[w_id] = {}

            detected_viols = active_worker_violations.get(w_id, set())

            for neg_cls in NEGATIVE_CLASSES:
                if neg_cls not in violation_tracker[w_id]:
                    violation_tracker[w_id][neg_cls] = {"count": 0, "triggered": False}

                state = violation_tracker[w_id][neg_cls]

                if neg_cls in detected_viols:
                    state["count"] += 1
                    # Trigger confirmed violation at exactly 15 consecutive frames
                    if state["count"] >= VIOLATION_FRAME_THRESHOLD and not state["triggered"]:
                        state["triggered"] = True
                        timestamp_iso = datetime.now(timezone.utc).isoformat()
                        print(f"[VIOLATION DETECTED] Worker #{w_id} missing {neg_cls} for {VIOLATION_FRAME_THRESHOLD} frames!")
                        http_executor.submit(
                            dispatch_violation_alert,
                            w_id,
                            neg_cls,
                            timestamp_iso
                        )
                else:
                    # Reset counter and trigger flag if condition clears
                    state["count"] = 0
                    state["triggered"] = False

        # Step 4: Render visual overlay directly on video stream
        for det in current_frame_detections:
            x1, y1, x2, y2 = det["box"]
            cls_name = det["class"]
            conf = det["conf"]
            w_id = det["worker_id"]

            # Visual styling: red for negative PPE violations, green/blue for others
            if cls_name in NEGATIVE_CLASSES:
                color = (0, 0, 255)  # BGR Red
            elif cls_name == "Person":
                color = (255, 140, 0)  # BGR Light Blue
            else:
                color = (0, 255, 0)  # BGR Green

            cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)

            # Construct label
            label = f"{cls_name} {conf:.2f}"
            if w_id is not None:
                label = f"ID:{w_id} | {label}"

            # Check if this worker has an active confirmed violation
            if w_id is not None and w_id in violation_tracker:
                active_confirmed = [
                    v for v, s in violation_tracker[w_id].items() if s["triggered"]
                ]
                if active_confirmed:
                    label += f" [ALERT: {','.join(active_confirmed)}]"
                    color = (0, 0, 255)

            # Render text banner
            (w, h), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
            cv2.rectangle(frame, (x1, max(0, y1 - 20)), (x1 + w, max(20, y1)), color, -1)
            cv2.putText(
                frame,
                label,
                (x1, max(15, y1 - 5)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                (255, 255, 255),
                1,
                cv2.LINE_AA
            )

        # Display output window
        cv2.imshow("PPE Compliance Edge Inference (ByteTrack)", frame)

        # Clean keyboard interrupt listener on 'q'
        if cv2.waitKey(1) & 0xFF == ord('q'):
            print("[STREAM] 'q' pressed. Terminating inference loop...")
            break

    # Resource cleanup
    cap.release()
    cv2.destroyAllWindows()
    http_executor.shutdown(wait=False)
    print("[CLEANUP] Video capture released and windows closed cleanly.")


if __name__ == "__main__":
    main()
