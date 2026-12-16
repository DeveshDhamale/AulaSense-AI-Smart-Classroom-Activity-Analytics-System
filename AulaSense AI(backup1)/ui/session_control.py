"""Session Control page exposing the session state machine and 7-step calibration."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.state_manager import AppStateManager
from core.calibration import CalibrationResult
from ui.widgets.cards import CardFrame, MetricCard, StatusPill, make_page_header


class SessionControlPage(QWidget):
    """Controls calibration, consent-gated session start, pause, resume, and end."""

    calibrate_requested = Signal()
    start_requested = Signal()
    pause_requested = Signal()
    resume_requested = Signal()
    end_requested = Signal()

    def __init__(self, state_manager: AppStateManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.state_manager = state_manager

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 22)
        layout.setSpacing(14)

        layout.addWidget(
            make_page_header(
                "Session Control & Automatic Calibration",
                "Manage session state transitions (IDLE -> CALIBRATING -> READY -> RUNNING -> PAUSED -> COMPLETED).",
            )
        )

        # Top KPI strip
        kpi_row = QGridLayout()
        kpi_row.setSpacing(12)
        self.state_card = MetricCard("Session State", "IDLE", "Calibration required before start")
        self.timer_card = MetricCard("Active Duration", "00:00:00", "Paused intervals excluded")
        self.source_card = MetricCard("Selected Input", self.state_manager.selected_source.label, "Local offline processing")
        kpi_row.addWidget(self.state_card, 0, 0)
        kpi_row.addWidget(self.timer_card, 0, 1)
        kpi_row.addWidget(self.source_card, 0, 2)
        layout.addLayout(kpi_row)

        # Session buttons card
        ctrl_card = CardFrame()
        ctrl_layout = QHBoxLayout(ctrl_card)
        ctrl_layout.setContentsMargins(16, 14, 16, 14)
        ctrl_layout.setSpacing(10)

        self.btn_calibrate = QPushButton("1. Run Automatic Calibration")
        self.btn_calibrate.setObjectName("PrimaryButton")
        self.btn_calibrate.clicked.connect(self.calibrate_requested.emit)

        self.btn_start = QPushButton("2. Start Session")
        self.btn_start.setObjectName("SuccessButton")
        self.btn_start.setEnabled(False)
        self.btn_start.clicked.connect(self.start_requested.emit)

        self.btn_pause = QPushButton("Pause Session")
        self.btn_pause.setObjectName("WarningButton")
        self.btn_pause.setEnabled(False)
        self.btn_pause.clicked.connect(self.pause_requested.emit)

        self.btn_resume = QPushButton("Resume Session")
        self.btn_resume.setObjectName("SuccessButton")
        self.btn_resume.setEnabled(False)
        self.btn_resume.clicked.connect(self.resume_requested.emit)

        self.btn_end = QPushButton("End & Save Session")
        self.btn_end.setObjectName("DangerButton")
        self.btn_end.setEnabled(False)
        self.btn_end.clicked.connect(self.end_requested.emit)

        for b in (self.btn_calibrate, self.btn_start, self.btn_pause, self.btn_resume, self.btn_end):
            ctrl_layout.addWidget(b)
        layout.addWidget(ctrl_card)

        # Calibration Status Card
        cal_card = CardFrame()
        cal_layout = QVBoxLayout(cal_card)
        cal_layout.setContentsMargins(16, 14, 16, 14)
        cal_layout.setSpacing(10)

        cal_hdr = QLabel("Automatic Calibration Report (7 Steps)")
        cal_hdr.setStyleSheet("font-size: 14px; font-weight: 700; color: #E2E8F0;")
        cal_layout.addWidget(cal_hdr)

        self.cal_progress_label = QLabel("Calibration has not been run yet.")
        self.cal_progress_label.setStyleSheet("color: #94A3B8;")
        cal_layout.addWidget(self.cal_progress_label)

        self.cal_progress_bar = QProgressBar()
        self.cal_progress_bar.setRange(0, 7)
        self.cal_progress_bar.setValue(0)
        cal_layout.addWidget(self.cal_progress_bar)

        pills_row = QHBoxLayout()
        self.pills = {
            "camera": StatusPill("Camera: --", "neutral"),
            "face": StatusPill("Face: --", "neutral"),
            "lighting": StatusPill("Lighting: --", "neutral"),
            "mic": StatusPill("Mic: --", "neutral"),
            "movement": StatusPill("Movement: --", "neutral"),
            "eye": StatusPill("Eye: --", "neutral"),
        }
        for pill in self.pills.values():
            pills_row.addWidget(pill)
        cal_layout.addLayout(pills_row)

        self.cal_table = QTableWidget(0, 4)
        self.cal_table.setHorizontalHeaderLabels(["Step", "Component", "Status", "Measurement / Diagnostic"])
        self.cal_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.cal_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.cal_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.cal_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.cal_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        cal_layout.addWidget(self.cal_table, 1)

        layout.addWidget(cal_card, 1)

    def update_session_state(self, state_str: str) -> None:
        self.state_card.set_value(state_str, f"Source: {self.state_manager.selected_source.label}")
        self.source_card.set_value(self.state_manager.selected_source.source_type.upper(), self.state_manager.selected_source.label)

        self.btn_calibrate.setEnabled(state_str in {"IDLE", "READY", "COMPLETED", "ERROR"})
        self.btn_start.setEnabled(state_str == "READY")
        self.btn_pause.setEnabled(state_str == "RUNNING")
        self.btn_resume.setEnabled(state_str == "PAUSED")
        self.btn_end.setEnabled(state_str in {"RUNNING", "PAUSED"})

    def update_duration(self, formatted: str) -> None:
        self.timer_card.set_value(formatted)

    def on_calibration_progress(self, step: int, text: str) -> None:
        self.cal_progress_bar.setValue(step)
        self.cal_progress_label.setText(f"Step {step}/7: {text}")

    def on_calibration_finished(self, result: CalibrationResult) -> None:
        self.cal_progress_bar.setValue(7)
        self.cal_progress_label.setText(f"Result: {result.overall_status}")

        def tone(val: str) -> str:
            if val in {"Ready", "Good"}:
                return "success"
            if val in {"Warning", "Poor"}:
                return "warning"
            return "danger"

        self.pills["camera"].set_status(f"Camera: {result.camera_status}", tone(result.camera_status))
        self.pills["face"].set_status(f"Face: {result.face_visibility}", tone(result.face_visibility))
        self.pills["lighting"].set_status(f"Lighting: {result.lighting_status}", tone(result.lighting_status))
        self.pills["mic"].set_status(f"Mic: {result.microphone_status}", tone(result.microphone_status))
        self.pills["movement"].set_status(f"Movement: {result.movement_detector_status}", tone(result.movement_detector_status))
        self.pills["eye"].set_status(f"Eye: {result.eye_detector_status}", tone(result.eye_detector_status))

        self.cal_table.setRowCount(len(result.steps))
        for r, item in enumerate(result.steps):
            self.cal_table.setItem(r, 0, QTableWidgetItem(str(item.step_number)))
            self.cal_table.setItem(r, 1, QTableWidgetItem(item.name))
            self.cal_table.setItem(r, 2, QTableWidgetItem(item.status))
            self.cal_table.setItem(r, 3, QTableWidgetItem(item.detail))
