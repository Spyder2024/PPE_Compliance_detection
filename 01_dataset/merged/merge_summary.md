# Merged Manufacturing Lab PPE Dataset Summary

Generated (UTC): `2026-11-28T23:51:47.298332+00:00` | Seed: `42`

## 1. Per-Source Dataset Breakdown & Stratified Splits (80/10/10)

| Source Dataset | Prefix | Raw Scanned | Valid Annotated | Kept After Cap | Train | Val | Test |
| :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `sh17` | `sh17` | 8099 | 7992 | 7992 | 6394 | 799 | 799 |
| `ppe_by_laboratory` | `lab` | 2223 | 2177 | 2177 | 1742 | 218 | 217 |
| `ppe_detection_ua` | `ua` | 982 | 784 | 784 | 627 | 78 | 79 |
| `ppe_welding` | `weld` | 6316 | 662 | 662 | 530 | 66 | 66 |
| **Total** | — | **17620** | **11615** | **11615** | **9293** | **1161** | **1161** |

## 2. Canonical Class Distribution (Before vs. After SH17 Teacher A Pseudo-Labeling)

| Class ID | Canonical Class | Instances (Before) | Pseudo-Labels Added (Train Only) | Instances (After) |
| :---: | :--- | ---: | ---: | ---: |
| `0` | `person` | 15643 | +1036 | 16679 |
| `1` | `head` | 11977 | +1961 | 13938 |
| `2` | `face` | 8950 | +1112 | 10062 |
| `3` | `hands` | 15837 | +712 | 16549 |
| `4` | `foot` | 757 | +0 | 757 |
| `5` | `safety_glasses` | 2518 | +10 | 2528 |
| `6` | `gloves` | 6623 | +0 | 6623 |
| `7` | `safety_shoes` | 4557 | +246 | 4803 |
| `8` | `apron_coat` | 1958 | +0 | 1958 |
| `9` | `helmet` | 2094 | +0 | 2094 |
| `10` | `earmuffs` | 318 | +0 | 318 |
| `11` | `no_apron` | 822 | +0 | 822 |
| — | **Total** | **72054** | **+5077** | **77131** |

## 3. Pseudo-Labeling Breakdown by Target Dataset (Train Split Only)

- Teacher A: `yolo26n.pt` trained 10 epochs on `sh17` train split (`conf >= 0.6`, `IoU < 0.45`).
- Total pseudo-labels appended: **5077** (validation and test splits remain 100% ground-truth).

| Target Dataset | Train Images Augmented | Added Pseudo-Labels by Class |
| :--- | ---: | :--- |
| `ppe_by_laboratory` | 915 | `head`: 985, `face`: 480, `hands`: 282 |
| `ppe_detection_ua` | 589 | `person`: 1036, `head`: 854, `face`: 588, `hands`: 378, `safety_shoes`: 233, `safety_glasses`: 10 |
| `ppe_welding` | 128 | `head`: 122, `hands`: 52, `face`: 44, `safety_shoes`: 13 |

## 4. Sanitization & Integrity Verification

- Polygons converted to tight YOLO boxes: **1664**
- Duplicate images skipped (SHA-256): **667**
- Duplicate boxes removed (`IoU > 0.95`): **24**
- Degenerate boxes dropped (`w/h <= 0.002`): **42**
- Pairing mismatches across train/val/test: **0**
- Out-of-range class IDs: **0**
- Out-of-bounds coordinates (`<0` or `>1`): **0**
