"""Telegram Bot API dispatcher with per-camera/track cooldown for blurred JPEG alerts."""

from __future__ import annotations

import logging
import os
import time
from pathlib import Path
from typing import Any

import httpx

logger = logging.getLogger(__name__)


class TelegramAlertDispatcher:
    def __init__(self, cooldown_sec: float = 30.0) -> None:
        self.bot_token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
        self.chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
        self.evidence_dir = Path(os.environ.get("EVIDENCE_DIR", "/app/storage/evidence"))
        self.cooldown_sec = cooldown_sec
        self._last_sent: dict[tuple[str, int], float] = {}

    @property
    def enabled(self) -> bool:
        return bool(self.bot_token and self.chat_id)

    async def send_violation_alert(self, event: dict[str, Any]) -> bool:
        if not self.enabled:
            return False

        key = (str(event["camera_id"]), int(event["track_id"]))
        now = time.monotonic()
        if (now - self._last_sent.get(key, -1e9)) < self.cooldown_sec:
            return False
        self._last_sent[key] = now

        missing_str = ", ".join(event.get("missing_ppe", []))
        caption = (
            f"PPE Violation Alert\n"
            f"Camera: {event['camera_id']}\n"
            f"Track ID: {event['track_id']}\n"
            f"Missing PPE: {missing_str}\n"
            f"Time (UTC): {event['timestamp_utc']}"
        )

        snapshot_file = self.evidence_dir / Path(str(event["snapshot_path"])).name
        base_url = f"https://api.telegram.org/bot{self.bot_token}"

        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                if snapshot_file.is_file():
                    with snapshot_file.open("rb") as photo:
                        resp = await client.post(
                            f"{base_url}/sendPhoto",
                            data={"chat_id": self.chat_id, "caption": caption},
                            files={"photo": (snapshot_file.name, photo, "image/jpeg")},
                        )
                else:
                    resp = await client.post(
                        f"{base_url}/sendMessage",
                        json={"chat_id": self.chat_id, "text": caption},
                    )
                resp.raise_for_status()
                return True
        except Exception as exc:
            logger.error("Telegram alert dispatch failed: %s", exc)
            return False
