"""Non-blocking video frame analysis pipeline combining eye, movement, and lighting checks."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Optional, Tuple

import cv2
import numpy as np
from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QImage

from core.analytics_engine import EyeFrameResult, MovementFrameResult
from core.eye_detector import EyeDetector
from core.movement_detector import MovementDetector
from utils.logger import get_logger

logger = get_logger("video_processor")


def estimate_frame_brightness(rgb_frame: np.ndarray) -> float:
    """Estimate mean luminance (0-255) of an RGB frame."""
    if rgb_frame is None or rgb_frame.size == 0:
        return 0.0
    gray = cv2.cvtColor(rgb_frame, cv2.COLOR_RGB2GRAY)
    return float(np.mean(gray))


def classify_lighting(
    brightness: float,
    min_brightness: float = 40.0,
    max_brightness: float = 220.0,
) -> str:
    """Classify frame lighting into Good or Poor with reason."""
    if brightness < min_brightness:
        return "Poor (Too Dark)"
    if brightness > max_brightness:
        return "Poor (Overexposed)"
    return "Good"


@dataclass
class ProcessedFrameOutput:
    """Processed visual output and observable frame metrics."""

    image: QImage
    eye_result: EyeFrameResult
    movement_result: MovementFrameResult
    brightness: float
    lighting_status: str
    timestamp_sec: float


class VideoProcessorWorker(QObject):
    """Runs MediaPipe eye & movement detection off the GUI thread using a latest-frame slot."""

    frame_processed = Signal(object)  # ProcessedFrameOutput
    error_occurred = Signal(str)
    finished = Signal()

    def __init__(
        self,
        eye_detector: EyeDetector,
        movement_detector: MovementDetector,
        min_brightness: float = 40.0,
        max_brightness: float = 220.0,
        process_every_n_frames: int = 2,
    ) -> None:
        super().__init__()
        self.eye_detector = eye_detector
        self.movement_detector = movement_detector
        self.min_brightness = float(min_brightness)
        self.max_brightness = float(max_brightness)
        self.process_every_n_frames = max(1, int(process_every_n_frames))

        self._lock = threading.Lock()
        self._has_frame = threading.Event()
        self._stop_event = threading.Event()
        self._latest_payload: Optional[Tuple[np.ndarray, float, int]] = None

        self._last_eye_result = EyeFrameResult()
        self._last_move_result = MovementFrameResult()
        self._last_brightness = 0.0
        self._last_lighting = "Unknown"

    def submit_frame(self, rgb_frame: np.ndarray, timestamp_sec: float, frame_idx: int) -> None:
        """Store only the newest unconsumed frame so processing never builds lag."""
        if rgb_frame is None or rgb_frame.size == 0:
            return
        with self._lock:
            self._latest_payload = (rgb_frame, timestamp_sec, frame_idx)
        self._has_frame.set()

    def stop(self) -> None:
        self._stop_event.set()
        self._has_frame.set()

    def reset_state(self) -> None:
        self.eye_detector.reset()
        self.movement_detector.reset()
        self._last_eye_result = EyeFrameResult()
        self._last_move_result = MovementFrameResult()

    def run(self) -> None:
        self._stop_event.clear()
        try:
            while not self._stop_event.is_set():
                if not self._has_frame.wait(timeout=0.1):
                    continue
                if self._stop_event.is_set():
                    break

                with self._lock:
                    payload = self._latest_payload
                    self._latest_payload = None
                    self._has_frame.clear()

                if payload is None:
                    continue

                rgb_frame, timestamp_sec, frame_idx = payload
                run_inference = (frame_idx % self.process_every_n_frames == 1) or (self.process_every_n_frames == 1)

                if run_inference:
                    self._last_brightness = estimate_frame_brightness(rgb_frame)
                    self._last_lighting = classify_lighting(
                        self._last_brightness, self.min_brightness, self.max_brightness
                    )
                    self._last_eye_result = self.eye_detector.process_frame(rgb_frame, timestamp_sec)
                    self._last_move_result = self.movement_detector.process_frame(
                        rgb_frame,
                        timestamp_sec,
                        fallback_face_center=self.eye_detector.last_face_center,
                    )

                annotated = self._annotate_preview(
                    rgb_frame,
                    self._last_eye_result,
                    self._last_move_result,
                    self._last_lighting,
                )
                qimg = self._to_qimage(annotated)
                self.frame_processed.emit(
                    ProcessedFrameOutput(
                        image=qimg,
                        eye_result=self._last_eye_result,
                        movement_result=self._last_move_result,
                        brightness=self._last_brightness,
                        lighting_status=self._last_lighting,
                        timestamp_sec=timestamp_sec,
                    )
                )
        except Exception as exc:
            logger.exception("VideoProcessorWorker error: %s", exc)
            self.error_occurred.emit(f"Frame processing error: {exc}")
        finally:
            self.finished.emit()

    @staticmethod
    def _annotate_preview(
        rgb_frame: np.ndarray,
        eye_res: EyeFrameResult,
        move_res: MovementFrameResult,
        lighting_status: str,
    ) -> np.ndarray:
        """Render concise non-identifying status overlay onto transient preview copy."""
        canvas = rgb_frame.copy()
        h, w, _ = canvas.shape
        bar_h = min(44, max(32, h // 12))
        overlay = canvas.copy()
        cv2.rectangle(overlay, (0, 0), (w, bar_h), (15, 23, 42), -1)
        cv2.addWeighted(overlay, 0.72, canvas, 0.28, 0, canvas)

        posture_txt = f"Posture: {move_res.posture}"
        eye_txt = f"Eyes: {eye_res.status_label}"
        light_txt = f"Light: {lighting_status}"

        cv2.putText(canvas, posture_txt, (10, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (226, 232, 240), 1, cv2.LINE_AA)
        cv2.putText(canvas, eye_txt, (max(190, w // 3), 22), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (56, 189, 248), 1, cv2.LINE_AA)
        cv2.putText(canvas, light_txt, (max(390, (2 * w) // 3), 22), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (148, 163, 184), 1, cv2.LINE_AA)
        return canvas

    @staticmethod
    def _to_qimage(rgb_frame: np.ndarray) -> QImage:
        h, w, ch = rgb_frame.shape
        bytes_per_line = ch * w
        qimg = QImage(rgb_frame.data, w, h, bytes_per_line, QImage.Format.Format_RGB888)
        return qimg.copy()
