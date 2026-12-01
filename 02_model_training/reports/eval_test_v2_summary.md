# Model 1 V2 (Universal YOLO26s) — Held-Out Test Set Evaluation

Generated (UTC): `2026-12-01T23:38:08.399839+00:00` | Weights: `02_model_training/weights/universal_v2_best.pt` | Split: `test`

## 1. Overall Held-Out Test Metrics

| Metric | Value |
| :--- | ---: |
| **mAP@0.5** | `0.7004` |
| **mAP@0.5:0.95** | `0.5001` |
| **Mean Precision** | `0.7518` |
| **Mean Recall** | `0.6826` |
| **Macro F1** | `0.7155` |

## 2. Per-Class Performance Breakdown (10 Canonical Classes)

### 2A. Visibility Anchors

| Class ID | Canonical Class | Precision | Recall | F1 | AP@0.5 | AP@0.5:0.95 |
| :---: | :--- | ---: | ---: | ---: | ---: | ---: |
| `0` | `person` | 0.8108 | 0.8399 | 0.8251 | 0.8114 | 0.6455 |
| `1` | `face` | 0.6907 | 0.8516 | 0.7628 | 0.6866 | 0.5017 |
| `2` | `hands` | 0.8229 | 0.8031 | 0.8129 | 0.8161 | 0.5327 |
| `3` | `foot` | 0.5764 | 0.1739 | 0.2672 | 0.2604 | 0.1041 |

### 2B. Manufacturing Lab PPE Classes

| Class ID | Canonical Class | Precision | Recall | F1 | AP@0.5 | AP@0.5:0.95 |
| :---: | :--- | ---: | ---: | ---: | ---: | ---: |
| `4` | `safety_glasses` | 0.8046 | 0.6577 | 0.7237 | 0.7295 | 0.4765 |
| `5` | `apron_coat` | 0.8556 | 0.8792 | 0.8672 | 0.9150 | 0.7825 |
| `6` | `gloves` | 0.8609 | 0.7964 | 0.8274 | 0.8550 | 0.6285 |
| `7` | `safety_shoes` | 0.7171 | 0.6392 | 0.6759 | 0.6816 | 0.4930 |
| `8` | `welding_helmet` | 0.8837 | 0.7999 | 0.8397 | 0.9049 | 0.6670 |
| `9` | `earmuffs` | 0.4958 | 0.3846 | 0.4332 | 0.3438 | 0.1695 |

## 3. Model v1 (12-Class) vs. v2 (10-Class) Delta

- **mAP@0.5:** `0.7117` -> `0.7004` (`-0.0113`)
- **mAP@0.5:0.95:** `0.4835` -> `0.5001` (`+0.0166`)
- **Macro F1:** `0.7346` -> `0.7155` (`-0.0191`)

## 4. Saved Evaluation Plots

- `02_model_training/reports/plots_v2/confusion_matrix_normalized.png`
- `02_model_training/reports/plots_v2/BoxPR_curve.png`
- `02_model_training/reports/plots_v2/BoxF1_curve.png`
- `02_model_training/reports/plots_v2/results.png`
