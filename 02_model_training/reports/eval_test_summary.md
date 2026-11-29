# Model 1 (Universal YOLO26s) — Held-Out Test Set Evaluation

Generated (UTC): `2026-11-29T06:14:14.359232+00:00` | Weights: `02_model_training/weights/universal_best.pt` | Split: `test`

## 1. Overall Held-Out Test Metrics

| Metric | Value |
| :--- | ---: |
| **mAP@0.5** | `0.7117` |
| **mAP@0.5:0.95** | `0.4835` |
| **Mean Precision** | `0.7733` |
| **Mean Recall** | `0.6996` |
| **Macro F1** | `0.7346` |

## 2. Per-Class Performance Breakdown (12 Canonical Classes)

| Class ID | Canonical Class | Precision | Recall | F1 | AP@0.5 | AP@0.5:0.95 |
| :---: | :--- | ---: | ---: | ---: | ---: | ---: |
| `0` | `person` | 0.8095 | 0.8759 | 0.8414 | 0.8162 | 0.6515 |
| `1` | `head` | 0.7572 | 0.8666 | 0.8082 | 0.7202 | 0.5285 |
| `2` | `face` | 0.7707 | 0.8775 | 0.8207 | 0.7637 | 0.5515 |
| `3` | `hands` | 0.7998 | 0.8043 | 0.8021 | 0.8155 | 0.5496 |
| `4` | `foot` | 0.5561 | 0.1524 | 0.2392 | 0.2517 | 0.0911 |
| `5` | `safety_glasses` | 0.7099 | 0.6502 | 0.6787 | 0.6692 | 0.3802 |
| `6` | `gloves` | 0.8069 | 0.7726 | 0.7894 | 0.8207 | 0.5324 |
| `7` | `safety_shoes` | 0.5955 | 0.5490 | 0.5713 | 0.4972 | 0.2656 |
| `8` | `apron_coat` | 0.8872 | 0.8148 | 0.8494 | 0.9018 | 0.7251 |
| `9` | `helmet` | 0.9055 | 0.7502 | 0.8206 | 0.8288 | 0.5979 |
| `10` | `earmuffs` | 0.8090 | 0.3214 | 0.4601 | 0.4793 | 0.2712 |
| `11` | `no_apron` | 0.8718 | 0.9598 | 0.9137 | 0.9764 | 0.6570 |

## 3. Small-Object & Manufacturing Lab PPE Observations

Key target PPE classes on the held-out test split:
- **`safety_glasses`**: P=`0.7099`, R=`0.6502`, F1=`0.6787`, AP@0.5=`0.6692`, AP@0.5:0.95=`0.3802`.
- **`gloves`**: P=`0.8069`, R=`0.7726`, F1=`0.7894`, AP@0.5=`0.8207`, AP@0.5:0.95=`0.5324`.
- **`apron_coat`**: P=`0.8872`, R=`0.8148`, F1=`0.8494`, AP@0.5=`0.9018`, AP@0.5:0.95=`0.7251`.
- **`no_apron`**: P=`0.8718`, R=`0.9598`, F1=`0.9137`, AP@0.5=`0.9764`, AP@0.5:0.95=`0.6570`.
- Small PPE items (`safety_glasses`, `gloves`) typically exhibit lower `AP@0.5:0.95` than large body-part boxes (`person`, `head`) due to small pixel area at 640x640; temporal hysteresis (2.0s 75% window) and anatomical IoA gating in Part 3 mitigate single-frame flicker.

## 4. Saved Evaluation Plots

- `02_model_training/reports/plots/confusion_matrix_normalized.png`
- `02_model_training/reports/plots/BoxPR_curve.png`
- `02_model_training/reports/plots/BoxF1_curve.png`
- `02_model_training/reports/plots/results.png`
