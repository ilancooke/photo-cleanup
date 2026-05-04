"""Explain why two images are in the same near-duplicate component."""

from __future__ import annotations

import argparse
from pathlib import Path

from photo_dedupe.diagnostics import load_edge_report, shortest_edge_path


def parse_args() -> argparse.Namespace:
    """Parse command-line options."""
    parser = argparse.ArgumentParser(
        description="Print the shortest direct-edge path between two images."
    )
    parser.add_argument(
        "--edges",
        required=True,
        type=Path,
        help="Edge diagnostics CSV written with --edge-output.",
    )
    parser.add_argument(
        "--cluster",
        help="Optional near-duplicate group id to restrict the search.",
    )
    parser.add_argument("start", type=Path, help="Start image path.")
    parser.add_argument("end", type=Path, help="End image path.")
    return parser.parse_args()


def main() -> int:
    """Load an edge CSV and print a shortest graph path."""
    args = parse_args()
    edges = load_edge_report(args.edges, cluster_id=args.cluster)
    steps = shortest_edge_path(edges, args.start, args.end)

    if args.start == args.end:
        print(args.start)
        return 0

    if not steps:
        cluster_text = f" in {args.cluster}" if args.cluster else ""
        raise SystemExit(
            f"No direct-edge path found between {args.start} and {args.end}{cluster_text}."
        )

    print(args.start)
    for step in steps:
        print(f"  --{step.distance}--> {step.right}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
