"""Flask review app for photo dedupe recommendations.

The app is intentionally read-only: it scans, scores, generates thumbnails, and
exports CSV recommendations, but it never deletes files.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

from flask import Flask, abort, redirect, render_template, request, send_file, url_for

from photo_dedupe.pipeline import PipelineResult, run_pipeline
from photo_dedupe.report import ImageReportRow
from photo_dedupe.scoring import QualityWeights
from photo_dedupe.thumbnails import get_or_create_thumbnail, is_path_inside


DEFAULT_REPORT_PATH = Path(".review_report.csv")
DEFAULT_CACHE_DIR = Path(".thumbnail_cache")


@dataclass
class AppState:
    """Mutable state for the current single-user review session."""

    input_dir: Path | None = None
    threshold: int = 20
    hash_size: int = 8
    sharpness_weight: float = 0.5
    resolution_weight: float = 0.35
    exposure_weight: float = 0.15
    report_path: Path = DEFAULT_REPORT_PATH
    result: PipelineResult | None = None
    error: str = ""


def create_app(
    state: AppState | None = None,
    cache_dir: Path = DEFAULT_CACHE_DIR,
) -> Flask:
    """Create the Flask app."""
    app = Flask(__name__)
    app.config["PHOTO_DEDUPE_STATE"] = state or AppState()
    app.config["PHOTO_DEDUPE_CACHE_DIR"] = cache_dir.resolve()
    app.add_template_filter(delete_count)
    app.add_template_filter(dimensions_text)
    app.add_template_filter(format_optional_float)

    @app.get("/")
    def index() -> str:
        current_state = _state(app)
        clusters = group_rows_for_review(
            current_state.result.rows if current_state.result else []
        )
        return render_template(
            "review.html",
            state=current_state,
            clusters=clusters,
            default_input_dir=Path("test_images").resolve(),
        )

    @app.post("/scan")
    def scan() -> object:
        current_state = _state(app)

        try:
            update_state_from_form(current_state, request.form)
            if current_state.input_dir is None:
                raise ValueError("Choose an input directory.")

            current_state.result = run_pipeline(
                input_dir=current_state.input_dir,
                output=current_state.report_path,
                phash_threshold=current_state.threshold,
                hash_size=current_state.hash_size,
                weights=QualityWeights(
                    sharpness=current_state.sharpness_weight,
                    resolution=current_state.resolution_weight,
                    exposure=current_state.exposure_weight,
                ),
            )
            current_state.error = ""
        except ValueError as exc:
            current_state.result = None
            current_state.error = str(exc)

        return redirect(url_for("index"))

    @app.get("/thumbnail")
    def thumbnail() -> object:
        current_state = _state(app)
        if current_state.input_dir is None:
            abort(400, "No input directory selected.")

        raw_path = request.args.get("path", "")
        source_path = Path(raw_path).expanduser().resolve()

        if not is_path_inside(source_path, current_state.input_dir):
            abort(403, "Image path is outside input dir.")

        try:
            thumb_path = get_or_create_thumbnail(
                source_path,
                app.config["PHOTO_DEDUPE_CACHE_DIR"],
            )
        except ValueError as exc:
            abort(500, str(exc))

        return send_file(thumb_path, mimetype="image/jpeg")

    @app.get("/report.csv")
    def report_csv() -> object:
        current_state = _state(app)
        if not current_state.report_path.exists():
            abort(404)
        return send_file(
            current_state.report_path,
            mimetype="text/csv",
            as_attachment=True,
            download_name="photo_dedupe_report.csv",
        )

    return app


def update_state_from_form(state: AppState, form: object) -> None:
    """Parse scan form fields into app state."""
    state.input_dir = Path(_form_value(form, "input_dir", "")).expanduser().resolve()
    state.threshold = int(_form_value(form, "threshold", str(state.threshold)))
    state.hash_size = int(_form_value(form, "hash_size", str(state.hash_size)))
    state.sharpness_weight = float(
        _form_value(form, "sharpness_weight", str(state.sharpness_weight))
    )
    state.resolution_weight = float(
        _form_value(form, "resolution_weight", str(state.resolution_weight))
    )
    state.exposure_weight = float(
        _form_value(form, "exposure_weight", str(state.exposure_weight))
    )


def group_rows_for_review(
    rows: list[ImageReportRow],
) -> list[tuple[str, list[ImageReportRow]]]:
    """Group report rows into duplicate clusters for review."""
    grouped: dict[str, list[ImageReportRow]] = {}

    for row in rows:
        cluster_id = row.near_duplicate_group or row.exact_duplicate_group
        if not cluster_id:
            continue
        grouped.setdefault(cluster_id, []).append(row)

    return sorted(grouped.items(), key=lambda item: item[0])


def delete_count(rows: list[ImageReportRow]) -> int:
    """Return the number of rows recommended for deletion."""
    return sum(1 for row in rows if row.recommended_delete)


def dimensions_text(row: ImageReportRow) -> str:
    """Format image dimensions for display."""
    if row.width is None or row.height is None:
        return "unknown dimensions"
    return f"{row.width} x {row.height}"


def format_optional_float(value: float | None) -> str:
    """Format optional score values for display."""
    if value is None:
        return "n/a"
    return f"{value:.4f}"


def _state(app: Flask) -> AppState:
    return app.config["PHOTO_DEDUPE_STATE"]


def _form_value(form: object, key: str, default: str) -> str:
    value = form.get(key, default)  # type: ignore[attr-defined]
    return str(value)


def parse_args() -> argparse.Namespace:
    """Parse review server options."""
    parser = argparse.ArgumentParser(description="Run the local photo review app.")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=5000)
    parser.add_argument("--input_dir", type=Path, default=Path("test_images"))
    parser.add_argument("--threshold", type=int, default=20)
    return parser.parse_args()


def main() -> int:
    """Start the local review server."""
    args = parse_args()
    state = AppState(
        input_dir=args.input_dir.expanduser().resolve(),
        threshold=args.threshold,
    )
    app = create_app(state=state)

    print(f"Review app running at http://{args.host}:{args.port}")
    print("Press Ctrl+C to stop.")
    app.run(host=args.host, port=args.port, debug=False)
    return 0


app = create_app()


if __name__ == "__main__":
    raise SystemExit(main())
