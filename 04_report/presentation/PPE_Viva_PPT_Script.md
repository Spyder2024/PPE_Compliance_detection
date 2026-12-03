# Final-Year B.Tech Viva Presentation Script (Canva MCP Blueprint)

**Deck Title:** Real-Time PPE Compliance Monitoring Using Object Tracking and Visibility-Aware Video Analytics  
**Source of Truth:** `04_report/main.tex` & `04_report/COEP_End_Semester_PPE_Report.pdf` (100% verified metrics; zero fabricated claims)

---

## Part 1 — Global Presentation Brief & Canva Visual Style Guide

### 1.1 Academic & Presenter Metadata
- **Institution:** Department of Mechanical Engineering, COEP Technological University, Pune
- **Degree:** Bachelor of Technology in Robotics and Artificial Intelligence (6-Credit Final-Year Project)
- **Date:** December, 2026
- **Project Guide:** Dr. S. S. Mohite
- **Team Members (4 Presenters — Target Duration: 15–18 minutes):**
  - **More Kshitij** (`MIS-612302037`) — Slides 1–5 (Motivation, Problem Statement, Evolution, Objectives)
  - **Patadiya Vishesh** (`MIS-612302042`) — Slides 6–10 (Literature, 6-Source Dataset, 2-Teacher Pseudo-Labeling, Architecture & Dual Topology)
  - **Tanpure Anushka** (`MIS-612302062`) — Slides 11–14 (Visibility-Aware Logic, React Command Center, Privacy/Security Audit, Test Results)
  - **Waghchaure Saraswati** (`MIS-612302067`) — Slides 15–18 (Error Analysis, RTX 3050 Benchmarks & Ablation, Conclusions/Future Scope, Live Demo & Q&A)

### 1.2 Canva Visual Style Specification (16:9 Widescreen — Projector-Optimized)
- **Aspect Ratio:** `16:9` Widescreen (`1920 x 1080 px` / `13.333 x 7.5 in`).
- **Canvas Background:** Crisp White (`#FFFFFF`) or Light Cool Gray (`#F8FAFC`) — never pitch black, ensuring high contrast on bright classroom and auditorium projectors.
- **Color Palette:**
  - **Primary Accent (Headers, Bars, Structural Anchors):** Deep COEP Navy (`#1E3A5F`)
  - **Secondary Accent (Compliant Metrics, Highlights):** Industrial Teal (`#0D9488`)
  - **Alert Accent (Violations, Failure Modes — use sparingly):** Alert Crimson (`#DC2626`)
  - **Body Text & Subtle Borders:** Slate Dark (`#0F172A`), Slate Muted (`#475569`), Light Hairline (`#CBD5E1`)
- **Typography:**
  - **Slide Titles & Section Headers:** `Montserrat` Bold or `Inter` Bold (`28–34 pt`) in Deep COEP Navy (`#1E3A5F`).
  - **Body Bullets & Table Cells:** `Inter` Regular or `Open Sans` Regular (`15–18 pt`) in `#0F172A`.
  - **Metrics, Class Names, Endpoints & CLI Commands:** `JetBrains Mono` Medium (`13–15 pt`).
- **Mandatory COEP Logo Placement (`04_report/assets/coep_logo.png`):**
  - **Slide 1 (Title Slide) & Slide 18 (Thank You / Q&A):** Prominent official crest (`1.8–2.2 in` height), centered or clean top-left anchor.
  - **Slides 2–17 (All Content Slides):** Subtle, clean corner mark at **top-right (`0.75–0.85 in` height)** with `0.35 in` outer margin and slide number at bottom-right.
- **Slide Density & Readability Guardrails:**
  - Maximum **3–5 concise bullets per slide** (`<= 12–15 words` per bullet).
  - Highlight key numbers inside **large KPI callout cards** (`28–36 pt` bold numerals).
  - Zero paragraph walls; maintain at least **25–30% open whitespace** per slide.
  - Add a subtle `1 pt` `#CBD5E1` border around light-mode dashboard screenshots so UI edges stay crisp against the white slide canvas.

---

## Part 2 — Exact 18-Slide Plan

---

### Slide 1 — "Real-Time PPE Compliance Monitoring System"
- **Goal:** Establish academic identity, project scope, team credentials, and institutional branding immediately.
- **Layout Specification:** Clean executive title slide with a vertical Deep COEP Navy (`#1E3A5F`) left accent bar (`0.4 in`), prominent COEP crest top-left, bold 2-line project title, compact 2x2 presenter grid with MIS numbers, and Guide/Department footer strip.
- **On-Slide Content (Exact Copy):**
  - **Title:** Real-Time PPE Compliance Monitoring Using Object Tracking and Visibility-Aware Video Analytics
  - **Subtitle:** B.Tech Project Viva — Robotics and Artificial Intelligence
  - **Presenters:**
    - More Kshitij (`MIS-612302037`) | Patadiya Vishesh (`MIS-612302042`)
    - Tanpure Anushka (`MIS-612302062`) | Waghchaure Saraswati (`MIS-612302067`)
  - **Guide:** Dr. S. S. Mohite
  - **Institution:** Department of Mechanical Engineering, COEP Technological University, Pune | December, 2026
- **Visual / Asset Mapping:**
  - `04_report/assets/coep_logo.png` (Prominent, `2.0 in` height, top-left or centered above institution line)
- **Speaker Notes:**
  Good morning/afternoon respected examiners and Dr. Mohite. We are presenting our 6-credit Final-Year B.Tech project on Real-Time PPE Compliance Monitoring Using Object Tracking and Visibility-Aware Video Analytics, built for university and industrial manufacturing workshops. Over the next 16 minutes, we will walk through the workshop safety problem, our 6-source 10-class dataset and 2-teacher pseudo-labeling pipeline, our visibility-aware tracking architecture, our held-out benchmarks on an RTX 3050, and a live demonstration.
  - *Anticipated Examiner Q:* Why focus specifically on indoor manufacturing workshops instead of construction sites?
  - *1-Sentence Answer:* Existing public PPE systems target outdoor hardhats and vests, whereas university machine shops and welding bays require indoor lab coats, safety glasses, gloves, shoes, and welding helmets under strict campus privacy constraints.
- **Transition:** Let us start with why continuous PPE monitoring matters inside active university machine shops.

---

### Slide 2 — "Background & Industrial Safety Motivation"
- **Goal:** Show why manual PPE supervision fails in 20–40 student university workshops and why edge CCTV analytics is needed.
- **Layout Specification:** 2-column split (55% left: 4 crisp icon-led bullets; 45% right: 3 stacked KPI / hazard callout cards in Navy & Teal).
- **On-Slide Content (Exact Copy):**
  - **Active Workshop Hazards:** CNC turning centers, conventional lathes, milling, surface grinders, and arc-welding booths.
  - **Regulatory Mandate:** OSHA 29 CFR 1910 Subpart I requires task-specific glasses, aprons/coats, gloves, shoes, welding helmets, and earmuffs.
  - **Supervision Bottleneck:** COEP Mechanical lab sessions host **20–40 students** across multiple bays simultaneously.
  - **Edge Vision Opportunity:** Reuse existing CCTV feeds on a commodity **RTX 3050 (6 GB VRAM)** for continuous real-time auditing.
  - **Callout Cards (Right):**
    - `20–40` Students per practical batch
    - `6` Mandatory lab PPE classes tracked
    - `< 1.5 GB` Target edge VRAM budget
- **Visual / Asset Mapping:**
  - `04_report/assets/coep_logo.png` (Top-right corner mark, `0.8 in`)
  - Clean Canva vector icons for CNC/welding hazard, safety goggles, and CCTV edge camera
- **Speaker Notes:**
  In COEP's Mechanical Engineering workshops, students operate lathes, milling machines, grinders, and arc-welding booths next to rotating spindles, hot swarf, and UV arcs. Instructors brief every batch before class, but one faculty member cannot keep continuous line-of-sight on 20 to 40 students across multiple bays. Even a 10-second lapse, like lifting safety glasses near a spinning chuck, causes preventable injuries. Edge computer vision lets us audit existing CCTV feeds automatically on a single RTX 3050 workstation.
  - *Anticipated Examiner Q:* Does this system replace the laboratory instructor?
  - *1-Sentence Answer:* No, it acts as a continuous decision-support assistant that surfaces verified alerts so instructors can intervene faster.
- **Transition:** Turning an offline detector into a dependable campus monitor, however, runs into five specific engineering challenges.

---

### Slide 3 — "Problem Statement: 5 Core Engineering Challenges"
- **Goal:** Convince the examiner that naive frame-level YOLO deployment fails in real labs for five concrete reasons.
- **Layout Specification:** 5-card horizontal/grid matrix (2 cards top row + 3 cards bottom row) with Alert Crimson (`#DC2626`) numbered badges (`01`–`05`).
- **On-Slide Content (Exact Copy):**
  - **01 | Alert Storms:** Fluorescent flicker and 1-frame occlusions trigger dozens of duplicate alerts per minute.
  - **02 | Partial-Body Crops:** Waist-up lathe views hide feet, causing naive detectors to spam false `missing_safety_shoes` alarms.
  - **03 | Domain & Label Bias:** Public datasets favor outdoor hardhats/vests and omit cross-dataset classes (`lab_coat` vs. `face`).
  - **04 | Campus Privacy Risk:** Storing unblurred student faces or using biometric Re-ID violates Privacy by Design.
  - **05 | Mixed Lab Hardware:** Workshops vary between RTX 3050 workstations and zero-GPU classroom PCs with USB webcams.
- **Visual / Asset Mapping:**
  - `04_report/assets/coep_logo.png` (Top-right corner mark, `0.8 in`)
- **Speaker Notes:**
  During early prototyping, we found five reasons why dropping a raw YOLO model onto a lab camera fails immediately. First, single-frame flicker causes alert storms that instructors quickly mute. Second, waist-up camera angles hide students' feet and trigger constant false shoe alarms. Third, public datasets suffer from outdoor construction bias and missing cross-dataset annotations. Fourth, university labs require strict face anonymization with zero facial recognition, and fifth, not every classroom has a local GPU.
  - *Anticipated Examiner Q:* Which of these five issues caused the most false positives in practice?
  - *1-Sentence Answer:* Single-frame flicker and waist-up camera crops were the top two false-alarm drivers, which we solved via visibility gating and 2.0 s hysteresis.
- **Transition:** Next, let us trace how our project evolved from the mid-semester prototype to solve all five challenges.

---

### Slide 4 — "Project Evolution: Mid-Semester to End-Semester"
- **Goal:** Show disciplined engineering iteration and faculty-feedback responsiveness across both semesters.
- **Layout Specification:** Top 65%: Full-width Gantt timeline figure (`fig_1_1_timeline.png`); Bottom 35%: 2-column Before vs. After comparison strip (Mid-Sem vs. End-Sem).
- **On-Slide Content (Exact Copy):**
  - **Mid-Semester Exploration (Retired):**
    - UCF-Crime MIL anomaly study + MobileNetV2 road-accident CNN (`73.0%` acc, `0.8266` ROC-AUC on 891 frames).
    - 11-class Construction-PPE baseline (`48.7 FPS`, 1,416 images, rigid 15-frame counter, Streamlit UI).
  - **End-Semester Production System (Active):**
    - 3-part monorepo (`01_dataset/`, `02_model_training/`, `03_deployment/`), single PyTorch/Ultralytics runtime.
    - 6-source 10-class corpus (`14,592` imgs), 2-teacher pseudo-labeling, visibility-gated hysteresis, face blur, FastAPI WAL + React UI.
- **Visual / Asset Mapping:**
  - `04_report/assets/figures/fig_1_1_timeline.png` (Main visual, 90% slide width)
  - `04_report/assets/coep_logo.png` (Top-right corner mark, `0.8 in`)
- **Speaker Notes:**
  This timeline summarizes our transition across both semesters. In the mid-semester phase, we explored UCF-Crime anomaly detection, a MobileNetV2 road-accident classifier at 73% accuracy, and an 11-class construction PPE baseline on Streamlit. Following faculty review, we retired the road-accident track and outdoor construction classes, reorganized into a clean three-part monorepo on a single vision runtime, and rebuilt the entire system specifically for indoor machining and welding laboratories.
  - *Anticipated Examiner Q:* Why did you retire the MobileNetV2 road-accident classifier?
  - *1-Sentence Answer:* It operated on single frames without object localization and ran a second runtime context, whereas our faculty review prioritized focused, deployable workshop PPE compliance.
- **Transition:** This focused end-semester rebuild was governed by four verifiable engineering objectives.

---

### Slide 5 — "Project Objectives & Operational Scope"
- **Goal:** Clearly anchor the four project objectives that will be verified in the Results and Conclusions slides.
- **Layout Specification:** 4 numbered horizontal objective strips (Left 70%) + vertical Scope & Zero-Fabrication Boundary callout box (Right 30%).
- **On-Slide Content (Exact Copy):**
  - **Obj 1 — Dataset & Pseudo-Labeling:** Unify 6 PPE datasets (SHA-256 dedup) into a 10-class schema via train-only 2-teacher pseudo-labeling.
  - **Obj 2 — Real-Time Visibility-Aware Engine:** Train YOLO26s + ByteTrack with hazard ROIs, visibility gating, expanded torso overlap, and 2.0 s (75%) hysteresis.
  - **Obj 3 — Privacy & Audited Console:** Enforce pre-write `51x51` face blur, `X-API-Key` auth, 48 h TTL, SQLite WAL, and zero-ML React UI.
  - **Obj 4 — Dual Deployment Verification:** Verify Local RTX 3050 and Cloud + Zero-GPU Agent via held-out metrics, benchmarks, and unit tests.
  - **Scope Boundary (Right Box):**
    - **In Scope:** Indoor CNC, lathe, milling, fabrication, and welding bays.
    - **Future Scope (Unfabricated):** COEP live-footage fine-tuning (`Model 2`) and `Apd 300` OOD benchmark.
- **Visual / Asset Mapping:**
  - `04_report/assets/coep_logo.png` (Top-right corner mark, `0.8 in`)
- **Speaker Notes:**
  Four concrete objectives guided our end-semester work: curating a sanitized 10-class dataset with 2-teacher pseudo-labeling, building a real-time visibility-aware tracking engine, enforcing privacy-by-design storage with an audited React console, and verifying both local and cloud deployment modes. We also enforce strict zero-fabrication reporting: campus-specific fine-tuning for Model 2 and the Apd 300 out-of-distribution test are architected in the repository and explicitly marked as future work pending staged COEP footage.
  - *Anticipated Examiner Q:* Why keep `Model 2` and `Apd 300` out of the current metrics?
  - *1-Sentence Answer:* We only report measurements from executed runs saved in `02_model_training/reports/`, avoiding any placeholder or estimated numbers.
- **Transition:** Before designing our architecture, we surveyed prior detection, tracking, and PPE literature to pinpoint the exact gaps.

---

### Slide 6 — "Literature Review & Research Gaps"
- **Goal:** Position our system rigorously against prior peer-reviewed works and highlight the four unresolved gaps.
- **Layout Specification:** Compact 6-row styled comparison table (Top 70%, Navy header, alternating light rows, Teal highlighted bottom row for Proposed System) + 4 compact gap pills at bottom (30%).
- **On-Slide Content (Exact Copy):**

| Author (Year) | Method / Dataset | Key Result | Gap Addressed by Our System |
| :--- | :--- | :--- | :--- |
| Redmon et al. (2016) / Jocher et al. (2026) | Single-stage YOLO / YOLO26 | 45+ FPS real-time detection | Base detector; lacks tracking, PPE rules & privacy. |
| Wojke et al. (2017) vs. Zhang et al. (2022) | DeepSORT (Re-ID) vs. ByteTrack | 80.3 MOTA (ByteTrack, no Re-ID) | ByteTrack gives anonymous IDs without biometric Re-ID. |
| Nath et al. (2020) / Delhi et al. (2020) | YOLOv3 + Rules (Pictor-v3 / Site) | 72.3% mAP / 96% prec. | Construction-only; no lab coats, hysteresis, or blur. |
| Chen & Demachi (2020) | YOLOv3 + Geometry (Decomm.) | 85.4% mAP | No sliding-window hysteresis or TTL privacy storage. |
| Ahmad et al. (2024) | YOLOv8/v9 on SH17 (8,099 imgs) | 70.9%+ mAP@0.5 | Has body anchors, lacks indoor `apron_coat`. |
| **Proposed System (2026)** | **YOLO26s + ByteTrack + IoA (14,592 imgs)** | **0.7004 mAP@0.5, 63.5 FPS, -98.24% alerts** | **Visibility gate, 2-teacher bridge, blur, Local/Cloud.** |

  - **4 Core Gaps Solved:** `Visibility-Gated 3-State Logic` | `Cross-Dataset Annotation Bridge` | `Sliding-Window Hysteresis` | `Integrated Pre-Write Privacy`
- **Visual / Asset Mapping:**
  - `04_report/assets/coep_logo.png` (Top-right corner mark, `0.8 in`)
- **Speaker Notes:**
  Our literature review spans single-stage detectors from YOLOv1 through YOLO26, multi-object trackers, PPE compliance papers, and Privacy by Design. Comparing DeepSORT and ByteTrack was decisive: ByteTrack achieves 80.3 MOTA using pure IoU cascades without a biometric Re-ID CNN, saving VRAM and protecting student privacy. Similarly, while SH17 provides body-part anchors, it lacks indoor lab coats, and prior PPE systems omit temporal hysteresis and pre-write face blurring.
  - *Anticipated Examiner Q:* Why choose ByteTrack over DeepSORT when workers cross paths?
  - *1-Sentence Answer:* DeepSORT extracts visual appearance embeddings that increase VRAM and create biometric privacy risks, whereas ByteTrack recovers occluded tracks geometrically via low-confidence box association.
- **Transition:** Addressing the cross-dataset label gap started with curating our unified 6-source, 10-class dataset.

---

### Slide 7 — "6-Source Dataset Curation & 10-Class Taxonomy"
- **Goal:** Show the scale, cleanliness, and intentional taxonomy design of the 14,592-image corpus.
- **Layout Specification:** Top KPI banner (4 metrics) + 2-column split (Left 52%: `fig_3_1_dataset_splits.png`; Right 48%: `fig_3_3_dataset_samples.png` + compact 10-class taxonomy pill box).
- **On-Slide Content (Exact Copy):**
  - **KPI Strip:** `36,460` Raw Scanned | `14,592` Unique Kept | `11,675 / 1,460 / 1,457` Stratified 80/10/10 | `10` Canonical Classes
  - **4 Anatomical Visibility Anchors (IDs 0–3):** `person`, `face`, `hands`, `foot`
  - **6 Lab PPE Classes (IDs 4–9):** `safety_glasses`, `apron_coat`, `gloves`, `safety_shoes`, `welding_helmet`, `earmuffs`
  - **Excluded Sources:** Mendeley (`zkzghjvpn2`, construction-only) and `spearpath/ppe-2` (auth-gated / unlabeled) dropped deliberately.
- **Visual / Asset Mapping:**
  - `04_report/assets/figures/fig_3_1_dataset_splits.png` (Left panel)
  - `04_report/assets/figures/fig_3_3_dataset_samples.png` (Right panel)
  - `04_report/assets/coep_logo.png` (Top-right corner mark, `0.8 in`)
- **Speaker Notes:**
  We scanned 36,460 raw images across six curated sources: SH17, PPE by Laboratory, PPE Detection UA, Masters Lab PPE, PPE-Welding, and a seed-42 subsample of Kaggle PPE v1. We explicitly excluded Mendeley because it only contains outdoor hardhats and vests, and stripped construction-only classes like vests and helmets. Every kept image was stratified 80/10/10 per source into 14,592 unique images mapped to 4 anatomical anchors and 6 manufacturing PPE classes.
  - *Anticipated Examiner Q:* Why include `face`, `hands`, and `foot` as separate classes?
  - *1-Sentence Answer:* They act as visibility anchors that gate compliance checks when body parts are occluded, and `face` directly drives our pre-write Gaussian privacy blur.
- **Transition:** Merging six heterogeneous sources still left cross-dataset missing annotations, which we solved with sanitization and 2-teacher pseudo-labeling.

---

### Slide 8 — "Sanitization & 2-Teacher Bidirectional Pseudo-Labeling"
- **Goal:** Demonstrate zero-leakage data hygiene and how bidirectional train-only pseudo-labeling fixed partial-annotation bias.
- **Layout Specification:** 2-column split (Left 45%: 4 crisp sanitization & teacher bullets; Right 55%: `fig_3_2_pseudo_labeling.png`).
- **On-Slide Content (Exact Copy):**
  - **Deterministic Sanitization:** `36,161` polygons converted to boxes; `710` SHA-256 duplicates, `41` degenerate boxes, and `49` intra-image duplicates removed.
  - **Teacher A (`teacher_a_sh17.pt`):** Trained on SH17 train split; projected missing `person`, `face`, `hands`, `safety_shoes`, `safety_glasses` onto 5,282 non-SH17 train images.
  - **Teacher B (`teacher_b_apron.pt`):** Trained on lab/apron splits (**0.977 val AP@0.5**); projected missing `apron_coat` onto 1,730 non-lab train images.
  - **Strict Leak-Free Rule:** `conf >= 0.65`, `IoU < 0.45`, **train split only** (`+7,089` boxes: `80,943 -> 88,032`); val/test remain **100% human ground truth**.
- **Visual / Asset Mapping:**
  - `04_report/assets/figures/fig_3_2_pseudo_labeling.png` (Right panel)
  - `04_report/assets/coep_logo.png` (Top-right corner mark, `0.8 in`)
- **Speaker Notes:**
  Before training, our merge pipeline converted 36,161 polygon masks into tight bounding boxes and eliminated 710 cross-source SHA-256 duplicates to prevent train-test leakage. Because SH17 lacks lab coats and lab datasets lack faces and shoes, we trained two specialized YOLO26n teachers exclusively on training splits. Teacher A and Teacher B added 7,089 high-confidence boxes to the training split only, raising total instances to 88,032 while keeping validation and test splits 100% untouched human labels.
  - *Anticipated Examiner Q:* How did you guarantee pseudo-labeling did not inflate your test mAP?
  - *1-Sentence Answer:* Both teachers were trained strictly on training splits and applied only to `labels/train`, leaving all 1,460 validation and 1,457 test labels completely unmodified.
- **Transition:** With a clean 10-class dataset in place, let us examine how our real-time edge architecture runs without blocking the frame loop.

---

### Slide 9 — "Deterministic Edge Hot Path & Async Architecture"
- **Goal:** Explain how decoupling the 4 FPS vision hot path from async persistence, alerts, and UI prevents latency stalls.
- **Layout Specification:** Top 62%: Full-width crisp diagram (`fig_4_1_architecture.png`); Bottom 38%: 3 concise architectural callout cards.
- **On-Slide Content (Exact Copy):**
  - **Hot Path (`edge_worker/`):** Drop-oldest ring buffer (`maxsize=1`), 4 FPS pacing, YOLO26s + ByteTrack, Compliance Engine, Pre-Write `51x51` Gaussian Blur.
  - **Durable Async Backend (`backend/`):** FastAPI (`:8000`) with `X-API-Key`, SQLite WAL (`busy_timeout=5000`), bounded `DiskRetryQueue` (1,000 entries / 2 MiB), Telegram alerts.
  - **Zero-ML Thin Frontend (`frontend/`):** React + TypeScript (`:8501`) receiving live `WS /ws/events` and blurred MJPEG (`:8001/stream/{id}`) with zero OpenCV/PyTorch imports.
- **Visual / Asset Mapping:**
  - `04_report/assets/figures/fig_4_1_architecture.png` (Main visual, 94% slide width)
  - `04_report/assets/coep_logo.png` (Top-right corner mark, `0.8 in`)
- **Speaker Notes:**
  Real-time video analytics fails when network requests or database locks block the inference loop. We strictly separate a deterministic edge hot path from asynchronous backend services. A dedicated capture thread feeds a drop-oldest ring buffer of size 1 so the worker never processes stale frames, paces inference at 4 FPS per bay, and applies Gaussian face blur before any JPEG hits disk or MJPEG. Confirmed violations post asynchronously to FastAPI with SQLite WAL persistence and a bounded disk retry queue.
  - *Anticipated Examiner Q:* What happens if the FastAPI backend restarts while the edge worker is running?
  - *1-Sentence Answer:* Confirmed events spill safely into a bounded JSONL `DiskRetryQueue` (capped at 1,000 entries / 2 MiB) and flush automatically once the API recovers.
- **Transition:** Crucially, this exact vision pipeline runs in two deployment topologies for both GPU workstations and CPU-only classrooms.

---

### Slide 10 — "Dual Deployment Topology: Local PC vs. Cloud GPU"
- **Goal:** Highlight practical campus deployability across both GPU-equipped workshops and zero-GPU classrooms.
- **Layout Specification:** Top 60%: Full-width topology diagram (`fig_4_2_deployment_topology.png`); Bottom 40%: 2 side-by-side comparison cards (`Method 1: Local PC` vs. `Method 2: Cloud + Lab Agent`).
- **On-Slide Content (Exact Copy):**
  - **Method 1 — Local PC Server (`DEPLOYMENT_MODE=local`):**
    - One-command launcher (`start_local.ps1` / `run_local_server.py`) on Windows 11 + RTX 3050 6 GB.
    - Runs FastAPI (`:8000`), Edge Worker (`:8001`), and React UI (`:8501`) against local webcams (`CAP_DSHOW`) or RTSP/MP4.
  - **Method 2 — Cloud GPU + Zero-GPU Lab Agent (`DEPLOYMENT_MODE=cloud`):**
    - Lightweight `capture_agent/agent.py` needs only OpenCV + WebSockets (**zero PyTorch/CUDA**).
    - Streams JPEG frames over authenticated `wss://.../ws/ingest/{id}` behind Caddy TLS into `CloudIngestBuffer`.
- **Visual / Asset Mapping:**
  - `04_report/assets/figures/fig_4_2_deployment_topology.png` (Main visual, 94% slide width)
  - `04_report/assets/coep_logo.png` (Top-right corner mark, `0.8 in`)
- **Speaker Notes:**
  Not every university classroom has a dedicated NVIDIA GPU, so we engineered dual deployment modes sharing the exact same `process_frame_sync()` pipeline. Method 1 launches the full stack locally on a Windows 11 RTX 3050 workstation with a single command. Method 2 runs a zero-GPU capture agent on any basic classroom PC using only OpenCV and WebSockets, streaming frames securely over Caddy WSS TLS to a remote cloud GPU server.
  - *Anticipated Examiner Q:* How does Method 2 avoid network congestion on campus Wi-Fi?
  - *1-Sentence Answer:* The capture agent paces frames to 4 FPS at JPEG quality 75 before upload, and the cloud receiver uses a drop-oldest buffer of size 1.
- **Transition:** Now let us look inside the mathematical compliance engine that eliminates waist-up false alarms and alert storms.

---

### Slide 11 — "Visibility-Aware Compliance & Temporal Hysteresis"
- **Goal:** Clearly convey the mathematical novelty: 3-state visibility gating, expanded torso overlap, strict OR logic, and 2.0 s hysteresis.
- **Layout Specification:** 2-column visual flow (Left 50%: 3-State Gate + Anatomical Zones diagram/cards; Right 50%: 2 clean math callout blocks for Overlap & Hysteresis).
- **On-Slide Content (Exact Copy):**
  - **3-State Visibility Gate (`S_r(k, t)`):**
    - `COMPLIANT` (Green): PPE matched in anatomical sub-zone `Z_r(B_p)`.
    - `NOT_VISIBLE` (Gray): Edge-clipped (`15 px` margin) or anatomical anchor (`face`/`hands`/`foot`) absent — **skipped, never alerts**.
    - `VIOLATION` (Red): Anchor visible and required PPE absent.
  - **Expanded Torso Overlap (`apron_coat`):**
    - Zone expanded to `0.15–0.85 h_p` using `Overlap_min(B_d, Z_coat) >= 0.25` at `conf >= 0.25` (fixes full-length lab coat false alarms).
    - Compact PPE uses `IoA(B_d, Z_r) >= 0.30`.
  - **Strict Logical `OR` + Sliding-Window Hysteresis:**
    - Each required PPE item evaluated independently; confirms alert only when `|W| >= 4`, `span >= 1.0 s`, violation ratio `>= 75%` over `W = 2.0 s`, and `60 s` per-track cooldown.
- **Visual / Asset Mapping:**
  - `04_report/assets/coep_logo.png` (Top-right corner mark, `0.8 in`)
  - Clean Canva vector/diagram showing a person box divided into Head (`0–30%`), Expanded Torso (`15–85%`), and Foot (`75–100%`) zones
- **Speaker Notes:**
  Instead of binary present-or-missing logic, our compliance engine outputs three states: COMPLIANT, NOT_VISIBLE, and VIOLATION. If a student's feet are cropped within 15 pixels of the bottom edge or no foot anchor is seen, safety shoes resolve to NOT_VISIBLE and are skipped rather than triggering a false alarm. During live testing, full-length lab coats triggered false missing-apron alerts under a rigid waist crop, so we expanded the apron zone to 15–85% of person height with minimum-area overlap >= 0.25. Finally, strict logical OR checks feed a 2.0-second sliding window requiring 75% violation ratio and a 60-second cooldown.
  - *Anticipated Examiner Q:* Why use a 75% sliding-window ratio instead of 15 consecutive frames?
  - *1-Sentence Answer:* A single 1-frame glare drop resets a consecutive counter to zero, whereas a 75% time-indexed window tolerates isolated drops while rejecting transient flicker.
- **Transition:** All verified violations stream in real time into our React Command Center.

---

### Slide 12 — "Real-Time React Command Center & Dual Camera Bays"
- **Goal:** Showcase the polished, production-ready operator console across all three live tabs.
- **Layout Specification:** 3-panel visual gallery (Top-left: `fig_5_1_dashboard_overview.png`; Top-right: `fig_5_2_incident_triage.png`; Bottom-left: `fig_5_3_analytics_audit.png`; Bottom-right: 4 crisp feature bullets). Every screenshot framed with `1 pt` `#CBD5E1` border.
- **On-Slide Content (Exact Copy):**
  - **Tab 1 — Operations Overview:** Live telemetry bar (`FPS`, `INFER`, `VRAM`, `SQLite WAL`, `MODEL universal_v2_best.pt · 10 cls`), 4 KPI cards, offline Web Audio dual-tone chime, and dual bays (`lathe_bay_01` + on-demand `live_camera_01`).
  - **Tab 2 — Incident Triage Feed:** Camera/violation/status filters, `Track_ID` search, keyboard shortcuts (`J/K/A/F/R`), blurred lightbox, atomic Bulk Triage & Delete/Clear All.
  - **Tab 3 — Compliance Analytics & Audit:** Lazy-loaded Recharts breakdowns (`13.45 kB` gzipped initial bundle), Shift Audit Summary, and formula-safe CSV export.
- **Visual / Asset Mapping:**
  - `04_report/assets/figures/fig_5_1_dashboard_overview.png` (Top-left, bordered)
  - `04_report/assets/figures/fig_5_2_incident_triage.png` (Top-right, bordered)
  - `04_report/assets/figures/fig_5_3_analytics_audit.png` (Bottom-left, bordered)
  - `04_report/assets/coep_logo.png` (Top-right corner mark, `0.8 in`)
- **Speaker Notes:**
  These three screenshots are live captures of our React + TypeScript Command Center. Operations Overview shows real-time GPU telemetry, the active v2 10-class model pill, an offline Web Audio chime, and side-by-side bays with an on-demand webcam toggle so the camera stays released until needed. Incident Triage pairs every anonymized Track ID with its pre-blurred snapshot and atomic bulk acknowledge, resolve, or clear controls. Compliance Analytics lazy-loads Recharts charts, keeping the initial bundle at just 13.45 kB gzipped.
  - *Anticipated Examiner Q:* Why build a thin React frontend instead of keeping Streamlit?
  - *1-Sentence Answer:* Streamlit reruns the entire Python script on interactions and risks mixing UI state with OpenCV/PyTorch, whereas React consumes pure WebSocket/REST JSON with zero ML imports.
- **Transition:** Equally important to usability is proving that student privacy and API security hold at every boundary.

---

### Slide 13 — "Privacy-by-Design & Source-Level Security Audit"
- **Goal:** Demonstrate institutional campus readiness through pre-write face anonymization and 8 verified security fixes.
- **Layout Specification:** 2-column split (Left 44%: `fig_5_4_privacy_blur_overlay.png` with `1 pt` border + 2 privacy callouts; Right 56%: Compact 8-row Security Audit remediation table).
- **On-Slide Content (Exact Copy):**
  - **Mandatory Privacy Controls (Left):**
    - Zero facial recognition; anonymous ByteTrack `Track_ID`s only.
    - Pre-write `51x51` Gaussian face blur (with upper-25% person-box fallback) + **48-hour automatic TTL cleanup**.
  - **8/8 Remediated Audit Findings (`SECURITY_PRIVACY_AUDIT.md`, Right):**
    - `SEC-01` (High): Constant-time `X-API-Key` (`hmac.compare_digest`) on mutating & WS ingest routes.
    - `SEC-02` (High): `.jpg/.jpeg` allowlist + symlink & path-traversal jail on `/api/evidence`.
    - `SEC-03` (Med): `sanitize_csv_cell()` neutralizing CSV formula injection (`=`, `+`, `-`, `@`).
    - `SEC-04` (Med): `redact_rtsp_url()` masking embedded credentials as `***:***@`.
    - `SEC-05` (Med): Explicit `ALLOWED_ORIGINS` CORS + sanitized HTTP 500 handler.
    - `STG-01` (Med): Bounded `DiskRetryQueue` (1,000 entries / 2 MiB) + `.gitignore` hygiene.
    - `SEC-06` (Med): Non-root Docker `appuser`, read-only weights (`:ro`), `127.0.0.1` bindings.
    - `PRV-01` (Low): 6-hour background TTL cleanup in FastAPI lifespan + CLI retention script.
- **Visual / Asset Mapping:**
  - `04_report/assets/figures/fig_5_4_privacy_blur_overlay.png` (Left panel, bordered)
  - `04_report/assets/coep_logo.png` (Top-right corner mark, `0.8 in`)
- **Speaker Notes:**
  Before finalizing deployment, we ran a source-level security and privacy audit across every backend route, egress path, and Dockerfile. As shown on the left, `anonymize_frame()` applies a 51x51 Gaussian blur to every detected face—and falls back to blurring the upper 25% of any person box—before any frame is written to disk, streamed over MJPEG, or sent to Telegram. On the right, all 8 identified audit findings—including constant-time API key auth, path-traversal jailing, CSV formula sanitization, and 48-hour automated TTL cleanup—were fixed and covered by unit tests.
  - *Anticipated Examiner Q:* What if the face detector misses a student's profile view?
  - *1-Sentence Answer:* Our upper-25% person-box fallback automatically blurs the head region whenever a `person` box lacks an overlapping `face` detection.
- **Transition:** Next, let us examine our held-out test accuracy on all 1,457 unseen human-labeled test images.

---

### Slide 14 — "Held-Out Test Results & Model Progression"
- **Goal:** Present verified Model 1 v2 detection accuracy and localization improvement over v1 cleanly.
- **Layout Specification:** Top 4-card KPI strip (`0.7004 mAP@0.5`, `0.5001 mAP@0.5:0.95`, `0.9150 apron_coat`, `0.9049 welding_helmet`) + 2-column bottom split (Left 52%: `fig_6_4_per_class_metrics.png`; Right 48%: `crop_results.png` + mini v1 vs. v2 delta note).
- **On-Slide Content (Exact Copy):**
  - **Headline v2 Held-Out Test Metrics (1,457 Unseen Images, 100% Human Labels):**
    - **mAP@0.5:** `0.7004` | **mAP@0.5:0.95:** `0.5001` (`+0.0166` box localization gain over v1 `0.4835`)
    - **Precision:** `0.7518` | **Recall:** `0.6826` | **Macro F1:** `0.7155`
  - **Top Operational Classes (AP@0.5 / F1):**
    - `apron_coat`: **0.9150** / `0.8672` | `welding_helmet`: **0.9049** / `0.8397`
    - `gloves`: **0.8550** / `0.8274` | `hands`: **0.8161** / `0.8129` | `person`: **0.8114** / `0.8251`
    - `safety_glasses`: **0.7295** (`0.8046` precision) | `safety_shoes`: **0.6816** | `face`: **0.8516** recall
- **Visual / Asset Mapping:**
  - `04_report/assets/figures/fig_6_4_per_class_metrics.png` (Bottom-left)
  - `04_report/assets/figures/crop_results.png` (Bottom-right; source: `02_model_training/reports/plots_v2/results.png`)
  - `04_report/assets/coep_logo.png` (Top-right corner mark, `0.8 in`)
- **Speaker Notes:**
  Trained for 40 epochs with mosaic closed at epoch 25, Model 1 v2 reaches 0.7004 mAP@0.5 and 0.5001 mAP@0.5:0.95 across all 1,457 unseen test images. Compared to our 12-class v1 checkpoint, tighter box localization improved mAP@0.5:0.95 by +0.0166 even while expanding to two harder laboratory domains. Core workshop PPE classes perform strongly: apron_coat at 0.9150 AP@0.5, welding_helmet at 0.9049, gloves at 0.8550, and face at 0.8516 recall for reliable privacy blurring.
  - *Anticipated Examiner Q:* Why did overall mAP@0.5 shift slightly from 0.7117 in v1 to 0.7004 in v2?
  - *1-Sentence Answer:* V2 added two harder indoor lab domains and removed easy construction hardhat classes, yet stricter localization (mAP@0.5:0.95) improved by +0.0166.
- **Transition:** Rather than hiding weak classes, let us look closely at the confusion matrix and failure modes.

---

### Slide 15 — "Confusion Matrix, Curves & Honest Error Analysis"
- **Goal:** Demonstrate scientific rigor through transparent failure analysis and engineered mitigations.
- **Layout Specification:** 3-panel layout (Left 44%: `crop_confusion_matrix_normalized.png`; Middle 28%: stacked `crop_BoxPR_curve.png` + `crop_BoxF1_curve.png`; Right 28%: 3 crisp Failure Mode -> Mitigation cards).
- **On-Slide Content (Exact Copy):**
  - **Failure Mode 1 — Small Low-Support Objects (`foot` 0.2672 F1, `earmuffs` 0.4332 F1):**
    - *Mitigation:* `foot` acts as a visibility gate—missed `foot` moves `safety_shoes` to `NOT_VISIBLE` instead of firing false alarms.
  - **Failure Mode 2 — Glare on Clear `safety_glasses` (0.6577 Recall vs. 0.8046 Precision):**
    - *Mitigation:* `2.0 s` (75%) sliding-window hysteresis absorbs brief 1-frame specular reflection drops.
  - **Failure Mode 3 — Full-Length Lab Coats (`apron_coat`):**
    - *Mitigation:* Expanded torso zone (`0.15–0.85 h_p`) + `Overlap_min >= 0.25` removed false missing-apron alerts (unit-tested).
- **Visual / Asset Mapping:**
  - `04_report/assets/figures/crop_confusion_matrix_normalized.png` (Left; source: `02_model_training/reports/plots_v2/confusion_matrix_normalized.png`)
  - `04_report/assets/figures/crop_BoxPR_curve.png` (Middle-top; source: `02_model_training/reports/plots_v2/BoxPR_curve.png`)
  - `04_report/assets/figures/crop_BoxF1_curve.png` (Middle-bottom; source: `02_model_training/reports/plots_v2/BoxF1_curve.png`)
  - `04_report/assets/coep_logo.png` (Top-right corner mark, `0.8 in`)
- **Speaker Notes:**
  Inspecting the normalized confusion matrix and PR/F1 curves reveals three specific failure modes. First, rare small objects like `foot` (757 instances) and `earmuffs` (318 instances) have lower recall at 640x640, so using `foot` purely as a visibility gate prevents missed feet from becoming false shoe alerts. Second, fluorescent glare depresses recall on transparent safety glasses, which our 75% temporal window smooths out. Third, expanding the apron torso zone eliminated false missing-coat alerts on long lab coats.
  - *Anticipated Examiner Q:* How would you improve recall on `earmuffs` and clear `safety_glasses`?
  - *1-Sentence Answer:* Fine-tuning Model 2 on local COEP workshop frames with higher-resolution tiling or an asynchronous VLM check on borderline alerts directly targets small-object recall.
- **Transition:** Beyond accuracy, real-time deployment depends on RTX 3050 latency, VRAM headroom, and alert-storm suppression.

---

### Slide 16 — "RTX 3050 Edge Benchmarks, Ablation & Verification"
- **Goal:** Prove real-time hardware feasibility (>14x headroom) and 98.24% alert-storm suppression quantitatively.
- **Layout Specification:** 2-column split (Left 52%: `fig_6_5_ablation_reduction.png`; Right 48%: Compact RTX 3050 Benchmark Table + 3 Verification KPI badges).
- **On-Slide Content (Exact Copy):**

| Runtime (RTX 3050 6 GB) | Mean (ms) | P95 (ms) | FPS | Peak VRAM |
| :--- | :---: | :---: | :---: | :---: |
| **PyTorch FP32** (`universal_v2_best.pt`) | `15.75` | `20.72` | **63.50** | `110.4 MB` |
| **PyTorch FP16** (`universal_v2_best.pt`) | `17.62` | `22.53` | **56.76** | **71.3 MB** |
| **Live E2E Integration** (5 FPS cap) | `50.92` | — | `5.00` | `528.9 MB` NVML |

  - **Ablation Result (600 Frames, v1 Checkpoint):** Config 3 (IoA + 2.0 s 75% Hysteresis + 60 s Cooldown) cut alerts by **98.24%** (`2,616 -> 46`).
  - **Automated Verification:** **25/25** unit tests passing (`9` API + `13` Edge Pipeline + `3` Cloud Ingest) + clean React/Vite build (`npm run build`).
  - **Headroom:** `>14x` faster than our `4 FPS` per-bay pacing target on a single laptop RTX 3050.
- **Visual / Asset Mapping:**
  - `04_report/assets/figures/fig_6_5_ablation_reduction.png` (Left panel)
  - `04_report/assets/coep_logo.png` (Top-right corner mark, `0.8 in`)
- **Speaker Notes:**
  On an NVIDIA RTX 3050 Laptop GPU across 100 warmup and 200 timed frames, Model 1 v2 achieves 63.50 FPS in FP32 and 56.76 FPS in FP16 at just 71.3 MB tensor VRAM—over 14 times faster than our 4 FPS per-camera pacing target. In our 600-frame ablation study with simulated jitter and occlusions, combining ByteTrack, anatomical IoA, 2.0-second hysteresis, and 60-second cooldown cut total emitted alerts by 98.24%, from 2,616 down to 46. All 25 automated unit tests and the production TypeScript build pass with zero errors.
  - *Anticipated Examiner Q:* Why is the live E2E NVML VRAM 528.9 MB when FP16 tensor VRAM is 71.3 MB?
  - *1-Sentence Answer:* PyTorch CUDA caching allocator and driver context add ~450 MB of fixed process overhead, keeping total system GPU VRAM at 528.9 MB—still nearly 3x below our 1.5 GB budget.
- **Transition:** Let us wrap up with our objective-mapped conclusions and concrete roadmap for campus deployment.

---

### Slide 17 — "Conclusions, Contributions & Future Scope"
- **Goal:** Tie every project objective to its verified outcome and show a realistic engineering roadmap.
- **Layout Specification:** 2-column balanced split (Left 52%: 4 Objective-Mapped Conclusions with Teal checkmarks; Right 48%: 4 Future Scope cards in Navy outline).
- **On-Slide Content (Exact Copy):**
  - **Key Conclusions & Contributions (Left):**
    - **Obj 1:** 6-source corpus (`14,592` imgs) + train-only 2-teacher bridge (`+7,089` boxes) fixed cross-dataset label bias with 100% human test truth.
    - **Obj 2:** YOLO26s (`0.7004 mAP@0.5`, `0.5001 mAP@50:95`) + visibility gating & 2.0 s hysteresis cut alert storms by **98.24%**.
    - **Obj 3:** Pre-write `51x51` face blur, `X-API-Key`, SQLite WAL, 48 h TTL, and zero-ML React UI remediated **8/8** security audit items.
    - **Obj 4:** `63.50 FPS` (FP32) / `56.76 FPS` (FP16, `71.3 MB` VRAM) + **25/25** unit tests verify both Local and Cloud deployment modes.
  - **Future Scope (Right):**
    - **1. COEP `Model 2` & `Apd 300`:** Fine-tune on pre-blurred COEP workshop footage and benchmark OOD generalization.
    - **2. TensorRT FP16 Export:** Compile `universal_best.engine` on target hosts for higher multi-bay density.
    - **3. Async VLM Gate (Qwen2.5-VL):** Off-loop verification of borderline small-object alerts (`safety_glasses`).
    - **4. ESP32 / MQTT Lab Beacon:** Trigger physical stack-lights or local buzzers inside welding booths.
- **Visual / Asset Mapping:**
  - `04_report/assets/coep_logo.png` (Top-right corner mark, `0.8 in`)
- **Speaker Notes:**
  To summarize, all four project objectives were met and verified quantitatively: a clean 10-class multi-source dataset with 2-teacher bridging, a real-time visibility-aware detector that cuts alert storms by 98.24%, a privacy-preserving audited Command Center, and dual local/cloud deployment running at over 56 FPS on an RTX 3050. Looking ahead, we plan four extensions: campus-specific Model 2 fine-tuning and Apd 300 benchmarking, TensorRT FP16 compilation, an asynchronous Vision-Language Model verification gate for borderline eyewear alerts, and an ESP32/MQTT physical warning beacon.
  - *Anticipated Examiner Q:* What is the single highest-impact next step for COEP deployment?
  - *1-Sentence Answer:* Recording a small set of pre-blurred COEP lathe and welding bay clips to fine-tune Model 2 under actual campus lighting and camera angles.
- **Transition:** We are now ready to switch to the live system demonstration and take your questions.

---

### Slide 18 — "Live Demonstration & Questions"
- **Goal:** Smoothly cue the live demo on `localhost:8501` and close professionally with full COEP branding and credits.
- **Layout Specification:** Clean split closing slide (Left 50%: Live Demo Runbook card in Teal border; Right 50%: Prominent COEP Crest + "Thank You — Questions & Discussion" + Team & Guide credits).
- **On-Slide Content (Exact Copy):**
  - **Live Demo Sequence (`http://localhost:8501`):**
    1. **Bay 1 (`lathe_bay_01`):** Continuous welding & industrial loop with real-time ROI, worn PPE boxes, and pre-write face blur.
    2. **Bay 2 (`live_camera_01`):** Click **Start Live Camera** (Windows DirectShow webcam) to demonstrate live waist-up visibility gating.
    3. **Triage & Audio:** Trigger live WebSocket alert + offline chime, inspect blurred lightbox, and run bulk triage/clear.
  - **Thank You — Questions & Discussion**
  - **Team:** More Kshitij (`612302037`) · Patadiya Vishesh (`612302042`) · Tanpure Anushka (`612302062`) · Waghchaure Saraswati (`612302067`)
  - **Guide:** Dr. S. S. Mohite | Department of Mechanical Engineering, COEP Technological University, Pune
- **Visual / Asset Mapping:**
  - `04_report/assets/coep_logo.png` (Prominent, `2.0 in` height, right panel top)
- **Speaker Notes:**
  Thank you for your attention. We will now launch the live React Command Center on our RTX 3050 workstation to demonstrate Bay 1's continuous industrial and welding stream, toggle Bay 2's live webcam on demand to show waist-up visibility gating and real-time face blurring, and walk through incident triage and shift audit export. We welcome any questions from the panel.
  - *Anticipated Examiner Q:* Can we test removing glasses live on the webcam right now?
  - *1-Sentence Answer:* Yes—once Bay 2 is toggled on, removing safety glasses inside the ROI for 2.0 seconds triggers a live WebSocket alert, blurred snapshot, and audible chime.
- **Transition:** *(Switch display to `http://localhost:8501` for live demonstration.)*

---

## Part 3 — Canva MCP Asset Manifest Table

Every visual asset referenced across Slides 1–18 has been verified on disk at 300 DPI / high resolution:

| Asset Filename | Used On Slide(s) | Exact Local Path |
| :--- | :--- | :--- |
| `coep_logo.png` | Slide 1, Slide 18 (prominent); Slides 2–17 (top-right corner) | `04_report/assets/coep_logo.png` |
| `fig_1_1_timeline.png` | Slide 4 | `04_report/assets/figures/fig_1_1_timeline.png` |
| `fig_3_1_dataset_splits.png` | Slide 7 | `04_report/assets/figures/fig_3_1_dataset_splits.png` |
| `fig_3_3_dataset_samples.png` | Slide 7 | `04_report/assets/figures/fig_3_3_dataset_samples.png` |
| `fig_3_2_pseudo_labeling.png` | Slide 8 | `04_report/assets/figures/fig_3_2_pseudo_labeling.png` |
| `fig_4_1_architecture.png` | Slide 9 | `04_report/assets/figures/fig_4_1_architecture.png` |
| `fig_4_2_deployment_topology.png` | Slide 10 | `04_report/assets/figures/fig_4_2_deployment_topology.png` |
| `fig_5_1_dashboard_overview.png` | Slide 12 | `04_report/assets/figures/fig_5_1_dashboard_overview.png` |
| `fig_5_2_incident_triage.png` | Slide 12 | `04_report/assets/figures/fig_5_2_incident_triage.png` |
| `fig_5_3_analytics_audit.png` | Slide 12 | `04_report/assets/figures/fig_5_3_analytics_audit.png` |
| `fig_5_4_privacy_blur_overlay.png` | Slide 13 | `04_report/assets/figures/fig_5_4_privacy_blur_overlay.png` |
| `fig_6_4_per_class_metrics.png` | Slide 14 | `04_report/assets/figures/fig_6_4_per_class_metrics.png` |
| `crop_results.png` (`results.png`) | Slide 14 | `04_report/assets/figures/crop_results.png` (`02_model_training/reports/plots_v2/results.png`) |
| `crop_confusion_matrix_normalized.png` | Slide 15 | `04_report/assets/figures/crop_confusion_matrix_normalized.png` (`02_model_training/reports/plots_v2/confusion_matrix_normalized.png`) |
| `crop_BoxPR_curve.png` | Slide 15 | `04_report/assets/figures/crop_BoxPR_curve.png` (`02_model_training/reports/plots_v2/BoxPR_curve.png`) |
| `crop_BoxF1_curve.png` | Slide 15 | `04_report/assets/figures/crop_BoxF1_curve.png` (`02_model_training/reports/plots_v2/BoxF1_curve.png`) |
| `fig_6_5_ablation_reduction.png` | Slide 16 | `04_report/assets/figures/fig_6_5_ablation_reduction.png` |
