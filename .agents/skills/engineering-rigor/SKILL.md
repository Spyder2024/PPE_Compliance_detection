---
name: engineering-rigor
description: Meta-skill enforcing inspect-first discipline, non-destructive phased execution, mandatory runtime verification via venv_cuda, and simple debuggable implementations.
---

# Engineering Rigor — Execution & Verification Protocol

Follow this protocol on every coding, refactoring, dataset, training, or deployment task in this repository.

## 1. Inspect Before Writing
- Always read existing source-of-truth files before writing or modifying code:
  - `01_dataset/configs/class_mapping.yaml` (canonical class IDs and remap rules)
  - `01_dataset/raw/manifest.json` (staged dataset counts and original class maps)
  - `02_model_training/configs/*.yaml` and `03_deployment/configs/cameras.yaml`
- Never assume file paths, class indices, or environment variables without inspecting them first.

## 2. Non-Destructive, Phased Execution
- Work phase-by-phase with clear, small, reviewable steps.
- Never permanently delete user data, raw datasets, or trained weights; move superseded files to `_legacy_archive/` when archiving.
- Keep `01_dataset/raw/` and `.env` untouched unless explicitly instructed.

## 3. Mandatory Verification After Edits
- Never claim code works without running it. After every edit, run targeted checks using `venv_cuda\Scripts\python.exe` (or `python` if active):
  - **Syntax:** `py_compile` on all modified `.py` files.
  - **Configs:** `yaml.safe_load` on all modified `.yaml`/`.yml` files.
  - **Behavior:** Dry-run CLI execution, unit test, or smoke check where applicable.
- Report exact pass/fail command outputs; fix all errors before finishing.

## 4. Simplicity Over Over-Engineering
- Prefer clear, flat, debuggable Python modules over unnecessary factory layers, metaclasses, or premature abstractions.
- Only add dependencies that are actively imported and declared in the corresponding `requirements.txt`.
