---
name: blackbook-report-writer
description: Enforces academic rigor, zero-fabrication metric verification, IEEE citations, and formatting standards for the 6-credit COEP Technological University B.Tech BlackBook report.
---

# COEP B.Tech BlackBook Report Standards (6-Credit Project)

Apply these rules whenever drafting, editing, auditing, or generating `.md`, `.tex`, or `.docx` BlackBook report deliverables.

## 1. Zero Fabricated Claims or Metrics
- **Taxonomy fidelity:** Every class name and class count mentioned in the report MUST match `01_dataset/configs/class_mapping.yaml` verbatim.
- **Evidence-backed metrics only:** Every quantitative metric MUST be read directly from generated files in `02_model_training/reports/`:
  - In-distribution `mAP@0.5`, `mAP@0.5:0.95`, per-class Precision / Recall / F1, and Confusion Matrix PNGs.
  - Out-of-distribution (`Apd 300`) generalization metrics (`apd300_ood_metrics.json`).
  - Hysteresis ablation table (`ablation_results.csv`: Raw YOLO vs. 15-frame counter vs. Anatomical IoA + 2.0s 75% hysteresis).
  - Hardware benchmarks on RTX 3050 6GB (FPS, latency ms, peak VRAM MB from `benchmark_*.json`).
- If an experiment has not been run yet, mark the cell as `[PENDING: run <script>]`—never invent placeholder numbers.

## 2. Academic Rigor & Citations
- Include real, verifiable **IEEE-formatted** peer-reviewed citations covering:
  - ByteTrack (Zhang et al., ECCV 2022)
  - SH17 PPE Dataset (Ahmad et al., 2024)
  - Ultralytics YOLO architecture & real-time edge PPE monitoring literature
- Include a structured **Literature Comparison Table** comparing prior works on dataset, detector, tracking/temporal logic, privacy handling, edge hardware, and reported mAP/FPS.

## 3. Formatting Hygiene
- Enforce clean **UTF-8 ASCII / LaTeX** only:
  - Zero Cyrillic or Greek homoglyph lookalikes (e.g., Cyrillic `а`, `е`, `о`, `р`).
  - Zero scientific-notation typos such as `le-6` instead of `1e-6` or `$10^{-6}$`.
  - Zero duplicate section headings or broken figure/table references.
- Ensure auto-indexed **Table of Contents**, **List of Figures**, and **List of Tables** in generated DOCX/LaTeX outputs.
