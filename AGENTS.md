# Agent Guide

This file guides future coding-agent sessions in this repo.

## Project Intent

This is a Python learning project for detecting and reviewing duplicate and
near-duplicate photos. Favor clear, explicit implementations over high-level
libraries that hide the core logic. Do not replace the manual pHash, SHA256,
Hamming-distance, or graph-clustering logic with packages like `imagededup`.

The project must remain read-only unless the user explicitly asks for deletion
behavior. Current output is recommendation-only.

## Current Workflow

The shared pipeline lives in `photo_dedupe/pipeline.py` and is used by both:

- CLI: `main.py` -> `photo_dedupe/main.py`
- GUI: `review_app.py`

The core pipeline:

1. Scan images recursively with `photo_dedupe/ingest.py`
2. Compute SHA256 exact hashes with `photo_dedupe/hashing.py`
3. Compute manual pHash values with `photo_dedupe/hashing.py`
4. Compare pHashes with Hamming distance
5. Build near-duplicate connected components in `photo_dedupe/grouping.py`
6. Score image quality in `photo_dedupe/scoring.py`
7. Recommend deleting every clustered image except the top-quality image
8. Write CSV rows with `photo_dedupe/report.py`
9. Optionally render thumbnail clusters in the Flask GUI

## Commands

Use the repo venv:

```bash
.venv/bin/python ...
```

Run tests:

```bash
.venv/bin/python -m unittest discover
```

Compile-check:

```bash
.venv/bin/python -m compileall main.py review_app.py photo_dedupe tests
```

Run the CLI on the sample images:

```bash
.venv/bin/python main.py --input_dir test_images --output test_report.csv --phash-threshold 20
```

Run the GUI:

```bash
.venv/bin/python review_app.py --input_dir test_images --threshold 20
```

Then open:

```text
http://127.0.0.1:5000
```

## Parameters And Semantics

`pHash threshold` controls grouping only. It is the maximum Hamming distance
between two pHashes before adding a graph edge. With default `hash_size=8`, the
range is `0..63`. The current sample set works well at `20`.

Quality weights control ranking inside a cluster only:

```text
quality_score =
  sharpness_weight  * normalized_sharpness
+ resolution_weight * normalized_resolution
+ exposure_weight   * exposure_score
```

Defaults:

- sharpness: `0.5`
- resolution: `0.35`
- exposure: `0.15`

The CSV column `recommended_delete` is the automatic pipeline recommendation.
Do not reintroduce `recommended_keep` unless the user explicitly changes
direction.

The GUI supports manual delete overrides by clicking thumbnail cards. Preserve
the distinction between:

- `recommended_delete`: automatic pipeline recommendation
- `manual_delete_override`: GUI user choice, either `delete`, `keep`, or blank
- `final_delete`: effective delete list after applying overrides

## GUI Standards

The GUI is a local Flask app in `review_app.py`.

Keep it read-only. It may:

- scan directories
- generate thumbnails in `.thumbnail_cache/`
- export CSV
- show red borders for the effective `final_delete` state
- let users click thumbnails to override final delete state

It must not:

- delete files
- move files
- overwrite source images
- serve thumbnails outside the selected input directory

Use `photo_dedupe/thumbnails.py` for thumbnail safety and cache behavior.

Visual convention:

- red border: final delete
- green border: final keep

## Implementation Standards

- Preserve type hints and docstrings.
- Prefer explicit, readable code over cleverness.
- Add focused unit tests for new behavior.
- Keep generated artifacts out of source control.
- Avoid unrelated refactors.
- Keep CLI and GUI behavior using the shared pipeline instead of duplicating
  scan/hash/score logic.
- Continue using `unittest` unless the project intentionally adopts another
  test runner.

## Safety Notes

Never add actual deletion as a default behavior. If deletion is introduced later,
it should be a separate explicit workflow with:

- dry-run output
- confirmation
- clear file list
- ideally move-to-trash/quarantine before permanent deletion

This repo may contain generated files during local runs:

- `.review_report.csv`
- `.thumbnail_cache/`
- `test_report.csv`

They are ignored by git and should not be treated as source.
