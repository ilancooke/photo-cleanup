"""Command-line entry point for the photo dedupe learning project."""

from __future__ import annotations

import argparse
from pathlib import Path

from .pipeline import run_pipeline
from .scoring import QualityWeights


def parse_args() -> argparse.Namespace:
    """Parse CLI options."""
    parser = argparse.ArgumentParser(
        description="Scan photo directories and report exact/perceptual hashes."
    )
    parser.add_argument(
        "--input_dir",
        required=True,
        type=Path,
        help="Directory to scan recursively for images.",
    )
    parser.add_argument(
        "--output",
        required=True,
        type=Path,
        help="CSV report path to write.",
    )
    parser.add_argument(
        "--phash-threshold",
        type=int,
        default=10,
        help="Near-duplicate pHash Hamming distance threshold. Default: 10.",
    )
    parser.add_argument(
        "--hash-size",
        type=int,
        default=8,
        help="pHash dimension. 8 produces a 63-bit hash because the DC term is skipped.",
    )
    parser.add_argument(
        "--sharpness-weight",
        type=float,
        default=0.5,
        help="Quality-score weight for sharpness. Default: 0.5.",
    )
    parser.add_argument(
        "--resolution-weight",
        type=float,
        default=0.35,
        help="Quality-score weight for resolution. Default: 0.35.",
    )
    parser.add_argument(
        "--exposure-weight",
        type=float,
        default=0.15,
        help="Quality-score weight for exposure. Default: 0.15.",
    )
    return parser.parse_args()


def main() -> int:
    """Scan images, group exact/near duplicates, and write a CSV report."""
    args = parse_args()

    try:
        result = run_pipeline(
            input_dir=args.input_dir,
            output=args.output,
            phash_threshold=args.phash_threshold,
            hash_size=args.hash_size,
            weights=QualityWeights(
                sharpness=args.sharpness_weight,
                resolution=args.resolution_weight,
                exposure=args.exposure_weight,
            ),
        )
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc

    print(f"Scanned {len(result.metadata)} supported image files.")
    print(f"Found {result.exact_duplicate_group_count} exact duplicate SHA256 groups.")
    print(f"Found {result.near_duplicate_group_count} near-duplicate pHash groups.")
    print(f"Wrote report to {args.output}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
