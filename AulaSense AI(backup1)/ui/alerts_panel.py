"""Alert Center page displaying categorized system, hardware, noise, and eye-closure events."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox,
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
from services.alert_service import AlertItem
from ui.widgets.cards import CardFrame, make_page_header


class AlertCenterPage(QWidget):
    """Filterable system & activity alert feed."""

    def __init__(self, state_manager: AppStateManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.state_manager = state_manager

        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 18, 22, 22)
        layout.setSpacing(12)

        layout.addWidget(
            make_page_header(
                "Alert Center",
                "Prolonged eye-closure notifications (visual + sound), high-noise indicators (visual only), and hardware warnings.",
            )
        )

        toolbar = CardFrame()
        tb_layout = QHBoxLayout(toolbar)
        tb_layout.setContentsMargins(12, 10, 12, 10)

        self.category_filter = QComboBox()
        self.category_filter.addItems(["All", "Eye Activity", "Noise Level", "Camera", "Microphone", "Calibration", "System"])
        self.category_filter.currentTextChanged.connect(self.refresh_table)

        self.clear_btn = QPushButton("Clear Alert Feed")
        self.clear_btn.clicked.connect(self._clear_alerts)

        tb_layout.addWidget(QLabel("Filter Category:"))
        tb_layout.addWidget(self.category_filter)
        tb_layout.addStretch()
        tb_layout.addWidget(self.clear_btn)
        layout.addWidget(toolbar)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Time", "Category", "Severity", "Event", "Details"])
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        layout.addWidget(self.table, 1)

        policy_note = QLabel(
            "Alert Policy: Prolonged eye closure triggers a dashboard alert + local sound. "
            "High noise triggers a dashboard indicator only. Normal movement never triggers alerts."
        )
        policy_note.setStyleSheet("color: #64748B; font-size: 12px;")
        policy_note.setWordWrap(True)
        layout.addWidget(policy_note)

    def on_alert_added(self, _item: AlertItem) -> None:
        self.refresh_table()

    def refresh_table(self) -> None:
        selected = self.category_filter.currentText()
        alerts = self.state_manager.alert_service.get_alerts()
        if selected != "All":
            alerts = [a for a in alerts if a.category.value == selected]

        self.table.setRowCount(len(alerts))
        for r, item in enumerate(alerts):
            self.table.setItem(r, 0, QTableWidgetItem(item.timestamp))
            self.table.setItem(r, 1, QTableWidgetItem(item.category.value))
            sev_item = QTableWidgetItem(item.severity.value)
            if item.severity.value == "CRITICAL":
                sev_item.setForeground(Qt.GlobalColor.red)
            elif item.severity.value == "WARNING":
                sev_item.setForeground(Qt.GlobalColor.yellow)
            self.table.setItem(r, 2, sev_item)
            self.table.setItem(r, 3, QTableWidgetItem(item.title))
            self.table.setItem(r, 4, QTableWidgetItem(item.message))

    def _clear_alerts(self) -> None:
        self.state_manager.alert_service.clear_alerts()
        self.refresh_table()
