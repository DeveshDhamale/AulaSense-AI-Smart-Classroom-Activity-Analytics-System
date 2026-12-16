"""Reusable PySide6 dashboard cards, status badges, and Matplotlib chart widgets."""

from __future__ import annotations

from typing import List, Tuple

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QVBoxLayout, QWidget


class CardFrame(QFrame):
    """Styled dark navy container card."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("CardFrame")


class MetricCard(CardFrame):
    """Compact KPI summary card showing title, value, and subtitle."""

    def __init__(self, title: str, initial_value: str = "--", subtitle: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(6)

        self.title_label = QLabel(title.upper())
        self.title_label.setStyleSheet("color: #7DD3FC; font-size: 11px; font-weight: 700; letter-spacing: 0.7px;")

        self.value_label = QLabel(initial_value)
        self.value_label.setStyleSheet("color: #F8FAFC; font-size: 22px; font-weight: 700;")
        self.value_label.setWordWrap(True)

        self.subtitle_label = QLabel(subtitle)
        self.subtitle_label.setStyleSheet("color: #94A3B8; font-size: 12px;")
        self.subtitle_label.setWordWrap(True)

        layout.addWidget(self.title_label)
        layout.addWidget(self.value_label)
        layout.addWidget(self.subtitle_label)

    def set_value(self, value: str, subtitle: str | None = None, accent_color: str | None = None) -> None:
        self.value_label.setText(value)
        if accent_color:
            self.value_label.setStyleSheet(f"color: {accent_color}; font-size: 22px; font-weight: 700;")
        else:
            self.value_label.setStyleSheet("color: #F8FAFC; font-size: 22px; font-weight: 700;")
        if subtitle is not None:
            self.subtitle_label.setText(subtitle)


class StatusPill(QLabel):
    """Rounded status indicator badge with semantic coloring."""

    _TONES = {
        "neutral": ("#0E2040", "#CBD5E1", "#234070"),
        "info": ("#093154", "#67E8F9", "#0EA5E9"),
        "success": ("#0B3B28", "#86EFAC", "#22C55E"),
        "warning": ("#4A2508", "#FCD34D", "#F59E0B"),
        "danger": ("#4C1115", "#FCA5A5", "#EF4444"),
    }

    def __init__(self, text: str = "IDLE", tone: str = "neutral", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.set_status(text, tone)

    def set_status(self, text: str, tone: str = "neutral") -> None:
        bg, fg, border = self._TONES.get(tone, self._TONES["neutral"])
        self.setText(text)
        self.setStyleSheet(
            f"background-color: {bg}; color: {fg}; border: 1px solid {border}; "
            f"border-radius: 12px; padding: 4px 12px; font-size: 11px; font-weight: 700;"
        )


def make_page_header(title: str, subtitle: str) -> QWidget:
    """Create a consistent page header banner with subtle cyan accent bar."""
    box = QWidget()
    outer = QHBoxLayout(box)
    outer.setContentsMargins(0, 0, 0, 6)
    outer.setSpacing(12)

    accent_bar = QFrame()
    accent_bar.setFixedWidth(4)
    accent_bar.setStyleSheet(
        "background-color: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #22D3EE, stop:1 #0284C7); "
        "border-radius: 2px;"
    )
    outer.addWidget(accent_bar)

    text_col = QVBoxLayout()
    text_col.setContentsMargins(0, 0, 0, 0)
    text_col.setSpacing(2)

    lbl_title = QLabel(title)
    lbl_title.setStyleSheet("font-size: 21px; font-weight: 700; color: #F8FAFC; letter-spacing: 0.2px;")
    lbl_sub = QLabel(subtitle)
    lbl_sub.setStyleSheet("font-size: 13px; color: #94A3B8;")
    lbl_sub.setWordWrap(True)

    text_col.addWidget(lbl_title)
    text_col.addWidget(lbl_sub)
    outer.addLayout(text_col, 1)
    return box


class DarkChartCanvas(CardFrame):
    """Matplotlib canvas styled for dark navy PySide6 dashboards with safe non-blocking updates."""

    def __init__(self, title: str, height_px: int = 250, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 12)
        layout.setSpacing(6)

        self.header = QLabel(title)
        self.header.setStyleSheet("color: #E2E8F0; font-size: 13px; font-weight: 600;")
        layout.addWidget(self.header)

        self.figure = Figure(figsize=(5, 2.8), dpi=96, facecolor="#0B1933")
        self.canvas = FigureCanvas(self.figure)
        self.canvas.setMinimumHeight(height_px)
        self.ax = self.figure.add_subplot(111)
        self._style_axes()
        layout.addWidget(self.canvas)

    def _style_axes(self) -> None:
        self.ax.set_facecolor("#07132A")
        self.ax.tick_params(colors="#94A3B8", labelsize=8)
        for spine in self.ax.spines.values():
            spine.set_color("#1E3A66")
        self.ax.grid(True, color="#14284B", linestyle="--", linewidth=0.6)

    def plot_line(self, points: List[Tuple[float, float]], ylabel: str, color: str = "#22D3EE", y_max: float | None = None) -> None:
        self.ax.clear()
        self._style_axes()
        if points:
            xs = [p[0] for p in points]
            ys = [p[1] for p in points]
            self.ax.plot(xs, ys, color=color, linewidth=2.2)
            self.ax.fill_between(xs, ys, color=color, alpha=0.16)
            self.ax.set_xlabel("Session Time (s)", color="#94A3B8", fontsize=8)
        else:
            self.ax.text(0.5, 0.5, "Waiting for active session data", color="#64748B", ha="center", va="center", transform=self.ax.transAxes)
        self.ax.set_ylabel(ylabel, color="#94A3B8", fontsize=8)
        if y_max is not None:
            self.ax.set_ylim(0, y_max)
        self.figure.tight_layout(pad=1.0)
        self.canvas.draw_idle()

    def plot_bars(self, labels: List[str], values: List[float], colors_list: List[str], ylabel: str) -> None:
        self.ax.clear()
        self._style_axes()
        if any(v > 0 for v in values):
            bars = self.ax.bar(labels, values, color=colors_list, width=0.5)
            for bar, val in zip(bars, values):
                self.ax.text(
                    bar.get_x() + bar.get_width() / 2.0,
                    bar.get_height() + max(values) * 0.02,
                    f"{val:.1f}" if isinstance(val, float) and not val.is_integer() else f"{int(val)}",
                    ha="center",
                    va="bottom",
                    color="#E2E8F0",
                    fontsize=8,
                )
        else:
            self.ax.text(0.5, 0.5, "No recorded observations yet", color="#64748B", ha="center", va="center", transform=self.ax.transAxes)
        self.ax.set_ylabel(ylabel, color="#94A3B8", fontsize=8)
        self.figure.tight_layout(pad=1.0)
        self.canvas.draw_idle()
