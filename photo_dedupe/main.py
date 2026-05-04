"""Command-line entry point for the photo dedupe learning project."""

from __future__ import annotations

import argparse
from pathlib import Path

from .pipeline import run_pipeline
from .scoring import QualityWeights


DEFAULT_OUTPUT_DIR = Path("test_outputs")
DEFAULT_REPORT_NAME = "report.csv"
DEFAULT_EDGE_NAME = "edges.csv"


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
        type=Path,
        default=DEFAULT_OUTPUT_DIR / DEFAULT_REPORT_NAME,
        help="CSV report path to write. Default: test_outputs/report.csv.",
    )
    parser.add_argument(
        "--edge-output",
        nargs="?",
        const=DEFAULT_OUTPUT_DIR / DEFAULT_EDGE_NAME,
        type=Path,
        help=(
            "Optional CSV path for direct pHash edges used to build clusters. "
            "Use without a value for test_outputs/edges.csv."
        ),
    )
    parser.add_argument(
        "--phash-threshold",
        type=int,
        default=10,
        help="Near-duplicate pHash Hamming distance threshold. Default: 10.",
    )
    parser.add_argument(
        "--candidate-window",
        type=int,
        default=0,
        help=(
            "Compare only +/- N neighbors in filename order. "
            "Default 0 compares every pair."
        ),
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
            edge_output=args.edge_output,
            phash_threshold=args.phash_threshold,
            candidate_window=args.candidate_window,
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
    if args.candidate_window:
        print(f"Used filename candidate window {args.candidate_window}.")
    print(f"Wrote report to {args.output}")
    if args.edge_output is not None:
        print(f"Wrote edge diagnostics to {args.edge_output}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
