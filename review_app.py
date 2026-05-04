"""Flask review app for photo dedupe recommendations.

The app is intentionally read-only: it scans, scores, generates thumbnails, and
exports CSV recommendations, but it never deletes files.
"""

from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
from io import StringIO
from pathlib import Path

from flask import (
    Flask,
    Response,
    abort,
    jsonify,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)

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
    candidate_window: int = 0
    hash_size: int = 8
    sharpness_weight: float = 0.5
    resolution_weight: float = 0.35
    exposure_weight: float = 0.15
    report_path: Path = DEFAULT_REPORT_PATH
    result: PipelineResult | None = None
    error: str = ""
    delete_overrides: dict[Path, bool] | None = None

    def __post_init__(self) -> None:
        """Initialize mutable fields that should not be shared across states."""
        if self.delete_overrides is None:
            self.delete_overrides = {}


@dataclass(frozen=True)
class ReviewImage:
    """One image row plus GUI override state."""

    row: ImageReportRow
    final_delete: bool
    manual_delete_override: bool | None

    @property
    def badge_text(self) -> str:
        """Return the card badge text for the current final state."""
        if self.final_delete:
            if self.manual_delete_override is True:
                return "Manual delete"
            return "Recommended delete"
        if self.manual_delete_override is False:
            return "Manual keep"
        return "Top quality"

    @property
    def badge_class(self) -> str:
        """Return the badge color class."""
        return "delete" if self.final_delete else "keep"

    @property
    def card_class(self) -> str:
        """Return the card border class."""
        return "delete-recommended" if self.final_delete else "keep-candidate"

    @property
    def manual_state(self) -> str:
        """Return a compact CSV/display value for the manual override."""
        if self.manual_delete_override is True:
            return "delete"
        if self.manual_delete_override is False:
            return "keep"
        return ""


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
        clusters = build_review_clusters(
            current_state.result.rows if current_state.result else [],
            current_state.delete_overrides or {},
        )
        return render_template(
            "review.html",
            state=current_state,
            clusters=clusters,
            total_delete_count=review_delete_count(
                current_state.result.rows if current_state.result else [],
                current_state.delete_overrides or {},
            ),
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
                candidate_window=current_state.candidate_window,
                hash_size=current_state.hash_size,
                weights=QualityWeights(
                    sharpness=current_state.sharpness_weight,
                    resolution=current_state.resolution_weight,
                    exposure=current_state.exposure_weight,
                ),
            )
            current_state.delete_overrides = {}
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

    @app.post("/toggle-delete")
    def toggle_delete() -> object:
        current_state = _state(app)
        if current_state.result is None:
            abort(400, "Run a scan before changing the delete list.")

        raw_path = request.form.get("path", "")
        source_path = Path(raw_path).expanduser().resolve()
        row = find_row_by_path(current_state.result.rows, source_path)
        if row is None:
            abort(404, "Image is not in the current scan.")

        overrides = current_state.delete_overrides or {}
        current_state.delete_overrides = overrides
        current_final = effective_delete(row, overrides)
        next_final = not current_final
        resolved_path = row.path.resolve()

        if next_final == row.recommended_delete:
            overrides.pop(resolved_path, None)
        else:
            overrides[resolved_path] = next_final

        clusters = build_review_clusters(current_state.result.rows, overrides)
        image = ReviewImage(
            row=row,
            final_delete=effective_delete(row, overrides),
            manual_delete_override=overrides.get(resolved_path),
        )

        return jsonify(
            {
                "path": str(resolved_path),
                "final_delete": image.final_delete,
                "manual_delete_override": image.manual_state,
                "badge_text": image.badge_text,
                "badge_class": image.badge_class,
                "card_class": image.card_class,
                "total_delete_count": review_delete_count(
                    current_state.result.rows,
                    overrides,
                ),
                "cluster_delete_counts": {
                    cluster_id: delete_count(images)
                    for cluster_id, images in clusters
                },
            }
        )

    @app.get("/report.csv")
    def report_csv() -> object:
        current_state = _state(app)
        if current_state.result is None:
            abort(404)
        csv_text = build_review_csv(
            current_state.result.rows,
            current_state.delete_overrides or {},
        )
        return Response(
            csv_text,
            mimetype="text/csv",
            headers={
                "Content-Disposition": "attachment; filename=photo_dedupe_report.csv"
            },
        )

    return app


def update_state_from_form(state: AppState, form: object) -> None:
    """Parse scan form fields into app state."""
    state.input_dir = Path(_form_value(form, "input_dir", "")).expanduser().resolve()
    state.threshold = int(_form_value(form, "threshold", str(state.threshold)))
    state.candidate_window = int(
        _form_value(form, "candidate_window", str(state.candidate_window))
    )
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


def build_review_clusters(
    rows: list[ImageReportRow],
    delete_overrides: dict[Path, bool],
) -> list[tuple[str, list[ReviewImage]]]:
    """Group report rows and attach effective delete state."""
    clusters: list[tuple[str, list[ReviewImage]]] = []

    for cluster_id, group in group_rows_for_review(rows):
        clusters.append(
            (
                cluster_id,
                [
                    ReviewImage(
                        row=row,
                        final_delete=effective_delete(row, delete_overrides),
                        manual_delete_override=delete_overrides.get(row.path.resolve()),
                    )
                    for row in group
                ],
            )
        )

    return clusters


def effective_delete(row: ImageReportRow, delete_overrides: dict[Path, bool]) -> bool:
    """Return the current delete state after manual overrides."""
    return delete_overrides.get(row.path.resolve(), row.recommended_delete)


def delete_count(images: list[ReviewImage]) -> int:
    """Return the number of review images currently marked for deletion."""
    return sum(1 for image in images if image.final_delete)


def review_delete_count(
    rows: list[ImageReportRow],
    delete_overrides: dict[Path, bool],
) -> int:
    """Return the number of rows currently marked for deletion."""
    return sum(1 for row in rows if effective_delete(row, delete_overrides))


def find_row_by_path(
    rows: list[ImageReportRow],
    source_path: Path,
) -> ImageReportRow | None:
    """Find a scanned row by resolved path."""
    for row in rows:
        if row.path.resolve() == source_path:
            return row
    return None


def build_review_csv(
    rows: list[ImageReportRow],
    delete_overrides: dict[Path, bool],
) -> str:
    """Build CSV text with automatic, manual, and final delete columns."""
    output = StringIO()
    fieldnames = [
        "path",
        "file_size",
        "width",
        "height",
        "timestamp",
        "sha256",
        "exact_duplicate_group",
        "exact_duplicate_count",
        "phash",
        "near_duplicate_group",
        "near_duplicate_count",
        "sharpness",
        "resolution",
        "brightness",
        "exposure_score",
        "quality_score",
        "recommended_delete",
        "nearest_neighbor_path",
        "nearest_neighbor_distance",
        "distance_to_cluster_medoid",
        "distance_to_best_quality",
        "cluster_edge_count",
        "cluster_min_pair_distance",
        "cluster_max_pair_distance",
        "cluster_avg_pair_distance",
        "cluster_medoid_path",
        "cluster_best_quality_path",
        "manual_delete_override",
        "final_delete",
        "error",
    ]
    writer = csv.DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()

    for row in rows:
        override = delete_overrides.get(row.path.resolve())
        writer.writerow(
            {
                "path": str(row.path),
                "file_size": row.file_size,
                "width": row.width or "",
                "height": row.height or "",
                "timestamp": row.timestamp,
                "sha256": row.sha256 or "",
                "exact_duplicate_group": row.exact_duplicate_group,
                "exact_duplicate_count": row.exact_duplicate_count,
                "phash": row.phash or "",
                "near_duplicate_group": row.near_duplicate_group,
                "near_duplicate_count": row.near_duplicate_count,
                "sharpness": format_optional_float(row.sharpness),
                "resolution": row.resolution or "",
                "brightness": format_optional_float(row.brightness),
                "exposure_score": format_optional_float(row.exposure_score),
                "quality_score": format_optional_float(row.quality_score),
                "recommended_delete": "yes" if row.recommended_delete else "",
                "nearest_neighbor_path": _format_path(row.nearest_neighbor_path),
                "nearest_neighbor_distance": _format_optional_int(
                    row.nearest_neighbor_distance
                ),
                "distance_to_cluster_medoid": _format_optional_int(
                    row.distance_to_cluster_medoid
                ),
                "distance_to_best_quality": _format_optional_int(
                    row.distance_to_best_quality
                ),
                "cluster_edge_count": _format_optional_int(row.cluster_edge_count),
                "cluster_min_pair_distance": _format_optional_int(
                    row.cluster_min_pair_distance
                ),
                "cluster_max_pair_distance": _format_optional_int(
                    row.cluster_max_pair_distance
                ),
                "cluster_avg_pair_distance": format_optional_float(
                    row.cluster_avg_pair_distance
                ),
                "cluster_medoid_path": _format_path(row.cluster_medoid_path),
                "cluster_best_quality_path": _format_path(
                    row.cluster_best_quality_path
                ),
                "manual_delete_override": _manual_override_text(override),
                "final_delete": "yes" if effective_delete(row, delete_overrides) else "",
                "error": row.error or "",
            }
        )

    return output.getvalue()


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


def _manual_override_text(value: bool | None) -> str:
    if value is True:
        return "delete"
    if value is False:
        return "keep"
    return ""


def _format_path(value: Path | None) -> str:
    if value is None:
        return ""
    return str(value)


def _format_optional_int(value: int | None) -> str:
    if value is None:
        return ""
    return str(value)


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
