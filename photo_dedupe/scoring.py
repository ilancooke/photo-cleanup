"""Image quality scoring for duplicate-cluster recommendations."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError


@dataclass(frozen=True)
class QualityMetrics:
    """Raw and normalized quality signals for one image."""

    sharpness: float
    resolution: int
    brightness: float
    exposure_score: float
    quality_score: float


@dataclass(frozen=True)
class QualityWeights:
    """Weights used to combine normalized quality signals."""

    sharpness: float = 0.5
    resolution: float = 0.35
    exposure: float = 0.15


def score_image(
    path: Path,
    width: int | None,
    height: int | None,
    max_sharpness: float,
    max_resolution: int,
    weights: QualityWeights,
) -> QualityMetrics:
    """Compute a weighted quality score for one image.

    Variance of the Laplacian is a compact blur heuristic: sharp edges produce
    stronger second-derivative responses, while blurry images produce lower
    variance. Resolution and exposure are normalized so the final score stays
    readable instead of being dominated by large pixel counts.
    """
    sharpness, brightness = _read_sharpness_and_brightness(path)
    resolution = (width or 0) * (height or 0)
    exposure_score = _exposure_score(brightness)

    normalized_sharpness = _safe_ratio(sharpness, max_sharpness)
    normalized_resolution = _safe_ratio(float(resolution), float(max_resolution))

    quality_score = (
        weights.sharpness * normalized_sharpness
        + weights.resolution * normalized_resolution
        + weights.exposure * exposure_score
    )

    return QualityMetrics(
        sharpness=sharpness,
        resolution=resolution,
        brightness=brightness,
        exposure_score=exposure_score,
        quality_score=quality_score,
    )


def score_images(
    paths: list[Path],
    dimensions_by_path: dict[Path, tuple[int | None, int | None]],
    weights: QualityWeights,
) -> dict[Path, QualityMetrics]:
    """Score every readable image with normalization based on the full scan."""
    raw_values: dict[Path, tuple[float, int, float, float]] = {}

    for path in paths:
        width, height = dimensions_by_path.get(path, (None, None))
        sharpness, brightness = _read_sharpness_and_brightness(path)
        resolution = (width or 0) * (height or 0)
        exposure_score = _exposure_score(brightness)
        raw_values[path] = (sharpness, resolution, brightness, exposure_score)

    max_sharpness = max((values[0] for values in raw_values.values()), default=0.0)
    max_resolution = max((values[1] for values in raw_values.values()), default=0)
    scores: dict[Path, QualityMetrics] = {}

    for path, values in raw_values.items():
        sharpness, resolution, brightness, exposure_score = values
        normalized_sharpness = _safe_ratio(sharpness, max_sharpness)
        normalized_resolution = _safe_ratio(float(resolution), float(max_resolution))
        quality_score = (
            weights.sharpness * normalized_sharpness
            + weights.resolution * normalized_resolution
            + weights.exposure * exposure_score
        )
        scores[path] = QualityMetrics(
            sharpness=sharpness,
            resolution=resolution,
            brightness=brightness,
            exposure_score=exposure_score,
            quality_score=quality_score,
        )

    return scores


def recommend_deletes_by_cluster(
    clusters: list[list[Path]],
    scores_by_path: dict[Path, QualityMetrics],
) -> dict[Path, bool]:
    """Mark lower-scoring images in each duplicate cluster as delete candidates."""
    recommendations: dict[Path, bool] = {}

    for cluster in clusters:
        scored_paths = [path for path in cluster if path in scores_by_path]
        if not scored_paths:
            continue

        best_path = max(
            scored_paths,
            key=lambda path: (
                scores_by_path[path].quality_score,
                scores_by_path[path].resolution,
                scores_by_path[path].sharpness,
                str(path),
            ),
        )

        for path in scored_paths:
            recommendations[path] = path != best_path

    return recommendations


def _read_sharpness_and_brightness(path: Path) -> tuple[float, float]:
    """Read an image and return Laplacian variance plus mean brightness."""
    try:
        with Image.open(path) as image:
            image = ImageOps.exif_transpose(image).convert("L")
            grayscale = np.asarray(image, dtype=np.uint8)
    except (OSError, UnidentifiedImageError, ValueError):
        return 0.0, 0.0

    # OpenCV computes the Laplacian; its variance rises when edge detail is crisp.
    sharpness = float(cv2.Laplacian(grayscale, cv2.CV_64F).var())
    brightness = float(grayscale.mean() / 255.0)
    return sharpness, brightness


def _exposure_score(brightness: float) -> float:
    """Score exposure by rewarding images near middle gray."""
    return max(0.0, 1.0 - abs(brightness - 0.5) / 0.5)


def _safe_ratio(value: float, maximum: float) -> float:
    """Normalize a positive value to 0..1 without dividing by zero."""
    if maximum <= 0:
        return 0.0
    return min(1.0, value / maximum)
