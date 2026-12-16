"""Reports page for manual PDF/Excel export and browsing generated reports."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QLabel,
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


class ReportsPage(QWidget):
    """Generates PDF and Excel reports strictly from saved SQLite session summaries."""

    def __init__(self, state_manager: AppStateManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.state_manager = state_manager
        self._sessions_cache: list[SessionRecord] = []

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 22)
        layout.setSpacing(14)

        layout.addWidget(
            make_page_header(
                "Smart Activity Reports",
                "Generate PDF and Excel session summaries strictly from verified local measurements.",
            )
        )

        # Selection & Export Controls
        ctrl_card = CardFrame()
        ctrl_layout = QHBoxLayout(ctrl_card)
        ctrl_layout.setContentsMargins(14, 12, 14, 12)
        ctrl_layout.setSpacing(10)

        self.session_combo = QComboBox()
        self.session_combo.currentIndexChanged.connect(self._update_preview)

        self.export_pdf_btn = QPushButton("Export PDF")
        self.export_pdf_btn.setObjectName("PrimaryButton")
        self.export_pdf_btn.clicked.connect(self._export_pdf)

        self.export_excel_btn = QPushButton("Export Excel (.xlsx)")
        self.export_excel_btn.setObjectName("SuccessButton")
        self.export_excel_btn.clicked.connect(self._export_excel)

        self.open_folder_btn = QPushButton("Open Reports Folder")
        self.open_folder_btn.clicked.connect(self._open_reports_folder)

        ctrl_layout.addWidget(QLabel("Saved Session:"))
        ctrl_layout.addWidget(self.session_combo, 1)
        ctrl_layout.addWidget(self.export_pdf_btn)
        ctrl_layout.addWidget(self.export_excel_btn)
        ctrl_layout.addWidget(self.open_folder_btn)
        layout.addWidget(ctrl_card)

        # Report Preview Card
        preview_card = CardFrame()
        pv_layout = QVBoxLayout(preview_card)
        pv_layout.setContentsMargins(14, 12, 14, 12)
        pv_lbl = QLabel("Selected Session Summary Preview")
        pv_lbl.setStyleSheet("font-weight: 700; color: #E2E8F0;")
        self.preview_box = QTextEdit()
        self.preview_box.setReadOnly(True)
        self.preview_box.setMaximumHeight(200)
        pv_layout.addWidget(pv_lbl)
        pv_layout.addWidget(self.preview_box)
        layout.addWidget(preview_card)

        # Generated files list
        files_lbl = QLabel("Generated Report Files")
        files_lbl.setStyleSheet("font-weight: 700; color: #E2E8F0;")
        layout.addWidget(files_lbl)

        self.files_table = QTableWidget(0, 3)
        self.files_table.setHorizontalHeaderLabels(["File Name", "Format", "Location"])
        self.files_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.files_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.files_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.files_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.files_table, 1)

        self.refresh_all()

    def refresh_all(self) -> None:
        self._load_sessions()
        self._load_report_files()

    def _load_sessions(self) -> None:
        self.session_combo.blockSignals(True)
        self.session_combo.clear()
        try:
            self._sessions_cache = self.state_manager.db.list_sessions(limit=100)
        except Exception as exc:
            self.state_manager.error_handler.handle(exc, context="Reports Session List")
            self._sessions_cache = []

        if not self._sessions_cache:
            self.session_combo.addItem("No completed sessions saved yet", None)
            self.export_pdf_btn.setEnabled(False)
            self.export_excel_btn.setEnabled(False)
        else:
            for rec in self._sessions_cache:
                tag = " [DEMO]" if rec.is_demo else ""
                label = f"{rec.session_uid} | {rec.session_date} {rec.start_time} | {format_duration(rec.duration_seconds)}{tag}"
                self.session_combo.addItem(label, rec)
            self.export_pdf_btn.setEnabled(True)
            self.export_excel_btn.setEnabled(True)

        self.session_combo.blockSignals(False)
        self._update_preview()

    def _update_preview(self) -> None:
        rec: SessionRecord | None = self.session_combo.currentData()
        if rec is None:
            self.preview_box.setPlainText(
                "No session data available. Complete a monitoring session to generate real PDF or Excel reports."
            )
            return

        data = self.state_manager.report_service.build_report_data(rec)
        text = (
            f"Session ID: {data.session_id}  |  Origin: {data.data_origin_label}\n"
            f"Date: {data.session_date}  |  Start: {data.start_time}  |  End: {data.end_time}  |  Duration: {data.duration_formatted}\n"
            f"Source: {data.source_mode}  |  Calibration: {data.calibration_status}\n\n"
            f"Movement Summary: {data.movement_summary}\n"
            f"Eye Activity: {data.eye_event_count} prolonged closure event(s), {data.eye_closure_duration:.1f}s total duration\n"
            f"Noise Intensity: LOW {data.low_noise_duration:.1f}s ({data.noise_percentages['LOW']}%), "
            f"MODERATE {data.moderate_noise_duration:.1f}s ({data.noise_percentages['MODERATE']}%), "
            f"HIGH {data.high_noise_duration:.1f}s ({data.noise_percentages['HIGH']}%)\n\n"
            f"Limitations: {data.data_limitations}"
        )
        self.preview_box.setPlainText(text)

    def _load_report_files(self) -> None:
        out_dir = self.state_manager.config.resolve_reports_dir()
        files = self.state_manager.report_service.list_generated_reports(out_dir)
        self.files_table.setRowCount(len(files))
        for r, path in enumerate(files):
            self.files_table.setItem(r, 0, QTableWidgetItem(path.name))
            self.files_table.setItem(r, 1, QTableWidgetItem(path.suffix.lstrip(".").upper()))
            self.files_table.setItem(r, 2, QTableWidgetItem(str(path)))

    def _export_pdf(self) -> None:
        rec: SessionRecord | None = self.session_combo.currentData()
        if rec is None:
            return
        out_dir = self.state_manager.config.resolve_reports_dir()
        default_file = out_dir / f"{rec.session_uid}_report.pdf"
        chosen, _ = QFileDialog.getSaveFileName(self, "Save PDF Report", str(default_file), "PDF Files (*.pdf)")
        if not chosen:
            return
        try:
            saved = self.state_manager.export_service.export_pdf(rec, custom_path=Path(chosen))
            self._load_report_files()
            QMessageBox.information(self, "PDF Exported", f"PDF report saved successfully:\n{saved}")
        except Exception as exc:
            self.state_manager.error_handler.handle(exc, context="PDF Export")
            QMessageBox.critical(self, "PDF Export Failed", str(exc))

    def _export_excel(self) -> None:
        rec: SessionRecord | None = self.session_combo.currentData()
        if rec is None:
            return
        out_dir = self.state_manager.config.resolve_reports_dir()
        default_file = out_dir / f"{rec.session_uid}_report.xlsx"
        chosen, _ = QFileDialog.getSaveFileName(self, "Save Excel Report", str(default_file), "Excel Files (*.xlsx)")
        if not chosen:
            return
        try:
            saved = self.state_manager.export_service.export_excel(rec, custom_path=Path(chosen))
            self._load_report_files()
            QMessageBox.information(self, "Excel Exported", f"Excel workbook saved successfully:\n{saved}")
        except Exception as exc:
            self.state_manager.error_handler.handle(exc, context="Excel Export")
            QMessageBox.critical(self, "Excel Export Failed", str(exc))

    def _open_reports_folder(self) -> None:
        out_dir = self.state_manager.config.resolve_reports_dir()
        out_dir.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(out_dir)))
