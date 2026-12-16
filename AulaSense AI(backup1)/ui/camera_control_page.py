"""Camera Control page for webcam selection, mobile stream setup, and video upload."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.state_manager import AppStateManager
from config import SUPPORTED_VIDEO_EXTENSIONS, UPLOADED_VIDEOS_DIR
from core.session_manager import SessionState
from ui.widgets.cards import CardFrame, make_page_header


class CameraControlPage(QWidget):
    """Manages local webcams, mobile network streams, recorded videos, and microphones."""

    source_changed = Signal()
    open_monitoring_requested = Signal()

    def __init__(self, state_manager: AppStateManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.state_manager = state_manager

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(24, 20, 24, 22)
        layout.setSpacing(14)

        layout.addWidget(
            make_page_header(
                "Camera & Audio Source Control",
                "Configure laptop webcam, compatible mobile camera stream, recorded video upload, and microphone input.",
            )
        )

        # 1. Local Webcam Selection
        webcam_group = QGroupBox("1. Laptop / USB Webcam")
        wg_layout = QHBoxLayout(webcam_group)
        wg_layout.setContentsMargins(14, 16, 14, 14)
        wg_layout.setSpacing(10)

        self.camera_combo = QComboBox()
        self.refresh_cam_btn = QPushButton("Scan Cameras")
        self.refresh_cam_btn.clicked.connect(lambda: self.refresh_cameras(force_refresh=True))

        self.use_webcam_btn = QPushButton("Activate Selected Webcam")
        self.use_webcam_btn.setObjectName("PrimaryButton")
        self.use_webcam_btn.clicked.connect(self._apply_webcam)

        wg_layout.addWidget(QLabel("Detected Cameras:"))
        wg_layout.addWidget(self.camera_combo, 1)
        wg_layout.addWidget(self.refresh_cam_btn)
        wg_layout.addWidget(self.use_webcam_btn)
        layout.addWidget(webcam_group)

        # 2. Mobile Camera Stream
        mobile_group = QGroupBox("2. Mobile Camera Stream (Optional Network Source)")
        mg_layout = QVBoxLayout(mobile_group)
        mg_layout.setContentsMargins(14, 16, 14, 14)
        mg_layout.setSpacing(8)

        url_row = QHBoxLayout()
        url_row.setSpacing(10)
        self.stream_url_input = QLineEdit(self.state_manager.config.mobile_stream_url)
        self.stream_url_input.setPlaceholderText("e.g., http://192.168.1.50:8080/video or rtsp://192.168.1.50:8554/live")
        self.use_stream_btn = QPushButton("Select Mobile Stream")
        self.use_stream_btn.setObjectName("PrimaryButton")
        self.use_stream_btn.clicked.connect(self._apply_mobile_stream)
        url_row.addWidget(QLabel("Stream URL:"))
        url_row.addWidget(self.stream_url_input, 1)
        url_row.addWidget(self.use_stream_btn)
        mg_layout.addLayout(url_row)

        guide = QTextEdit()
        guide.setReadOnly(True)
        guide.setMaximumHeight(88)
        guide.setPlainText(
            "Mobile Camera Setup Instructions:\n"
            "1. Connect phone and laptop to the same local Wi-Fi network (no internet required).\n"
            "2. Start an IP camera / RTSP app on your phone (e.g., IP Webcam on Android -> Start Server).\n"
            "3. Enter the local MJPEG/RTSP URL shown on the phone (e.g., http://192.168.1.50:8080/video) and click 'Select Mobile Stream'."
        )
        mg_layout.addWidget(guide)
        layout.addWidget(mobile_group)

        # 3. Recorded Video Upload & Library (uploaded_videos/)
        video_group = QGroupBox("3. Recorded Video Upload (Offline Analysis)")
        vg_outer = QVBoxLayout(video_group)
        vg_outer.setContentsMargins(14, 16, 14, 14)
        vg_outer.setSpacing(10)

        upload_row = QHBoxLayout()
        upload_row.setSpacing(10)

        self.video_name_label = QLabel("No video selected")
        self.video_name_label.setStyleSheet("color: #67E8F9; font-weight: 700;")

        self.video_path_label = QLineEdit()
        self.video_path_label.setReadOnly(True)
        self.video_path_label.setPlaceholderText("Full path of uploaded video (stored in uploaded_videos/)")

        self.browse_video_btn = QPushButton("Upload Video...")
        self.browse_video_btn.setObjectName("PrimaryButton")
        self.browse_video_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.browse_video_btn.clicked.connect(self._on_upload_btn_clicked)

        upload_row.addWidget(QLabel("File:"))
        upload_row.addWidget(self.video_name_label)
        upload_row.addWidget(self.video_path_label, 1)
        upload_row.addWidget(self.browse_video_btn)
        vg_outer.addLayout(upload_row)

        library_row = QHBoxLayout()
        library_row.setSpacing(10)
        self.uploaded_videos_combo = QComboBox()
        self.use_saved_video_btn = QPushButton("Load Saved Video")
        self.use_saved_video_btn.clicked.connect(self._apply_saved_video)
        self.preview_video_btn = QPushButton("Open in Live Monitoring")
        self.preview_video_btn.setObjectName("SuccessButton")
        self.preview_video_btn.clicked.connect(self.open_monitoring_requested.emit)

        library_row.addWidget(QLabel("Uploaded Library:"))
        library_row.addWidget(self.uploaded_videos_combo, 1)
        library_row.addWidget(self.use_saved_video_btn)
        library_row.addWidget(self.preview_video_btn)
        vg_outer.addLayout(library_row)

        layout.addWidget(video_group)

        # 4. Microphone Selection
        mic_group = QGroupBox("4. Microphone Input (Sound Intensity Only)")
        mic_layout = QHBoxLayout(mic_group)
        mic_layout.setContentsMargins(14, 16, 14, 14)
        mic_layout.setSpacing(10)

        self.mic_combo = QComboBox()
        self.refresh_mic_btn = QPushButton("Scan Microphones")
        self.refresh_mic_btn.clicked.connect(self.refresh_microphones)

        self.apply_mic_btn = QPushButton("Select Microphone")
        self.apply_mic_btn.clicked.connect(self._apply_microphone)

        mic_layout.addWidget(QLabel("Input Device:"))
        mic_layout.addWidget(self.mic_combo, 1)
        mic_layout.addWidget(self.refresh_mic_btn)
        mic_layout.addWidget(self.apply_mic_btn)
        layout.addWidget(mic_group)

        # Active source summary card
        status_card = CardFrame()
        sc_layout = QGridLayout(status_card)
        sc_layout.setContentsMargins(16, 14, 16, 14)
        self.active_source_lbl = QLabel(f"Active Video Source: {self.state_manager.selected_source.label}")
        self.active_source_lbl.setStyleSheet("font-weight: 700; color: #22D3EE;")
        sc_layout.addWidget(self.active_source_lbl, 0, 0)
        layout.addWidget(status_card)

        layout.addStretch()
        scroll.setWidget(container)
        outer.addWidget(scroll)

        self.refresh_cameras(force_refresh=False)
        self.refresh_microphones()
        self.refresh_uploaded_videos()
        self._sync_selected_video_fields()

    def refresh_cameras(self, force_refresh: bool = False) -> None:
        self.camera_combo.clear()
        cams = self.state_manager.discover_cameras(force_refresh=force_refresh)
        if not cams:
            self.camera_combo.addItem("No local webcam detected (Index 0 fallback)", 0)
        else:
            for cam in cams:
                self.camera_combo.addItem(f"{cam.label} ({cam.resolution})", cam.camera_index)

    def refresh_microphones(self) -> None:
        self.mic_combo.clear()
        self.mic_combo.addItem("System Default Microphone", None)
        for dev in self.state_manager.discover_microphones():
            self.mic_combo.addItem(f"[{dev.index}] {dev.name}", dev.index)

    def refresh_uploaded_videos(self) -> None:
        self.uploaded_videos_combo.clear()
        videos = self.state_manager.list_uploaded_videos()
        if not videos:
            self.uploaded_videos_combo.addItem("No uploaded videos in uploaded_videos/ yet", "")
            self.use_saved_video_btn.setEnabled(False)
        else:
            for path in videos:
                self.uploaded_videos_combo.addItem(path.name, str(path))
            self.use_saved_video_btn.setEnabled(True)

    def _sync_selected_video_fields(self) -> None:
        src = self.state_manager.selected_source
        if src.source_type == "video" and src.location:
            p = Path(src.location)
            self.video_name_label.setText(p.name)
            self.video_path_label.setText(str(p))
            idx = self.uploaded_videos_combo.findData(str(p))
            if idx >= 0:
                self.uploaded_videos_combo.setCurrentIndex(idx)
        self.active_source_lbl.setText(f"Active Video Source: {src.label}")

    def _guard_active_session_switch(self) -> bool:
        if self.state_manager.session_manager.state in {SessionState.RUNNING, SessionState.PAUSED}:
            QMessageBox.warning(
                self,
                "Active Session Running",
                "Please end the current monitoring session before changing the video source.",
            )
            return False
        if self.state_manager.is_monitoring:
            self.state_manager.stop_monitoring()
        return True

    def _apply_webcam(self) -> None:
        if not self._guard_active_session_switch():
            return
        idx = self.camera_combo.currentData()
        idx_val = int(idx) if idx is not None else 0
        self.state_manager.select_webcam(idx_val, self.camera_combo.currentText())
        self.active_source_lbl.setText(f"Active Video Source: {self.state_manager.selected_source.label}")
        self.source_changed.emit()

    def _apply_mobile_stream(self) -> None:
        if not self._guard_active_session_switch():
            return
        try:
            self.state_manager.select_mobile_stream(self.stream_url_input.text())
            self.active_source_lbl.setText(f"Active Video Source: {self.state_manager.selected_source.label}")
            self.source_changed.emit()
        except Exception as exc:
            QMessageBox.warning(self, "Invalid Mobile Stream URL", str(exc))

    def _on_upload_btn_clicked(self) -> None:
        if self.choose_video_file():
            self.open_monitoring_requested.emit()

    def choose_video_file(self) -> bool:
        if not self._guard_active_session_switch():
            return False

        ext_list = " ".join(f"*{ext}" for ext in SUPPORTED_VIDEO_EXTENSIONS)
        ext_filter = (
            f"Video Files ({ext_list});;"
            "MP4 Videos (*.mp4);;AVI Videos (*.avi);;MOV Videos (*.mov);;MKV Videos (*.mkv);;All Files (*.*)"
        )
        start_dir = str(self.state_manager.config.resolve_uploaded_videos_dir() or UPLOADED_VIDEOS_DIR)
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Recorded Classroom Video",
            start_dir,
            ext_filter,
        )
        if not file_path:
            return False

        try:
            stored_path = self.state_manager.upload_video_file(file_path)
            self.video_name_label.setText(stored_path.name)
            self.video_path_label.setText(str(stored_path))
            self.refresh_uploaded_videos()
            self._sync_selected_video_fields()
            self.source_changed.emit()
            return True
        except Exception as exc:
            self.state_manager.error_handler.handle(exc, context="Video Upload")
            QMessageBox.critical(
                self,
                "Video Upload Failed",
                f"Could not load the selected video file:\n{exc}",
            )
            return False

    def _apply_saved_video(self) -> None:
        if not self._guard_active_session_switch():
            return
        selected = self.uploaded_videos_combo.currentData()
        if not selected:
            return
        try:
            self.state_manager.select_video_file(str(selected))
            self._sync_selected_video_fields()
            self.source_changed.emit()
        except Exception as exc:
            QMessageBox.warning(self, "Video Load Failed", str(exc))

    def _apply_microphone(self) -> None:
        dev_idx = self.mic_combo.currentData()
        cfg = self.state_manager.config
        cfg.mic_device_index = dev_idx
        self.state_manager.update_config(cfg)
        QMessageBox.information(self, "Microphone Updated", f"Selected input: {self.mic_combo.currentText()}")
