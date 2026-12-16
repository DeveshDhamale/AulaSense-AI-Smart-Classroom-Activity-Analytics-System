"""Observable posture and movement detection using MediaPipe PoseLandmarker."""

from __future__ import annotations

from pathlib import Path
from typing import Optional, Sequence, Tuple

import numpy as np

from config import MODELS_DIR
from core.analytics_engine import MovementFrameResult
from utils.error_handler import ModelLoadError
from utils.logger import get_logger

logger = get_logger("movement_detector")

# MediaPipe Pose landmark indices
NOSE = 0
LEFT_SHOULDER = 11
RIGHT_SHOULDER = 12
LEFT_HIP = 23
RIGHT_HIP = 24
LEFT_KNEE = 25
RIGHT_KNEE = 26


def classify_posture_from_landmarks(
    shoulders_mid: Optional[Tuple[float, float]],
    hips_mid: Optional[Tuple[float, float]],
    knees_mid: Optional[Tuple[float, float]],
    shoulders_visible: bool,
    hips_visible: bool,
    knees_visible: bool,
) -> str:
    """Classify observable Sitting/Standing posture or return 'Insufficient visibility'.

    Never invents a posture when hip/lower-body landmarks are unavailable.
    """
    if not (shoulders_visible and hips_visible and shoulders_mid and hips_mid):
        return "Insufficient visibility"

    torso_dy = hips_mid[1] - shoulders_mid[1]
    if torso_dy <= 0.05:
        return "Insufficient visibility"

    if not (knees_visible and knees_mid):
        # Upper body + hips only: cannot distinguish sitting vs standing reliably without knees
        return "Insufficient visibility"

    leg_dy = knees_mid[1] - hips_mid[1]
    ratio = leg_dy / torso_dy
    if ratio < 0.65:
        return "Sitting"
    if ratio >= 0.72:
        return "Standing"
    return "Sitting"


class MovementTracker:
    """Stateful displacement and posture-change analyzer."""

    def __init__(
        self,
        body_movement_threshold: float = 0.025,
        head_movement_threshold: float = 0.020,
        posture_change_cooldown_sec: float = 2.0,
    ) -> None:
        self.body_movement_threshold = float(body_movement_threshold)
        self.head_movement_threshold = float(head_movement_threshold)
        self.posture_change_cooldown_sec = float(posture_change_cooldown_sec)
        self.reset()

    def reset(self) -> None:
        self._prev_head: Optional[Tuple[float, float]] = None
        self._prev_body: Optional[Tuple[float, float]] = None
        self._last_valid_posture: Optional[str] = None
        self._last_posture_change_ts: float = -100.0

    def update(
        self,
        timestamp_sec: float,
        posture: str,
        head_point: Optional[Tuple[float, float]],
        body_point: Optional[Tuple[float, float]],
    ) -> MovementFrameResult:
        head_moved = False
        body_moved = False
        posture_changed = False

        if head_point is not None:
            if self._prev_head is not None:
                dist = float(np.hypot(head_point[0] - self._prev_head[0], head_point[1] - self._prev_head[1]))
                if dist >= self.head_movement_threshold:
                    head_moved = True
            self._prev_head = head_point

        if body_point is not None:
            if self._prev_body is not None:
                dist = float(np.hypot(body_point[0] - self._prev_body[0], body_point[1] - self._prev_body[1]))
                if dist >= self.body_movement_threshold:
                    body_moved = True
            self._prev_body = body_point

        if posture in {"Sitting", "Standing"}:
            if (
                self._last_valid_posture is not None
                and posture != self._last_valid_posture
                and (timestamp_sec - self._last_posture_change_ts) >= self.posture_change_cooldown_sec
            ):
                posture_changed = True
                self._last_posture_change_ts = timestamp_sec
            self._last_valid_posture = posture

        return MovementFrameResult(
            posture=posture,
            head_moved=head_moved,
            body_moved=body_moved,
            posture_changed=posture_changed,
            landmarks_visible=(body_point is not None or head_point is not None),
        )


class MovementDetector:
    """Runs MediaPipe PoseLandmarker locally for observable posture and movement tracking."""

    def __init__(
        self,
        model_path: Optional[Path] = None,
        min_visibility: float = 0.50,
        body_movement_threshold: float = 0.025,
        head_movement_threshold: float = 0.020,
        posture_change_cooldown_sec: float = 2.0,
    ) -> None:
        self.model_path = Path(model_path) if model_path else MODELS_DIR / "pose_landmarker_lite.task"
        self.min_visibility = float(min_visibility)
        self.tracker = MovementTracker(
            body_movement_threshold=body_movement_threshold,
            head_movement_threshold=head_movement_threshold,
            posture_change_cooldown_sec=posture_change_cooldown_sec,
        )
        self._landmarker = None
        self._available = False
        self._init_error: str = ""

    @property
    def is_available(self) -> bool:
        return self._available

    @property
    def init_error(self) -> str:
        return self._init_error

    def initialize(self) -> bool:
        """Load the offline MediaPipe PoseLandmarker model."""
        if not self.model_path.exists():
            self._init_error = f"Missing pose landmarker model: {self.model_path.name}"
            self._available = False
            raise ModelLoadError(self._init_error)

        try:
            import mediapipe as mp

            vision = mp.tasks.vision
            options = vision.PoseLandmarkerOptions(
                base_options=mp.tasks.BaseOptions(model_asset_path=str(self.model_path)),
                running_mode=vision.RunningMode.IMAGE,
                num_poses=1,
                min_pose_detection_confidence=0.5,
                min_pose_presence_confidence=0.5,
                min_tracking_confidence=0.5,
            )
            self._landmarker = vision.PoseLandmarker.create_from_options(options)
            self._mp = mp
            self._available = True
            self._init_error = ""
            logger.info("PoseLandmarker initialized from %s", self.model_path.name)
            return True
        except Exception as exc:
            self._available = False
            self._init_error = f"Failed to initialize PoseLandmarker: {exc}"
            raise ModelLoadError(self._init_error) from exc

    def _pair_midpoint(self, lm_list: Sequence, idx_a: int, idx_b: int) -> Tuple[Optional[Tuple[float, float]], bool]:
        a, b = lm_list[idx_a], lm_list[idx_b]
        vis_a = getattr(a, "visibility", 1.0) or 0.0
        vis_b = getattr(b, "visibility", 1.0) or 0.0
        if vis_a >= self.min_visibility and vis_b >= self.min_visibility:
            return ((a.x + b.x) / 2.0, (a.y + b.y) / 2.0), True
        return None, False

    def process_frame(
        self,
        rgb_frame: np.ndarray,
        timestamp_sec: float,
        fallback_face_center: Optional[Tuple[float, float]] = None,
    ) -> MovementFrameResult:
        """Analyze RGB frame for observable posture and movement."""
        if not self._available or self._landmarker is None:
            return self.tracker.update(
                timestamp_sec,
                posture="Insufficient visibility",
                head_point=fallback_face_center,
                body_point=None,
            )

        mp_image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb_frame)
        result = self._landmarker.detect(mp_image)

        if not result.pose_landmarks:
            return self.tracker.update(
                timestamp_sec,
                posture="Insufficient visibility",
                head_point=fallback_face_center,
                body_point=None,
            )

        lms = result.pose_landmarks[0]
        shoulders_mid, shoulders_ok = self._pair_midpoint(lms, LEFT_SHOULDER, RIGHT_SHOULDER)
        hips_mid, hips_ok = self._pair_midpoint(lms, LEFT_HIP, RIGHT_HIP)
        knees_mid, knees_ok = self._pair_midpoint(lms, LEFT_KNEE, RIGHT_KNEE)

        nose = lms[NOSE]
        nose_vis = getattr(nose, "visibility", 1.0) or 0.0
        head_pt = (float(nose.x), float(nose.y)) if nose_vis >= self.min_visibility else fallback_face_center
        body_pt = shoulders_mid if shoulders_ok else hips_mid

        posture = classify_posture_from_landmarks(
            shoulders_mid=shoulders_mid,
            hips_mid=hips_mid,
            knees_mid=knees_mid,
            shoulders_visible=shoulders_ok,
            hips_visible=hips_ok,
            knees_visible=knees_ok,
        )
        return self.tracker.update(timestamp_sec, posture=posture, head_point=head_pt, body_point=body_pt)

    def reset(self) -> None:
        self.tracker.reset()

    def close(self) -> None:
        if self._landmarker is not None:
            try:
                self._landmarker.close()
            except Exception:
                pass
            self._landmarker = None
        self._available = False
