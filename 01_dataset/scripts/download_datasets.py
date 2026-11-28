#!/usr/bin/env python3
"""Idempotent Kaggle + Roboflow PPE dataset downloader into 01_dataset/raw/."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import tempfile
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import yaml
from dotenv import load_dotenv


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATASET_ROOT = PROJECT_ROOT / "01_dataset"
RAW_ROOT = DATASET_ROOT / "raw"
IMAGE_SUFFIXES = {".bmp", ".jpeg", ".jpg", ".png", ".tif", ".tiff", ".webp"}
SH17_CLASSES = [
    "person",
    "ear",
    "ear-mufs",
    "face",
    "face-guard",
    "face-mask",
    "foot",
    "tool",
    "glasses",
    "gloves",
    "helmet",
    "hands",
    "head",
    "medical-suit",
    "shoes",
    "safety-suit",
    "safety-vest",
]


@dataclass(frozen=True)
class DatasetSpec:
    key: str
    name: str
    target_name: str
    source: str
    workspace: str | None = None
    project: str | None = None

    @property
    def target(self) -> Path:
        return RAW_ROOT / self.target_name


DATASETS = (
    DatasetSpec(
        key="sh17",
        name="SH17 Dataset for PPE Detection",
        target_name="sh17",
        source="kaggle:mugheesahmad/sh17-dataset-for-ppe-detection",
    ),
    DatasetSpec(
        key="ppe_by_laboratory",
        name="PPE by Laboratory",
        target_name="ppe_by_laboratory",
        source="roboflow:laboratory-cgd3p/ppe-grpbh",
        workspace="laboratory-cgd3p",
        project="ppe-grpbh",
    ),
    DatasetSpec(
        key="ppe_detection_ua",
        name="PPE Detection UA",
        target_name="ppe_detection_ua",
        source="roboflow:ppe-meotf/ppe-detection-ua",
        workspace="ppe-meotf",
        project="ppe-detection-ua",
    ),
    DatasetSpec(
        key="ppe_welding",
        name="PPE-Welding",
        target_name="ppe_welding",
        source="roboflow:surshri280-gmail-com/ppe-welding",
        workspace="surshri280-gmail-com",
        project="ppe-welding",
    ),
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _credential_state() -> tuple[bool, bool]:
    username = os.environ.get("KAGGLE_USERNAME", "").strip()
    key = os.environ.get("KAGGLE_KEY", "").strip()
    if bool(username) != bool(key):
        raise ValueError(
            "Set both KAGGLE_USERNAME and KAGGLE_KEY in .env, or configure "
            "~/.kaggle/kaggle.json."
        )

    config_path = Path.home() / ".kaggle" / "kaggle.json"
    has_config = False
    if config_path.is_file():
        try:
            config = json.loads(config_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(
                f"Could not read valid Kaggle credentials at {config_path}."
            ) from exc
        if not isinstance(config, dict):
            raise ValueError(
                f"Kaggle credentials at {config_path} must be a JSON object."
            )
        has_config = bool(config.get("username") and config.get("key"))

    return bool(username and key) or has_config, bool(
        os.environ.get("ROBOFLOW_API_KEY", "").strip()
    )


def _validate_credentials() -> None:
    has_kaggle, has_roboflow = _credential_state()
    missing = []
    if not has_kaggle:
        missing.append(
            "Kaggle: set KAGGLE_USERNAME and KAGGLE_KEY in .env or configure "
            "~/.kaggle/kaggle.json"
        )
    if not has_roboflow:
        missing.append("Roboflow: set ROBOFLOW_API_KEY in .env")
    if missing:
        raise ValueError("Missing dataset credentials. " + "; ".join(missing))


def _nonempty_directory(path: Path) -> bool:
    return path.is_dir() and next(path.iterdir(), None) is not None


def _has_training_data(path: Path) -> bool:
    return any(_nonempty_directory(path / folder) for folder in ("images", "train"))


def _find_sh17_root(staging: Path) -> Path:
    candidates = [staging]
    candidates.extend(path.parent for path in staging.rglob("train_files.txt"))
    for candidate in candidates:
        if (
            (candidate / "images").is_dir()
            and (candidate / "labels").is_dir()
            and (candidate / "train_files.txt").is_file()
            and (candidate / "val_files.txt").is_file()
        ):
            return candidate
    raise ValueError(
        "SH17 extraction is missing images/, labels/, train_files.txt, "
        "or val_files.txt."
    )


def _find_yolo_root(staging: Path) -> Path:
    candidates = [staging]
    candidates.extend(path.parent for path in staging.rglob("data.yaml"))
    for candidate in candidates:
        if (candidate / "data.yaml").is_file() and any(
            (candidate / folder).is_dir() for folder in ("images", "train")
        ):
            return candidate
    raise ValueError(
        "Roboflow export is missing data.yaml and an images/ or train/ folder."
    )


def _download_sh17(staging: Path) -> Path:
    try:
        from kaggle.api.kaggle_api_extended import KaggleApi

        api = KaggleApi()
        api.authenticate()
        api.dataset_download_files(
            "mugheesahmad/sh17-dataset-for-ppe-detection",
            path=str(staging),
            unzip=True,
            quiet=False,
        )
    except Exception as exc:
        raise RuntimeError(
            "Kaggle SH17 download failed "
            f"({type(exc).__name__}). Check your Kaggle credentials and "
            "dataset access, then retry."
        ) from None
    return _find_sh17_root(staging)


def _version_number(version: Any) -> int:
    value = getattr(version, "version", None)
    if value is None and isinstance(version, dict):
        value = version.get("version")
    try:
        return int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(
            "Roboflow returned a dataset version without a numeric version."
        ) from exc


def _download_roboflow(spec: DatasetSpec, staging: Path) -> tuple[Path, int]:
    try:
        from roboflow import Roboflow

        rf = Roboflow(api_key=os.environ["ROBOFLOW_API_KEY"])
        project = rf.workspace(spec.workspace).project(spec.project)
        versions = project.versions()
        if not versions:
            raise ValueError("The Roboflow project has no dataset versions.")
        latest = max(versions, key=_version_number)
        version_number = _version_number(latest)
        latest.download("yolov8", location=str(staging), overwrite=True)
    except Exception as exc:
        raise RuntimeError(
            f"Roboflow download failed for {spec.name} "
            f"({type(exc).__name__}). Check the API key, Universe access, "
            "and project availability."
        ) from None
    return _find_yolo_root(staging), version_number


def _class_mapping(dataset_root: Path, *, sh17: bool) -> dict[str, str]:
    for filename in ("data.yaml", "sh17.yaml"):
        config_path = dataset_root / filename
        if not config_path.is_file():
            continue
        try:
            config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
        except (OSError, yaml.YAMLError) as exc:
            raise ValueError(f"Could not parse {config_path}.") from exc
        names = config.get("names") if isinstance(config, dict) else None
        if (
            isinstance(names, list)
            and names
            and all(isinstance(name, str) for name in names)
        ):
            return {str(index): name for index, name in enumerate(names)}
        if isinstance(names, dict) and names:
            try:
                indexed = [(int(index), name) for index, name in names.items()]
            except (TypeError, ValueError) as exc:
                raise ValueError(
                    f"Class indexes in {config_path} must be integers."
                ) from exc
            if (
                all(index >= 0 and isinstance(name, str) for index, name in indexed)
                and len({index for index, _ in indexed}) == len(indexed)
            ):
                return {str(index): name for index, name in sorted(indexed)}
    if sh17:
        return {str(index): name for index, name in enumerate(SH17_CLASSES)}
    raise ValueError(f"No valid class list found in {dataset_root / 'data.yaml'}.")


def _count_images(dataset_root: Path) -> int:
    return sum(
        1
        for path in dataset_root.rglob("*")
        if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES
    )


def _count_labels(dataset_root: Path) -> int:
    label_dirs = (
        path
        for path in dataset_root.rglob("labels")
        if path.is_dir() and not path.is_symlink()
    )
    return sum(
        1
        for label_dir in label_dirs
        for path in label_dir.rglob("*.txt")
        if path.is_file()
    )


def _scan_dataset(spec: DatasetSpec, dataset_root: Path) -> dict[str, Any]:
    class_mapping = _class_mapping(dataset_root, sh17=spec.key == "sh17")
    classes = list(class_mapping.values())
    image_count = _count_images(dataset_root)
    label_count = _count_labels(dataset_root)
    if image_count == 0:
        raise ValueError(f"No images found in {dataset_root}.")
    return {
        "dataset_name": spec.name,
        "source": spec.source,
        "local_path": spec.target.relative_to(PROJECT_ROOT).as_posix(),
        "image_count": image_count,
        "label_count": label_count,
        "classes": classes,
        "original_class_mapping": class_mapping,
    }


def _move_path(source: Path, target: Path) -> None:
    attempts = 6
    for attempt in range(attempts):
        try:
            os.replace(source, target)
            return
        except PermissionError as exc:
            if target.exists() or target.is_symlink():
                raise FileExistsError(
                    f"Refusing to overwrite a path created during promotion: {target}."
                ) from exc
            if not source.exists() and not source.is_symlink():
                raise
            if attempt == attempts - 1:
                raise PermissionError(
                    f"Windows denied moving {source} to {target} after {attempts} "
                    "attempts. Close processes using the dataset and retry."
                ) from exc
            time.sleep(0.25 * (2**attempt))


def _replace_dataset(
    source: Path, target: Path, raw_root: Path, *, force: bool
) -> None:
    if target.is_symlink():
        raise ValueError(f"Refusing to replace symlink target {target}.")
    if target.exists() and not force:
        raise FileExistsError(
            f"{target} already exists but has no non-empty images/ or train/ "
            "folder. Inspect it or rerun with --force to replace it."
        )

    backup: Path | None = None
    if target.exists():
        backup = raw_root / f".{target.name}.backup-{uuid.uuid4().hex}"
        _move_path(target, backup)
    try:
        _move_path(source, target)
    except OSError:
        if backup is not None and not target.exists():
            _move_path(backup, target)
        raise

    if backup is not None:
        if backup.parent.resolve() != raw_root.resolve() or backup.is_symlink():
            raise RuntimeError(f"Refusing to remove unexpected backup path {backup}.")
        if backup.is_dir():
            shutil.rmtree(backup)
        else:
            backup.unlink()


def _load_manifest(path: Path) -> dict[str, Any]:
    if path.is_symlink():
        raise ValueError(f"Refusing to read manifest symlink {path}.")
    if not path.exists():
        return {"datasets": {}}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Could not read existing manifest at {path}.") from exc
    if not isinstance(data, dict) or not isinstance(data.get("datasets", {}), dict):
        raise ValueError(f"Existing manifest at {path} has an invalid structure.")
    if any(not isinstance(record, dict) for record in data.get("datasets", {}).values()):
        raise ValueError(f"Existing manifest at {path} has an invalid dataset record.")
    return data


def _write_manifest(path: Path, manifest: dict[str, Any]) -> None:
    if path.is_symlink():
        raise ValueError(f"Refusing to replace manifest symlink {path}.")
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=path.parent,
            prefix=".manifest-",
            suffix=".tmp",
            delete=False,
        ) as temporary:
            temporary_path = Path(temporary.name)
            json.dump(manifest, temporary, indent=2, ensure_ascii=False)
            temporary.write("\n")
            temporary.flush()
            os.fsync(temporary.fileno())
        os.replace(temporary_path, path)
    finally:
        if temporary_path is not None and temporary_path.exists():
            temporary_path.unlink()


def _print_summary(records: list[dict[str, Any]]) -> None:
    headings = ("Dataset", "Local path", "Images", "Labels", "Classes")
    rows = [
        (
            record["dataset_name"],
            record["local_path"],
            str(record["image_count"]),
            str(record["label_count"]),
            ", ".join(record["classes"]),
        )
        for record in records
    ]
    widths = [
        max(len(headings[index]), *(len(row[index]) for row in rows))
        for index in range(len(headings))
    ]
    print("\nDataset download summary")
    print(" | ".join(heading.ljust(widths[i]) for i, heading in enumerate(headings)))
    print("-+-".join("-" * width for width in widths))
    for row in rows:
        print(" | ".join(value.ljust(widths[i]) for i, value in enumerate(row)))


def download_all(*, force: bool) -> None:
    _validate_credentials()
    if DATASET_ROOT.is_symlink() or RAW_ROOT.is_symlink():
        raise ValueError("Refusing to use a symlinked 01_dataset/raw directory.")
    RAW_ROOT.mkdir(parents=True, exist_ok=True)
    raw_root = RAW_ROOT.resolve()
    if raw_root.parent != DATASET_ROOT.resolve():
        raise ValueError(
            "Resolved 01_dataset/raw directory is outside 01_dataset."
        )
    manifest_path = raw_root / "manifest.json"
    manifest = _load_manifest(manifest_path)
    prior_records = manifest.get("datasets", {})
    records = []

    for spec in DATASETS:
        if spec.target.is_symlink():
            raise ValueError(f"Refusing to use symlink dataset target {spec.target}.")
        if _has_training_data(spec.target) and not force:
            dataset_root = spec.target
            prior_record = prior_records.get(spec.key, {})
            downloaded_at = prior_record.get("downloaded_at_utc")
            print(f"Skipping {spec.name}: existing training data found.")
            version_number = prior_record.get("version")
            record = _scan_dataset(spec, dataset_root)
        else:
            if spec.target.exists() and not force:
                raise FileExistsError(
                    f"{spec.target} exists but has no non-empty images/ or "
                    "train/ folder. Inspect it or rerun with --force."
                )
            staging = Path(
                tempfile.mkdtemp(prefix=f".{spec.key}.staging-", dir=raw_root)
            )
            try:
                if spec.key == "sh17":
                    dataset_root = _download_sh17(staging)
                    version_number = None
                else:
                    dataset_root, version_number = _download_roboflow(spec, staging)
                record = _scan_dataset(spec, dataset_root)
                _replace_dataset(
                    dataset_root, spec.target, raw_root, force=force
                )
            finally:
                if staging.exists():
                    shutil.rmtree(staging)
            downloaded_at = _utc_now()
            print(f"Downloaded {spec.name}.")

        record["timestamp_utc"] = _utc_now()
        record["downloaded_at_utc"] = downloaded_at
        record["version"] = version_number
        records.append(record)
        manifest.setdefault("datasets", {})[spec.key] = record

    manifest["generated_at_utc"] = _utc_now()
    _write_manifest(manifest_path, manifest)
    _print_summary(records)
    print(f"\nManifest: {manifest_path.relative_to(PROJECT_ROOT).as_posix()}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Download and stage SH17 and Roboflow PPE datasets into 01_dataset/raw/."
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="redownload datasets and replace existing target directories",
    )
    args = parser.parse_args(argv)
    load_dotenv(PROJECT_ROOT / ".env")

    try:
        download_all(force=args.force)
    except (FileExistsError, RuntimeError, ValueError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
