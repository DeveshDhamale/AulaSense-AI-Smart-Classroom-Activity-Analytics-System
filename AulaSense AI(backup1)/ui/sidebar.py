"""Fixed-width left navigation sidebar for AulaSense AI."""

from __future__ import annotations

from typing import Dict, List, Tuple

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from config import LOGO_PATH

NAV_ITEMS: List[Tuple[str, str]] = [
    ("dashboard", "  Main Dashboard"),
    ("camera_control", "  Camera Control"),
    ("monitoring", "  Live Monitoring"),
    ("analytics", "  Activity Analytics"),
    ("alerts", "  Alert Center"),
    ("session_control", "  Session Control"),
    ("reports", "  Reports"),
    ("history", "  Session History"),
    ("system_status", "  System Status"),
    ("feedback", "  Feedback"),
    ("settings", "  Settings"),
]


class Sidebar(QFrame):
    """Left navigation rail with official AulaSense AI branding and 11 sections."""

    page_selected = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("SidebarFrame")
        self.setFixedWidth(244)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 16, 14, 14)
        layout.setSpacing(8)

        # Brand Header Card featuring the official AulaSense AI logo
        brand_card = QFrame()
        brand_card.setStyleSheet(
            "QFrame {"
            "  background-color: #020D2A;"
            "  border: 1px solid #163668;"
            "  border-radius: 12px;"
            "}"
        )
        bc_layout = QVBoxLayout(brand_card)
        bc_layout.setContentsMargins(10, 10, 10, 10)
        bc_layout.setSpacing(4)
        bc_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        logo_lbl = QLabel()
        logo_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo_lbl.setStyleSheet("border: none; background: transparent;")
        if LOGO_PATH.exists():
            pix = QPixmap(str(LOGO_PATH))
            if not pix.isNull():
                logo_lbl.setPixmap(
                    pix.scaled(
                        170,
                        86,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                )
        bc_layout.addWidget(logo_lbl)

        brand_title = QLabel("<span style='color:#F8FAFC;'>AulaSense</span> <span style='color:#22D3EE;'>AI</span>")
        brand_title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        brand_title.setStyleSheet("font-size: 16px; font-weight: 800; letter-spacing: 0.6px; border: none;")
        brand_sub = QLabel("Smart Classroom Activity Analytics")
        brand_sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
        brand_sub.setWordWrap(True)
        brand_sub.setStyleSheet("font-size: 11px; color: #94A3B8; border: none;")

        bc_layout.addWidget(brand_title)
        bc_layout.addWidget(brand_sub)
        layout.addWidget(brand_card)

        divider = QFrame()
        divider.setFrameShape(QFrame.Shape.HLine)
        divider.setStyleSheet("background-color: #162D54; max-height: 1px; margin: 2px 0px;")
        layout.addWidget(divider)

        # Scrollable Navigation List so all items fit cleanly at any window height
        nav_scroll = QScrollArea()
        nav_scroll.setWidgetResizable(True)
        nav_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        nav_scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")

        nav_container = QWidget()
        nav_container.setStyleSheet("background: transparent;")
        nav_layout = QVBoxLayout(nav_container)
        nav_layout.setContentsMargins(0, 2, 2, 2)
        nav_layout.setSpacing(5)

        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._buttons: Dict[str, QPushButton] = {}

        for key, label in NAV_ITEMS:
            btn = QPushButton(label)
            btn.setObjectName("NavButton")
            btn.setCheckable(True)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(lambda _checked=False, k=key: self.page_selected.emit(k))
            self._group.addButton(btn)
            self._buttons[key] = btn
            nav_layout.addWidget(btn)

        nav_layout.addStretch()
        nav_scroll.setWidget(nav_container)
        layout.addWidget(nav_scroll, 1)

        offline_badge = QLabel("LOCAL AI • 100% OFFLINE\nPrivacy-First Analytics")
        offline_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        offline_badge.setStyleSheet(
            "background-color: #062822; color: #5EEAD4; border: 1px solid #0F766E; "
            "border-radius: 10px; padding: 8px; font-size: 11px; font-weight: 600;"
        )
        layout.addWidget(offline_badge)

        self.set_active_page("dashboard")

    def set_active_page(self, key: str) -> None:
        btn = self._buttons.get(key)
        if btn is not None:
            btn.setChecked(True)
