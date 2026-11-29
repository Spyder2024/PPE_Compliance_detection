#!/usr/bin/env python3
"""Privacy-by-design retention cleanup: delete blurred evidence JPEGs older than TTL hours.

Preserves .gitkeep and leaves anonymized SQLite compliance metrics untouched.
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

EVIDENCE_DIR = Path(__file__).resolve().parent
IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png"}


def purge_old_snapshots(
    evidence_dir: Path, retention_hours: float = 48.0, dry_run: bool = False
) -> dict[str, int]:
    cutoff = time.time() - (retention_hours * 3600.0)
    scanned = 0
    matched = 0
    removed = 0

    for item in sorted(evidence_dir.iterdir()):
        if not item.is_file() or item.name == ".gitkeep":
            continue
        if item.suffix.lower() not in IMAGE_SUFFIXES:
            continue
        scanned += 1
        if item.stat().st_mtime < cutoff:
            matched += 1
            if dry_run:
                print(f"[DRY-RUN] Would delete expired snapshot: {item.name}")
            else:
                item.unlink()
                removed += 1
                print(f"[DELETED] Expired snapshot: {item.name}")

    print(
        f"Retention cleanup (TTL={retention_hours:.1f}h, dry_run={dry_run}): "
        f"scanned={scanned}, expired={matched}, removed={removed}"
    )
    return {"scanned": scanned, "expired": matched, "removed": removed}


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Delete blurred JPEG evidence snapshots older than --retention-hours."
    )
    parser.add_argument(
        "--retention-hours",
        type=float,
        default=48.0,
        help="Delete evidence images older than this many hours (default: 48).",
    )
    parser.add_argument(
        "--evidence-dir",
        type=Path,
        default=EVIDENCE_DIR,
        help="Directory containing blurred evidence snapshots.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Report expired files without deleting them.",
    )
    args = parser.parse_args()
    purge_old_snapshots(args.evidence_dir, args.retention_hours, args.dry_run)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
