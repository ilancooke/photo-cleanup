"""Directory scanning and image metadata extraction."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable

from PIL import ExifTags, Image, ImageOps, UnidentifiedImageError

from .utils import is_supported_image

try:
    import pillow_heif
except ImportError:  # pragma: no cover - depends on optional local install
    pillow_heif = None
else:  # pragma: no cover - simple integration hook
    pillow_heif.register_heif_opener()


@dataclass(frozen=True)
class ImageMetadata:
    """Metadata captured during ingestion for one image file."""

    path: Path
    file_size: int
    width: int | None
    height: int | None
    timestamp: datetime | None
    error: str | None = None


def scan_images(input_dir: Path) -> list[ImageMetadata]:
    """Walk input_dir recursively and collect metadata for supported images."""
    images: list[ImageMetadata] = []

    for path in iter_image_paths(input_dir):
        images.append(read_image_metadata(path))

    return images


def iter_image_paths(input_dir: Path) -> Iterable[Path]:
    """Yield supported image files below input_dir in stable sorted order."""
    for path in sorted(input_dir.rglob("*")):
        if is_supported_image(path):
            yield path


def read_image_metadata(path: Path) -> ImageMetadata:
    """Extract size, dimensions, and best-effort timestamp for one image."""
    file_size = path.stat().st_size

    try:
        with Image.open(path) as image:
            image = ImageOps.exif_transpose(image)
            width, height = image.size
            timestamp = extract_timestamp(image)
    except (OSError, UnidentifiedImageError) as exc:
        return ImageMetadata(
            path=path,
            file_size=file_size,
            width=None,
            height=None,
            timestamp=None,
            error=str(exc),
        )

    return ImageMetadata(
        path=path,
        file_size=file_size,
        width=width,
        height=height,
        timestamp=timestamp,
    )


def extract_timestamp(image: Image.Image) -> datetime | None:
    """Read common EXIF timestamp fields when present."""
    try:
        exif = image.getexif()
    except (AttributeError, OSError):
        return None

    if not exif:
        return None

    tag_names = {
        ExifTags.TAGS.get(tag_id, tag_id): value for tag_id, value in exif.items()
    }

    for key in ("DateTimeOriginal", "DateTimeDigitized", "DateTime"):
        parsed = parse_exif_datetime(tag_names.get(key))
        if parsed is not None:
            return parsed

    return None


def parse_exif_datetime(value: object) -> datetime | None:
    """Parse EXIF's usual YYYY:MM:DD HH:MM:SS timestamp format."""
    if not isinstance(value, str):
        return None

    try:
        return datetime.strptime(value, "%Y:%m:%d %H:%M:%S")
    except ValueError:
        return None

