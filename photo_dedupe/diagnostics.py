"""Diagnostic metrics for understanding near-duplicate clusters."""

from __future__ import annotations

import csv
from collections import deque
from dataclasses import dataclass
from pathlib import Path

from .grouping import SimilarityEdge
from .hashing import hamming_distance
from .scoring import QualityMetrics


@dataclass(frozen=True)
class ImageSimilarityDiagnostics:
    """Per-image similarity details within a near-duplicate cluster."""

    nearest_neighbor_path: Path | None
    nearest_neighbor_distance: int | None
    distance_to_cluster_medoid: int | None
    distance_to_best_quality: int | None


@dataclass(frozen=True)
class ClusterSimilarityDiagnostics:
    """Cluster-level similarity details."""

    edge_count: int
    min_pair_distance: int | None
    max_pair_distance: int | None
    avg_pair_distance: float | None
    medoid_path: Path | None
    best_quality_path: Path | None


@dataclass(frozen=True)
class EdgePathStep:
    """One hop in an explanation path."""

    left: Path
    right: Path
    distance: int


def build_similarity_diagnostics(
    components: list[list[Path]],
    edges: list[SimilarityEdge],
    phash_by_path: dict[Path, int],
    quality_scores: dict[Path, QualityMetrics],
) -> tuple[
    dict[Path, ImageSimilarityDiagnostics],
    dict[str, ClusterSimilarityDiagnostics],
]:
    """Build per-image and per-cluster pHash diagnostics.

    Connected components can drift through chains of edges. These metrics expose
    that drift by comparing every pair inside each final component, not just the
    direct edges that created the graph.
    """
    edge_counts_by_path = _edge_counts_by_component_path(edges)
    image_diagnostics: dict[Path, ImageSimilarityDiagnostics] = {}
    cluster_diagnostics: dict[str, ClusterSimilarityDiagnostics] = {}

    sorted_components = sorted(components, key=lambda group: str(group[0]))
    for index, component in enumerate(sorted_components, 1):
        cluster_id = f"near_{index:04d}"
        pair_distances: list[int] = []
        distance_sums = {path: 0 for path in component}
        nearest: dict[Path, tuple[Path | None, int | None]] = {
            path: (None, None) for path in component
        }

        for left_index, left in enumerate(component):
            for right in component[left_index + 1 :]:
                distance = hamming_distance(phash_by_path[left], phash_by_path[right])
                pair_distances.append(distance)
                distance_sums[left] += distance
                distance_sums[right] += distance
                _update_nearest(nearest, left, right, distance)
                _update_nearest(nearest, right, left, distance)

        medoid_path = _choose_medoid(component, distance_sums)
        best_quality_path = _choose_best_quality(component, quality_scores)
        edge_count = sum(edge_counts_by_path.get(path, 0) for path in component) // 2
        cluster_diagnostics[cluster_id] = ClusterSimilarityDiagnostics(
            edge_count=edge_count,
            min_pair_distance=min(pair_distances) if pair_distances else None,
            max_pair_distance=max(pair_distances) if pair_distances else None,
            avg_pair_distance=(
                sum(pair_distances) / len(pair_distances) if pair_distances else None
            ),
            medoid_path=medoid_path,
            best_quality_path=best_quality_path,
        )

        for path in component:
            nearest_path, nearest_distance = nearest[path]
            image_diagnostics[path] = ImageSimilarityDiagnostics(
                nearest_neighbor_path=nearest_path,
                nearest_neighbor_distance=nearest_distance,
                distance_to_cluster_medoid=(
                    hamming_distance(phash_by_path[path], phash_by_path[medoid_path])
                    if medoid_path is not None
                    else None
                ),
                distance_to_best_quality=(
                    hamming_distance(
                        phash_by_path[path],
                        phash_by_path[best_quality_path],
                    )
                    if best_quality_path is not None
                    else None
                ),
            )

    return image_diagnostics, cluster_diagnostics


def write_edge_report(
    output_path: Path,
    edges: list[SimilarityEdge],
    near_duplicate_groups: dict[Path, tuple[str, int]],
) -> None:
    """Write every direct pHash graph edge to a CSV file."""
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with output_path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(
            file,
            fieldnames=[
                "near_duplicate_group",
                "left_path",
                "right_path",
                "phash_distance",
            ],
        )
        writer.writeheader()

        for edge in sorted(edges, key=lambda item: (str(item.left), str(item.right))):
            group_id = near_duplicate_groups.get(edge.left, ("", 0))[0]
            writer.writerow(
                {
                    "near_duplicate_group": group_id,
                    "left_path": str(edge.left),
                    "right_path": str(edge.right),
                    "phash_distance": edge.distance,
                }
            )


def load_edge_report(
    input_path: Path,
    cluster_id: str | None = None,
) -> list[SimilarityEdge]:
    """Load direct pHash edges from an edge diagnostics CSV."""
    edges: list[SimilarityEdge] = []

    with input_path.open(newline="", encoding="utf-8") as file:
        for row in csv.DictReader(file):
            if cluster_id is not None and row["near_duplicate_group"] != cluster_id:
                continue
            edges.append(
                SimilarityEdge(
                    left=Path(row["left_path"]),
                    right=Path(row["right_path"]),
                    distance=int(row["phash_distance"]),
                )
            )

    return edges


def shortest_edge_path(
    edges: list[SimilarityEdge],
    start: Path,
    end: Path,
) -> list[EdgePathStep]:
    """Return the shortest direct-edge chain between two images."""
    if start == end:
        return []

    adjacency: dict[Path, list[tuple[Path, int]]] = {}
    for edge in edges:
        adjacency.setdefault(edge.left, []).append((edge.right, edge.distance))
        adjacency.setdefault(edge.right, []).append((edge.left, edge.distance))

    queue = deque([start])
    previous: dict[Path, tuple[Path | None, int | None]] = {start: (None, None)}

    while queue:
        path = queue.popleft()
        if path == end:
            break

        for neighbor, distance in sorted(adjacency.get(path, []), key=lambda item: str(item[0])):
            if neighbor in previous:
                continue
            previous[neighbor] = (path, distance)
            queue.append(neighbor)

    if end not in previous:
        return []

    steps: list[EdgePathStep] = []
    current = end
    while current != start:
        parent, distance = previous[current]
        if parent is None or distance is None:
            break
        steps.append(EdgePathStep(left=parent, right=current, distance=distance))
        current = parent

    return list(reversed(steps))


def _update_nearest(
    nearest: dict[Path, tuple[Path | None, int | None]],
    path: Path,
    candidate: Path,
    distance: int,
) -> None:
    current_path, current_distance = nearest[path]
    if current_distance is None or distance < current_distance:
        nearest[path] = (candidate, distance)
    elif distance == current_distance and current_path is not None:
        nearest[path] = (min(current_path, candidate, key=str), distance)


def _choose_medoid(component: list[Path], distance_sums: dict[Path, int]) -> Path | None:
    if not component:
        return None
    return min(component, key=lambda path: (distance_sums[path], str(path)))


def _choose_best_quality(
    component: list[Path],
    quality_scores: dict[Path, QualityMetrics],
) -> Path | None:
    scored_paths = [path for path in component if path in quality_scores]
    if not scored_paths:
        return None
    return max(
        scored_paths,
        key=lambda path: (
            quality_scores[path].quality_score,
            quality_scores[path].resolution,
            quality_scores[path].sharpness,
            str(path),
        ),
    )


def _edge_counts_by_component_path(edges: list[SimilarityEdge]) -> dict[Path, int]:
    counts: dict[Path, int] = {}
    for edge in edges:
        counts[edge.left] = counts.get(edge.left, 0) + 1
        counts[edge.right] = counts.get(edge.right, 0) + 1
    return counts
