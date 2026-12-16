"""7-step automatic hardware and detector calibration workflow."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, List, Optional

import cv2
import numpy as np
from PySide6.QtCore import QObject, Signal

from config import AppConfig
from core.camera_manager import CameraSourceInfo, open_capture
from core.eye_detector import EyeDetector
from core.movement_detector import MovementDetector
from core.noise_monitor import measure_microphone_baseline
from core.video_processor import classify_lighting, estimate_frame_brightness
from utils.logger import get_logger

logger = get_logger("calibration")


@dataclass
class CalibrationStepItem:
    """Single step status inside the calibration sequence."""

    step_number: int
    name: str
    status: str  # "Ready" | "Good" | "Warning" | "Poor" | "Failed"
    detail: str


@dataclass
class CalibrationResult:
    """Complete 7-step calibration summary."""

    camera_status: str = "Failed"          # Ready / Warning / Failed
    face_visibility: str = "Poor"          # Good / Poor
    lighting_status: str = "Poor"          # Good / Poor
    microphone_status: str = "Failed"      # Ready / Warning / Failed
    movement_detector_status: str = "Failed"  # Ready / Failed
    eye_detector_status: str = "Failed"    # Ready / Failed

    measured_brightness: float = 0.0
    measured_noise_baseline: float = 0.008
    overall_status: str = "Not Run"        # Ready / Ready with Warnings / Failed
    can_start_session: bool = False
    warnings: List[str] = field(default_factory=list)
    steps: List[CalibrationStepItem] = field(default_factory=list)

    @property
    def compact_summary(self) -> str:
        return (
            f"{self.overall_status} (Cam:{self.camera_status}, "
            f"Face:{self.face_visibility}, Light:{self.lighting_status}, Mic:{self.microphone_status})"
        )


def run_calibration_sequence(
    source: CameraSourceInfo,
    config: AppConfig,
    eye_detector: EyeDetector,
    movement_detector: MovementDetector,
    progress_cb: Optional[Callable[[int, str], None]] = None,
) -> CalibrationResult:
    """Execute the 7-step automatic calibration sequence honestly reporting hardware/visibility state."""
    result = CalibrationResult()
    sample_rgb: Optional[np.ndarray] = None

    def report_step(num: int, text: str) -> None:
        if progress_cb:
            progress_cb(num, text)

    # STEP 1 — Camera Check
    report_step(1, "Checking camera availability and frame capture...")
    cap = None
    try:
        cap, res_text = open_capture(source, config.frame_width, config.frame_height)
        frames = []
        for _ in range(5):
            ret, bgr = cap.read()
            if ret and bgr is not None and bgr.size > 0:
                frames.append(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))
        if not frames:
            result.camera_status = "Failed"
            result.steps.append(CalibrationStepItem(1, "Camera Check", "Failed", "Source opened but returned empty frames."))
            result.warnings.append("Camera returned empty frames.")
        else:
            sample_rgb = frames[-1]
            # Basic sharpness / variance check
            variance = float(np.var(cv2.cvtColor(sample_rgb, cv2.COLOR_RGB2GRAY)))
            if variance < 15.0:
                result.camera_status = "Warning"
                detail = f"Captured {res_text}, but image appears uniform/covered (variance={variance:.1f})."
                result.warnings.append(detail)
            else:
                result.camera_status = "Ready"
                detail = f"Source '{source.label}' ready at {res_text}."
            result.steps.append(CalibrationStepItem(1, "Camera Check", result.camera_status, detail))
    except Exception as exc:
        result.camera_status = "Failed"
        result.steps.append(CalibrationStepItem(1, "Camera Check", "Failed", str(exc)))
        result.warnings.append(f"Camera check failed: {exc}")
    finally:
        if cap is not None:
            cap.release()

    # STEP 4 & 5 model readiness (initialize detectors before testing face/movement on sample frame)
    # Reported in exact step order 1..7 in result.steps
    eye_init_ok = eye_detector.is_available
    if not eye_init_ok:
        try:
            eye_init_ok = eye_detector.initialize()
        except Exception as exc:
            eye_init_ok = False
            result.warnings.append(str(exc))

    move_init_ok = movement_detector.is_available
    if not move_init_ok:
        try:
            move_init_ok = movement_detector.initialize()
        except Exception as exc:
            move_init_ok = False
            result.warnings.append(str(exc))

    # STEP 2 — Face Visibility
    report_step(2, "Checking face visibility and facial landmarks...")
    if sample_rgb is not None and eye_init_ok:
        eye_detector.reset()
        eye_res = eye_detector.process_frame(sample_rgb, timestamp_sec=0.0)
        if eye_res.face_visible:
            result.face_visibility = "Good"
            result.steps.append(CalibrationStepItem(2, "Face Visibility", "Good", "Face and eye landmarks detected."))
        else:
            result.face_visibility = "Poor"
            msg = "No frontal face landmarks detected in sample frame; position volunteer in view."
            result.steps.append(CalibrationStepItem(2, "Face Visibility", "Poor", msg))
            result.warnings.append(msg)
    else:
        result.face_visibility = "Poor"
        msg = "Cannot verify face visibility without valid camera frame and eye detector."
        result.steps.append(CalibrationStepItem(2, "Face Visibility", "Poor", msg))
        result.warnings.append(msg)

    # STEP 3 — Lighting Check
    report_step(3, "Estimating frame brightness and lighting quality...")
    if sample_rgb is not None:
        brightness = estimate_frame_brightness(sample_rgb)
        result.measured_brightness = round(brightness, 1)
        light_label = classify_lighting(brightness, config.lighting_min_brightness, config.lighting_max_brightness)
        if light_label == "Good":
            result.lighting_status = "Good"
            result.steps.append(
                CalibrationStepItem(3, "Lighting Check", "Good", f"Balanced brightness ({brightness:.1f}/255).")
            )
        else:
            result.lighting_status = "Poor"
            msg = f"{light_label} (brightness={brightness:.1f}/255)."
            result.steps.append(CalibrationStepItem(3, "Lighting Check", "Poor", msg))
            result.warnings.append(f"Lighting warning: {msg}")
    else:
        result.lighting_status = "Poor"
        result.steps.append(CalibrationStepItem(3, "Lighting Check", "Poor", "No frame available to assess lighting."))

    # STEP 4 — Eye Detection Setup
    report_step(4, "Configuring eye detection threshold...")
    eye_detector.tracker.update_thresholds(config.eye_closure_threshold_sec, config.ear_threshold)
    eye_detector.reset()
    if eye_init_ok:
        result.eye_detector_status = "Ready"
        result.steps.append(
            CalibrationStepItem(
                4,
                "Eye Detection Setup",
                "Ready",
                f"FaceLandmarker ready (prolonged closure threshold: {config.eye_closure_threshold_sec:.0f}s).",
            )
        )
    else:
        result.eye_detector_status = "Failed"
        result.steps.append(
            CalibrationStepItem(4, "Eye Detection Setup", "Failed", eye_detector.init_error or "Model load failed.")
        )

    # STEP 5 — Movement Setup
    report_step(5, "Configuring posture and movement sensitivity...")
    movement_detector.tracker.body_movement_threshold = config.body_movement_threshold
    movement_detector.tracker.head_movement_threshold = config.head_movement_threshold
    movement_detector.tracker.posture_change_cooldown_sec = config.posture_change_cooldown_sec
    movement_detector.reset()
    if move_init_ok:
        result.movement_detector_status = "Ready"
        result.steps.append(
            CalibrationStepItem(
                5,
                "Movement Setup",
                "Ready",
                f"PoseLandmarker ready (body sensitivity={config.body_movement_threshold:.3f}).",
            )
        )
    else:
        result.movement_detector_status = "Failed"
        result.steps.append(
            CalibrationStepItem(5, "Movement Setup", "Failed", movement_detector.init_error or "Model load failed.")
        )

    # STEP 6 — Microphone Calibration
    report_step(6, "Calibrating microphone background sound baseline...")
    mic_ok, baseline_rms, mic_msg = measure_microphone_baseline(
        device_index=config.mic_device_index,
        sample_rate=config.audio_sample_rate,
        duration_sec=0.7,
    )
    if mic_ok:
        result.measured_noise_baseline = round(max(0.002, baseline_rms), 5)
        if baseline_rms > config.noise_high_abs:
            result.microphone_status = "Warning"
            warn = f"High ambient room noise during baseline ({baseline_rms:.4f})."
            result.warnings.append(warn)
            result.steps.append(CalibrationStepItem(6, "Microphone Calibration", "Warning", warn))
        else:
            result.microphone_status = "Ready"
            result.steps.append(
                CalibrationStepItem(
                    6,
                    "Microphone Calibration",
                    "Ready",
                    f"Relative baseline RMS={result.measured_noise_baseline:.4f} (no audio stored).",
                )
            )
    else:
        result.microphone_status = "Failed"
        result.steps.append(CalibrationStepItem(6, "Microphone Calibration", "Failed", mic_msg))
        result.warnings.append(mic_msg)

    # STEP 7 — Calibration Result
    report_step(7, "Finalizing calibration report...")
    has_any_sensor = (result.camera_status != "Failed") or (result.microphone_status != "Failed")
    if not has_any_sensor:
        result.overall_status = "Failed"
        result.can_start_session = False
    elif result.warnings or result.camera_status != "Ready" or result.microphone_status != "Ready":
        result.overall_status = "Ready with Warnings"
        result.can_start_session = True
    else:
        result.overall_status = "Ready"
        result.can_start_session = True

    result.steps.append(
        CalibrationStepItem(
            7,
            "Calibration Result",
            "Ready" if result.overall_status == "Ready" else ("Warning" if result.can_start_session else "Failed"),
            f"Overall: {result.overall_status}",
        )
    )
    logger.info("Calibration finished: %s", result.compact_summary)
    return result


class CalibrationWorker(QObject):
    """Background worker executing the 7-step calibration sequence without freezing UI."""

    step_progress = Signal(int, str)
    completed = Signal(object)  # CalibrationResult
    finished = Signal()

    def __init__(
        self,
        source: CameraSourceInfo,
        config: AppConfig,
        eye_detector: EyeDetector,
        movement_detector: MovementDetector,
    ) -> None:
        super().__init__()
        self.source = source
        self.config = config
        self.eye_detector = eye_detector
        self.movement_detector = movement_detector

    def run(self) -> None:
        try:
            res = run_calibration_sequence(
                source=self.source,
                config=self.config,
                eye_detector=self.eye_detector,
                movement_detector=self.movement_detector,
                progress_cb=lambda num, txt: self.step_progress.emit(num, txt),
            )
            self.completed.emit(res)
        finally:
            self.finished.emit()
