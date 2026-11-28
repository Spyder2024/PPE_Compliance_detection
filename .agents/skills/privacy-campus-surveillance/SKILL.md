---
name: privacy-campus-surveillance
description: Enforces privacy-by-design, face anonymization, secret hygiene, and media retention standards for university manufacturing lab CCTV deployment.
---

# Privacy-by-Design — Campus Surveillance & Edge Security

Apply these rules to all camera ingestion, snapshot persistence, dataset curation, alerting, and configuration tasks.

## 1. Zero Facial Recognition
- Track students and lab personnel strictly via **anonymous, session-scoped ByteTrack IDs** (e.g., `Track_14`).
- Never integrate face recognition, biometric embeddings, student ID matching, or cross-session re-identification.

## 2. Mandatory Pre-Write Face Anonymization
- Before **any** evidence JPEG (`03_deployment/storage/evidence/`) or campus training crop (`01_dataset/college_lab/`) is written to disk:
  1. Apply **Gaussian blur** (minimum kernel `51x51`) to all detected `face` and `head` bounding boxes (`privacy_blur.py`).
  2. **Fallback rule:** If a `person` box has no overlapping `face`/`head` detection, blur the **upper 25%** of that `person` bounding box so unblurred faces are never persisted.
- Telegram alerts may only transmit already-blurred JPEGs—never raw frames.

## 3. Secret Hygiene
- Never hardcode RTSP credentials, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `KAGGLE_KEY`, or `ROBOFLOW_API_KEY` in source files, YAML configs, or commit history.
- Load all secrets exclusively from `.env` (gitignored) and document only empty keys in `.env.example`.
- Verify `.gitignore` and `.dockerignore` exclude `.env`, `03_deployment/storage/`, `01_dataset/raw/`, and `_legacy_archive/`.

## 4. Retention & Minimal Storage
- Enforce automated **24–72h TTL cleanup** via `03_deployment/storage/evidence/cleanup_retention.py` for all raw/evidence JPEGs.
- Retain only **anonymized SQLite compliance metrics** (timestamps, camera IDs, track IDs, missing PPE counts) long-term.
