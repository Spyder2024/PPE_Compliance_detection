#!/usr/bin/env python3
"""Delete blurred JPEG evidence snapshots older than N days (default: 7 days)."""

from __future__ import annotations

import argparse
import time
from pathlib import Path

EVIDENCE_DIR = Path(__file__).resolve().parent


def purge_old_snapshots(evidence_dir: Path, retention_days: float, dry_run: bool) -> int:
    cutoff = time.time() - (retention_days * 86400.0)
    removed = 0
    for jpg in sorted(evidence_dir.glob("*.jpg")):
        if jpg.stat().st_mtime < cutoff:
            if dry_run:
                print(f"[DRY-RUN] Would remove {jpg.name}")
            else:
                jpg.unlink()
            removed += 1
    print(f"Retention cleanup complete: {removed} snapshot(s) {'matched' if dry_run else 'removed'}.")
    return removed


def main() -> int:
    parser = argparse.ArgumentParser(description="Clean up expired blurred evidence JPEGs.")
    parser.add_argument("--days", type=float, default=7.0)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    purge_old_snapshots(EVIDENCE_DIR, args.days, args.dry_run)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
