"""Session History page for searching, inspecting, exporting, and deleting SQLite summaries."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app.state_manager import AppStateManager
from config import REPORTS_DIR
from database.models import SessionRecord
from ui.widgets.cards import CardFrame, make_page_header
from utils.helpers import format_duration
from utils.validators import validate_date_string


class HistoryPage(QWidget):
    """Displays and manages locally stored aggregate session summaries."""

    def __init__(self, state_manager: AppStateManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.state_manager = state_manager
        self._records: list[SessionRecord] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 22)
        layout.setSpacing(12)

        layout.addWidget(
            make_page_header(
                "Session History",
                "Local SQLite session summaries (aggregate statistics only — no raw audio, video, or identities).",
            )
        )

        # Filter bar
        filter_card = CardFrame()
        fb_layout = QHBoxLayout(filter_card)
        fb_layout.setContentsMargins(12, 10, 12, 10)
        fb_layout.setSpacing(8)

        self.date_input = QLineEdit()
        self.date_input.setPlaceholderText("YYYY-MM-DD")
        self.date_input.setMaximumWidth(130)

        self.source_filter = QComboBox()
        self.source_filter.addItems(["All", "Live Webcam", "Mobile Stream", "Recorded Video"])

        self.cal_filter = QComboBox()
        self.cal_filter.addItems(["All", "Ready", "Warning", "Failed"])

        self.search_btn = QPushButton("Search / Filter")
        self.search_btn.setObjectName("PrimaryButton")
        self.search_btn.clicked.connect(self.refresh_history)

        self.reset_btn = QPushButton("Clear Filters")
        self.reset_btn.clicked.connect(self._clear_filters)

        fb_layout.addWidget(QLabel("Date:"))
        fb_layout.addWidget(self.date_input)
        fb_layout.addWidget(QLabel("Source:"))
        fb_layout.addWidget(self.source_filter)
        fb_layout.addWidget(QLabel("Calibration:"))
        fb_layout.addWidget(self.cal_filter)
        fb_layout.addWidget(self.search_btn)
        fb_layout.addWidget(self.reset_btn)
        fb_layout.addStretch()
        layout.addWidget(filter_card)

        # Sessions table
        self.table = QTableWidget(0, 8)
        self.table.setHorizontalHeaderLabels(
            ["Session ID", "Date", "Start", "End", "Duration", "Eye Events", "Source", "Calibration"]
        )
        for col in range(7):
            self.table.horizontalHeader().setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(7, QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.itemSelectionChanged.connect(self._on_selection_changed)
        layout.addWidget(self.table, 2)

        # Detail viewer + actions
        detail_card = CardFrame()
        dt_layout = QVBoxLayout(detail_card)
        dt_layout.setContentsMargins(14, 12, 14, 12)
        dt_layout.setSpacing(8)

        hdr_row = QHBoxLayout()
        hdr_lbl = QLabel("Selected Session Aggregate Details")
        hdr_lbl.setStyleSheet("font-weight: 700; color: #E2E8F0;")

        self.export_pdf_btn = QPushButton("Export PDF")
        self.export_pdf_btn.setEnabled(False)
        self.export_pdf_btn.clicked.connect(self._export_selected_pdf)

        self.export_xlsx_btn = QPushButton("Export Excel")
        self.export_xlsx_btn.setEnabled(False)
        self.export_xlsx_btn.clicked.connect(self._export_selected_excel)

        self.delete_btn = QPushButton("Delete Selected Session")
        self.delete_btn.setObjectName("DangerButton")
        self.delete_btn.setEnabled(False)
        self.delete_btn.clicked.connect(self._delete_selected)

        hdr_row.addWidget(hdr_lbl)
        hdr_row.addStretch()
        hdr_row.addWidget(self.export_pdf_btn)
        hdr_row.addWidget(self.export_xlsx_btn)
        hdr_row.addWidget(self.delete_btn)
        dt_layout.addLayout(hdr_row)

        self.detail_box = QTextEdit()
        self.detail_box.setReadOnly(True)
        self.detail_box.setMaximumHeight(135)
        dt_layout.addWidget(self.detail_box)
        layout.addWidget(detail_card, 1)

        self.refresh_history()

    def _clear_filters(self) -> None:
        self.date_input.clear()
        self.source_filter.setCurrentIndex(0)
        self.cal_filter.setCurrentIndex(0)
        self.refresh_history()

    def refresh_history(self) -> None:
        date_str = self.date_input.text().strip()
        ok, msg = validate_date_string(date_str)
        if not ok:
            QMessageBox.warning(self, "Invalid Date Filter", msg)
            return

        try:
            self._records = self.state_manager.db.list_sessions(
                date_filter=date_str,
                calibration_filter=self.cal_filter.currentText(),
                source_filter=self.source_filter.currentText(),
            )
        except Exception as exc:
            self.state_manager.error_handler.handle(exc, context="Session History Query")
            self._records = []

        self.table.setRowCount(len(self._records))
        for r, rec in enumerate(self._records):
            uid_text = f"{rec.session_uid} [DEMO]" if rec.is_demo else rec.session_uid
            item_uid = QTableWidgetItem(uid_text)
            item_uid.setData(Qt.ItemDataRole.UserRole, rec)
            self.table.setItem(r, 0, item_uid)
            self.table.setItem(r, 1, QTableWidgetItem(rec.session_date))
            self.table.setItem(r, 2, QTableWidgetItem(rec.start_time))
            self.table.setItem(r, 3, QTableWidgetItem(rec.end_time))
            self.table.setItem(r, 4, QTableWidgetItem(format_duration(rec.duration_seconds)))
            self.table.setItem(r, 5, QTableWidgetItem(str(rec.eye_event_count)))
            self.table.setItem(r, 6, QTableWidgetItem(rec.source_mode))
            self.table.setItem(r, 7, QTableWidgetItem(rec.calibration_status))

        self._on_selection_changed()

    def _selected_record(self) -> SessionRecord | None:
        rows = self.table.selectionModel().selectedRows()
        if not rows:
            return None
        row_idx = rows[0].row()
        item = self.table.item(row_idx, 0)
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def _on_selection_changed(self) -> None:
        rec = self._selected_record()
        has_sel = rec is not None
        self.delete_btn.setEnabled(has_sel)
        self.export_pdf_btn.setEnabled(has_sel)
        self.export_xlsx_btn.setEnabled(has_sel)
        if not rec:
            self.detail_box.setPlainText("Select a session row above to view its aggregate summary.")
            return

        noise_pct = rec.noise_percentages()
        self.detail_box.setPlainText(
            f"Session: {rec.session_uid} ({'Demonstration' if rec.is_demo else 'Classroom Measurement'}) | "
            f"Date: {rec.session_date} ({rec.start_time} - {rec.end_time})\n"
            f"Movement Summary: {rec.movement_summary}\n"
            f"Sitting Obs: {rec.sitting_observation} | Standing Obs: {rec.standing_observation} | "
            f"Head Mov: {rec.head_movement_count} | Body Mov: {rec.body_movement_count} | Posture Changes: {rec.posture_change_count}\n"
            f"Eye Activity: {rec.eye_event_count} threshold events | Total prolonged closure: {rec.eye_closure_duration:.1f}s\n"
            f"Noise Stats: LOW {rec.low_noise_duration:.1f}s ({noise_pct['LOW']}%), "
            f"MODERATE {rec.moderate_noise_duration:.1f}s ({noise_pct['MODERATE']}%), "
            f"HIGH {rec.high_noise_duration:.1f}s ({noise_pct['HIGH']}%)"
        )

    def _delete_selected(self) -> None:
        rec = self._selected_record()
        if rec is None or rec.id is None:
            return
        reply = QMessageBox.question(
            self,
            "Confirm Session Deletion",
            f"Permanently delete session summary {rec.session_uid} ({rec.session_date}) from the local database?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        try:
            self.state_manager.db.delete_session(rec.id)
            self.refresh_history()
            self.state_manager.history_changed.emit()
        except Exception as exc:
            self.state_manager.error_handler.handle(exc, context="Delete Session")
            QMessageBox.critical(self, "Delete Failed", str(exc))

    def _export_selected_pdf(self) -> None:
        rec = self._selected_record()
        if rec is None:
            return
        try:
            out = self.state_manager.export_service.export_pdf(
                rec, output_dir=self.state_manager.config.resolve_reports_dir()
            )
            self.state_manager.reports_changed.emit()
            QMessageBox.information(self, "PDF Exported", f"Saved PDF report to:\n{out}")
        except Exception as exc:
            self.state_manager.error_handler.handle(exc, context="History PDF Export")
            QMessageBox.critical(self, "Export Failed", str(exc))

    def _export_selected_excel(self) -> None:
        rec = self._selected_record()
        if rec is None:
            return
        try:
            out = self.state_manager.export_service.export_excel(
                rec, output_dir=self.state_manager.config.resolve_reports_dir()
            )
            self.state_manager.reports_changed.emit()
            QMessageBox.information(self, "Excel Exported", f"Saved Excel report to:\n{out}")
        except Exception as exc:
            self.state_manager.error_handler.handle(exc, context="History Excel Export")
            QMessageBox.critical(self, "Export Failed", str(exc))
