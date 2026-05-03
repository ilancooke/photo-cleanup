"""Convenience wrapper for running the package CLI from the repo root."""

from photo_dedupe.main import main


if __name__ == "__main__":
    raise SystemExit(main())

