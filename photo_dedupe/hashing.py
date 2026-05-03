"""Exact and perceptual hashing for images."""

from __future__ import annotations

import hashlib
import math
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError


def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    """Compute a SHA256 digest for exact duplicate detection.

    SHA256 is intentionally strict: one changed metadata byte, resize, or JPEG
    recompression creates a totally different digest, so it is not enough for
    near-duplicate detection.
    """
    digest = hashlib.sha256()

    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(chunk_size), b""):
            digest.update(chunk)

    return digest.hexdigest()


def group_by_sha256(paths: list[Path]) -> dict[str, list[Path]]:
    """Group paths by identical SHA256 digest."""
    groups: dict[str, list[Path]] = {}

    for path in paths:
        digest = sha256_file(path)
        groups.setdefault(digest, []).append(path)

    return groups


def group_hashes_by_digest(sha256_by_path: dict[Path, str]) -> dict[str, list[Path]]:
    """Group an existing path-to-SHA256 mapping by digest."""
    groups: dict[str, list[Path]] = {}

    for path, digest in sha256_by_path.items():
        groups.setdefault(digest, []).append(path)

    return groups


def duplicate_sha256_groups(paths: list[Path]) -> dict[str, list[Path]]:
    """Return only SHA256 groups containing more than one file."""
    return {
        digest: group
        for digest, group in group_by_sha256(paths).items()
        if len(group) > 1
    }


def phash_file(path: Path, hash_size: int = 8, highfreq_factor: int = 4) -> int:
    """Compute a perceptual hash using a small manual DCT implementation.

    pHash works by shrinking the image, converting it to grayscale, and keeping
    only low-frequency DCT coefficients. Those coefficients describe broad
    visual structure instead of exact bytes, so visually similar resized or
    recompressed images tend to produce similar hashes.
    """
    if hash_size < 2:
        raise ValueError("hash_size must be at least 2")
    if highfreq_factor < 1:
        raise ValueError("highfreq_factor must be at least 1")

    image_size = hash_size * highfreq_factor

    try:
        with Image.open(path) as image:
            image = ImageOps.exif_transpose(image).convert("L")
            image = image.resize((image_size, image_size), Image.Resampling.LANCZOS)
            pixels = _normalized_pixels(image)
    except (OSError, UnidentifiedImageError) as exc:
        raise ValueError(f"Could not compute pHash for {path}: {exc}") from exc

    dct = _dct_2d(pixels)
    low_freq = [
        dct[y][x]
        for y in range(hash_size)
        for x in range(hash_size)
        if not (x == 0 and y == 0)
    ]
    average = sum(low_freq) / len(low_freq)

    bits = 0
    for coefficient in low_freq:
        bits = (bits << 1) | int(coefficient > average)

    return bits


def phash_hex(hash_value: int, hash_size: int = 8) -> str:
    """Format a pHash integer as fixed-width hexadecimal."""
    bit_count = hash_size * hash_size - 1
    hex_width = math.ceil(bit_count / 4)
    return f"{hash_value:0{hex_width}x}"


def hamming_distance(left: int, right: int) -> int:
    """Count differing bits between two perceptual hashes.

    Hamming distance is useful here because each pHash bit captures whether one
    visual frequency is above or below the image's average. Fewer different bits
    means more similar broad image structure.
    """
    return (left ^ right).bit_count()


def _normalized_pixels(image: Image.Image) -> list[list[float]]:
    """Return grayscale pixel values centered around zero."""
    width, height = image.size
    raw = list(image.getdata())
    return [
        [float(raw[y * width + x]) - 128.0 for x in range(width)]
        for y in range(height)
    ]


def _dct_2d(matrix: list[list[float]]) -> list[list[float]]:
    """Compute a simple DCT-II transform for a square matrix.

    This is deliberately straightforward instead of optimized; seeing the math
    makes the learning project easier to reason about.
    """
    size = len(matrix)
    cos_table = [
        [
            math.cos(((2 * coordinate + 1) * frequency * math.pi) / (2 * size))
            for coordinate in range(size)
        ]
        for frequency in range(size)
    ]

    coefficients: list[list[float]] = []
    for v in range(size):
        row: list[float] = []
        alpha_v = math.sqrt(1 / size) if v == 0 else math.sqrt(2 / size)

        for u in range(size):
            alpha_u = math.sqrt(1 / size) if u == 0 else math.sqrt(2 / size)
            total = 0.0

            for y in range(size):
                for x in range(size):
                    total += matrix[y][x] * cos_table[u][x] * cos_table[v][y]

            row.append(alpha_u * alpha_v * total)

        coefficients.append(row)

    return coefficients
