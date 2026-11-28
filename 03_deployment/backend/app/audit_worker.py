"""Decoupled background worker for periodic shift summaries and optional Ollama audit."""

from __future__ import annotations

import logging
import os
from collections import Counter
from datetime import datetime, timezone

import httpx

from .database import insert_audit_record, list_events

logger = logging.getLogger(__name__)


async def generate_shift_audit(window_hours: int = 8) -> str:
    """Summarize recent violation events using optional Ollama LLM with deterministic fallback."""
    events = list_events(limit=500)
    total = len(events)
    ppe_counts = Counter(item for ev in events for item in ev.get("missing_ppe", []))
    cam_counts = Counter(ev.get("camera_id", "unknown") for ev in events)

    deterministic_summary = (
        f"Shift Audit ({window_hours}h window): {total} total PPE violations. "
        f"Top missing PPE: {dict(ppe_counts.most_common(5))}. "
        f"By camera: {dict(cam_counts)}."
    )

    ollama_url = os.environ.get("OLLAMA_BASE_URL", "").strip()
    ollama_model = os.environ.get("OLLAMA_MODEL", "llama3.2:3b").strip()
    summary_text = deterministic_summary

    if ollama_url and total > 0:
        prompt = (
            "Write a concise 3-sentence industrial safety shift audit summary based on these counts:\n"
            f"{deterministic_summary}"
        )
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(
                    f"{ollama_url.rstrip('/')}/api/generate",
                    json={"model": ollama_model, "prompt": prompt, "stream": False},
                )
                resp.raise_for_status()
                generated = resp.json().get("response", "").strip()
                if generated:
                    summary_text = generated
        except Exception as exc:
            logger.warning("Optional Ollama audit unavailable, using deterministic summary: %s", exc)

    insert_audit_record(
        created_at_utc=datetime.now(timezone.utc).isoformat(),
        window_hours=window_hours,
        total_events=total,
        summary_text=summary_text,
    )
    return summary_text
