"""7-step automatic calibration progress and results dialog."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
    QHeaderView,
)

from core.calibration import CalibrationResult
from ui.widgets.cards import StatusPill


class CalibrationDialog(QDialog):
    """Displays real-time 7-step hardware & detector calibration status."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Automatic System Calibration — AulaSense AI")
        self.setMinimumSize(680, 480)
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(12)

        title = QLabel("7-Step Hardware & AI Detector Calibration")
        title.setStyleSheet("font-size: 16px; font-weight: 700; color: #38BDF8;")
        layout.addWidget(title)

        self.progress_label = QLabel("Preparing calibration sequence...")
        self.progress_label.setStyleSheet("color: #CBD5E1;")
        layout.addWidget(self.progress_label)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 7)
        self.progress_bar.setValue(0)
        layout.addWidget(self.progress_bar)

        # Summary pills grid (Step 7 outputs)
        summary_grid = QGridLayout()
        summary_grid.setSpacing(8)
        self.pills = {
            "camera": StatusPill("Camera: Pending", "neutral"),
            "face": StatusPill("Face Visibility: Pending", "neutral"),
            "lighting": StatusPill("Lighting: Pending", "neutral"),
            "mic": StatusPill("Microphone: Pending", "neutral"),
            "movement": StatusPill("Movement Detector: Pending", "neutral"),
            "eye": StatusPill("Eye Detector: Pending", "neutral"),
        }
        keys = list(self.pills.keys())
        for idx, k in enumerate(keys):
            summary_grid.addWidget(self.pills[k], idx // 3, idx % 3)
        layout.addLayout(summary_grid)

        self.steps_table = QTableWidget(0, 4)
        self.steps_table.setHorizontalHeaderLabels(["Step", "Check", "Status", "Detail"])
        self.steps_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.steps_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.steps_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.steps_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        self.steps_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.steps_table)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        self.close_btn = QPushButton("Close")
        self.close_btn.setObjectName("PrimaryButton")
        self.close_btn.setEnabled(False)
        self.close_btn.clicked.connect(self.accept)
        btn_row.addWidget(self.close_btn)
        layout.addLayout(btn_row)

    def on_step_progress(self, step_num: int, message: str) -> None:
        self.progress_bar.setValue(step_num)
        self.progress_label.setText(f"Step {step_num}/7: {message}")

    def set_result(self, result: CalibrationResult) -> None:
        self.progress_bar.setValue(7)
        self.progress_label.setText(f"Calibration Complete — {result.overall_status}")
        self.close_btn.setEnabled(True)

        def tone_for(status: str) -> str:
            if status in {"Ready", "Good"}:
                return "success"
            if status in {"Warning", "Poor"}:
                return "warning"
            return "danger"

        self.pills["camera"].set_status(f"Camera: {result.camera_status}", tone_for(result.camera_status))
        self.pills["face"].set_status(f"Face: {result.face_visibility}", tone_for(result.face_visibility))
        self.pills["lighting"].set_status(f"Lighting: {result.lighting_status}", tone_for(result.lighting_status))
        self.pills["mic"].set_status(f"Mic: {result.microphone_status}", tone_for(result.microphone_status))
        self.pills["movement"].set_status(f"Movement: {result.movement_detector_status}", tone_for(result.movement_detector_status))
        self.pills["eye"].set_status(f"Eye: {result.eye_detector_status}", tone_for(result.eye_detector_status))

        self.steps_table.setRowCount(len(result.steps))
        for r, item in enumerate(result.steps):
            self.steps_table.setItem(r, 0, QTableWidgetItem(str(item.step_number)))
            self.steps_table.setItem(r, 1, QTableWidgetItem(item.name))
            self.steps_table.setItem(r, 2, QTableWidgetItem(item.status))
            self.steps_table.setItem(r, 3, QTableWidgetItem(item.detail))
