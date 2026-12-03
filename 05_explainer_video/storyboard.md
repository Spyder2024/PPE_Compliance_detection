# PaperMorph Storyboard — Manufacturing Lab PPE Compliance Explainer

- **Target Output:** `05_explainer_video/PPE_Compliance_Explainer.mp4` (`1920x1080`, `30 FPS`, `~3.5 min`, `-16 LUFS` stereo AAC + `.srt` captions)
- **Ground Truth:** `04_report/COEP_End_Semester_PPE_Report.pdf` & `04_report/main.tex` (zero fabricated numbers)

| Scene | Time Target | Visual Assets | Core Takeaway & Verified Numbers |
| :--- | :--- | :--- | :--- |
| **1. Title & Hook** | 0:00–0:20 | `coep_logo.png` | COEP Mechanical Engineering B.Tech capstone; 20–40 student machine shop supervision challenge. |
| **2. Why Naive PPE Detectors Fail** | 0:20–0:45 | Animated 3-card breakdown | 1-frame flicker alert storms, waist-up false `missing_safety_shoes` alarms, unblurred face privacy risk. |
| **3. 6-Source Dataset & 10-Class Taxonomy** | 0:45–1:15 | `fig_3_3_dataset_samples.png`, `fig_3_1_dataset_splits.png` | 36,460 raw -> 14,592 unique images (80/10/10); 4 Visibility Anchors + 6 Lab PPE classes; Mendeley excluded. |
| **4. 2-Teacher Pseudo-Labeling** | 1:15–1:40 | `fig_3_2_pseudo_labeling.png` | Teacher A (SH17) + Teacher B (Lab Apron, 0.977 val AP@0.5) add +7,089 train-only boxes (80,943 -> 88,032); 100% human val/test. |
| **5. Visibility Gate & 2.0s Hysteresis** | 1:40–2:10 | Animated 3-state diagram + `fig_6_5_ablation_reduction.png` | `COMPLIANT`/`VIOLATION`/`NOT_VISIBLE`, 15 px edge guard, 0.15–0.85 apron torso overlap, strict OR, 2.0 s (75%) hysteresis -> **98.24% alert reduction** (2,616 -> 46). |
| **6. Edge Architecture, Blur & Dual Mode** | 2:10–2:40 | `fig_4_1_architecture.png`, `fig_5_4_privacy_blur_overlay.png`, `fig_4_2_deployment_topology.png` | Drop-oldest ring buffer, 4 FPS pacing, `51x51` Gaussian face blur + upper-25% fallback, 48 h TTL, Local RTX 3050 vs. Cloud + Zero-GPU Lab Agent. |
| **7. Real-Time React Command Center** | 2:40–3:05 | `fig_5_1_dashboard_overview.png`, `fig_5_2_incident_triage.png`, `fig_5_3_analytics_audit.png` | Dual bays (`lathe_bay_01` + on-demand `live_camera_01`), WebSocket alerts, offline chime, bulk triage/clear, Recharts + CSV export, zero ML in browser. |
| **8. Verified Results & RTX 3050 Benchmarks** | 3:05–3:30 | `fig_6_4_per_class_metrics.png`, `crop_confusion_matrix_normalized.png` | `0.7004 mAP@0.5`, `0.5001 mAP@0.5:0.95`, `0.9150 apron_coat`, `0.9049 welding_helmet`, `0.8550 gloves`, `0.7295 safety_glasses`; `63.50 FPS` FP32 / `56.76 FPS` FP16 (`71.3 MB` VRAM); `25/25` unit tests. |
| **9. Future Scope & Closing** | 3:30–3:50 | 4 roadmap cards + `coep_logo.png` | COEP `Model 2` & `Apd 300`, TensorRT FP16, Async Qwen2.5-VL gate, ESP32/MQTT lab beacon; Team & Guide Dr. S. S. Mohite credits. |
