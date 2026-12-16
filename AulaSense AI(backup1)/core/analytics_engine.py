"""Central analytics aggregation engine for movement, eye activity, and noise."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Deque, Dict, List, Optional, Tuple

from core.session_manager import ActiveSessionContext
from database.models import SessionRecord
from utils.logger import get_logger

logger = get_logger("analytics_engine")


@dataclass
class MovementFrameResult:
    """Observable movement/posture result from a single processed frame."""

    posture: str = "Insufficient visibility"  # "Sitting" | "Standing" | "Insufficient visibility"
    head_moved: bool = False
    body_moved: bool = False
    posture_changed: bool = False
    landmarks_visible: bool = False


@dataclass
class EyeFrameResult:
    """Observable eye-activity result from a single processed frame."""

    face_visible: bool = False
    ear: Optional[float] = None
    eyes_closed: bool = False
    current_closure_streak_sec: float = 0.0
    threshold_event_triggered: bool = False
    prolonged_delta_sec: float = 0.0
    status_label: str = "Face Not Reliably Visible"


@dataclass
class NoiseSample:
    """Single relative microphone energy measurement."""

    level: str = "LOW"  # "LOW" | "MODERATE" | "HIGH" | "UNAVAILABLE"
    relative_rms: float = 0.0
    normalized_index: float = 0.0
    duration_sec: float = 0.0


@dataclass
class AnalyticsSnapshot:
    """Thread-safe snapshot of current session analytics for dashboard and charts."""

    sitting_observation: int = 0
    standing_observation: int = 0
    insufficient_visibility_count: int = 0
    head_movement_count: int = 0
    body_movement_count: int = 0
    posture_change_count: int = 0
    current_posture: str = "Idle"
    movement_summary: str = "No movement observations recorded yet."

    face_visible: bool = False
    current_ear: Optional[float] = None
    current_closure_streak_sec: float = 0.0
    eye_event_count: int = 0
    eye_closure_duration: float = 0.0
    eye_status_label: str = "Waiting for Monitoring"

    current_noise_level: str = "LOW"
    current_rms: float = 0.0
    current_noise_index: float = 0.0
    low_noise_duration: float = 0.0
    moderate_noise_duration: float = 0.0
    high_noise_duration: float = 0.0
    noise_series: List[Tuple[float, float]] = field(default_factory=list)
    activity_series: List[Tuple[float, int]] = field(default_factory=list)


class AnalyticsEngine:
    """Aggregates observable classroom metrics in memory during an active session."""

    def __init__(self, max_chart_points: int = 120) -> None:
        self._max_chart_points = max_chart_points
        self.reset()

    def reset(self) -> None:
        """Clear all accumulated metrics and ephemeral chart buffers."""
        self.sitting_observation: int = 0
        self.standing_observation: int = 0
        self.insufficient_visibility_count: int = 0
        self.head_movement_count: int = 0
        self.body_movement_count: int = 0
        self.posture_change_count: int = 0
        self.current_posture: str = "Idle"

        self.face_visible: bool = False
        self.current_ear: Optional[float] = None
        self.current_closure_streak_sec: float = 0.0
        self.eye_event_count: int = 0
        self.eye_closure_duration: float = 0.0
        self.eye_status_label: str = "Waiting for Monitoring"

        self.current_noise_level: str = "LOW"
        self.current_rms: float = 0.0
        self.current_noise_index: float = 0.0
        self.low_noise_duration: float = 0.0
        self.moderate_noise_duration: float = 0.0
        self.high_noise_duration: float = 0.0

        self._noise_series: Deque[Tuple[float, float]] = deque(maxlen=self._max_chart_points)
        self._activity_series: Deque[Tuple[float, int]] = deque(maxlen=self._max_chart_points)

    @property
    def ephemeral_buffers(self) -> Tuple[Deque[Tuple[float, float]], Deque[Tuple[float, int]]]:
        return self._noise_series, self._activity_series

    def record_movement(self, result: MovementFrameResult, elapsed_sec: float, accumulate: bool) -> None:
        """Update live posture state and accumulate counts only when session is RUNNING."""
        self.current_posture = result.posture
        if not accumulate:
            return

        if result.posture == "Sitting":
            self.sitting_observation += 1
        elif result.posture == "Standing":
            self.standing_observation += 1
        else:
            self.insufficient_visibility_count += 1

        step_activity = 0
        if result.head_moved:
            self.head_movement_count += 1
            step_activity += 1
        if result.body_moved:
            self.body_movement_count += 1
            step_activity += 1
        if result.posture_changed:
            self.posture_change_count += 1
            step_activity += 1

        self._activity_series.append((round(elapsed_sec, 1), step_activity))

    def record_eye_activity(self, result: EyeFrameResult, accumulate: bool) -> None:
        """Update live eye status and accumulate threshold events when RUNNING."""
        self.face_visible = result.face_visible
        self.current_ear = result.ear
        self.current_closure_streak_sec = result.current_closure_streak_sec
        self.eye_status_label = result.status_label

        if not accumulate:
            return

        if result.threshold_event_triggered:
            self.eye_event_count += 1
        if result.prolonged_delta_sec > 0:
            self.eye_closure_duration += result.prolonged_delta_sec

    def record_noise(self, sample: NoiseSample, elapsed_sec: float, accumulate: bool) -> None:
        """Update live noise intensity and accumulate level durations when RUNNING."""
        self.current_noise_level = sample.level
        self.current_rms = sample.relative_rms
        self.current_noise_index = sample.normalized_index

        if not accumulate:
            return

        if sample.duration_sec > 0:
            if sample.level == "LOW":
                self.low_noise_duration += sample.duration_sec
            elif sample.level == "MODERATE":
                self.moderate_noise_duration += sample.duration_sec
            elif sample.level == "HIGH":
                self.high_noise_duration += sample.duration_sec

        self._noise_series.append((round(elapsed_sec, 1), round(sample.normalized_index, 3)))

    def build_movement_summary(self) -> str:
        """Generate an objective, observable summary string without behavioral claims."""
        total_posture = self.sitting_observation + self.standing_observation
        if total_posture == 0 and self.head_movement_count == 0 and self.body_movement_count == 0:
            if self.insufficient_visibility_count > 0:
                return "Insufficient body landmark visibility for posture classification."
            return "No observable movement or posture data recorded."

        if self.sitting_observation >= self.standing_observation and self.sitting_observation > 0:
            posture_part = f"Sitting observed ({self.sitting_observation} obs vs {self.standing_observation} standing)"
        elif self.standing_observation > 0:
            posture_part = f"Standing observed ({self.standing_observation} obs vs {self.sitting_observation} sitting)"
        else:
            posture_part = "Insufficient posture visibility"

        return (
            f"{posture_part}; {self.posture_change_count} posture changes; "
            f"{self.head_movement_count} head and {self.body_movement_count} body movements"
        )

    def get_snapshot(self) -> AnalyticsSnapshot:
        """Return an immutable-like copy of current metrics for UI rendering."""
        return AnalyticsSnapshot(
            sitting_observation=self.sitting_observation,
            standing_observation=self.standing_observation,
            insufficient_visibility_count=self.insufficient_visibility_count,
            head_movement_count=self.head_movement_count,
            body_movement_count=self.body_movement_count,
            posture_change_count=self.posture_change_count,
            current_posture=self.current_posture,
            movement_summary=self.build_movement_summary(),
            face_visible=self.face_visible,
            current_ear=self.current_ear,
            current_closure_streak_sec=self.current_closure_streak_sec,
            eye_event_count=self.eye_event_count,
            eye_closure_duration=round(self.eye_closure_duration, 2),
            eye_status_label=self.eye_status_label,
            current_noise_level=self.current_noise_level,
            current_rms=self.current_rms,
            current_noise_index=self.current_noise_index,
            low_noise_duration=round(self.low_noise_duration, 2),
            moderate_noise_duration=round(self.moderate_noise_duration, 2),
            high_noise_duration=round(self.high_noise_duration, 2),
            noise_series=list(self._noise_series),
            activity_series=list(self._activity_series),
        )

    def build_session_record(self, ctx: ActiveSessionContext, duration_seconds: float) -> SessionRecord:
        """Create a privacy-safe SessionRecord from finalized session context and metrics."""
        return SessionRecord(
            session_uid=ctx.session_uid,
            session_date=ctx.session_date,
            start_time=ctx.start_time or "00:00:00",
            end_time=ctx.end_time or "00:00:00",
            duration_seconds=round(max(0.0, duration_seconds), 2),
            movement_summary=self.build_movement_summary(),
            sitting_observation=self.sitting_observation,
            standing_observation=self.standing_observation,
            head_movement_count=self.head_movement_count,
            body_movement_count=self.body_movement_count,
            posture_change_count=self.posture_change_count,
            eye_event_count=self.eye_event_count,
            eye_closure_duration=round(self.eye_closure_duration, 2),
            low_noise_duration=round(self.low_noise_duration, 2),
            moderate_noise_duration=round(self.moderate_noise_duration, 2),
            high_noise_duration=round(self.high_noise_duration, 2),
            calibration_status=ctx.calibration_status,
            source_mode=ctx.source_mode,
            is_demo=ctx.is_demo,
        )
