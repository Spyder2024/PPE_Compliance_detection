"""Async Telegram Bot API dispatcher with per-(camera_id, track_id, violation_type) cooldown."""

from __future__ import annotations

import logging
import os
import time
from pathlib import Path
from typing import Any

import httpx

logger = logging.getLogger(__name__)

DEPLOYMENT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_EVIDENCE_DIR = DEPLOYMENT_ROOT / "storage" / "evidence"


def get_evidence_dir() -> Path:
    raw = os.environ.get("EVIDENCE_DIR")
    return Path(raw) if raw else DEFAULT_EVIDENCE_DIR


def get_cooldown_sec() -> float:
    try:
        return max(0.0, float(os.environ.get("ALERT_COOLDOWN_SEC", "60")))
    except ValueError:
        return 60.0


class CooldownDeduplicator:
    """In-memory per-(camera_id, track_id, violation_type) cooldown gate."""

    def __init__(self, cooldown_sec: float | None = None) -> None:
        self._explicit_cooldown = cooldown_sec
        self._last_seen: dict[tuple[str, str, str], float] = {}

    @property
    def cooldown_sec(self) -> float:
        return self._explicit_cooldown if self._explicit_cooldown is not None else get_cooldown_sec()

    def check_and_mark(self, camera_id: str, track_id: str, violation_type: str) -> bool:
        """Return True if within cooldown (duplicate), False if allowed (and marks timestamp)."""
        now = time.monotonic()
        key = (camera_id, track_id, violation_type)
        prev = self._last_seen.get(key)
        if prev is not None and (now - prev) < self.cooldown_sec:
            return True
        self._last_seen[key] = now
        return False

    def clear(self) -> None:
        self._last_seen.clear()


class TelegramAlertDispatcher:
    """Async Telegram photo/text alert dispatcher reading credentials strictly from env."""

    def __init__(self) -> None:
        self._dispatch_dedup = CooldownDeduplicator()

    def _credentials(self) -> tuple[str, str]:
        token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
        chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
        return token, chat_id

    async def send_violation_alert(self, event: dict[str, Any], *, bypass_cooldown: bool = False) -> bool:
        token, chat_id = self._credentials()
        camera_id = str(event["camera_id"])
        track_id = str(event["track_id"])
        violation_type = str(event["violation_type"])

        if not bypass_cooldown and self._dispatch_dedup.check_and_mark(
            camera_id, track_id, violation_type
        ):
            logger.info(
                "Telegram alert suppressed by cooldown for (%s, %s, %s)",
                camera_id,
                track_id,
                violation_type,
            )
            return False

        if not token or not chat_id:
            logger.info(
                "[DRY-RUN] Telegram skipped (TELEGRAM_BOT_TOKEN/TELEGRAM_CHAT_ID unset) for %s | %s | %s",
                camera_id,
                track_id,
                violation_type,
            )
            return False

        caption = (
            f"PPE Compliance Alert [{event.get('severity', 'WARNING')}]\n"
            f"Camera: {camera_id}\n"
            f"Track ID: {track_id}\n"
            f"Violation: {violation_type}\n"
            f"Duration: {float(event.get('duration_sec', 0.0)):.1f}s "
            f"(conf {float(event.get('confidence', 0.0)):.2f})\n"
            f"Timestamp (UTC): {event.get('created_at', '')}"
        )

        evidence_dir = get_evidence_dir().resolve()
        safe_name = Path(str(event.get("snapshot_filename", ""))).name
        snapshot_path = (evidence_dir / safe_name).resolve()
        has_valid_photo = (
            safe_name != ""
            and snapshot_path.parent == evidence_dir
            and snapshot_path.is_file()
        )

        base_url = f"https://api.telegram.org/bot{token}"
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                if has_valid_photo:
                    with snapshot_path.open("rb") as photo_file:
                        resp = await client.post(
                            f"{base_url}/sendPhoto",
                            data={"chat_id": chat_id, "caption": caption},
                            files={"photo": (safe_name, photo_file, "image/jpeg")},
                        )
                else:
                    resp = await client.post(
                        f"{base_url}/sendMessage",
                        json={"chat_id": chat_id, "text": caption},
                    )
                resp.raise_for_status()
                return True
        except Exception as exc:
            logger.error("Telegram alert dispatch failed: %s", exc)
            return False
