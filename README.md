# Photo Cleanup

Photo Cleanup is a learning project for detecting exact and near-duplicate
images across local photo directories. It scans images, groups duplicates,
scores image quality, recommends deletion candidates, and provides both CSV and
local thumbnail-review output.

The project is intentionally read-only. It does not delete files.

## Features

- Recursively scans image directories
- Supports `jpg`, `jpeg`, `png`, and `heic`
- Extracts path, file size, dimensions, and EXIF timestamp when available
- Detects exact duplicates with SHA256
- Detects near-duplicates with a manual pHash implementation
- Groups near-duplicates with graph connected components
- Scores quality with sharpness, resolution, and exposure signals
- Recommends deleting lower-quality images in each duplicate cluster
- Exports a CSV report
- Provides a local Flask GUI with thumbnails and red delete borders

## Setup

Create and activate a virtual environment, then install dependencies:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

If the venv already exists, just install or refresh dependencies:

```bash
.venv/bin/python -m pip install -r requirements.txt
```

## CLI Usage

Run the read-only CSV pipeline:

```bash
.venv/bin/python main.py --input_dir test_images --output test_report.csv --phash-threshold 20
```

For another directory:

```bash
.venv/bin/python main.py --input_dir /path/to/photos --output report.csv --phash-threshold 20
```

The CSV includes:

- metadata columns
- SHA256 exact duplicate grouping
- pHash near-duplicate grouping
- quality metrics
- `recommended_delete`

`recommended_delete=yes` means the image is in a duplicate or near-duplicate
cluster and was not the top-quality image in that cluster.

The GUI CSV export also includes:

- `manual_delete_override`
- `final_delete`

## GUI Usage

Start the local Flask review app:

```bash
.venv/bin/python review_app.py --input_dir test_images --threshold 20
```

Open:

```text
http://127.0.0.1:5000
```

Click **Run Scan** to review clusters. Thumbnails with red borders are in the
final delete list. Thumbnails with green borders are currently kept.

Click a thumbnail to add or remove it from the final delete list. Manual
changes update the border immediately. The GUI CSV download includes the
automatic recommendation, the manual override, and the final delete state.

## Key Parameters

### pHash Threshold

`--phash-threshold` controls near-duplicate grouping. It is the maximum Hamming
distance allowed between two pHashes before they are considered similar.

With the default `--hash-size 8`, pHash has `8 * 8 - 1 = 63` bits, so possible
distances are `0..63`.

Practical starting points:

- `0-5`: very strict
- `6-10`: strict to moderate
- `11-18`: forgiving
- `20`: currently works well for the included `test_images`
- `25+`: likely loose for real dedupe

### Quality Weights

The GUI fields `sharpness`, `resolution`, and `exposure` control how images are
ranked inside a duplicate cluster. They do not affect clustering.

The score is:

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

## Architecture

```text
photo_dedupe/
  ingest.py       Directory scanning and metadata extraction
  hashing.py      SHA256 and manual pHash implementation
  similarity.py   Hamming-distance similarity helper
  grouping.py     Graph connected components and cluster membership
  scoring.py      Quality metrics and delete recommendations
  report.py       CSV row construction and writing
  pipeline.py     Shared read-only pipeline used by CLI and GUI
  thumbnails.py   Safe thumbnail generation for the GUI
  utils.py        Shared small helpers

main.py           Root CLI wrapper
review_app.py     Flask thumbnail review app
templates/        Flask templates
static/           GUI CSS
tests/            Unit tests
```

## Verification

Run tests:

```bash
.venv/bin/python -m unittest discover
```

Compile-check Python files:

```bash
.venv/bin/python -m compileall main.py review_app.py photo_dedupe tests
```

Run the sample pipeline:

```bash
.venv/bin/python main.py --input_dir test_images --output test_report.csv --phash-threshold 20
```

## Safety

This project only reports recommendations. It does not delete, move, or modify
source images.

Generated files such as CSV reports and thumbnail cache files are ignored by
git.
