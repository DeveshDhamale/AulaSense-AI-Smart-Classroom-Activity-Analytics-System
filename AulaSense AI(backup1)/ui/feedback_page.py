"""Local user feedback submission page for AulaSense AI."""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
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

from config import APP_NAME, APP_VERSION, FEEDBACK_DIR
from ui.widgets.cards import CardFrame, StatusPill, make_page_header
from utils.logger import get_logger

logger = get_logger("feedback_page")


class FeedbackPage(QWidget):
    """Simple offline feedback form saving user notes locally in the project data folder."""

    FEEDBACK_CATEGORIES = [
        "General Feedback",
        "User Interface",
        "Video Upload & Playback",
        "Monitoring & Analytics",
        "Stability / Bug Report",
        "Suggestion",
    ]

    def __init__(self, feedback_dir: Optional[Path] = None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.feedback_dir = Path(feedback_dir) if feedback_dir is not None else FEEDBACK_DIR
        self.feedback_file = self.feedback_dir / "feedback_submissions.json"

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 20, 24, 22)
        layout.setSpacing(14)

        layout.addWidget(
            make_page_header(
                "User Feedback",
                f"Share observations, UI suggestions, or issue reports for {APP_NAME}. All feedback is saved locally offline.",
            )
        )

        # Confirmation banner (hidden until successful submission)
        self.confirm_banner = QFrame()
        self.confirm_banner.setObjectName("SuccessBanner")
        self.confirm_banner.setVisible(False)
        cb_layout = QHBoxLayout(self.confirm_banner)
        cb_layout.setContentsMargins(14, 10, 14, 10)
        self.confirm_label = QLabel("")
        self.confirm_label.setStyleSheet("color: #A7F3D0; font-weight: 600;")
        self.confirm_label.setWordWrap(True)
        dismiss_btn = QPushButton("Dismiss")
        dismiss_btn.clicked.connect(lambda: self.confirm_banner.setVisible(False))
        cb_layout.addWidget(self.confirm_label, 1)
        cb_layout.addWidget(dismiss_btn)
        layout.addWidget(self.confirm_banner)

        # Feedback submission card
        form_card = CardFrame()
        fc_layout = QVBoxLayout(form_card)
        fc_layout.setContentsMargins(18, 16, 18, 16)
        fc_layout.setSpacing(12)

        top_row = QHBoxLayout()
        top_row.setSpacing(10)
        cat_lbl = QLabel("Category:")
        cat_lbl.setStyleSheet("font-weight: 600; color: #CBD5E1;")
        self.category_combo = QComboBox()
        self.category_combo.addItems(self.FEEDBACK_CATEGORIES)
        self.category_combo.setMinimumWidth(220)

        self.storage_pill = StatusPill(f"Local Storage: data/feedback", "info")
        top_row.addWidget(cat_lbl)
        top_row.addWidget(self.category_combo)
        top_row.addStretch()
        top_row.addWidget(self.storage_pill)
        fc_layout.addLayout(top_row)

        msg_lbl = QLabel("Your Feedback:")
        msg_lbl.setStyleSheet("font-weight: 600; color: #CBD5E1;")
        fc_layout.addWidget(msg_lbl)

        self.feedback_input = QTextEdit()
        self.feedback_input.setPlaceholderText(
            "Write your feedback about AulaSense AI (usability, classroom workflow, video playback, or suggestions)..."
        )
        self.feedback_input.setMinimumHeight(135)
        fc_layout.addWidget(self.feedback_input)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        self.char_hint_lbl = QLabel("Saved locally as JSON inside the project data folder. No internet connection used.")
        self.char_hint_lbl.setStyleSheet("color: #64748B; font-size: 12px;")

        self.clear_btn = QPushButton("Clear")
        self.clear_btn.clicked.connect(self._clear_form)

        self.submit_btn = QPushButton("Submit Feedback")
        self.submit_btn.setObjectName("PrimaryButton")
        self.submit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.submit_btn.clicked.connect(self.submit_feedback)

        btn_row.addWidget(self.char_hint_lbl, 1)
        btn_row.addWidget(self.clear_btn)
        btn_row.addWidget(self.submit_btn)
        fc_layout.addLayout(btn_row)

        layout.addWidget(form_card)

        # Saved Feedback History Card
        history_card = CardFrame()
        hc_layout = QVBoxLayout(history_card)
        hc_layout.setContentsMargins(18, 14, 18, 16)
        hc_layout.setSpacing(10)

        hist_hdr = QHBoxLayout()
        hist_title = QLabel("Locally Saved Feedback Log")
        hist_title.setStyleSheet("font-size: 14px; font-weight: 700; color: #E2E8F0;")
        self.count_pill = StatusPill("0 entries", "neutral")
        hist_hdr.addWidget(hist_title)
        hist_hdr.addStretch()
        hist_hdr.addWidget(self.count_pill)
        hc_layout.addLayout(hist_hdr)

        self.history_table = QTableWidget(0, 3)
        self.history_table.setHorizontalHeaderLabels(["Timestamp", "Category", "Feedback"])
        self.history_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.history_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.history_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.history_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.history_table.setAlternatingRowColors(True)
        self.history_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        hc_layout.addWidget(self.history_table, 1)

        layout.addWidget(history_card, 1)
        self.refresh_history()

    def _clear_form(self) -> None:
        self.feedback_input.clear()
        self.category_combo.setCurrentIndex(0)

    def _load_entries(self) -> List[Dict[str, Any]]:
        if not self.feedback_file.exists():
            return []
        try:
            raw = json.loads(self.feedback_file.read_text(encoding="utf-8"))
            if isinstance(raw, list):
                return [item for item in raw if isinstance(item, dict)]
        except Exception as exc:
            logger.warning("Failed reading feedback log %s: %s", self.feedback_file, exc)
        return []

    def _save_entries(self, entries: List[Dict[str, Any]]) -> None:
        self.feedback_dir.mkdir(parents=True, exist_ok=True)
        tmp_path = self.feedback_file.with_suffix(".tmp")
        tmp_path.write_text(json.dumps(entries, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp_path.replace(self.feedback_file)

    def submit_feedback(self) -> bool:
        """Validate and persist user feedback locally in JSON format."""
        message = self.feedback_input.toPlainText().strip()
        if not message:
            QMessageBox.warning(
                self,
                "Feedback Empty",
                "Please enter your feedback message before submitting.",
            )
            self.feedback_input.setFocus()
            return False

        entry: Dict[str, Any] = {
            "id": f"FB-{uuid.uuid4().hex[:8].upper()}",
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "category": self.category_combo.currentText(),
            "message": message,
            "app_version": APP_VERSION,
        }

        try:
            entries = self._load_entries()
            entries.insert(0, entry)
            self._save_entries(entries)
        except Exception as exc:
            logger.error("Could not save feedback locally: %s", exc)
            QMessageBox.critical(
                self,
                "Save Failed",
                f"Could not save feedback to {self.feedback_file}:\n{exc}",
            )
            return False

        self.feedback_input.clear()
        self.confirm_label.setText(
            f"Thank you! Feedback ({entry['id']}) saved locally to {self.feedback_file}."
        )
        self.confirm_banner.setVisible(True)
        self.refresh_history()
        logger.info("Saved user feedback %s (%s)", entry["id"], entry["category"])
        return True

    def refresh_history(self) -> None:
        entries = self._load_entries()
        self.count_pill.set_status(
            f"{len(entries)} {'entry' if len(entries) == 1 else 'entries'}",
            "info" if entries else "neutral",
        )
        self.history_table.setRowCount(len(entries))
        for r, item in enumerate(entries):
            self.history_table.setItem(r, 0, QTableWidgetItem(str(item.get("timestamp", ""))))
            self.history_table.setItem(r, 1, QTableWidgetItem(str(item.get("category", ""))))
            self.history_table.setItem(r, 2, QTableWidgetItem(str(item.get("message", ""))))
