"""Decoupled async shift-audit generator with deterministic fallback and optional Ollama."""

from __future__ import annotations

import json
import logging
import os

import httpx

from .database import get_stats
from .models import ShiftAuditReport

logger = logging.getLogger(__name__)


def _deterministic_recommendations(
    top_violation: str, hotspot_camera: str, total_events: int, fp_rate: float
) -> list[str]:
    if total_events == 0:
        return [
            "Zero PPE violations recorded in this period; maintain standard pre-shift safety briefings.",
            "Verify RTSP camera streams and edge worker heartbeat in the Operations Overview tab.",
        ]

    actions = [
        f"Conduct targeted PPE compliance check for '{top_violation}' at station '{hotspot_camera}'.",
        f"Confirm required PPE dispenser/storage availability near '{hotspot_camera}'.",
    ]
    if fp_rate >= 15.0:
        actions.append(
            f"Review camera ROI polygon and hysteresis threshold (current false-positive rate: {fp_rate:.1f}%)."
        )
    else:
        actions.append(
            "Review all unacknowledged incidents in the Incident Triage Feed before shift handover."
        )
    return actions


async def generate_shift_audit(period: str = "Last 8 Hours") -> ShiftAuditReport:
    """Build a structured ShiftAuditReport; uses optional Ollama only when ENABLE_OLLAMA_AUDIT=true."""
    stats = get_stats()
    total_events = int(stats["total_events"])
    by_violation: dict[str, int] = stats["by_violation_type"]
    by_camera: dict[str, int] = stats["by_camera"]
    by_severity: dict[str, int] = stats["by_severity"]
    fp_rate = float(stats["false_positive_rate_pct"])

    top_violation = next(iter(by_violation.keys()), "none")
    hotspot_camera = next(iter(by_camera.keys()), "none")
    recommendations = _deterministic_recommendations(
        top_violation, hotspot_camera, total_events, fp_rate
    )

    fallback_report = ShiftAuditReport(
        period=period,
        total_events=total_events,
        top_violation=top_violation,
        hotspot_camera=hotspot_camera,
        severity_breakdown=by_severity,
        recommended_actions=recommendations,
        source="deterministic",
    )

    enable_ollama = os.environ.get("ENABLE_OLLAMA_AUDIT", "false").strip().lower() == "true"
    ollama_url = os.environ.get("OLLAMA_BASE_URL", "").strip()
    ollama_model = os.environ.get("OLLAMA_MODEL", "llama3.2:3b").strip()

    if not enable_ollama or not ollama_url or total_events == 0:
        return fallback_report

    prompt = (
        "Return ONLY valid JSON with key 'recommended_actions' (list of 3 concise industrial lab safety "
        f"actions) for this PPE shift summary: total_events={total_events}, "
        f"top_violation={top_violation}, hotspot_camera={hotspot_camera}, "
        f"severity_breakdown={json.dumps(by_severity)}, false_positive_rate_pct={fp_rate}."
    )
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(
                f"{ollama_url.rstrip('/')}/api/generate",
                json={"model": ollama_model, "prompt": prompt, "stream": False, "format": "json"},
            )
            resp.raise_for_status()
            parsed = json.loads(resp.json().get("response", "{}"))
            actions = parsed.get("recommended_actions")
            if isinstance(actions, list) and all(isinstance(a, str) and a.strip() for a in actions):
                return fallback_report.model_copy(
                    update={"recommended_actions": actions[:5], "source": "ollama"}
                )
    except Exception as exc:
        logger.warning("Optional Ollama audit unavailable, using deterministic fallback: %s", exc)

    return fallback_report
