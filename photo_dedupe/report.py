"""CSV reporting for current pipeline results."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

from .ingest import ImageMetadata
from .scoring import QualityMetrics


@dataclass(frozen=True)
class ImageReportRow:
    """One CSV row for the first pipeline slice."""

    path: Path
    file_size: int
    width: int | None
    height: int | None
    timestamp: str
    sha256: str | None
    exact_duplicate_group: str
    exact_duplicate_count: int
    phash: str | None
    near_duplicate_group: str
    near_duplicate_count: int
    sharpness: float | None
    resolution: int | None
    brightness: float | None
    exposure_score: float | None
    quality_score: float | None
    recommended_delete: bool
    error: str | None


def write_csv_report(output_path: Path, rows: list[ImageReportRow]) -> None:
    """Write a CSV report with image metadata and computed hashes."""
    output_path.parent.mkdir(parents=True, exist_ok=True)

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
        "error",
    ]

    with output_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames)
        writer.writeheader()

        for row in rows:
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
                    "sharpness": _format_float(row.sharpness),
                    "resolution": row.resolution or "",
                    "brightness": _format_float(row.brightness),
                    "exposure_score": _format_float(row.exposure_score),
                    "quality_score": _format_float(row.quality_score),
                    "recommended_delete": "yes" if row.recommended_delete else "",
                    "error": row.error or "",
                }
            )


def build_report_rows(
    metadata: list[ImageMetadata],
    sha256_by_path: dict[Path, str],
    phash_by_path: dict[Path, str],
    sha256_groups: dict[str, list[Path]],
    near_duplicate_groups: dict[Path, tuple[str, int]],
    quality_scores: dict[Path, QualityMetrics],
    delete_recommendations: dict[Path, bool],
) -> list[ImageReportRow]:
    """Combine ingestion and hashing results into CSV rows."""
    rows: list[ImageReportRow] = []

    for item in metadata:
        digest = sha256_by_path.get(item.path)
        duplicate_group = sha256_groups.get(digest, []) if digest is not None else []
        duplicate_count = len(duplicate_group)
        group_id = digest[:12] if duplicate_count > 1 and digest is not None else ""
        near_duplicate_group, near_duplicate_count = near_duplicate_groups.get(
            item.path,
            ("", 0),
        )
        quality = quality_scores.get(item.path)
        timestamp = item.timestamp.isoformat(sep=" ") if item.timestamp else ""

        rows.append(
            ImageReportRow(
                path=item.path,
                file_size=item.file_size,
                width=item.width,
                height=item.height,
                timestamp=timestamp,
                sha256=digest,
                exact_duplicate_group=group_id,
                exact_duplicate_count=duplicate_count,
                phash=phash_by_path.get(item.path),
                near_duplicate_group=near_duplicate_group,
                near_duplicate_count=near_duplicate_count,
                sharpness=quality.sharpness if quality else None,
                resolution=quality.resolution if quality else None,
                brightness=quality.brightness if quality else None,
                exposure_score=quality.exposure_score if quality else None,
                quality_score=quality.quality_score if quality else None,
                recommended_delete=delete_recommendations.get(item.path, False),
                error=item.error,
            )
        )

    return rows


def _format_float(value: float | None) -> str:
    """Format optional scores compactly for CSV output."""
    if value is None:
        return ""
    return f"{value:.4f}"
