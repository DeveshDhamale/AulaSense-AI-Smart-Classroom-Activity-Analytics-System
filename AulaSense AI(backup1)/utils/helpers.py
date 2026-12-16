"""General helper utilities for formatting, system checks, and local sound alerts."""

from __future__ import annotations

import platform
import shutil
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, Tuple

from utils.logger import get_logger

logger = get_logger("helpers")


def format_duration(seconds: float) -> str:
    """Format duration in seconds as HH:MM:SS."""
    total = max(0, int(round(seconds)))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}"


def format_short_duration(seconds: float) -> str:
    """Format duration cleanly for cards and tables."""
    val = max(0.0, float(seconds))
    if val < 60:
        return f"{val:.1f}s"
    return format_duration(val)


def current_timestamp_str() -> str:
    """Return local ISO-like display timestamp."""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def has_sufficient_disk_space(target_path: Path, min_free_mb: int = 50) -> Tuple[bool, float]:
    """Check whether the target drive has at least min_free_mb megabytes free."""
    check_path = target_path if target_path.exists() else target_path.parent
    while not check_path.exists() and check_path != check_path.parent:
        check_path = check_path.parent
    usage = shutil.disk_usage(check_path)
    free_mb = usage.free / (1024 * 1024)
    return free_mb >= min_free_mb, free_mb


def play_alert_sound() -> bool:
    """Play a brief non-blocking local alert tone for prolonged eye closure."""
    try:
        if platform.system() == "Windows":
            import winsound

            winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
            return True
    except Exception as exc:
        logger.debug("winsound alert failed: %s", exc)

    try:
        import numpy as np
        import sounddevice as sd

        sample_rate = 16000
        duration = 0.22
        t = np.linspace(0, duration, int(sample_rate * duration), endpoint=False)
        tone = 0.20 * np.sin(2 * np.pi * 880 * t).astype(np.float32)
        sd.play(tone, samplerate=sample_rate, blocking=False)
        return True
    except Exception as exc:
        logger.warning("Could not play alert sound: %s", exc)
        return False


def check_runtime_environment() -> Dict[str, str]:
    """Inspect Python and core dependency availability without crashing."""
    info: Dict[str, str] = {
        "python_version": platform.python_version(),
        "platform": f"{platform.system()} {platform.release()}",
        "executable": sys.executable,
    }
    modules = [
        ("PySide6", "PySide6"),
        ("cv2", "opencv-python"),
        ("mediapipe", "mediapipe"),
        ("numpy", "numpy"),
        ("matplotlib", "matplotlib"),
        ("reportlab", "reportlab"),
        ("openpyxl", "openpyxl"),
        ("sounddevice", "sounddevice"),
    ]
    for mod_name, pkg_label in modules:
        try:
            mod = __import__(mod_name)
            info[pkg_label] = getattr(mod, "__version__", "installed")
        except Exception as exc:
            info[pkg_label] = f"MISSING ({exc})"
    return info
