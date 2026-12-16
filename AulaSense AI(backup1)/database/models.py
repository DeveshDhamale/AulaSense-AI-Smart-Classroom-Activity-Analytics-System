"""Database record models for CLASSMATE AI."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional
import uuid


@dataclass
class SessionRecord:
    """Aggregate summary of one classroom monitoring session (privacy-preserving)."""

    session_date: str
    start_time: str
    end_time: str
    duration_seconds: float
    movement_summary: str
    sitting_observation: int = 0
    standing_observation: int = 0
    head_movement_count: int = 0
    body_movement_count: int = 0
    posture_change_count: int = 0
    eye_event_count: int = 0
    eye_closure_duration: float = 0.0
    low_noise_duration: float = 0.0
    moderate_noise_duration: float = 0.0
    high_noise_duration: float = 0.0
    calibration_status: str = "Not Run"
    source_mode: str = "Live Camera"
    is_demo: bool = False
    id: Optional[int] = None
    session_uid: str = field(default_factory=lambda: f"SES-{uuid.uuid4().hex[:8].upper()}")
    created_at: str = field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d %H:%M:%S"))

    @property
    def total_noise_duration(self) -> float:
        return self.low_noise_duration + self.moderate_noise_duration + self.high_noise_duration

    def noise_percentages(self) -> dict[str, float]:
        total = self.total_noise_duration
        if total <= 0:
            return {"LOW": 0.0, "MODERATE": 0.0, "HIGH": 0.0}
        return {
            "LOW": round((self.low_noise_duration / total) * 100.0, 1),
            "MODERATE": round((self.moderate_noise_duration / total) * 100.0, 1),
            "HIGH": round((self.high_noise_duration / total) * 100.0, 1),
        }
