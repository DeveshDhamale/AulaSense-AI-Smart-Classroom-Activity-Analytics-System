"""Main PySide6 window assembling the left sidebar, top status strip, and 11 pages."""

from __future__ import annotations

from typing import Dict

from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent, QIcon, QPixmap
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app.state_manager import AppStateManager
from config import APP_NAME, APP_SUBTITLE, APP_VERSION, LOGO_PATH
from core.session_manager import SessionState
from ui.alerts_panel import AlertCenterPage
from ui.analytics_page import AnalyticsPage
from ui.camera_control_page import CameraControlPage
from ui.dashboard import DashboardPage
from ui.dialogs.calibration_dialog import CalibrationDialog
from ui.dialogs.consent_dialog import ConsentDialog
from ui.feedback_page import FeedbackPage
from ui.history_page import HistoryPage
from ui.monitoring import LiveMonitoringPage
from ui.reports_page import ReportsPage
from ui.session_control import SessionControlPage
from ui.settings_page import SettingsPage
from ui.sidebar import Sidebar
from ui.system_status_page import SystemStatusPage
from ui.widgets.cards import StatusPill


class MainWindow(QMainWindow):
    """Top-level desktop window for AulaSense AI."""

    def __init__(self, state_manager: AppStateManager) -> None:
        super().__init__()
        self.state_manager = state_manager
        self._calibration_dialog: CalibrationDialog | None = None

        self.setWindowTitle(f"{APP_NAME} — {APP_SUBTITLE} (v{APP_VERSION})")
        if LOGO_PATH.exists():
            self.setWindowIcon(QIcon(str(LOGO_PATH)))
        self.resize(1380, 860)
        self.setMinimumSize(1120, 720)

        root = QWidget()
        self.setCentralWidget(root)
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # Left Navigation Sidebar
        self.sidebar = Sidebar()
        self.sidebar.page_selected.connect(self.navigate_to)
        root_layout.addWidget(self.sidebar)

        # Right Main Content Area
        right_col = QVBoxLayout()
        right_col.setContentsMargins(0, 0, 0, 0)
        right_col.setSpacing(0)

        # Top Status Strip
        top_bar = QFrame()
        top_bar.setObjectName("TopBarFrame")
        top_bar.setFixedHeight(58)
        tb_layout = QHBoxLayout(top_bar)
        tb_layout.setContentsMargins(20, 8, 20, 8)
        tb_layout.setSpacing(10)

        if LOGO_PATH.exists():
            mini_logo = QLabel()
            pix = QPixmap(str(LOGO_PATH))
            if not pix.isNull():
                mini_logo.setPixmap(
                    pix.scaled(
                        34,
                        34,
                        Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation,
                    )
                )
            tb_layout.addWidget(mini_logo)

        title_lbl = QLabel(
            f"<span style='color:#F8FAFC; font-weight:700;'>{APP_NAME}</span>"
            f"<span style='color:#475569;'>  |  </span>"
            f"<span style='color:#94A3B8; font-weight:500;'>{APP_SUBTITLE}</span>"
        )
        title_lbl.setStyleSheet("font-size: 13px;")
        tb_layout.addWidget(title_lbl)
        tb_layout.addStretch()

        self.top_session_pill = StatusPill("Session: IDLE", "neutral")
        self.top_timer_pill = StatusPill("00:00:00", "info")
        self.top_cam_pill = StatusPill("Camera: Disconnected", "neutral")
        self.top_mic_pill = StatusPill("Mic: Stopped", "neutral")

        self.top_cal_btn = QPushButton("Calibrate")
        self.top_cal_btn.setObjectName("PrimaryButton")
        self.top_cal_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.top_cal_btn.clicked.connect(self._run_calibration)

        for w in (self.top_session_pill, self.top_timer_pill, self.top_cam_pill, self.top_mic_pill, self.top_cal_btn):
            tb_layout.addWidget(w)
        right_col.addWidget(top_bar)

        # Dismissible Error Banner
        self.error_banner = QFrame()
        self.error_banner.setObjectName("AlertBanner")
        self.error_banner.setVisible(False)
        eb_layout = QHBoxLayout(self.error_banner)
        eb_layout.setContentsMargins(14, 8, 14, 8)
        self.error_banner_lbl = QLabel("")
        self.error_banner_lbl.setStyleSheet("color: #FECACA; font-weight: 600;")
        self.error_banner_lbl.setWordWrap(True)
        dismiss_btn = QPushButton("Dismiss")
        dismiss_btn.clicked.connect(lambda: self.error_banner.setVisible(False))
        eb_layout.addWidget(self.error_banner_lbl, 1)
        eb_layout.addWidget(dismiss_btn)
        right_col.addWidget(self.error_banner)

        # Pages Stack
        self.stack = QStackedWidget()
        self.dashboard_page = DashboardPage(state_manager)
        self.camera_page = CameraControlPage(state_manager)
        self.monitoring_page = LiveMonitoringPage(state_manager)
        self.analytics_page = AnalyticsPage()
        self.alerts_page = AlertCenterPage(state_manager)
        self.session_page = SessionControlPage(state_manager)
        self.reports_page = ReportsPage(state_manager)
        self.history_page = HistoryPage(state_manager)
        self.system_page = SystemStatusPage(state_manager)
        self.feedback_page = FeedbackPage()
        self.settings_page = SettingsPage(state_manager)

        self._pages: Dict[str, QWidget] = {
            "dashboard": self.dashboard_page,
            "camera_control": self.camera_page,
            "monitoring": self.monitoring_page,
            "analytics": self.analytics_page,
            "alerts": self.alerts_page,
            "session_control": self.session_page,
            "reports": self.reports_page,
            "history": self.history_page,
            "system_status": self.system_page,
            "feedback": self.feedback_page,
            "settings": self.settings_page,
        }
        for page in self._pages.values():
            self.stack.addWidget(page)

        right_col.addWidget(self.stack, 1)
        root_layout.addLayout(right_col, 1)

        self._wire_signals()
        self.navigate_to("dashboard")

    def _wire_signals(self) -> None:
        sm = self.state_manager

        # StateManager -> UI
        sm.session_state_changed.connect(self._on_session_state_changed)
        sm.duration_tick.connect(self._on_duration_tick)
        sm.camera_status_changed.connect(self._on_camera_status_changed)
        sm.mic_status_changed.connect(self._on_mic_status_changed)
        sm.analytics_updated.connect(self.dashboard_page.update_analytics)
        sm.analytics_updated.connect(self.monitoring_page.update_analytics)
        sm.analytics_updated.connect(self.analytics_page.update_analytics)
        sm.frame_ready.connect(self.monitoring_page.update_frame)
        sm.alert_added.connect(self.dashboard_page.add_alert)
        sm.alert_added.connect(self.alerts_page.on_alert_added)
        sm.calibration_progress.connect(self._on_calibration_progress)
        sm.calibration_finished.connect(self._on_calibration_finished)
        sm.history_changed.connect(self.history_page.refresh_history)
        sm.history_changed.connect(self.reports_page.refresh_all)
        sm.reports_changed.connect(self.reports_page.refresh_all)
        sm.error_banner.connect(self._show_error_banner)

        # Page -> MainWindow Actions
        self.dashboard_page.navigate_requested.connect(self.navigate_to)
        self.dashboard_page.calibrate_requested.connect(self._run_calibration)
        self.dashboard_page.start_session_requested.connect(self._start_session_flow)
        self.dashboard_page.pause_resume_requested.connect(self._pause_or_resume_session)
        self.dashboard_page.end_session_requested.connect(self._end_session_flow)
        self.dashboard_page.upload_video_requested.connect(self._upload_video_flow)

        self.monitoring_page.upload_video_requested.connect(self._upload_video_flow)
        self.camera_page.source_changed.connect(self.monitoring_page.refresh_sources)
        self.camera_page.source_changed.connect(
            lambda: self.session_page.update_session_state(sm.session_manager.state.value)
        )
        self.camera_page.open_monitoring_requested.connect(self._open_and_preview_monitoring)

        self.session_page.calibrate_requested.connect(self._run_calibration)
        self.session_page.start_requested.connect(self._start_session_flow)
        self.session_page.pause_requested.connect(self._pause_session)
        self.session_page.resume_requested.connect(self._resume_session)
        self.session_page.end_requested.connect(self._end_session_flow)

    def navigate_to(self, page_key: str) -> None:
        widget = self._pages.get(page_key)
        if widget is None:
            return
        self.sidebar.set_active_page(page_key)
        self.stack.setCurrentWidget(widget)
        if page_key == "history":
            self.history_page.refresh_history()
        elif page_key == "reports":
            self.reports_page.refresh_all()
        elif page_key == "system_status":
            self.system_page.refresh_status()
        elif page_key == "feedback":
            self.feedback_page.refresh_history()
        elif page_key == "monitoring":
            self.monitoring_page.refresh_sources()

    # ------------------------------------------------------------------
    # Orchestrated UI Flows
    # ------------------------------------------------------------------
    def _run_calibration(self) -> None:
        self.error_banner.setVisible(False)
        dlg = CalibrationDialog(self)
        dlg.finished.connect(self._on_calibration_dialog_closed)
        self._calibration_dialog = dlg
        dlg.show()
        self.state_manager.start_calibration()

    def _on_calibration_dialog_closed(self) -> None:
        self._calibration_dialog = None

    def _on_calibration_progress(self, step: int, text: str) -> None:
        self.session_page.on_calibration_progress(step, text)
        if self._calibration_dialog is not None:
            self._calibration_dialog.on_step_progress(step, text)

    def _on_calibration_finished(self, result) -> None:
        self.session_page.on_calibration_finished(result)
        self.system_page.refresh_status()
        if self._calibration_dialog is not None:
            self._calibration_dialog.set_result(result)

    def _start_session_flow(self) -> None:
        if self.state_manager.session_manager.state != SessionState.READY:
            QMessageBox.information(
                self,
                "Calibration Required",
                "Please run Automatic Calibration first so hardware and detector readiness can be verified.",
            )
            return

        is_demo = self.state_manager.selected_source.source_type == "video"
        if self.state_manager.config.require_consent_prompt:
            dlg = ConsentDialog(is_demo=is_demo, parent=self)
            if dlg.exec() != ConsentDialog.DialogCode.Accepted:
                return
            is_demo = dlg.is_demo_selected

        try:
            self.state_manager.start_session(consent_confirmed=True, is_demo=is_demo)
        except Exception as exc:
            self.state_manager.error_handler.handle(exc, context="Start Session")
            QMessageBox.warning(self, "Cannot Start Session", str(exc))

    def _pause_session(self) -> None:
        try:
            self.state_manager.pause_session()
        except Exception as exc:
            QMessageBox.warning(self, "Pause Error", str(exc))

    def _resume_session(self) -> None:
        try:
            self.state_manager.resume_session()
        except Exception as exc:
            QMessageBox.warning(self, "Resume Error", str(exc))

    def _pause_or_resume_session(self) -> None:
        if self.state_manager.session_manager.state == SessionState.RUNNING:
            self._pause_session()
        elif self.state_manager.session_manager.state == SessionState.PAUSED:
            self._resume_session()

    def _end_session_flow(self) -> None:
        reply = QMessageBox.question(
            self,
            "End Monitoring Session",
            "End the current session and save its aggregate summary to SQLite?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.Yes,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        try:
            record = self.state_manager.end_session()
            if record is not None:
                QMessageBox.information(
                    self,
                    "Session Saved",
                    f"Session {record.session_uid} finalized and saved locally.\n"
                    f"You can view it in Session History or export reports in Reports.",
                )
        except Exception as exc:
            self.state_manager.error_handler.handle(exc, context="End Session")
            QMessageBox.critical(self, "End Session Error", str(exc))

    def _upload_video_flow(self) -> None:
        if self.camera_page.choose_video_file():
            self.navigate_to("monitoring")
            self.monitoring_page.start_uploaded_video_preview()

    def _open_and_preview_monitoring(self) -> None:
        self.navigate_to("monitoring")
        if self.state_manager.selected_source.source_type == "video":
            self.monitoring_page.start_uploaded_video_preview()

    # ------------------------------------------------------------------
    # Status Bar Sync
    # ------------------------------------------------------------------
    def _on_session_state_changed(self, state_str: str) -> None:
        tone_map = {
            "IDLE": "neutral",
            "CALIBRATING": "info",
            "READY": "success",
            "RUNNING": "success",
            "PAUSED": "warning",
            "STOPPING": "warning",
            "COMPLETED": "info",
            "ERROR": "danger",
        }
        self.top_session_pill.set_status(f"Session: {state_str}", tone_map.get(state_str, "neutral"))
        self.dashboard_page.update_session_state(state_str)
        self.session_page.update_session_state(state_str)

    def _on_duration_tick(self, formatted: str) -> None:
        self.top_timer_pill.set_status(formatted, "info")
        self.dashboard_page.update_duration(formatted)
        self.analytics_page.update_duration(formatted)
        self.session_page.update_duration(formatted)

    def _on_camera_status_changed(self, status: str, label: str, resolution: str) -> None:
        tone = "success" if status == "Connected" else (
            "danger" if status == "Error" else ("info" if status == "Selected" else "neutral")
        )
        self.top_cam_pill.set_status(f"Camera: {status}", tone)
        self.dashboard_page.update_camera_status(status, label, resolution)
        self.monitoring_page.update_camera_status(status, label, resolution)

    def _on_mic_status_changed(self, status: str) -> None:
        tone = "success" if status == "Connected" else ("warning" if status == "Unavailable" else "neutral")
        self.top_mic_pill.set_status(f"Mic: {status}", tone)
        self.dashboard_page.update_mic_status(status)

    def _show_error_banner(self, category: str, message: str) -> None:
        self.error_banner_lbl.setText(f"{category}: {message}")
        self.error_banner.setVisible(True)

    def closeEvent(self, event: QCloseEvent) -> None:
        state = self.state_manager.session_manager.state
        if state in {SessionState.RUNNING, SessionState.PAUSED}:
            reply = QMessageBox.question(
                self,
                "Active Session Running",
                "A monitoring session is currently active. End and save the session before closing?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No | QMessageBox.StandardButton.Cancel,
                QMessageBox.StandardButton.Yes,
            )
            if reply == QMessageBox.StandardButton.Cancel:
                event.ignore()
                return
            if reply == QMessageBox.StandardButton.Yes:
                try:
                    self.state_manager.end_session()
                except Exception as exc:
                    self.state_manager.error_handler.handle(exc, context="Shutdown End Session")

        self.state_manager.shutdown()
        event.accept()
