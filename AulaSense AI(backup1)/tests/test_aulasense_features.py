"""Tests for AulaSense AI branding, splash screen, feedback page, video upload/storage, and stability."""

from __future__ import annotations

import json
import time
from pathlib import Path

import cv2
import numpy as np
import pytest

from config import APP_NAME, APP_SUBTITLE, AppConfig, LOGO_PATH, SCHEMA_PATH
from database.db_manager import DatabaseManager
from utils.error_handler import CameraError, ValidationError


def _make_sample_video(path: Path, frames: int = 8) -> Path:
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 10.0, (320, 240))
    for i in range(frames):
        frame = np.full((240, 320, 3), 120, dtype=np.uint8)
        cv2.rectangle(frame, (40 + i * 4, 50), (140 + i * 4, 170), (56, 189, 248), -1)
        writer.write(frame)
    writer.release()
    return path


def test_logo_and_splash_screen_transition(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("MPLCONFIGDIR", str(tmp_path / "mpl"))

    from PySide6.QtWidgets import QApplication, QWidget
    from ui.splash_screen import SplashScreen

    app = QApplication.instance() or QApplication([])
    assert LOGO_PATH.exists(), "Official AulaSense AI logo asset must exist."

    splash = SplashScreen(logo_path=LOGO_PATH)
    assert APP_SUBTITLE in splash.subtitle_label.text()
    assert splash.logo_label.pixmap() is not None and not splash.logo_label.pixmap().isNull()

    splash.start_fade_in(duration_ms=40)
    splash.set_progress(65, "Loading modules...")
    assert splash.progress_bar.value() == 65
    assert splash.status_label.text() == "Loading modules..."

    target = QWidget()
    completed = []
    splash.finished_transition.connect(lambda: completed.append(True))
    splash.finish_to_window(target, fade_out_ms=40)

    deadline = time.monotonic() + 2.0
    while not completed and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(0.01)

    assert completed == [True]
    assert target.isVisible() is True
    target.close()


def test_feedback_page_local_storage(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")

    from PySide6.QtWidgets import QApplication, QMessageBox
    from ui.feedback_page import FeedbackPage

    app = QApplication.instance() or QApplication([])
    fb_dir = tmp_path / "feedback"
    page = FeedbackPage(feedback_dir=fb_dir)

    # Empty submission should warn and not create file
    monkeypatch.setattr(QMessageBox, "warning", lambda *args, **kwargs: QMessageBox.StandardButton.Ok)
    assert page.submit_feedback() is False
    assert not (fb_dir / "feedback_submissions.json").exists()

    # Valid submission saves locally and shows confirmation
    page.category_combo.setCurrentText("User Interface")
    page.feedback_input.setPlainText("Dark navy and cyan theme looks clean and responsive.")
    assert page.submit_feedback() is True

    saved_file = fb_dir / "feedback_submissions.json"
    assert saved_file.exists()
    data = json.loads(saved_file.read_text(encoding="utf-8"))
    assert len(data) == 1
    assert data[0]["category"] == "User Interface"
    assert "Dark navy" in data[0]["message"]
    assert page.confirm_banner.isHidden() is False
    assert page.history_table.rowCount() == 1

    # Re-opening page reloads saved feedback
    page2 = FeedbackPage(feedback_dir=fb_dir)
    assert page2.history_table.rowCount() == 1
    app.processEvents()


def test_video_upload_copy_unique_and_preview(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("MPLCONFIGDIR", str(tmp_path / "mpl"))

    from PySide6.QtWidgets import QApplication
    from app.state_manager import AppStateManager

    QApplication.instance() or QApplication([])
    upload_dir = tmp_path / "uploaded_videos"
    cfg = AppConfig(
        reports_output_dir=str(tmp_path / "reports"),
        uploaded_videos_dir=str(upload_dir),
    )
    db = DatabaseManager(db_path=tmp_path / "upload_test.db", schema_path=SCHEMA_PATH)
    sm = AppStateManager(db_manager=db, config=cfg)

    src_dir = tmp_path / "external_source"
    src_dir.mkdir()
    sample_vid = _make_sample_video(src_dir / "classroom_clip.mp4")

    # 1. Upload copies file into uploaded_videos/ preserving original filename
    stored1 = sm.upload_video_file(sample_vid)
    assert stored1.parent.resolve() == upload_dir.resolve()
    assert stored1.name == "classroom_clip.mp4"
    assert stored1.exists()
    assert sm.selected_source.source_type == "video"
    assert Path(sm.selected_source.location).resolve() == stored1.resolve()

    # 2. Uploading another file with same name generates a unique filename without overwriting
    stored2 = sm.upload_video_file(sample_vid)
    assert stored2.parent.resolve() == upload_dir.resolve()
    assert stored2.name == "classroom_clip_1.mp4"
    assert stored1.exists() and stored2.exists()

    # 3. Selecting a file already inside uploaded_videos/ does not duplicate it
    stored_reuse = sm.upload_video_file(stored1)
    assert stored_reuse.resolve() == stored1.resolve()
    assert len(sm.list_uploaded_videos()) == 2

    # 4. Preview frame extraction works cleanly
    rgb, res_text = sm.get_video_preview_frame(stored1)
    assert rgb is not None and rgb.shape == (240, 320, 3)
    assert res_text == "320x240"

    # 5. Corrupt or unsupported files raise explicit errors
    bad_mp4 = src_dir / "corrupt.mp4"
    bad_mp4.write_bytes(b"not a real video")
    with pytest.raises(CameraError):
        sm.upload_video_file(bad_mp4)

    bad_ext = src_dir / "doc.txt"
    bad_ext.write_text("text", encoding="utf-8")
    with pytest.raises(ValidationError):
        sm.upload_video_file(bad_ext)

    # 6. Idempotent shutdown does not raise
    sm.shutdown()
    sm.shutdown()


def test_mainwindow_includes_feedback_and_video_labels(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("MPLCONFIGDIR", str(tmp_path / "mpl"))

    from PySide6.QtWidgets import QApplication
    from app.state_manager import AppStateManager
    from ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    upload_dir = tmp_path / "uploaded_videos"
    cfg = AppConfig(
        reports_output_dir=str(tmp_path / "reports"),
        uploaded_videos_dir=str(upload_dir),
    )
    db = DatabaseManager(db_path=tmp_path / "mw_test.db", schema_path=SCHEMA_PATH)
    sm = AppStateManager(db_manager=db, config=cfg)

    vid = _make_sample_video(tmp_path / "lecture.mp4")
    stored = sm.upload_video_file(vid)

    win = MainWindow(sm)
    assert APP_NAME in win.windowTitle()

    # Navigate to all 11 pages including feedback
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
        "feedback",
        "settings",
    ):
        win.navigate_to(key)
        assert win.stack.currentWidget() is win._pages[key]

    # Verify video filename and full path are shown in Camera Control and Monitoring
    assert win.camera_page.video_name_label.text() == stored.name
    assert win.camera_page.video_path_label.text() == str(stored)
    assert stored.name in win.monitoring_page.video_path_lbl.text()
    assert str(stored) in win.monitoring_page.video_path_lbl.text()
    assert win.monitoring_page.video_label.pixmap() is not None

    win.close()
    app.processEvents()
    sm.shutdown()
