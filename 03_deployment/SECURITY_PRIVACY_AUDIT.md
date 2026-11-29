# Security, Privacy, and Data Storage Audit Report

**System:** Real-Time Manufacturing Lab PPE Compliance System (`03_deployment/`)  
**Scope:** FastAPI Safety API (`backend/`), Edge Vision Worker (`edge_worker/`), Thin Dashboard (`frontend/`), MediaMTX Broker, Docker Compose stack, Evidence Retention, and Root Configs (`.gitignore`, `.dockerignore`, `.env.example`).  
**Target Deployment:** COEP Technological University Manufacturing / CNC / Welding Laboratories (Windows 11 + NVIDIA RTX 3050 6GB).

---

## 1. Executive Summary & Privacy Compliance Checklist (Lab In-Charge Sign-Off)

All **High**, **Medium**, and **Low** findings identified in the source-level audit of `03_deployment/` have been remediated and verified with automated CPU-only regression tests.

| Privacy & Governance Control | Verification Status | Implementation Reference |
| :--- | :---: | :--- |
| Zero facial recognition or biometric identity storage | **PASS** | Anonymous session-scoped ByteTrack IDs only (`Track_14`); zero face-recognition libraries. |
| Mandatory pre-write Gaussian face/head blur (`51x51`) | **PASS** | `edge_worker/src/privacy_blur.py` (`anonymize_frame`) runs before JPEG save and MJPEG stream. |
| Upper-25% `person` fallback blur when `face`/`head` missed | **PASS** | Verified via unit test (`test_face_head_blur_and_upper25_fallback_preserve_background`). |
| Blurred-only Telegram evidence egress | **PASS** | `backend/app/alerts.py` attaches only pre-blurred JPEGs from `storage/evidence/`. |
| Automated 24–72h evidence TTL retention (default 48h) | **PASS** | Background TTL cleanup task in `backend/app/main.py` + CLI `storage/evidence/cleanup_retention.py`. |
| Long-term storage limited to anonymized compliance metrics | **PASS** | SQLite WAL (`safety_events.db`) stores timestamps, camera IDs, anonymous Track IDs, and PPE types only. |
| Zero hardcoded secrets in code, YAML, or Dockerfiles | **PASS** | Secrets loaded exclusively from `.env` (gitignored); RTSP credentials redacted in logs & API responses. |

---

## 2. Findings & Remediation Table

| ID | Severity | Domain | File & Issue | Remediation Applied | Status |
| :--- | :---: | :--- | :--- | :--- | :---: |
| `SEC-01` | **High** | Security | `backend/app/main.py` — Mutating endpoints (`POST /api/events`, `POST /api/worker/telemetry`, `PATCH /api/events/{id}/triage`, `POST /api/audit/shift-summary`) lacked authentication, allowing LAN clients to forge events or dismiss real alerts. | Added constant-time `X-API-Key` header verification (`verify_api_key` using `hmac.compare_digest` against `INTERNAL_API_KEY`). Wired `edge_worker/src/main.py` and `frontend/app.py` to send `X-API-Key` automatically; logs startup warning if unset for local dev. | **Fixed** |
| `SEC-02` | **High** | Security | `backend/app/main.py` — `GET /api/evidence/{filename}` did not reject non-JPEG extensions, symlinks, or null bytes; `cleanup_retention.py` inside `storage/evidence/` was reachable over HTTP. | Enforced `.jpg`/`.jpeg` allowlist, rejected `\x00`, absolute paths, symlinks (`is_symlink()`), and verified `Path.resolve().parent == evidence_root`. | **Fixed** |
| `SEC-03` | **Medium** | Security | `backend/app/main.py` — `GET /api/export/csv` wrote user/event strings verbatim, exposing Excel/LibreOffice users to CSV formula injection (`=`, `+`, `-`, `@`). | Added `sanitize_csv_cell()` neutralizing leading `=`, `+`, `-`, `@`, `\t`, `\r` with a single-quote prefix. | **Fixed** |
| `SEC-04` | **Medium** | Security | `backend/app/main.py`, `edge_worker/src/rtsp_reader.py`, `edge_worker/src/main.py` — Embedded RTSP credentials (`rtsp://user:pass@host`) were returned unmasked in `GET /api/cameras` and logged in plaintext. | Added `redact_rtsp_url()` / `redact_stream_url()` masking embedded credentials as `***:***@` across API responses and worker logs. | **Fixed** |
| `SEC-05` | **Medium** | Security | `backend/app/main.py` — Missing explicit CORS origin allowlist and global error handler could leak internal tracebacks on unhandled exceptions. | Added `CORSMiddleware` reading `ALLOWED_ORIGINS` (default localhost:8501, no wildcard with credentials) and a sanitized HTTP 500 exception handler. | **Fixed** |
| `STG-01` | **Medium** | Storage | `edge_worker/src/main.py`, `.gitignore` — `DiskRetryQueue` (`retry_queue.jsonl`) grew unbounded during backend outages, risking disk exhaustion; `*.jsonl` was not in `.gitignore`. | Capped `DiskRetryQueue` at `max_entries=1000` and `max_bytes=2 MiB` (drop-oldest), confined `_save_anonymized_evidence()` inside `evidence_dir.resolve()`, and added `03_deployment/storage/*.jsonl` to `.gitignore`. | **Fixed** |
| `SEC-06` | **Medium** | Security | `backend/Dockerfile`, `frontend/Dockerfile`, `docker-compose.yml` — Backend and frontend containers ran as `root`; Compose published ports on `0.0.0.0`. | Switched backend & frontend Dockerfiles to non-root `appuser`, kept model weights mounted `:ro`, and bound Compose ports to `127.0.0.1` by default. | **Fixed** |
| `PRV-01` | **Low** | Privacy | `backend/app/main.py` — Evidence TTL cleanup required manual invocation of `cleanup_retention.py`. | Added an automated 6-hour background TTL cleanup task in `safety-api` lifespan (`EVIDENCE_RETENTION_HOURS=48`, CPU-only, preserves `.gitkeep` and SQLite rows). | **Fixed** |

---

## 3. Residual Risks & Production Hardening Notes

1. **TLS / HTTPS Reverse Proxy on Campus LAN:** `docker-compose.yml` binds services to `127.0.0.1` by default. When exposing the dashboard or API across the COEP campus LAN, place **Nginx** or **Caddy** in front of ports `8501`/`8000` with TLS certificates so `X-API-Key` headers and blurred snapshots are encrypted in transit.
2. **Dedicated Camera VLAN & MediaMTX Auth:** Isolate IP CCTV cameras on a non-routable lab VLAN and configure MediaMTX `authInternalUsers` credentials (via environment variables) if external publishers connect to port `8554`.
3. **Key Rotation & OS-Level Scheduling:** Generate a 32-byte random `INTERNAL_API_KEY` in `.env` before production launch. On bare-metal Windows deployments without Docker, optionally schedule `venv_cuda\Scripts\python.exe 03_deployment\storage\evidence\cleanup_retention.py --retention-hours 48` via Windows Task Scheduler as a redundant retention safeguard.
