"""Input and configuration validation utilities for CLASSMATE AI."""

from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from typing import Tuple
from urllib.parse import urlparse

from config import SUPPORTED_VIDEO_EXTENSIONS


def validate_video_file(file_path: str | Path) -> Tuple[bool, str]:
    """Validate that a recorded video path exists, is non-empty, and has a supported extension."""
    if not file_path:
        return False, "No video file path was provided."

    path = Path(file_path)
    if not path.exists():
        return False, f"Video file not found: {path.name}"
    if not path.is_file():
        return False, f"Selected path is not a file: {path.name}"
    if path.suffix.lower() not in SUPPORTED_VIDEO_EXTENSIONS:
        supported = ", ".join(SUPPORTED_VIDEO_EXTENSIONS)
        return False, f"Unsupported video format '{path.suffix}'. Supported: {supported}"
    if path.stat().st_size == 0:
        return False, f"Video file is empty: {path.name}"
    return True, "Valid video file."


def validate_stream_url(url: str) -> Tuple[bool, str]:
    """Validate a mobile or IP camera network stream URL."""
    cleaned = (url or "").strip()
    if not cleaned:
        return False, "Stream URL cannot be empty."

    parsed = urlparse(cleaned)
    if parsed.scheme.lower() not in {"http", "https", "rtsp", "rtsps"}:
        return False, "Stream URL must start with http://, https://, or rtsp://."
    if not parsed.netloc:
        return False, "Stream URL must include a host address (e.g., 192.168.1.50:8080)."
    return True, "Valid stream URL."


def validate_camera_index(index: int) -> Tuple[bool, str]:
    """Validate a local camera index."""
    if not isinstance(index, int) or isinstance(index, bool):
        return False, "Camera index must be an integer."
    if index < 0 or index > 16:
        return False, "Camera index must be between 0 and 16."
    return True, "Valid camera index."


def validate_eye_threshold(seconds: float) -> Tuple[bool, str]:
    """Validate prolonged eye-closure threshold duration in seconds."""
    try:
        val = float(seconds)
    except (TypeError, ValueError):
        return False, "Eye-closure threshold must be a number."
    if val < 2.0 or val > 120.0:
        return False, "Eye-closure threshold must be between 2 and 120 seconds."
    return True, "Valid eye-closure threshold."


def validate_ear_threshold(ear: float) -> Tuple[bool, str]:
    """Validate Eye Aspect Ratio (EAR) threshold."""
    try:
        val = float(ear)
    except (TypeError, ValueError):
        return False, "EAR threshold must be a number."
    if val < 0.10 or val > 0.35:
        return False, "EAR threshold must be between 0.10 and 0.35."
    return True, "Valid EAR threshold."


def validate_noise_thresholds(moderate: float, high: float) -> Tuple[bool, str]:
    """Validate relative noise intensity thresholds."""
    try:
        mod_val = float(moderate)
        high_val = float(high)
    except (TypeError, ValueError):
        return False, "Noise thresholds must be numeric."
    if mod_val <= 0 or high_val <= 0:
        return False, "Noise thresholds must be greater than zero."
    if high_val <= mod_val:
        return False, "HIGH noise threshold must be strictly greater than MODERATE threshold."
    return True, "Valid noise thresholds."


def validate_date_string(date_str: str) -> Tuple[bool, str]:
    """Validate YYYY-MM-DD date filter string."""
    cleaned = (date_str or "").strip()
    if not cleaned:
        return True, "Empty date filter."
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", cleaned):
        return False, "Date must follow YYYY-MM-DD format."
    try:
        datetime.strptime(cleaned, "%Y-%m-%d")
    except ValueError:
        return False, "Date is not a valid calendar date."
    return True, "Valid date."
