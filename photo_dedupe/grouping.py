"""Graph grouping helpers for duplicate clusters."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

from .hashing import hamming_distance


@dataclass(frozen=True)
class SimilarityEdge:
    """One direct pHash similarity edge between two images."""

    left: Path
    right: Path
    distance: int


@dataclass(frozen=True)
class NearDuplicateGraph:
    """Near-duplicate graph output."""

    components: list[list[Path]]
    edges: list[SimilarityEdge]


def connected_components(adjacency: Mapping[Path, Iterable[Path]]) -> list[list[Path]]:
    """Return stable connected components for an undirected graph."""
    visited: set[Path] = set()
    components: list[list[Path]] = []

    for start in sorted(adjacency, key=str):
        if start in visited:
            continue

        component: list[Path] = []
        stack = [start]
        visited.add(start)

        while stack:
            path = stack.pop()
            component.append(path)

            for neighbor in sorted(adjacency[path], key=str, reverse=True):
                if neighbor in visited:
                    continue
                visited.add(neighbor)
                stack.append(neighbor)

        components.append(sorted(component, key=str))

    return components


def near_duplicate_components(
    phash_by_path: dict[Path, int],
    threshold: int,
    candidate_window: int = 0,
) -> list[list[Path]]:
    """Group images whose pHashes are connected within a Hamming threshold."""
    return near_duplicate_graph(
        phash_by_path,
        threshold,
        candidate_window=candidate_window,
    ).components


def near_duplicate_graph(
    phash_by_path: dict[Path, int],
    threshold: int,
    candidate_window: int = 0,
) -> NearDuplicateGraph:
    """Build a pHash graph and return clustered components plus direct edges."""
    if threshold < 0:
        raise ValueError("threshold must be non-negative")
    if candidate_window < 0:
        raise ValueError("candidate_window must be non-negative")

    paths = sorted(phash_by_path, key=_filename_sort_key)
    adjacency: dict[Path, set[Path]] = {path: set() for path in paths}
    edges: list[SimilarityEdge] = []

    for index, left in enumerate(paths):
        for right in _candidate_neighbors(paths, index, candidate_window):
            distance = hamming_distance(phash_by_path[left], phash_by_path[right])
            if distance <= threshold:
                adjacency[left].add(right)
                adjacency[right].add(left)
                edges.append(SimilarityEdge(left=left, right=right, distance=distance))

    components = [
        component
        for component in connected_components(adjacency)
        if len(component) > 1
    ]

    return NearDuplicateGraph(components=components, edges=edges)


def _candidate_neighbors(
    paths: list[Path],
    index: int,
    candidate_window: int,
) -> list[Path]:
    """Return later paths to compare for all-pairs or local-window mode."""
    if candidate_window == 0:
        return paths[index + 1 :]

    end = min(len(paths), index + candidate_window + 1)
    return paths[index + 1 : end]


def _filename_sort_key(path: Path) -> tuple[str, str]:
    """Sort candidates by filename, then full path for deterministic ties."""
    return (path.name.lower(), str(path))


def component_membership_by_path(
    components: list[list[Path]],
    prefix: str,
) -> dict[Path, tuple[str, int]]:
    """Map every clustered path to a stable group id and group size."""
    membership: dict[Path, tuple[str, int]] = {}

    sorted_components = sorted(components, key=lambda group: str(group[0]))

    for index, component in enumerate(sorted_components, 1):
        group_id = f"{prefix}_{index:04d}"
        group_size = len(component)

        for path in component:
            membership[path] = (group_id, group_size)

    return membership
