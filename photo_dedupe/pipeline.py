"""Reusable scan/hash/cluster/score pipeline."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .diagnostics import build_similarity_diagnostics, write_edge_report
from .grouping import (
    component_membership_by_path,
    connected_components,
    near_duplicate_graph,
)
from .hashing import group_hashes_by_digest, phash_file, phash_hex, sha256_file
from .ingest import ImageMetadata, scan_images
from .report import ImageReportRow, build_report_rows, write_csv_report
from .scoring import QualityWeights, recommend_deletes_by_cluster, score_images


@dataclass(frozen=True)
class PipelineResult:
    """Results from one read-only duplicate scan."""

    metadata: list[ImageMetadata]
    rows: list[ImageReportRow]
    exact_duplicate_group_count: int
    near_duplicate_group_count: int


def run_pipeline(
    input_dir: Path,
    output: Path | None,
    phash_threshold: int,
    hash_size: int,
    weights: QualityWeights,
    edge_output: Path | None = None,
    candidate_window: int = 0,
) -> PipelineResult:
    """Scan an image directory and optionally write a CSV report."""
    if not input_dir.exists() or not input_dir.is_dir():
        raise ValueError(f"Input directory does not exist: {input_dir}")
    if phash_threshold < 0:
        raise ValueError("pHash threshold must be non-negative.")
    if hash_size < 2:
        raise ValueError("hash size must be at least 2.")
    if candidate_window < 0:
        raise ValueError("candidate window must be non-negative.")
    if min(weights.sharpness, weights.resolution, weights.exposure) < 0:
        raise ValueError("Quality score weights must be non-negative.")

    metadata = scan_images(input_dir)
    paths = [item.path for item in metadata if item.error is None]

    sha256_by_path: dict[Path, str] = {}
    phash_int_by_path: dict[Path, int] = {}
    phash_hex_by_path: dict[Path, str] = {}

    for path in paths:
        sha256_by_path[path] = sha256_file(path)

        try:
            phash_value = phash_file(path, hash_size=hash_size)
        except ValueError:
            # Keep scanning even when one image decodes poorly; the report will
            # still contain its ingestion error if Pillow found one earlier.
            phash_hex_by_path[path] = ""
        else:
            phash_int_by_path[path] = phash_value
            phash_hex_by_path[path] = phash_hex(
                phash_value,
                hash_size=hash_size,
            )

    sha256_groups = group_hashes_by_digest(sha256_by_path)
    near_graph = near_duplicate_graph(
        phash_int_by_path,
        threshold=phash_threshold,
        candidate_window=candidate_window,
    )
    near_duplicate_groups = near_graph.components
    near_duplicate_membership = component_membership_by_path(
        near_duplicate_groups,
        prefix="near",
    )
    dimensions_by_path = {
        item.path: (item.width, item.height)
        for item in metadata
        if item.error is None
    }
    quality_scores = score_images(paths, dimensions_by_path, weights=weights)
    image_diagnostics, cluster_diagnostics = build_similarity_diagnostics(
        near_duplicate_groups,
        near_graph.edges,
        phash_int_by_path,
        quality_scores,
    )
    exact_duplicate_groups = [
        sorted(group, key=str)
        for group in sha256_groups.values()
        if len(group) > 1
    ]
    recommendation_clusters = _build_recommendation_clusters(
        near_duplicate_groups,
        exact_duplicate_groups,
    )
    delete_recommendations = recommend_deletes_by_cluster(
        recommendation_clusters,
        quality_scores,
    )
    rows = build_report_rows(
        metadata,
        sha256_by_path,
        phash_hex_by_path,
        sha256_groups,
        near_duplicate_membership,
        quality_scores,
        delete_recommendations,
        image_diagnostics,
        cluster_diagnostics,
    )

    if output is not None:
        write_csv_report(output, rows)
    if edge_output is not None:
        write_edge_report(edge_output, near_graph.edges, near_duplicate_membership)

    return PipelineResult(
        metadata=metadata,
        rows=rows,
        exact_duplicate_group_count=len(exact_duplicate_groups),
        near_duplicate_group_count=len(near_duplicate_groups),
    )


def _build_recommendation_clusters(
    near_duplicate_groups: list[list[Path]],
    exact_duplicate_groups: list[list[Path]],
) -> list[list[Path]]:
    """Combine near/exact duplicate groups into clusters for delete recommendations."""
    grouped_paths = {
        path
        for group in near_duplicate_groups + exact_duplicate_groups
        for path in group
    }
    adjacency: dict[Path, set[Path]] = {path: set() for path in grouped_paths}

    for group in near_duplicate_groups + exact_duplicate_groups:
        if len(group) < 2:
            continue

        first = group[0]
        for path in group[1:]:
            adjacency[first].add(path)
            adjacency[path].add(first)

    return [
        component
        for component in connected_components(adjacency)
        if len(component) > 1
    ]
