"""Shared utility helpers for the photo dedupe pipeline."""

from __future__ import annotations

from pathlib import Path


SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".heic"}


def is_supported_image(path: Path) -> bool:
    """Return True when a path has one of the supported image extensions."""
    return path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS


def safe_int(value: object) -> int | None:
    """Convert a value to int when possible; return None for missing/bad data."""
    if value is None:
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None

