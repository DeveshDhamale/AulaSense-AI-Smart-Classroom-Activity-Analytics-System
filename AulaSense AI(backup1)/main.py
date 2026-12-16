"""Application entry point for AulaSense AI — Smart Classroom Activity Analytics System."""

from __future__ import annotations

import sys

from app.application import run_application


def main() -> int:
    """Launch the AulaSense AI desktop application."""
    return run_application(sys.argv)


if __name__ == "__main__":
    raise SystemExit(main())
