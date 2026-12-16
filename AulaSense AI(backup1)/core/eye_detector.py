"""Eye openness estimation and prolonged closure tracking using MediaPipe FaceLandmarker."""

from __future__ import annotations

from pathlib import Path
from typing import Optional, Sequence, Tuple

import numpy as np

from config import MODELS_DIR
from core.analytics_engine import EyeFrameResult
from utils.error_handler import ModelLoadError
from utils.logger import get_logger

logger = get_logger("eye_detector")

# Canonical 468/478 MediaPipe FaceMesh indices for Eye Aspect Ratio (EAR)
LEFT_EYE_IDX = (33, 160, 158, 133, 153, 144)
RIGHT_EYE_IDX = (362, 385, 387, 263, 373, 380)


def compute_ear(points: Sequence[Tuple[float, float]]) -> float:
    """Compute Eye Aspect Ratio from 6 ordered (x, y) eye contour points."""
    p1, p2, p3, p4, p5, p6 = [np.asarray(pt, dtype=np.float64) for pt in points]
    horiz = float(np.linalg.norm(p1 - p4))
    if horiz <= 1e-6:
        return 0.0
    vert1 = float(np.linalg.norm(p2 - p6))
    vert2 = float(np.linalg.norm(p3 - p5))
    return (vert1 + vert2) / (2.0 * horiz)


class EyeActivityTracker:
    """Stateful timer logic for continuous eye closure with visibility pausing.

    Separated from MediaPipe inference so timer rules can be deterministically unit-tested.
    """

    def __init__(self, closure_threshold_sec: float = 10.0, ear_threshold: float = 0.21) -> None:
        self.closure_threshold_sec = float(closure_threshold_sec)
        self.ear_threshold = float(ear_threshold)
        self.reset()

    def reset(self) -> None:
        self._closure_streak_sec: float = 0.0
        self._event_triggered_for_streak: bool = False
        self._last_timestamp_sec: Optional[float] = None

    def update_thresholds(self, closure_threshold_sec: float, ear_threshold: float) -> None:
        self.closure_threshold_sec = float(closure_threshold_sec)
        self.ear_threshold = float(ear_threshold)

    def update(
        self,
        timestamp_sec: float,
        face_visible: bool,
        ear: Optional[float],
    ) -> EyeFrameResult:
        """Advance eye-closure state for a frame.

        - Pauses closure timer when face is not reliably visible.
        - Resets closure timer when eyes are reliably open (ear >= ear_threshold).
        - Triggers a single threshold event when continuous closure reaches threshold.
        """
        dt = 0.0
        if self._last_timestamp_sec is not None:
            dt = max(0.0, min(timestamp_sec - self._last_timestamp_sec, 1.5))
        self._last_timestamp_sec = timestamp_sec

        if not face_visible or ear is None:
            # Pause timer cleanly without resetting or falsely triggering
            return EyeFrameResult(
                face_visible=False,
                ear=None,
                eyes_closed=False,
                current_closure_streak_sec=round(self._closure_streak_sec, 2),
                threshold_event_triggered=False,
                prolonged_delta_sec=0.0,
                status_label="Face Not Reliably Visible",
            )

        if ear >= self.ear_threshold:
            self._closure_streak_sec = 0.0
            self._event_triggered_for_streak = False
            return EyeFrameResult(
                face_visible=True,
                ear=round(ear, 3),
                eyes_closed=False,
                current_closure_streak_sec=0.0,
                threshold_event_triggered=False,
                prolonged_delta_sec=0.0,
                status_label="Eyes Open",
            )

        # Eyes closed while face is reliably visible
        self._closure_streak_sec += dt
        triggered = False
        prolonged_delta = 0.0
        status = f"Eyes Closed ({self._closure_streak_sec:.1f}s)"

        if self._closure_streak_sec >= self.closure_threshold_sec:
            status = "Prolonged Eye Closure Detected"
            if not self._event_triggered_for_streak:
                self._event_triggered_for_streak = True
                triggered = True
                prolonged_delta = self._closure_streak_sec
            else:
                prolonged_delta = dt

        return EyeFrameResult(
            face_visible=True,
            ear=round(ear, 3),
            eyes_closed=True,
            current_closure_streak_sec=round(self._closure_streak_sec, 2),
            threshold_event_triggered=triggered,
            prolonged_delta_sec=prolonged_delta,
            status_label=status,
        )


class EyeDetector:
    """Runs MediaPipe FaceLandmarker locally and delegates timer rules to EyeActivityTracker."""

    def __init__(
        self,
        model_path: Optional[Path] = None,
        closure_threshold_sec: float = 10.0,
        ear_threshold: float = 0.21,
    ) -> None:
        self.model_path = Path(model_path) if model_path else MODELS_DIR / "face_landmarker.task"
        self.tracker = EyeActivityTracker(
            closure_threshold_sec=closure_threshold_sec,
            ear_threshold=ear_threshold,
        )
        self._landmarker = None
        self._available = False
        self._init_error: str = ""
        self.last_face_center: Optional[Tuple[float, float]] = None

    @property
    def is_available(self) -> bool:
        return self._available

    @property
    def init_error(self) -> str:
        return self._init_error

    def initialize(self) -> bool:
        """Load the offline MediaPipe FaceLandmarker model."""
        if not self.model_path.exists():
            self._init_error = f"Missing face landmarker model: {self.model_path.name}"
            self._available = False
            raise ModelLoadError(self._init_error)

        try:
            import mediapipe as mp

            vision = mp.tasks.vision
            options = vision.FaceLandmarkerOptions(
                base_options=mp.tasks.BaseOptions(model_asset_path=str(self.model_path)),
                running_mode=vision.RunningMode.IMAGE,
                num_faces=1,
                min_face_detection_confidence=0.5,
                min_face_presence_confidence=0.5,
                min_tracking_confidence=0.5,
            )
            self._landmarker = vision.FaceLandmarker.create_from_options(options)
            self._mp = mp
            self._available = True
            self._init_error = ""
            logger.info("FaceLandmarker initialized from %s", self.model_path.name)
            return True
        except Exception as exc:
            self._available = False
            self._init_error = f"Failed to initialize FaceLandmarker: {exc}"
            raise ModelLoadError(self._init_error) from exc

    def process_frame(self, rgb_frame: np.ndarray, timestamp_sec: float) -> EyeFrameResult:
        """Analyze an RGB frame and return eye activity metrics."""
        if not self._available or self._landmarker is None:
            return self.tracker.update(timestamp_sec, face_visible=False, ear=None)

        mp_image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb_frame)
        result = self._landmarker.detect(mp_image)

        if not result.face_landmarks:
            self.last_face_center = None
            return self.tracker.update(timestamp_sec, face_visible=False, ear=None)

        landmarks = result.face_landmarks[0]
        if len(landmarks) < 388:
            self.last_face_center = None
            return self.tracker.update(timestamp_sec, face_visible=False, ear=None)

        # Check face frontal reliability (avoid false triggers on extreme yaw / side profile)
        left_outer = landmarks[33]
        right_outer = landmarks[263]
        nose_tip = landmarks[1]
        eye_span = abs(right_outer.x - left_outer.x)
        if eye_span < 0.04:
            self.last_face_center = (float(nose_tip.x), float(nose_tip.y))
            return self.tracker.update(timestamp_sec, face_visible=False, ear=None)

        self.last_face_center = (float(nose_tip.x), float(nose_tip.y))

        left_pts = [(landmarks[i].x, landmarks[i].y) for i in LEFT_EYE_IDX]
        right_pts = [(landmarks[i].x, landmarks[i].y) for i in RIGHT_EYE_IDX]
        avg_ear = (compute_ear(left_pts) + compute_ear(right_pts)) / 2.0

        return self.tracker.update(timestamp_sec, face_visible=True, ear=avg_ear)

    def reset(self) -> None:
        self.tracker.reset()
        self.last_face_center = None

    def close(self) -> None:
        if self._landmarker is not None:
            try:
                self._landmarker.close()
            except Exception:
                pass
            self._landmarker = None
        self._available = False
