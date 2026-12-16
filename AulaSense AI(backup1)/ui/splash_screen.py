"""Startup splash screen for AulaSense AI with fade-in animation and cyan glow."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsDropShadowEffect,
    QLabel,
    QProgressBar,
    QVBoxLayout,
    QWidget,
)

from config import APP_NAME, APP_SUBTITLE, APP_VERSION, LOGO_PATH


class SplashScreen(QWidget):
    """Frameless dark-navy startup splash screen displaying the official AulaSense AI logo."""

    finished_transition = Signal()

    def __init__(self, logo_path: Path = LOGO_PATH, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.SplashScreen
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedSize(560, 440)
        self.setWindowOpacity(0.0)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 20, 20, 20)

        self.card = QFrame()
        self.card.setStyleSheet(
            "QFrame {"
            "  background-color: #020D2A;"
            "  border: 1.5px solid #0EA5E9;"
            "  border-radius: 18px;"
            "}"
        )
        glow = QGraphicsDropShadowEffect(self.card)
        glow.setBlurRadius(34)
        glow.setOffset(0, 0)
        glow.setColor(QColor(34, 211, 238, 130))
        self.card.setGraphicsEffect(glow)

        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(32, 26, 32, 26)
        card_layout.setSpacing(10)
        card_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        # Official AulaSense AI Logo (preserved without distortion)
        self.logo_label = QLabel()
        self.logo_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.logo_label.setStyleSheet("border: none; background: transparent;")
        pixmap = QPixmap(str(logo_path)) if logo_path.exists() else QPixmap()
        if not pixmap.isNull():
            scaled = pixmap.scaled(
                230,
                210,
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            self.logo_label.setPixmap(scaled)
        else:
            self.logo_label.setText(APP_NAME)
            self.logo_label.setStyleSheet("font-size: 28px; font-weight: 800; color: #22D3EE; border: none;")

        logo_glow = QGraphicsDropShadowEffect(self.logo_label)
        logo_glow.setBlurRadius(24)
        logo_glow.setOffset(0, 0)
        logo_glow.setColor(QColor(56, 189, 248, 120))
        self.logo_label.setGraphicsEffect(logo_glow)
        card_layout.addWidget(self.logo_label)

        # Application Name
        self.title_label = QLabel(
            "<span style='color:#F8FAFC;'>AulaSense</span> "
            "<span style='color:#22D3EE;'>AI</span>"
        )
        self.title_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.title_label.setStyleSheet(
            "font-size: 26px; font-weight: 800; letter-spacing: 0.8px; border: none; background: transparent;"
        )
        card_layout.addWidget(self.title_label)

        # Subtitle
        self.subtitle_label = QLabel(APP_SUBTITLE)
        self.subtitle_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.subtitle_label.setStyleSheet(
            "font-size: 13px; font-weight: 500; color: #94A3B8; border: none; background: transparent;"
        )
        card_layout.addWidget(self.subtitle_label)

        card_layout.addSpacing(8)

        # Progress bar
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(15)
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedHeight(6)
        self.progress_bar.setStyleSheet(
            "QProgressBar {"
            "  background-color: #091B3D;"
            "  border: none;"
            "  border-radius: 3px;"
            "}"
            "QProgressBar::chunk {"
            "  background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #0284C7, stop:1 #22D3EE);"
            "  border-radius: 3px;"
            "}"
        )
        card_layout.addWidget(self.progress_bar)

        # Loading message
        self.status_label = QLabel(f"Initializing {APP_NAME} v{APP_VERSION}...")
        self.status_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.status_label.setStyleSheet(
            "font-size: 12px; color: #7DD3FC; border: none; background: transparent; margin-top: 2px;"
        )
        card_layout.addWidget(self.status_label)

        outer.addWidget(self.card)

        self._fade_anim: QPropertyAnimation | None = None
        self._closing = False

    def start_fade_in(self, duration_ms: int = 550) -> None:
        """Show the splash screen centered on screen with a smooth fade-in."""
        self._center_on_screen()
        self.show()
        anim = QPropertyAnimation(self, b"windowOpacity", self)
        anim.setDuration(duration_ms)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.start()
        self._fade_anim = anim

    def set_progress(self, value: int, message: str) -> None:
        """Update splash loading message and progress bar."""
        self.progress_bar.setValue(max(0, min(100, int(value))))
        self.status_label.setText(message)

    def finish_to_window(self, target_window: QWidget, fade_out_ms: int = 320) -> None:
        """Smoothly fade out the splash screen and show the main dashboard window."""
        if self._closing:
            return
        self._closing = True
        self.set_progress(100, "Launching dashboard...")

        anim = QPropertyAnimation(self, b"windowOpacity", self)
        anim.setDuration(fade_out_ms)
        anim.setStartValue(self.windowOpacity())
        anim.setEndValue(0.0)
        anim.setEasingCurve(QEasingCurve.Type.InCubic)

        def _complete() -> None:
            target_window.show()
            target_window.raise_()
            target_window.activateWindow()
            self.close()
            self.deleteLater()
            self.finished_transition.emit()

        anim.finished.connect(_complete)
        anim.start()
        self._fade_anim = anim

    def _center_on_screen(self) -> None:
        screen = self.screen()
        if screen is not None:
            geo = screen.availableGeometry()
            self.move(
                geo.center().x() - self.width() // 2,
                geo.center().y() - self.height() // 2,
            )
