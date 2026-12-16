"""Unit and calibration sequence tests."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from config import AppConfig
from core.calibration import run_calibration_sequence
from core.camera_manager import CameraSourceInfo
from core.eye_detector import EyeDetector
from core.movement_detector import MovementDetector
from core.video_processor import classify_lighting, estimate_frame_brightness


def test_lighting_estimation_and_classification() -> None:
    dark = np.full((64, 64, 3), 15, dtype=np.uint8)
    bright = np.full((64, 64, 3), 245, dtype=np.uint8)
    normal = np.full((64, 64, 3), 128, dtype=np.uint8)

    assert classify_lighting(estimate_frame_brightness(dark)) == "Poor (Too Dark)"
    assert classify_lighting(estimate_frame_brightness(bright)) == "Poor (Overexposed)"
    assert classify_lighting(estimate_frame_brightness(normal)) == "Good"


def test_calibration_with_staged_video_and_offline_models(tmp_path: Path, shared_detectors) -> None:
    video_path = tmp_path / "staged_demo.mp4"
    writer = cv2.VideoWriter(str(video_path), cv2.VideoWriter_fourcc(*"mp4v"), 10.0, (320, 240))
    for i in range(10):
        frame = np.full((240, 320, 3), 110, dtype=np.uint8)
        cv2.circle(frame, (160 + i, 120), 40, (210, 180, 160), -1)
        writer.write(frame)
    writer.release()

    source = CameraSourceInfo(source_type="video", label="staged_demo.mp4", location=str(video_path))
    cfg = AppConfig()
    eye, move = shared_detectors

    res = run_calibration_sequence(source=source, config=cfg, eye_detector=eye, movement_detector=move)
    assert len(res.steps) == 7
    assert res.camera_status == "Ready"
    assert res.lighting_status == "Good"
    assert res.eye_detector_status == "Ready"
    assert res.movement_detector_status == "Ready"
    assert res.can_start_session is True


def test_calibration_reports_failed_camera_gracefully(tmp_path: Path, shared_detectors) -> None:
    missing_source = CameraSourceInfo(
        source_type="video",
        label="missing.mp4",
        location=str(tmp_path / "does_not_exist.mp4"),
    )
    cfg = AppConfig()
    eye, move = shared_detectors
    res = run_calibration_sequence(source=missing_source, config=cfg, eye_detector=eye, movement_detector=move)
    assert res.camera_status == "Failed"
    assert res.face_visibility == "Poor"
    assert len(res.warnings) >= 1
