"""Graph grouping helpers for duplicate clusters."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from pathlib import Path

from .hashing import hamming_distance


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
) -> list[list[Path]]:
    """Group images whose pHashes are connected within a Hamming threshold."""
    if threshold < 0:
        raise ValueError("threshold must be non-negative")

    paths = sorted(phash_by_path, key=str)
    adjacency: dict[Path, set[Path]] = {path: set() for path in paths}

    for index, left in enumerate(paths):
        for right in paths[index + 1 :]:
            distance = hamming_distance(phash_by_path[left], phash_by_path[right])
            if distance <= threshold:
                adjacency[left].add(right)
                adjacency[right].add(left)

    return [
        component
        for component in connected_components(adjacency)
        if len(component) > 1
    ]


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
