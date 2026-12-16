"""Privacy & consent notice dialog displayed prior to session start."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from services.privacy_service import PrivacyService


class ConsentDialog(QDialog):
    """Requires explicit consent acknowledgment before monitoring begins."""

    def __init__(self, is_demo: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(PrivacyService.CONSENT_TITLE)
        self.setMinimumSize(560, 420)
        self.setModal(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(12)

        header = QLabel("Transparent Classroom Monitoring & Privacy Notice")
        header.setStyleSheet("font-size: 16px; font-weight: 700; color: #38BDF8;")
        layout.addWidget(header)

        notice_box = QTextEdit()
        notice_box.setReadOnly(True)
        notice_box.setPlainText(PrivacyService.CONSENT_TEXT)
        layout.addWidget(notice_box)

        self.demo_checkbox = QCheckBox("Mark this session as staged demonstration / sample footage")
        self.demo_checkbox.setChecked(is_demo)
        layout.addWidget(self.demo_checkbox)

        self.consent_checkbox = QCheckBox(
            "I confirm that participating volunteers/students have been informed and consent to local offline monitoring."
        )
        layout.addWidget(self.consent_checkbox)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)

        self.proceed_btn = QPushButton("Confirm & Start Session")
        self.proceed_btn.setObjectName("SuccessButton")
        self.proceed_btn.setEnabled(False)
        self.proceed_btn.clicked.connect(self.accept)

        self.consent_checkbox.toggled.connect(self.proceed_btn.setEnabled)

        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(self.proceed_btn)
        layout.addLayout(btn_row)

    @property
    def is_demo_selected(self) -> bool:
        return self.demo_checkbox.isChecked()
