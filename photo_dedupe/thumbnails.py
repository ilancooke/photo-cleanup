"""Thumbnail generation and path safety for the local review app."""

from __future__ import annotations

import hashlib
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError


THUMBNAIL_SIZE = (240, 240)


def is_path_inside(path: Path, root: Path) -> bool:
    """Return True when path resolves inside root."""
    try:
        path.resolve().relative_to(root.resolve())
    except ValueError:
        return False
    return True


def thumbnail_path(source_path: Path, cache_dir: Path) -> Path:
    """Return the deterministic thumbnail path for a source image."""
    digest = hashlib.sha256(str(source_path.resolve()).encode("utf-8")).hexdigest()
    return cache_dir / f"{digest}.jpg"


def get_or_create_thumbnail(
    source_path: Path,
    cache_dir: Path,
    size: tuple[int, int] = THUMBNAIL_SIZE,
) -> Path:
    """Create a JPEG thumbnail when needed and return its cache path."""
    cache_path = thumbnail_path(source_path, cache_dir)

    if _thumbnail_is_fresh(source_path, cache_path):
        return cache_path

    cache_dir.mkdir(parents=True, exist_ok=True)

    try:
        with Image.open(source_path) as image:
            image = ImageOps.exif_transpose(image).convert("RGB")
            image.thumbnail(size, Image.Resampling.LANCZOS)
            image.save(cache_path, format="JPEG", quality=85)
    except (OSError, UnidentifiedImageError, ValueError) as exc:
        raise ValueError(f"Could not create thumbnail for {source_path}: {exc}") from exc

    return cache_path


def _thumbnail_is_fresh(source_path: Path, cache_path: Path) -> bool:
    """Return True when the cached thumbnail exists and is newer than the image."""
    return (
        cache_path.exists()
        and cache_path.stat().st_mtime >= source_path.stat().st_mtime
    )
