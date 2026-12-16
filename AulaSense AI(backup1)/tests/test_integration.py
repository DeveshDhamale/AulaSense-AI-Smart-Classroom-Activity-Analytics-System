"""Integration tests for state manager, PDF/Excel reports, video worker, and PySide6 UI."""

from __future__ import annotations

import os
from pathlib import Path

import cv2
import numpy as np
import pytest

from config import AppConfig, SCHEMA_PATH
from database.db_manager import DatabaseManager
from database.models import SessionRecord
from services.export_service import ExportService


def test_pdf_and_excel_report_export_integration(tmp_path: Path) -> None:
    rec = SessionRecord(
        session_date="2026-12-10",
        start_time="10:00:00",
        end_time="10:02:00",
        duration_seconds=120.0,
        movement_summary="Sitting observed (40 obs vs 0 standing); 0 posture changes",
        sitting_observation=40,
        standing_observation=0,
        head_movement_count=5,
        body_movement_count=2,
        posture_change_count=0,
        eye_event_count=1,
        eye_closure_duration=11.2,
        low_noise_duration=90.0,
        moderate_noise_duration=25.0,
        high_noise_duration=5.0,
        calibration_status="Ready",
        source_mode="Recorded Video",
        is_demo=True,
    )
    exporter = ExportService()
    pdf_path = exporter.export_pdf(rec, output_dir=tmp_path)
    xlsx_path = exporter.export_excel(rec, output_dir=tmp_path)

    assert pdf_path.exists() and pdf_path.stat().st_size > 500
    assert xlsx_path.exists() and xlsx_path.stat().st_size > 500


def test_app_state_manager_and_mainwindow_headless(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("MPLCONFIGDIR", str(tmp_path / "mpl"))

    from PySide6.QtWidgets import QApplication
    from app.state_manager import AppStateManager
    from ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    cfg = AppConfig(
        auto_export_pdf=True,
        auto_export_excel=True,
        reports_output_dir=str(tmp_path / "reports"),
    )
    db = DatabaseManager(db_path=tmp_path / "integration.db", schema_path=SCHEMA_PATH)
    sm = AppStateManager(db_manager=db, config=cfg)

    # Create staged demo video
    video_path = tmp_path / "demo_session.mp4"
    writer = cv2.VideoWriter(str(video_path), cv2.VideoWriter_fourcc(*"mp4v"), 10.0, (320, 240))
    for i in range(15):
        frame = np.full((240, 320, 3), 120, dtype=np.uint8)
        cv2.rectangle(frame, (80 + i * 2, 60), (220 + i * 2, 200), (180, 200, 220), -1)
        writer.write(frame)
    writer.release()

    sm.select_video_file(str(video_path))
    win = MainWindow(sm)

    # Verify all 10 sidebar navigation keys switch cleanly
    for key in (
        "dashboard",
        "camera_control",
        "monitoring",
        "analytics",
        "alerts",
        "session_control",
        "reports",
        "history",
        "system_status",
        "settings",
    ):
        win.navigate_to(key)
        assert win.stack.currentWidget() is win._pages[key]

    # Run readiness -> start -> pause -> resume -> end session & verify DB + exports
    sm.session_manager.begin_calibration()
    sm.session_manager.mark_ready("Ready", source_mode="Recorded Video", is_demo=True)
    sm.start_session(consent_confirmed=True, is_demo=True)
    app.processEvents()
    sm.pause_session()
    sm.resume_session()
    saved = sm.end_session()

    assert saved is not None
    assert db.count_sessions() == 1
    reports = list((tmp_path / "reports").glob("*.pdf")) + list((tmp_path / "reports").glob("*.xlsx"))
    assert len(reports) == 2

    win.close()
    sm.shutdown()


def test_camera_and_video_processor_worker_pipeline(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, shared_detectors) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")

    from PySide6.QtCore import QThread, Qt
    from PySide6.QtWidgets import QApplication
    from core.camera_manager import CameraSourceInfo, CameraWorker
    from core.video_processor import VideoProcessorWorker

    app = QApplication.instance() or QApplication([])

    video_path = tmp_path / "pipeline_test.mp4"
    writer = cv2.VideoWriter(str(video_path), cv2.VideoWriter_fourcc(*"mp4v"), 15.0, (320, 240))
    for i in range(12):
        frame = np.full((240, 320, 3), 125, dtype=np.uint8)
        cv2.circle(frame, (160, 120), 30 + i, (200, 180, 150), -1)
        writer.write(frame)
    writer.release()

    eye, move = shared_detectors
    if not eye.is_available:
        eye.initialize()
    if not move.is_available:
        move.initialize()

    proc_thread = QThread()
    proc_worker = VideoProcessorWorker(eye_detector=eye, movement_detector=move, process_every_n_frames=2)
    proc_worker.moveToThread(proc_thread)
    proc_thread.started.connect(proc_worker.run)

    cam_thread = QThread()
    cam_worker = CameraWorker(
        source=CameraSourceInfo(source_type="video", label="pipeline_test.mp4", location=str(video_path)),
        target_width=320,
        target_height=240,
        target_fps=15,
    )
    cam_worker.moveToThread(cam_thread)
    cam_thread.started.connect(cam_worker.run)

    outputs = []
    completed = []
    cam_worker.frame_captured.connect(proc_worker.submit_frame, Qt.ConnectionType.DirectConnection)
    proc_worker.frame_processed.connect(outputs.append)
    cam_worker.video_completed.connect(lambda: completed.append(True))

    proc_thread.start()
    cam_thread.start()

    import time
    deadline = time.monotonic() + 8.0
    while not completed and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.05)

    # Give processor a moment to emit final queued frame
    for _ in range(10):
        app.processEvents()
        time.sleep(0.03)

    cam_worker.stop()
    cam_thread.quit()
    cam_thread.wait(3000)
    proc_worker.stop()
    proc_thread.quit()
    proc_thread.wait(3000)

    assert completed == [True]
    assert len(outputs) >= 1
    assert outputs[0].lighting_status == "Good"
