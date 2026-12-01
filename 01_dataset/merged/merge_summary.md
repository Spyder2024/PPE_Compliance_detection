# Merged Manufacturing Lab PPE Dataset Summary (v2 — 10-Class 6-Source + 2-Teacher)

Generated (UTC): `2026-12-01T16:45:15.646192+00:00` | Seed: `42`

## 1. Per-Source Dataset Breakdown & Stratified Splits (80/10/10)

| Source Dataset | Prefix | Raw Scanned | Valid Unique | Kept After Cap | Train | Val | Test |
| :--- | :---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `sh17` | `sh17` | 8099 | 7991 | 7991 | 6393 | 799 | 799 |
| `ppe_by_laboratory` | `lab` | 2223 | 2177 | 2177 | 1742 | 218 | 217 |
| `ppe_detection_ua` | `ua` | 982 | 686 | 686 | 549 | 69 | 68 |
| `masters_lab_ppe` | `mlab` | 1576 | 1576 | 1576 | 1261 | 158 | 157 |
| `ppe_welding` | `weld` | 6316 | 662 | 662 | 530 | 66 | 66 |
| `kaggle_ppe_v1` | `kag` | 17264 | 12901 | 1500 | 1200 | 150 | 150 |
| **Total** | — | **36460** | **25993** | **14592** | **11675** | **1460** | **1457** |

## 2. Canonical 10-Class Distribution (Before vs. After 2-Teacher Pseudo-Labeling)

| Class ID | Canonical Class | Instances (Before) | Pseudo-Labels Added (Train Only) | Instances (After) |
| :---: | :--- | ---: | ---: | ---: |
| `0` | `person` | 16721 | +889 | 17610 |
| `1` | `face` | 20919 | +5139 | 26058 |
| `2` | `hands` | 17016 | +724 | 17740 |
| `3` | `foot` | 757 | +0 | 757 |
| `4` | `safety_glasses` | 4095 | +3 | 4098 |
| `5` | `apron_coat` | 2557 | +50 | 2607 |
| `6` | `gloves` | 10372 | +0 | 10372 |
| `7` | `safety_shoes` | 7607 | +284 | 7891 |
| `8` | `welding_helmet` | 581 | +0 | 581 |
| `9` | `earmuffs` | 318 | +0 | 318 |
| — | **Total** | **80943** | **+7089** | **88032** |

## 3. Bidirectional 2-Teacher Pseudo-Labeling (Train Split Only)

- **Teacher A (`teacher_a_sh17.pt`):** `yolo26n.pt` trained 15 epochs on `sh17` train split (`conf >= 0.65`, `IoU < 0.45`).
- **Teacher B (`teacher_b_apron.pt`):** `yolo26n.pt` trained 15 epochs on `ppe_by_laboratory + ppe_detection_ua + masters_lab_ppe` train splits for `apron_coat` (`conf >= 0.65`, `IoU < 0.45`).
- **Total pseudo-labels appended:** **7089** (validation & test splits remain 100% ground-truth).

| Target Dataset | Train Images Augmented | Added Pseudo-Labels by Class |
| :--- | ---: | :--- |
| `kaggle_ppe_v1` | 771 | `face`: 1750, `hands`: 413, `apron_coat`: 50 |
| `ppe_by_laboratory` | 964 | `face`: 1040, `hands`: 269, `safety_shoes`: 97 |
| `masters_lab_ppe` | 1150 | `face`: 1252 |
| `ppe_detection_ua` | 517 | `face`: 940, `person`: 889, `safety_shoes`: 160, `safety_glasses`: 1 |
| `ppe_welding` | 125 | `face`: 157, `hands`: 42, `safety_shoes`: 27, `safety_glasses`: 2 |

## 4. Dropped Raw Classes (Audit Transparency)

| Raw Class Name | Dropped Instances |
| :--- | ---: |
| `vest` | 15296 |
| `helmet` | 14929 |
| `ear` | 7730 |
| `tool` | 4647 |
| `No Helmet` | 1375 |
| `Mask` | 936 |
| `No Apron` | 822 |
| `welding` | 744 |
| `Helmet` | 727 |
| `No Glasses` | 704 |
| `face-mask` | 670 |
| `face_mask` | 537 |
| `safety-vest` | 530 |
| `Sunglasses` | 194 |
| `medical-suit` | 157 |
| `No Lab Coat` | 134 |
| `Saftey Vest` | 88 |
| `No Mask` | 80 |

## 5. Sanitization & Integrity Verification

- Polygons converted to tight YOLO boxes: **36161**
- Duplicate images skipped (SHA-256): **710**
- Duplicate boxes removed (`IoU > 0.95`): **49**
- Degenerate boxes dropped (`w/h <= 0.002`): **41**
- Pairing mismatches across train/val/test: **0**
- Out-of-range class IDs: **0**
- Out-of-bounds coordinates (`<0` or `>1`): **0**
