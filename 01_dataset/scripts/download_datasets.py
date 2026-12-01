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
    DatasetSpec(
        key="masters_lab_ppe",
        name="Masters Lab PPE",
        target_name="masters_lab_ppe",
        source="roboflow:masters-ppe/lab-ppe",
        workspace="masters-ppe",
        project="lab-ppe",
    ),
    DatasetSpec(
        key="kaggle_ppe_v1",
        name="Kaggle PPE Detection v1",
        target_name="kaggle_ppe_v1",
        source="kaggle:beyzakucuk/ppe-detection-v1",
    ),
    DatasetSpec(
        key="spearpath_ppe_2",
        name="Spearpath PPE-2",
        target_name="spearpath_ppe_2",
        source="ultralytics:spearpath/ppe-2",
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
    if any(_nonempty_directory(path / folder) for folder in ("images", "train")):
        return True
    if path.is_dir():
        return any(
            p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES
            for p in path.rglob("*")
        )
    return False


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


def _find_generic_dataset_root(staging: Path) -> Path:
    candidates = [staging]
    candidates.extend(path.parent for path in staging.rglob("data.yaml"))
    for candidate in candidates:
        if (candidate / "data.yaml").is_file() and any(
            (candidate / folder).is_dir() for folder in ("images", "train")
        ):
            return candidate
    for folder in ("images", "train"):
        for match in staging.rglob(folder):
            if match.is_dir():
                return match.parent
    if any(p.is_file() and p.suffix.lower() in IMAGE_SUFFIXES for p in staging.rglob("*")):
        return staging
    raise ValueError(f"No images or YOLO directories found in {staging}.")


def _download_kaggle_dataset(slug: str, staging: Path) -> Path:
    try:
        from kaggle.api.kaggle_api_extended import KaggleApi

        api = KaggleApi()
        api.authenticate()
        api.dataset_download_files(
            slug,
            path=str(staging),
            unzip=True,
            quiet=False,
        )
    except Exception as exc:
        raise RuntimeError(
            f"Kaggle download failed for {slug} ({type(exc).__name__}: {exc}). "
            "Check your Kaggle credentials and dataset access, then retry."
        ) from None
    return _find_generic_dataset_root(staging)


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


def _download_ultralytics_spearpath(staging: Path) -> Path | None:
    """Attempt public/API download of spearpath/ppe-2; return None if auth-gated."""
    import urllib.request
    import zipfile

    candidate_urls = [
        "https://hub.ultralytics.com/datasets/spearpath/ppe-2",
        "https://platform.ultralytics.com/spearpath/ppe-2/export?format=yolov8",
        "https://api.ultralytics.com/v1/datasets/spearpath/ppe-2/download",
    ]
    api_key = os.environ.get("ULTRALYTICS_API_KEY", "").strip()
    headers = {"User-Agent": "Mozilla/5.0"}
    if api_key:
        headers["x-api-key"] = api_key

    for url in candidate_urls:
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=20) as resp:
                ctype = (resp.headers.get("Content-Type") or "").lower()
                if "zip" in ctype or "octet-stream" in ctype:
                    zip_path = staging / "spearpath_ppe_2.zip"
                    zip_path.write_bytes(resp.read())
                    with zipfile.ZipFile(zip_path, "r") as zf:
                        zf.extractall(staging)
                    zip_path.unlink(missing_ok=True)
                    return _find_generic_dataset_root(staging)
        except Exception:
            continue
    return None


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


def _download_roboflow_unversioned(spec: DatasetSpec, staging: Path) -> tuple[Path, int]:
    """Fallback downloader via Roboflow Search + Image API when project has 0 generated versions."""
    from concurrent.futures import ThreadPoolExecutor, as_completed
    import requests

    api_key = os.environ["ROBOFLOW_API_KEY"]
    base = f"https://api.roboflow.com/{spec.workspace}/{spec.project}"

    meta_resp = requests.get(f"{base}?api_key={api_key}", timeout=30)
    meta_resp.raise_for_status()
    meta = meta_resp.json()
    proj = meta.get("project", {})
    raw_classes = sorted((proj.get("classes") or {}).keys())
    if not raw_classes:
        raise ValueError(f"No classes found in Roboflow project {spec.workspace}/{spec.project}.")
    class_to_idx = {name: i for i, name in enumerate(raw_classes)}

    image_entries: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    offset = 0
    limit = 250
    while True:
        s_resp = requests.post(
            f"{base}/search?api_key={api_key}",
            json={"offset": offset, "limit": limit},
            timeout=30,
        )
        s_resp.raise_for_status()
        s_data = s_resp.json()
        results = s_data.get("results") or []
        if not results:
            break
        for item in results:
            img_id = item.get("id")
            if img_id and img_id not in seen_ids:
                seen_ids.add(img_id)
                image_entries.append(item)
        offset += len(results)
        total = int(s_data.get("total") or 0)
        if offset >= total:
            break

    if not image_entries:
        raise ValueError(f"Roboflow search returned 0 images for {spec.workspace}/{spec.project}.")

    session = requests.Session()
    adapter = requests.adapters.HTTPAdapter(pool_connections=24, pool_maxsize=24)
    session.mount("https://", adapter)

    def _fetch_one(item: dict[str, Any]) -> bool:
        img_id = item["id"]
        resp = session.get(f"{base}/images/{img_id}?api_key={api_key}", timeout=30)
        if resp.status_code != 200:
            return False
        img_obj = resp.json().get("image") or {}
        url = (img_obj.get("urls") or {}).get("original")
        if not url:
            return False
        split = img_obj.get("split") or item.get("split") or "train"
        if split not in {"train", "valid", "test"}:
            split = "train"
        ann = img_obj.get("annotation") or {}
        img_w = float(ann.get("width") or 0)
        img_h = float(ann.get("height") or 0)
        boxes = ann.get("boxes") or []
        if img_w <= 0 or img_h <= 0:
            return False

        img_bytes_resp = session.get(url, timeout=30)
        if img_bytes_resp.status_code != 200:
            return False

        orig_name = Path(img_obj.get("name") or f"{img_id}.jpg").name
        ext = Path(orig_name).suffix or ".jpg"
        stem = f"{Path(orig_name).stem}_{img_id[:6]}"

        img_dir = staging / split / "images"
        lbl_dir = staging / split / "labels"
        img_dir.mkdir(parents=True, exist_ok=True)
        lbl_dir.mkdir(parents=True, exist_ok=True)

        (img_dir / f"{stem}{ext}").write_bytes(img_bytes_resp.content)
        yolo_lines: list[str] = []
        for box in boxes:
            label = box.get("label")
            if label not in class_to_idx:
                continue
            cid = class_to_idx[label]
            cx = max(0.0, min(1.0, float(box["x"]) / img_w))
            cy = max(0.0, min(1.0, float(box["y"]) / img_h))
            bw = max(0.0, min(1.0, float(box["width"]) / img_w))
            bh = max(0.0, min(1.0, float(box["height"]) / img_h))
            yolo_lines.append(f"{cid} {cx:.6f} {cy:.6f} {bw:.6f} {bh:.6f}")
        (lbl_dir / f"{stem}.txt").write_text("\n".join(yolo_lines) + ("\n" if yolo_lines else ""), encoding="utf-8")
        return True

    print(f"Found {len(image_entries)} images in {spec.workspace}/{spec.project}; downloading...", flush=True)
    fetched = 0
    done_count = 0
    with ThreadPoolExecutor(max_workers=16) as pool:
        futures = [pool.submit(_fetch_one, item) for item in image_entries]
        for fut in as_completed(futures):
            done_count += 1
            if fut.result():
                fetched += 1
            if done_count % 250 == 0 or done_count == len(image_entries):
                print(f"  [{spec.key}] {done_count}/{len(image_entries)} processed ({fetched} saved)", flush=True)

    data_yaml = {
        "nc": len(raw_classes),
        "names": raw_classes,
        "train": "train/images",
        "val": "valid/images",
        "test": "test/images",
    }
    (staging / "data.yaml").write_text(yaml.safe_dump(data_yaml, sort_keys=False), encoding="utf-8")
    print(f"Downloaded {fetched}/{len(image_entries)} images via Roboflow Image API for {spec.name}.")
    return _find_yolo_root(staging), 0


def _download_roboflow(spec: DatasetSpec, staging: Path) -> tuple[Path, int]:
    try:
        from roboflow import Roboflow

        rf = Roboflow(api_key=os.environ["ROBOFLOW_API_KEY"])
        project = rf.workspace(spec.workspace).project(spec.project)
        versions = project.versions()
        if not versions:
            print(f"{spec.name} has 0 published Roboflow versions; using Search + Image API fallback...")
            return _download_roboflow_unversioned(spec, staging)
        latest = max(versions, key=_version_number)
        version_number = _version_number(latest)
        latest.download("yolov8", location=str(staging), overwrite=True)
    except Exception as exc:
        raise RuntimeError(
            f"Roboflow download failed for {spec.name} "
            f"({type(exc).__name__}: {exc}). Check the API key, Universe access, "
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
    return {}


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
                elif spec.source.startswith("kaggle:"):
                    slug = spec.source.split(":", 1)[1]
                    dataset_root = _download_kaggle_dataset(slug, staging)
                    version_number = None
                elif spec.source.startswith("ultralytics:"):
                    dataset_root_opt = _download_ultralytics_spearpath(staging)
                    if dataset_root_opt is None:
                        print(
                            f"[SKIP] {spec.name} ({spec.source}) is auth-gated or not publicly downloadable as a zip. "
                            f"Place files manually in {spec.target} if desired; skipping gracefully."
                        )
                        continue
                    dataset_root = dataset_root_opt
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
