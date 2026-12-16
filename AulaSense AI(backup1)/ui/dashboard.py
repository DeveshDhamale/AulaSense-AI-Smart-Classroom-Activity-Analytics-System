"""Main Dashboard page showing live session status, KPI cards, alerts, and quick actions."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from app.state_manager import AppStateManager
from core.analytics_engine import AnalyticsSnapshot
from services.alert_service import AlertItem, AlertSeverity
from ui.widgets.cards import CardFrame, DarkChartCanvas, MetricCard, make_page_header


class DashboardPage(QWidget):
    """Overview dashboard driven by real AppStateManager state."""

    navigate_requested = Signal(str)
    calibrate_requested = Signal()
    start_session_requested = Signal()
    pause_resume_requested = Signal()
    end_session_requested = Signal()
    upload_video_requested = Signal()

    def __init__(self, state_manager: AppStateManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.state_manager = state_manager

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(22, 18, 22, 22)
        layout.setSpacing(16)

        layout.addWidget(
            make_page_header(
                "Main Dashboard",
                "Real-time aggregate classroom activity overview, hardware readiness, and quick controls.",
            )
        )

        # Row 1: KPI Cards
        kpi_grid = QGridLayout()
        kpi_grid.setSpacing(12)

        self.session_card = MetricCard("Session Status", "IDLE", "Run calibration before starting")
        self.duration_card = MetricCard("Session Duration", "00:00:00", "Active monitoring time")
        self.camera_card = MetricCard("Camera Status", "Disconnected", "No active stream")
        self.mic_card = MetricCard("Microphone Status", "Stopped", "Sound intensity only")
        self.movement_card = MetricCard("Movement & Posture", "Idle", "0 posture changes")
        self.eye_card = MetricCard("Eye Activity Status", "Waiting", "0 threshold events")
        self.noise_card = MetricCard("Classroom Noise Level", "LOW", "Relative intensity index: 0.00")

        kpi_grid.addWidget(self.session_card, 0, 0)
        kpi_grid.addWidget(self.duration_card, 0, 1)
        kpi_grid.addWidget(self.camera_card, 0, 2)
        kpi_grid.addWidget(self.mic_card, 0, 3)
        kpi_grid.addWidget(self.movement_card, 1, 0, 1, 2)
        kpi_grid.addWidget(self.eye_card, 1, 2)
        kpi_grid.addWidget(self.noise_card, 1, 3)
        layout.addLayout(kpi_grid)

        # Row 2: Quick Actions Card
        actions_card = CardFrame()
        actions_layout = QVBoxLayout(actions_card)
        actions_layout.setContentsMargins(16, 12, 16, 14)
        actions_layout.setSpacing(10)

        actions_title = QLabel("Quick Admin Actions")
        actions_title.setStyleSheet("font-size: 14px; font-weight: 700; color: #7DD3FC;")
        actions_layout.addWidget(actions_title)

        btn_grid = QGridLayout()
        btn_grid.setSpacing(10)

        self.btn_calibrate = QPushButton("Run Calibration")
        self.btn_calibrate.setObjectName("PrimaryButton")
        self.btn_calibrate.clicked.connect(self.calibrate_requested.emit)

        self.btn_start_session = QPushButton("Start Session")
        self.btn_start_session.setObjectName("SuccessButton")
        self.btn_start_session.clicked.connect(self.start_session_requested.emit)

        self.btn_pause_resume = QPushButton("Pause Session")
        self.btn_pause_resume.setObjectName("WarningButton")
        self.btn_pause_resume.setEnabled(False)
        self.btn_pause_resume.clicked.connect(self.pause_resume_requested.emit)

        self.btn_end_session = QPushButton("End Session")
        self.btn_end_session.setObjectName("DangerButton")
        self.btn_end_session.setEnabled(False)
        self.btn_end_session.clicked.connect(self.end_session_requested.emit)

        self.btn_live_view = QPushButton("Open Live Monitoring")
        self.btn_live_view.clicked.connect(lambda: self.navigate_requested.emit("monitoring"))

        self.btn_upload_video = QPushButton("Upload Recorded Video")
        self.btn_upload_video.setObjectName("PrimaryButton")
        self.btn_upload_video.clicked.connect(self.upload_video_requested.emit)

        self.btn_reports = QPushButton("Reports")
        self.btn_reports.clicked.connect(lambda: self.navigate_requested.emit("reports"))

        for idx, b in enumerate((
            self.btn_calibrate,
            self.btn_start_session,
            self.btn_pause_resume,
            self.btn_end_session,
            self.btn_live_view,
            self.btn_upload_video,
            self.btn_reports,
        )):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            btn_grid.addWidget(b, idx // 4, idx % 4)
        actions_layout.addLayout(btn_grid)
        layout.addWidget(actions_card)

        # Row 3: Live Chart + Recent Alerts
        bottom_row = QHBoxLayout()
        bottom_row.setSpacing(14)

        self.noise_chart = DarkChartCanvas("Live Noise Intensity Trend (Relative Scale)", height_px=240)
        bottom_row.addWidget(self.noise_chart, 3)

        alerts_card = CardFrame()
        alerts_layout = QVBoxLayout(alerts_card)
        alerts_layout.setContentsMargins(14, 12, 14, 12)
        alerts_layout.setSpacing(8)

        alerts_header_row = QHBoxLayout()
        alerts_hdr = QLabel("Recent Alerts")
        alerts_hdr.setStyleSheet("font-size: 14px; font-weight: 700; color: #E2E8F0;")
        view_all_btn = QPushButton("View All")
        view_all_btn.clicked.connect(lambda: self.navigate_requested.emit("alerts"))
        alerts_header_row.addWidget(alerts_hdr)
        alerts_header_row.addStretch()
        alerts_header_row.addWidget(view_all_btn)
        alerts_layout.addLayout(alerts_header_row)

        self.recent_alerts_list = QListWidget()
        self.recent_alerts_list.setMinimumHeight(210)
        alerts_layout.addWidget(self.recent_alerts_list)
        bottom_row.addWidget(alerts_card, 2)

        layout.addLayout(bottom_row)
        layout.addStretch()

        scroll.setWidget(container)
        outer.addWidget(scroll)

        self._last_chart_len = -1

    def update_session_state(self, state_str: str) -> None:
        tone_map = {
            "IDLE": "#94A3B8",
            "CALIBRATING": "#38BDF8",
            "READY": "#22C55E",
            "RUNNING": "#22C55E",
            "PAUSED": "#F59E0B",
            "STOPPING": "#F59E0B",
            "COMPLETED": "#38BDF8",
            "ERROR": "#EF4444",
        }
        sub_map = {
            "IDLE": "Calibrate hardware before starting",
            "CALIBRATING": "Running 7-step hardware checks...",
            "READY": "System verified — ready to start",
            "RUNNING": "Accumulating aggregate analytics",
            "PAUSED": "Metrics paused",
            "STOPPING": "Finalizing session summary...",
            "COMPLETED": "Session summary saved to SQLite",
            "ERROR": "Check Alert Center for details",
        }
        self.session_card.set_value(state_str, sub_map.get(state_str, ""), tone_map.get(state_str))

        self.btn_start_session.setEnabled(state_str == "READY")
        self.btn_calibrate.setEnabled(state_str in {"IDLE", "READY", "COMPLETED", "ERROR"})
        self.btn_pause_resume.setEnabled(state_str in {"RUNNING", "PAUSED"})
        self.btn_pause_resume.setText("Resume Session" if state_str == "PAUSED" else "Pause Session")
        self.btn_end_session.setEnabled(state_str in {"RUNNING", "PAUSED"})

    def update_duration(self, formatted_time: str) -> None:
        self.duration_card.set_value(formatted_time)

    def update_camera_status(self, status: str, label: str, resolution: str) -> None:
        color = "#22C55E" if status == "Connected" else ("#EF4444" if status == "Error" else "#94A3B8")
        self.camera_card.set_value(status, f"{label} ({resolution})", color)

    def update_mic_status(self, status: str) -> None:
        color = "#22C55E" if status == "Connected" else ("#F59E0B" if status == "Unavailable" else "#94A3B8")
        self.mic_card.set_value(status, "RMS energy only (no recording)", color)

    def update_analytics(self, snap: AnalyticsSnapshot) -> None:
        self.movement_card.set_value(
            snap.current_posture,
            f"Head: {snap.head_movement_count} | Body: {snap.body_movement_count} | Changes: {snap.posture_change_count}",
        )
        eye_color = "#EF4444" if "Prolonged" in snap.eye_status_label else (
            "#22C55E" if snap.eye_status_label == "Eyes Open" else "#F59E0B"
        )
        self.eye_card.set_value(
            snap.eye_status_label,
            f"Events: {snap.eye_event_count} | Closure: {snap.eye_closure_duration:.1f}s",
            eye_color,
        )

        noise_colors = {
            "LOW": "#22C55E",
            "MODERATE": "#F59E0B",
            "HIGH": "#EF4444",
            "UNAVAILABLE": "#94A3B8",
        }
        self.noise_card.set_value(
            snap.current_noise_level,
            f"Relative index: {snap.current_noise_index:.2f}/10",
            noise_colors.get(snap.current_noise_level, "#F8FAFC"),
        )

        # Redraw chart only when new points arrive or on reset to keep UI fast
        if len(snap.noise_series) != self._last_chart_len:
            self._last_chart_len = len(snap.noise_series)
            self.noise_chart.plot_line(snap.noise_series, ylabel="Relative Level", color="#38BDF8", y_max=10.5)

    def add_alert(self, item: AlertItem) -> None:
        prefix = {
            AlertSeverity.CRITICAL: "[CRITICAL]",
            AlertSeverity.WARNING: "[WARNING]",
            AlertSeverity.INFO: "[INFO]",
        }.get(item.severity, "[INFO]")
        list_item = QListWidgetItem(f"{item.timestamp} {prefix} {item.title}: {item.message}")
        if item.severity == AlertSeverity.CRITICAL:
            list_item.setForeground(Qt.GlobalColor.red)
        elif item.severity == AlertSeverity.WARNING:
            list_item.setForeground(Qt.GlobalColor.yellow)
        self.recent_alerts_list.insertItem(0, list_item)
        while self.recent_alerts_list.count() > 25:
            self.recent_alerts_list.takeItem(self.recent_alerts_list.count() - 1)
