"""Reusable real-time process logger & Ultralytics epoch telemetry helper."""

from __future__ import annotations

import logging
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, TextIO

PROJECT_ROOT = Path(__file__).resolve().parents[2]
LOGS_DIR = PROJECT_ROOT / "02_model_training" / "logs"


class _TeeStream:
    """Tees writes to original console stream, timestamped log, and latest log with immediate flush."""

    def __init__(self, primary: TextIO, *mirrors: TextIO) -> None:
        self._primary = primary
        self._mirrors = mirrors

    def write(self, data: str) -> int:
        if not data:
            return 0
        self._primary.write(data)
        self._primary.flush()
        for stream in self._mirrors:
            stream.write(data)
            stream.flush()
        return len(data)

    def flush(self) -> None:
        self._primary.flush()
        for stream in self._mirrors:
            stream.flush()

    def isatty(self) -> bool:
        return getattr(self._primary, "isatty", lambda: False)()

    @property
    def encoding(self) -> str:
        return getattr(self._primary, "encoding", "utf-8")


class ProcessLogger:
    """Context manager that tees stdout/stderr/logging to timestamped + latest log files."""

    def __init__(self, step_name: str, logs_dir: Path = LOGS_DIR) -> None:
        self.step_name = step_name
        self.logs_dir = logs_dir
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.timestamped_log = self.logs_dir / f"{step_name}_{stamp}.log"
        self.latest_log = self.logs_dir / f"{step_name}_latest.log"
        self._orig_stdout: TextIO | None = None
        self._orig_stderr: TextIO | None = None
        self._f_ts: TextIO | None = None
        self._f_latest: TextIO | None = None
        self.start_monotonic: float = 0.0

    def __enter__(self) -> "ProcessLogger":
        self.start_monotonic = time.monotonic()
        self._f_ts = self.timestamped_log.open("w", encoding="utf-8", buffering=1)
        self._f_latest = self.latest_log.open("w", encoding="utf-8", buffering=1)

        self._orig_stdout = sys.stdout
        self._orig_stderr = sys.stderr
        sys.stdout = _TeeStream(self._orig_stdout, self._f_ts, self._f_latest)  # type: ignore[assignment]
        sys.stderr = _TeeStream(self._orig_stderr, self._f_ts, self._f_latest)  # type: ignore[assignment]

        # Rebind root logger handlers to teed stdout
        root_logger = logging.getLogger()
        root_logger.setLevel(logging.INFO)
        for h in list(root_logger.handlers):
            root_logger.removeHandler(h)
        handler = logging.StreamHandler(sys.stdout)
        handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
        root_logger.addHandler(handler)

        self._log_startup_banner()
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        elapsed_min = (time.monotonic() - self.start_monotonic) / 60.0
        status = "FAILED" if exc_type is not None else "COMPLETED"
        print(
            f"\n[PROCESS {status}] step={self.step_name} | elapsed={elapsed_min:.2f} min | "
            f"log={self.timestamped_log.relative_to(PROJECT_ROOT).as_posix()}",
            flush=True,
        )
        if self._orig_stdout is not None:
            sys.stdout = self._orig_stdout
        if self._orig_stderr is not None:
            sys.stderr = self._orig_stderr
        if self._f_ts is not None:
            self._f_ts.close()
        if self._f_latest is not None:
            self._f_latest.close()

    def _log_startup_banner(self) -> None:
        py_ver = sys.version.split()[0]
        torch_ver = cuda_ver = gpu_info = "unavailable"
        try:
            import torch

            torch_ver = torch.__version__
            cuda_ver = str(torch.version.cuda)
            if torch.cuda.is_available():
                props = torch.cuda.get_device_properties(0)
                gpu_info = f"{props.name} ({props.total_memory / (1024**2):.0f} MiB)"
            else:
                gpu_info = "CPU only"
        except ImportError:
            pass

        rel_latest = self.latest_log.relative_to(PROJECT_ROOT)
        print("=" * 88, flush=True)
        print(f"[START] step={self.step_name} | utc={datetime.now(timezone.utc).isoformat()}", flush=True)
        print(f"[ENV]   pid={os.getpid()} | python={py_ver} | torch={torch_ver} | cuda={cuda_ver}", flush=True)
        print(f"[GPU]   {gpu_info}", flush=True)
        print(f"[CMD]   {' '.join(sys.argv)}", flush=True)
        print(f"[LOGS]  timestamped={self.timestamped_log.relative_to(PROJECT_ROOT).as_posix()}", flush=True)
        print(f"[LOGS]  latest={rel_latest.as_posix()}", flush=True)
        print(f"[TAIL]  Get-Content {str(rel_latest)} -Wait -Tail 30", flush=True)
        print("=" * 88, flush=True)


def register_epoch_telemetry(model: Any, total_epochs: int) -> None:
    """Attach an Ultralytics on_fit_epoch_end callback emitting structured one-line telemetry."""
    fit_start = time.monotonic()

    def _on_fit_epoch_end(trainer: Any) -> None:
        epoch_num = int(getattr(trainer, "epoch", 0)) + 1
        epochs = int(getattr(trainer, "epochs", total_epochs))

        loss_str = "n/a"
        try:
            loss_dict = getattr(trainer, "loss_items", None)
            tloss = getattr(trainer, "tloss", None)
            if isinstance(loss_dict, dict):
                b = float(loss_dict.get("train/box_loss", loss_dict.get("box_loss", 0.0)))
                c = float(loss_dict.get("train/cls_loss", loss_dict.get("cls_loss", 0.0)))
                d = float(loss_dict.get("train/dfl_loss", loss_dict.get("dfl_loss", 0.0)))
                loss_str = f"{b:.4f}/{c:.4f}/{d:.4f}"
            elif tloss is not None and len(tloss) >= 3:
                loss_str = f"{float(tloss[0]):.4f}/{float(tloss[1]):.4f}/{float(tloss[2]):.4f}"
            elif loss_dict is not None and len(loss_dict) >= 3:
                vals = list(loss_dict)
                loss_str = f"{float(vals[0]):.4f}/{float(vals[1]):.4f}/{float(vals[2]):.4f}"
        except Exception:
            loss_str = "n/a"

        metrics = getattr(trainer, "metrics", {}) or {}
        map50 = float(metrics.get("metrics/mAP50(B)", 0.0))
        map50_95 = float(metrics.get("metrics/mAP50-95(B)", 0.0))

        peak_vram_mb = 0.0
        try:
            import torch

            if torch.cuda.is_available():
                peak_vram_mb = torch.cuda.max_memory_allocated() / (1024 * 1024)
        except ImportError:
            pass

        elapsed_min = (time.monotonic() - fit_start) / 60.0
        eta_min = (elapsed_min / epoch_num) * max(0, epochs - epoch_num) if epoch_num > 0 else 0.0

        print(
            f"[TELEMETRY] epoch={epoch_num:02d}/{epochs:02d} | train_box/cls/dfl={loss_str} | "
            f"val_mAP50={map50:.4f} | val_mAP50-95={map50_95:.4f} | "
            f"peak_vram_mb={peak_vram_mb:.1f} | elapsed_min={elapsed_min:.2f} | eta_min={eta_min:.2f}",
            flush=True,
        )

    model.add_callback("on_fit_epoch_end", _on_fit_epoch_end)
