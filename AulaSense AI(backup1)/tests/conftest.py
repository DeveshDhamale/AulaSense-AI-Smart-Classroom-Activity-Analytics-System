"""Pytest configuration and shared session-level detector fixtures for MediaPipe 1.3.0."""

from __future__ import annotations

import os
from pathlib import Path

import pytest


def pytest_configure() -> None:
    mpl_dir = Path(__file__).resolve().parent.parent / "data" / "mplconfig"
    mpl_dir.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("MPLCONFIGDIR", str(mpl_dir))


@pytest.fixture(scope="session")
def shared_detectors():
    from core.eye_detector import EyeDetector
    from core.movement_detector import MovementDetector

    eye = EyeDetector()
    move = MovementDetector()
    yield eye, move
    eye.close()
    move.close()
