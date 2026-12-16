"""Activity Analytics page with Matplotlib visualizations for movement, eye, and noise metrics."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from core.analytics_engine import AnalyticsSnapshot
from services.privacy_service import PrivacyService
from ui.widgets.cards import CardFrame, DarkChartCanvas, MetricCard, make_page_header


class AnalyticsPage(QWidget):
    """Displays aggregate session movement, eye, and noise analytics charts."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(22, 18, 22, 22)
        layout.setSpacing(14)

        layout.addWidget(
            make_page_header(
                "Activity Analytics",
                "Observable posture, movement, eye-closure duration, and sound intensity charts.",
            )
        )

        # KPI Strip
        grid = QGridLayout()
        grid.setSpacing(12)
        self.duration_card = MetricCard("Active Duration", "00:00:00", "Excludes paused intervals")
        self.posture_card = MetricCard("Posture Observations", "0 / 0", "Sitting / Standing frames")
        self.movement_card = MetricCard("Movements", "0 / 0 / 0", "Head / Body / Changes")
        self.eye_card = MetricCard("Prolonged Eye Closures", "0 events", "Total duration: 0.0s")

        grid.addWidget(self.duration_card, 0, 0)
        grid.addWidget(self.posture_card, 0, 1)
        grid.addWidget(self.movement_card, 0, 2)
        grid.addWidget(self.eye_card, 0, 3)
        layout.addLayout(grid)

        # Summary banner
        summary_card = CardFrame()
        sum_layout = QVBoxLayout(summary_card)
        sum_layout.setContentsMargins(14, 12, 14, 12)
        self.summary_label = QLabel("No active session observations yet.")
        self.summary_label.setStyleSheet("font-size: 13px; color: #E2E8F0; font-weight: 600;")
        self.summary_label.setWordWrap(True)
        sum_layout.addWidget(self.summary_label)
        layout.addWidget(summary_card)

        # Charts Grid
        charts_row = QHBoxLayout()
        charts_row.setSpacing(14)

        self.posture_chart = DarkChartCanvas("Posture & Movement Counts", height_px=250)
        self.noise_dist_chart = DarkChartCanvas("Noise Intensity Distribution (Seconds)", height_px=250)
        charts_row.addWidget(self.posture_chart, 1)
        charts_row.addWidget(self.noise_dist_chart, 1)
        layout.addLayout(charts_row)

        self.noise_timeline_chart = DarkChartCanvas("Session Noise Intensity Timeline (Relative Index)", height_px=240)
        layout.addWidget(self.noise_timeline_chart)

        disclaimer = QLabel(f"Note: {PrivacyService.LIMITATIONS_TEXT}")
        disclaimer.setWordWrap(True)
        disclaimer.setStyleSheet("color: #64748B; font-size: 12px;")
        layout.addWidget(disclaimer)

        layout.addStretch()
        scroll.setWidget(container)
        outer.addWidget(scroll)

        self._last_signature: tuple | None = None

    def update_duration(self, formatted: str) -> None:
        self.duration_card.set_value(formatted)

    def update_analytics(self, snap: AnalyticsSnapshot) -> None:
        self.posture_card.set_value(
            f"{snap.sitting_observation} / {snap.standing_observation}",
            f"Insufficient visibility frames: {snap.insufficient_visibility_count}",
        )
        self.movement_card.set_value(
            f"{snap.head_movement_count} / {snap.body_movement_count} / {snap.posture_change_count}",
            "Head / Body / Posture Changes",
        )
        self.eye_card.set_value(
            f"{snap.eye_event_count} events",
            f"Total prolonged duration: {snap.eye_closure_duration:.1f}s",
        )
        self.summary_label.setText(snap.movement_summary)

        sig = (
            snap.sitting_observation,
            snap.standing_observation,
            snap.head_movement_count,
            snap.body_movement_count,
            snap.posture_change_count,
            round(snap.low_noise_duration, 1),
            round(snap.moderate_noise_duration, 1),
            round(snap.high_noise_duration, 1),
            len(snap.noise_series),
        )
        if sig == self._last_signature:
            return
        self._last_signature = sig

        self.posture_chart.plot_bars(
            ["Sitting", "Standing", "Head Mov", "Body Mov", "Posture Chg"],
            [
                snap.sitting_observation,
                snap.standing_observation,
                snap.head_movement_count,
                snap.body_movement_count,
                snap.posture_change_count,
            ],
            ["#38BDF8", "#818CF8", "#22C55E", "#10B981", "#F59E0B"],
            ylabel="Count",
        )
        self.noise_dist_chart.plot_bars(
            ["LOW", "MODERATE", "HIGH"],
            [snap.low_noise_duration, snap.moderate_noise_duration, snap.high_noise_duration],
            ["#22C55E", "#F59E0B", "#EF4444"],
            ylabel="Duration (s)",
        )
        self.noise_timeline_chart.plot_line(
            snap.noise_series,
            ylabel="Relative Index",
            color="#38BDF8",
            y_max=10.5,
        )
