"""Application configuration and path definitions for CLASSMATE AI."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Optional

APP_NAME = "AulaSense AI"
APP_SUBTITLE = "Smart Classroom Activity Analytics System"
APP_VERSION = "1.0.0"
SCHEMA_VERSION = 1

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
REPORTS_DIR = BASE_DIR / "reports"
MODELS_DIR = BASE_DIR / "models"
ASSETS_DIR = BASE_DIR / "assets"
LOGS_DIR = DATA_DIR / "logs"
UPLOADED_VIDEOS_DIR = BASE_DIR / "uploaded_videos"
FEEDBACK_DIR = DATA_DIR / "feedback"
LOGO_PATH = ASSETS_DIR / "images" / "aulasense_logo.jpg"

DB_PATH = DATA_DIR / "classmate_ai.db"
CONFIG_PATH = DATA_DIR / "settings.json"
SCHEMA_PATH = BASE_DIR / "database" / "schema.sql"

SUPPORTED_VIDEO_EXTENSIONS = (".mp4", ".avi", ".mov", ".mkv", ".wmv", ".webm")


@dataclass
class AppConfig:
    """User-configurable settings stored separately from session history."""

    # Camera settings
    camera_index: int = 0
    camera_source_type: str = "webcam"  # "webcam" | "stream" | "video"
    mobile_stream_url: str = ""
    frame_width: int = 640
    frame_height: int = 480
    target_fps: int = 15
    process_every_n_frames: int = 2

    # Eye monitoring settings
    eye_closure_threshold_sec: float = 10.0
    ear_threshold: float = 0.21
    eye_sound_alert_enabled: bool = True

    # Movement detection settings
    body_movement_threshold: float = 0.025
    head_movement_threshold: float = 0.020
    posture_change_cooldown_sec: float = 2.0
    pose_min_visibility: float = 0.50

    # Audio / noise monitoring settings
    mic_device_index: Optional[int] = None
    audio_sample_rate: int = 16000
    noise_moderate_ratio: float = 2.5
    noise_high_ratio: float = 6.0
    noise_baseline_rms: float = 0.008
    noise_moderate_abs: float = 0.025
    noise_high_abs: float = 0.080

    # Lighting and calibration settings
    lighting_min_brightness: float = 40.0
    lighting_max_brightness: float = 220.0
    auto_calibrate_before_session: bool = True

    # Report & storage settings
    auto_export_pdf: bool = True
    auto_export_excel: bool = False
    reports_output_dir: str = field(default_factory=lambda: str(REPORTS_DIR))
    uploaded_videos_dir: str = field(default_factory=lambda: str(UPLOADED_VIDEOS_DIR))
    last_uploaded_video: str = ""

    # Privacy settings
    require_consent_prompt: bool = True

    def resolve_reports_dir(self) -> Path:
        """Resolve reports output directory relative to project root when needed."""
        raw = (self.reports_output_dir or "").strip()
        if not raw:
            return REPORTS_DIR
        p = Path(raw)
        return p if p.is_absolute() else (BASE_DIR / p)

    def resolve_uploaded_videos_dir(self) -> Path:
        """Resolve uploaded videos directory relative to project root when needed."""
        raw = (self.uploaded_videos_dir or "").strip()
        if not raw:
            return UPLOADED_VIDEOS_DIR
        p = Path(raw)
        return p if p.is_absolute() else (BASE_DIR / p)

    def ensure_directories(self) -> None:
        """Create required application directories if missing."""
        for directory in (
            DATA_DIR,
            REPORTS_DIR,
            MODELS_DIR,
            LOGS_DIR,
            UPLOADED_VIDEOS_DIR,
            FEEDBACK_DIR,
            self.resolve_reports_dir(),
            self.resolve_uploaded_videos_dir(),
        ):
            directory.mkdir(parents=True, exist_ok=True)

    def to_dict(self) -> dict[str, Any]:
        """Serialize configuration to a plain dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "AppConfig":
        """Create an AppConfig from dictionary values, ignoring unknown keys."""
        valid_fields = cls.__dataclass_fields__.keys()
        filtered = {k: v for k, v in raw.items() if k in valid_fields}
        return cls(**filtered)


def load_config(config_path: Path = CONFIG_PATH) -> AppConfig:
    """Load persisted settings from disk or return defaults."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not config_path.exists():
        cfg = AppConfig()
        cfg.ensure_directories()
        save_config(cfg, config_path)
        return cfg

    try:
        data = json.loads(config_path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Configuration JSON root must be an object.")
        cfg = AppConfig.from_dict(data)
        cfg.ensure_directories()
        return cfg
    except Exception:
        # Preserve fallback behavior without crashing startup
        cfg = AppConfig()
        cfg.ensure_directories()
        return cfg


def save_config(config: AppConfig, config_path: Path = CONFIG_PATH) -> None:
    """Persist configuration safely to disk."""
    config_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = config_path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(config.to_dict(), indent=2), encoding="utf-8")
    tmp_path.replace(config_path)
