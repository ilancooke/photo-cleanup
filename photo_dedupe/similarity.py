"""Similarity helpers for perceptual hashes."""

from __future__ import annotations

from .hashing import hamming_distance


def are_similar(left_hash: int, right_hash: int, threshold: int) -> bool:
    """Return True when two pHashes are within a Hamming distance threshold."""
    return hamming_distance(left_hash, right_hash) <= threshold

