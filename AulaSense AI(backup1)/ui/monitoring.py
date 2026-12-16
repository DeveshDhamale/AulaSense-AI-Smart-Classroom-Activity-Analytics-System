"""Live Monitoring page with large preview canvas and real-time observable metrics."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.state_manager import AppStateManager
from core.analytics_engine import AnalyticsSnapshot
from core.video_processor import ProcessedFrameOutput
from ui.widgets.cards import CardFrame, MetricCard, StatusPill, make_page_header


class LiveMonitoringPage(QWidget):
    """Displays large non-blocking video preview, camera status, and live telemetry."""

    upload_video_requested = Signal()

    def __init__(self, state_manager: AppStateManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.state_manager = state_manager

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)

        layout.addWidget(
            make_page_header(
                "Live Video & Activity Monitoring",
                "Non-blocking video preview with local posture, eye-closure duration, and sound intensity telemetry.",
            )
        )

        # Controls toolbar
        toolbar = CardFrame()
        tb_layout = QHBoxLayout(toolbar)
        tb_layout.setContentsMargins(14, 10, 14, 10)
        tb_layout.setSpacing(10)

        self.camera_selector = QComboBox()
        self.camera_selector.setMinimumWidth(240)
        self.camera_selector.activated.connect(self._on_selector_activated)

        self.start_btn = QPushButton("Start Monitoring")
        self.start_btn.setObjectName("SuccessButton")
        self.start_btn.clicked.connect(self._on_start_clicked)

        self.stop_btn = QPushButton("Stop Monitoring")
        self.stop_btn.setObjectName("DangerButton")
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self._on_stop_clicked)

        self.upload_btn = QPushButton("Upload Video")
        self.upload_btn.setObjectName("PrimaryButton")
        self.upload_btn.clicked.connect(self.upload_video_requested.emit)

        self.conn_pill = StatusPill("Disconnected", "neutral")
        self.monitor_pill = StatusPill("Preview Idle", "neutral")

        tb_layout.addWidget(QLabel("Source:"))
        tb_layout.addWidget(self.camera_selector)
        tb_layout.addWidget(self.start_btn)
        tb_layout.addWidget(self.stop_btn)
        tb_layout.addWidget(self.upload_btn)
        tb_layout.addStretch()
        tb_layout.addWidget(self.conn_pill)
        tb_layout.addWidget(self.monitor_pill)
        layout.addWidget(toolbar)

        # Main video + live telemetry split
        content_row = QHBoxLayout()
        content_row.setSpacing(14)

        # Video Preview Card
        preview_card = CardFrame()
        preview_layout = QVBoxLayout(preview_card)
        preview_layout.setContentsMargins(14, 12, 14, 12)
        preview_layout.setSpacing(8)

        meta_row = QHBoxLayout()
        self.source_name_lbl = QLabel(f"Source: {self.state_manager.selected_source.label}")
        self.source_name_lbl.setStyleSheet("font-weight: 700; color: #E2E8F0;")
        self.resolution_lbl = QLabel("Resolution: --")
        self.resolution_lbl.setStyleSheet("color: #7DD3FC; font-weight: 600;")
        meta_row.addWidget(self.source_name_lbl, 1)
        meta_row.addWidget(self.resolution_lbl)
        preview_layout.addLayout(meta_row)

        self.video_path_lbl = QLabel("")
        self.video_path_lbl.setStyleSheet("color: #94A3B8; font-size: 11px;")
        self.video_path_lbl.setWordWrap(True)
        self.video_path_lbl.setVisible(False)
        preview_layout.addWidget(self.video_path_lbl)

        self.video_label = QLabel(
            "Video preview inactive.\nSelect a camera or upload a recorded video and click Start Monitoring."
        )
        self.video_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.video_label.setMinimumSize(600, 400)
        self.video_label.setStyleSheet(
            "background-color: #030816; border: 1px solid #16305C; border-radius: 10px; color: #64748B;"
        )
        preview_layout.addWidget(self.video_label, 1)
        content_row.addWidget(preview_card, 3)

        # Telemetry sidebar column
        telemetry_col = QVBoxLayout()
        telemetry_col.setSpacing(10)

        self.posture_card = MetricCard("Observable Posture", "Idle", "Sitting / Standing requires body visibility")
        self.movement_card = MetricCard("Activity Counts", "0 / 0 / 0", "Head / Body / Posture Changes")
        self.eye_card = MetricCard("Eye Activity", "Waiting", "Streak: 0.0s | EAR: --")
        self.noise_card = MetricCard("Noise Intensity", "LOW", "Index: 0.00 / 10")
        self.lighting_card = MetricCard("Lighting & Brightness", "Unknown", "Assessed from video frames")

        for card in (
            self.posture_card,
            self.movement_card,
            self.eye_card,
            self.noise_card,
            self.lighting_card,
        ):
            telemetry_col.addWidget(card)
        telemetry_col.addStretch()
        content_row.addLayout(telemetry_col, 1)

        layout.addLayout(content_row, 1)
        self.refresh_sources()

    def refresh_sources(self) -> None:
        self.camera_selector.blockSignals(True)
        self.camera_selector.clear()
        cams = self.state_manager.discover_cameras(force_refresh=False)
        if not cams:
            self.camera_selector.addItem("Default Webcam #0", ("webcam", 0))
        else:
            for cam in cams:
                self.camera_selector.addItem(cam.label, ("webcam", cam.camera_index))

        # Populate saved videos from uploaded_videos/ so they are always accessible
        saved_videos = self.state_manager.list_uploaded_videos()
        for vpath in saved_videos:
            self.camera_selector.addItem(f"Recorded Video: {vpath.name}", ("video", str(vpath.resolve())))

        src = self.state_manager.selected_source
        matched_idx = -1
        if src.source_type == "webcam":
            for i in range(self.camera_selector.count()):
                data = self.camera_selector.itemData(i)
                if data == ("webcam", src.camera_index):
                    matched_idx = i
                    break
        elif src.source_type == "stream":
            self.camera_selector.addItem(src.label, ("stream", src.location))
            matched_idx = self.camera_selector.count() - 1
        elif src.source_type == "video":
            resolved = str(Path(src.location).resolve()) if src.location else ""
            for i in range(self.camera_selector.count()):
                data = self.camera_selector.itemData(i)
                if data and data[0] == "video" and str(Path(str(data[1])).resolve()) == resolved:
                    matched_idx = i
                    break
            if matched_idx < 0 and src.location:
                self.camera_selector.addItem(src.label, ("video", resolved))
                matched_idx = self.camera_selector.count() - 1

        if matched_idx >= 0:
            self.camera_selector.setCurrentIndex(matched_idx)
        self.camera_selector.blockSignals(False)

        self._update_source_metadata_labels()
        if src.source_type == "video" and src.location and not self.state_manager.is_monitoring:
            self._load_static_video_preview(src.location)

    def _update_source_metadata_labels(self) -> None:
        src = self.state_manager.selected_source
        self.source_name_lbl.setText(f"Source: {src.label}")
        if src.source_type == "video" and src.location:
            p = Path(src.location)
            self.video_path_lbl.setText(f"File: {p.name}  |  Path: {p}")
            self.video_path_lbl.setVisible(True)
        else:
            self.video_path_lbl.setText("")
            self.video_path_lbl.setVisible(False)

    def _load_static_video_preview(self, file_path: str) -> None:
        try:
            rgb, res_text = self.state_manager.get_video_preview_frame(file_path)
            if rgb is not None and rgb.size > 0:
                h, w, ch = rgb.shape
                qimg = QImage(rgb.data, w, h, ch * w, QImage.Format.Format_RGB888).copy()
                self._display_qimage(qimg)
                self.resolution_lbl.setText(f"Resolution: {res_text}")
                self.monitor_pill.set_status("Video Loaded (Ready)", "info")
        except Exception as exc:
            self.video_label.setPixmap(QPixmap())
            self.video_label.setText(f"Could not preview video:\n{exc}")
            self.monitor_pill.set_status("Video Error", "danger")

    def _on_selector_activated(self) -> None:
        if self.state_manager.is_monitoring:
            return
        data = self.camera_selector.currentData()
        if data is None:
            return
        kind, val = data
        try:
            if kind == "webcam":
                self.state_manager.select_webcam(int(val), self.camera_selector.currentText())
            elif kind == "stream":
                self.state_manager.select_mobile_stream(str(val))
            elif kind == "video":
                self.state_manager.select_video_file(str(val))
            self._update_source_metadata_labels()
            if kind == "video":
                self._load_static_video_preview(str(val))
        except Exception as exc:
            QMessageBox.warning(self, "Source Selection Error", str(exc))

    def start_uploaded_video_preview(self) -> None:
        """Load and immediately start processing the selected uploaded video."""
        self.refresh_sources()
        try:
            self.state_manager.start_monitoring(restart=True)
            self.start_btn.setEnabled(False)
            self.stop_btn.setEnabled(True)
            self.monitor_pill.set_status("Monitoring Active", "success")
        except Exception as exc:
            self.state_manager.error_handler.handle(exc, context="Start Video Preview")
            self.start_btn.setEnabled(True)
            self.stop_btn.setEnabled(False)
            self.monitor_pill.set_status("Video Error", "danger")
            QMessageBox.critical(self, "Video Preview Error", f"Failed starting video preview:\n{exc}")

    def _on_start_clicked(self) -> None:
        try:
            data = self.camera_selector.currentData()
            if data is not None:
                kind, val = data
                if kind == "webcam":
                    self.state_manager.select_webcam(int(val), self.camera_selector.currentText())
                elif kind == "stream":
                    self.state_manager.select_mobile_stream(str(val))
                elif kind == "video":
                    self.state_manager.select_video_file(str(val))

            self._update_source_metadata_labels()
            self.state_manager.start_monitoring(restart=True)
            self.start_btn.setEnabled(False)
            self.stop_btn.setEnabled(True)
            self.monitor_pill.set_status("Monitoring Active", "success")
        except Exception as exc:
            self.state_manager.error_handler.handle(exc, context="Start Monitoring")
            self.start_btn.setEnabled(True)
            self.stop_btn.setEnabled(False)
            self.monitor_pill.set_status("Error", "danger")
            QMessageBox.warning(self, "Cannot Start Monitoring", str(exc))

    def _on_stop_clicked(self) -> None:
        self.state_manager.stop_monitoring()
        self.start_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.monitor_pill.set_status("Preview Stopped", "neutral")

    def update_camera_status(self, status: str, label: str, resolution: str) -> None:
        self.source_name_lbl.setText(f"Source: {label}")
        self.resolution_lbl.setText(f"Resolution: {resolution}")
        self._update_source_metadata_labels()

        tone = "neutral"
        if status == "Connected":
            tone = "success"
            self.start_btn.setEnabled(False)
            self.stop_btn.setEnabled(True)
            self.monitor_pill.set_status("Monitoring Active", "success")
        elif status == "Connecting":
            tone = "info"
        elif status == "Selected":
            tone = "info"
        elif status == "Error":
            tone = "danger"
            self.start_btn.setEnabled(True)
            self.stop_btn.setEnabled(False)
            self.monitor_pill.set_status("Camera Error", "danger")
        elif status in {"Disconnected", "Playback Completed"}:
            self.start_btn.setEnabled(True)
            self.stop_btn.setEnabled(False)
            self.monitor_pill.set_status(status, "neutral")
        self.conn_pill.set_status(status, tone)

    def _display_qimage(self, image: QImage) -> None:
        if image.isNull():
            return
        target_size = self.video_label.size()
        if target_size.width() < 20 or target_size.height() < 20:
            target_size = self.video_label.minimumSize()
        pixmap = QPixmap.fromImage(image)
        scaled = pixmap.scaled(
            target_size,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self.video_label.setPixmap(scaled)

    def update_frame(self, output: ProcessedFrameOutput) -> None:
        self._display_qimage(output.image)

        light_color = "#22C55E" if output.lighting_status == "Good" else "#F59E0B"
        self.lighting_card.set_value(
            output.lighting_status,
            f"Mean luminance: {output.brightness:.1f}/255",
            light_color,
        )

    def update_analytics(self, snap: AnalyticsSnapshot) -> None:
        self.posture_card.set_value(
            snap.current_posture,
            f"Sitting: {snap.sitting_observation} | Standing: {snap.standing_observation}",
        )
        self.movement_card.set_value(
            f"{snap.head_movement_count} / {snap.body_movement_count} / {snap.posture_change_count}",
            "Head / Body / Posture Changes",
        )
        ear_txt = f"{snap.current_ear:.2f}" if snap.current_ear is not None else "--"
        eye_color = "#EF4444" if "Prolonged" in snap.eye_status_label else (
            "#22C55E" if snap.eye_status_label == "Eyes Open" else "#F59E0B"
        )
        self.eye_card.set_value(
            snap.eye_status_label,
            f"Streak: {snap.current_closure_streak_sec:.1f}s | EAR: {ear_txt}",
            eye_color,
        )
        noise_color = {"LOW": "#22C55E", "MODERATE": "#F59E0B", "HIGH": "#EF4444"}.get(
            snap.current_noise_level, "#94A3B8"
        )
        self.noise_card.set_value(
            snap.current_noise_level,
            f"Index: {snap.current_noise_index:.2f}/10",
            noise_color,
        )
