"""System Status page displaying dependency versions, offline models, and privacy guarantees."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from app.state_manager import AppStateManager
from config import DB_PATH, MODELS_DIR
from ui.widgets.cards import CardFrame, StatusPill, make_page_header
from utils.helpers import check_runtime_environment


class SystemStatusPage(QWidget):
    """Diagnostics page for Python runtime, dependencies, local models, and offline privacy."""

    def __init__(self, state_manager: AppStateManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.state_manager = state_manager

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 22)
        layout.setSpacing(14)

        layout.addWidget(
            make_page_header(
                "System Status & Diagnostics",
                "Verify local Python environment, offline AI model files, SQLite storage, and privacy guarantees.",
            )
        )

        # Privacy & Offline Status Banner
        priv_card = CardFrame()
        pv_layout = QHBoxLayout(priv_card)
        pv_layout.setContentsMargins(14, 12, 14, 12)
        pv_layout.setSpacing(10)

        self.offline_pill = StatusPill("100% Offline Processing", "success")
        self.no_raw_pill = StatusPill("No Raw Video/Audio Saved", "success")
        self.no_id_pill = StatusPill("No Student Identification", "success")
        self.refresh_btn = QPushButton("Refresh Diagnostics")
        self.refresh_btn.setObjectName("PrimaryButton")
        self.refresh_btn.clicked.connect(self.refresh_status)

        pv_layout.addWidget(self.offline_pill)
        pv_layout.addWidget(self.no_raw_pill)
        pv_layout.addWidget(self.no_id_pill)
        pv_layout.addStretch()
        pv_layout.addWidget(self.refresh_btn)
        layout.addWidget(priv_card)

        # Runtime & Model Status Table
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Component", "Status / Version", "Notes"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        layout.addWidget(self.table, 1)

        self.cal_summary_lbl = QLabel("Last Calibration: Not run in this session.")
        self.cal_summary_lbl.setStyleSheet("color: #94A3B8; font-weight: 600;")
        layout.addWidget(self.cal_summary_lbl)

        self.refresh_status()

    def refresh_status(self) -> None:
        env_info = check_runtime_environment()
        rows: list[tuple[str, str, str]] = []

        for key, val in env_info.items():
            note = "Verified local runtime" if "MISSING" not in val else "Dependency error"
            rows.append((key, val, note))

        face_model = MODELS_DIR / "face_landmarker.task"
        pose_model = MODELS_DIR / "pose_landmarker_lite.task"
        for lbl, mpath in (("Face Landmarker Model", face_model), ("Pose Landmarker Model", pose_model)):
            if mpath.exists():
                size_mb = mpath.stat().st_size / (1024 * 1024)
                rows.append((lbl, f"Present ({size_mb:.2f} MB)", str(mpath.name)))
            else:
                rows.append((lbl, "MISSING", f"Expected at {mpath}"))

        db_exists = DB_PATH.exists()
        session_cnt = self.state_manager.db.count_sessions() if db_exists else 0
        rows.append(("SQLite Database", f"Ready ({session_cnt} sessions)", f"Schema v{self.state_manager.db.get_schema_version()}"))

        self.table.setRowCount(len(rows))
        for r, (comp, st, note) in enumerate(rows):
            self.table.setItem(r, 0, QTableWidgetItem(comp))
            self.table.setItem(r, 1, QTableWidgetItem(st))
            self.table.setItem(r, 2, QTableWidgetItem(note))

        last_cal = self.state_manager.last_calibration
        if last_cal is not None:
            self.cal_summary_lbl.setText(f"Last Calibration: {last_cal.compact_summary}")
