"""Settings page for configurable detection thresholds, reports, and privacy options."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from app.state_manager import AppStateManager
from config import AppConfig
from ui.widgets.cards import make_page_header
from utils.validators import validate_ear_threshold, validate_eye_threshold, validate_noise_thresholds


class SettingsPage(QWidget):
    """Configures detection thresholds and preferences independently of session history."""

    def __init__(self, state_manager: AppStateManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.state_manager = state_manager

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
                "System Settings",
                "Adjust detection thresholds, audio sensitivity ratios, and export behavior.",
            )
        )

        # Eye Detection Settings
        eye_group = QGroupBox("Eye Activity Detection")
        eye_form = QFormLayout(eye_group)
        self.eye_threshold_spin = QDoubleSpinBox()
        self.eye_threshold_spin.setRange(2.0, 120.0)
        self.eye_threshold_spin.setSuffix(" s")

        self.ear_spin = QDoubleSpinBox()
        self.ear_spin.setRange(0.10, 0.35)
        self.ear_spin.setSingleStep(0.01)
        self.ear_spin.setDecimals(2)

        self.eye_sound_chk = QCheckBox("Play local sound alert when prolonged eye closure reaches threshold")

        eye_form.addRow("Prolonged Closure Threshold:", self.eye_threshold_spin)
        eye_form.addRow("Eye Aspect Ratio (EAR) Cutoff:", self.ear_spin)
        eye_form.addRow("", self.eye_sound_chk)
        layout.addWidget(eye_group)

        # Movement & Video Settings
        move_group = QGroupBox("Movement, Pose & Video Performance")
        move_form = QFormLayout(move_group)
        self.body_sens_spin = QDoubleSpinBox()
        self.body_sens_spin.setRange(0.005, 0.200)
        self.body_sens_spin.setSingleStep(0.005)
        self.body_sens_spin.setDecimals(3)

        self.head_sens_spin = QDoubleSpinBox()
        self.head_sens_spin.setRange(0.005, 0.200)
        self.head_sens_spin.setSingleStep(0.005)
        self.head_sens_spin.setDecimals(3)

        self.frame_skip_spin = QSpinBox()
        self.frame_skip_spin.setRange(1, 5)

        move_form.addRow("Body Movement Sensitivity:", self.body_sens_spin)
        move_form.addRow("Head Movement Sensitivity:", self.head_sens_spin)
        move_form.addRow("AI Inference Every N Frames:", self.frame_skip_spin)
        layout.addWidget(move_group)

        # Noise Settings
        noise_group = QGroupBox("Classroom Noise Intensity Thresholds")
        noise_form = QFormLayout(noise_group)
        self.noise_mod_spin = QDoubleSpinBox()
        self.noise_mod_spin.setRange(0.005, 0.500)
        self.noise_mod_spin.setSingleStep(0.005)
        self.noise_mod_spin.setDecimals(3)

        self.noise_high_spin = QDoubleSpinBox()
        self.noise_high_spin.setRange(0.010, 0.900)
        self.noise_high_spin.setSingleStep(0.010)
        self.noise_high_spin.setDecimals(3)

        noise_form.addRow("MODERATE Floor RMS:", self.noise_mod_spin)
        noise_form.addRow("HIGH Floor RMS:", self.noise_high_spin)
        layout.addWidget(noise_group)

        # Reports & Privacy Settings
        rep_group = QGroupBox("Reports & Privacy")
        rep_form = QFormLayout(rep_group)
        self.auto_pdf_chk = QCheckBox("Automatically export PDF report when a session ends")
        self.auto_excel_chk = QCheckBox("Automatically export Excel (.xlsx) report when a session ends")
        self.consent_chk = QCheckBox("Require consent confirmation dialog before every session")
        rep_form.addRow("", self.auto_pdf_chk)
        rep_form.addRow("", self.auto_excel_chk)
        rep_form.addRow("", self.consent_chk)
        layout.addWidget(rep_group)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        self.reset_btn = QPushButton("Reset to Defaults")
        self.reset_btn.clicked.connect(self._reset_defaults)
        self.save_btn = QPushButton("Save Settings")
        self.save_btn.setObjectName("PrimaryButton")
        self.save_btn.clicked.connect(self._save_settings)
        btn_row.addWidget(self.reset_btn)
        btn_row.addWidget(self.save_btn)
        layout.addLayout(btn_row)

        layout.addStretch()
        scroll.setWidget(container)
        outer.addWidget(scroll)

        self.load_from_config(self.state_manager.config)

    def load_from_config(self, cfg: AppConfig) -> None:
        self.eye_threshold_spin.setValue(cfg.eye_closure_threshold_sec)
        self.ear_spin.setValue(cfg.ear_threshold)
        self.eye_sound_chk.setChecked(cfg.eye_sound_alert_enabled)
        self.body_sens_spin.setValue(cfg.body_movement_threshold)
        self.head_sens_spin.setValue(cfg.head_movement_threshold)
        self.frame_skip_spin.setValue(cfg.process_every_n_frames)
        self.noise_mod_spin.setValue(cfg.noise_moderate_abs)
        self.noise_high_spin.setValue(cfg.noise_high_abs)
        self.auto_pdf_chk.setChecked(cfg.auto_export_pdf)
        self.auto_excel_chk.setChecked(cfg.auto_export_excel)
        self.consent_chk.setChecked(cfg.require_consent_prompt)

    def _save_settings(self) -> None:
        ok, msg = validate_eye_threshold(self.eye_threshold_spin.value())
        if not ok:
            QMessageBox.warning(self, "Invalid Setting", msg)
            return
        ok, msg = validate_ear_threshold(self.ear_spin.value())
        if not ok:
            QMessageBox.warning(self, "Invalid Setting", msg)
            return
        ok, msg = validate_noise_thresholds(self.noise_mod_spin.value(), self.noise_high_spin.value())
        if not ok:
            QMessageBox.warning(self, "Invalid Setting", msg)
            return

        cfg = self.state_manager.config
        cfg.eye_closure_threshold_sec = self.eye_threshold_spin.value()
        cfg.ear_threshold = self.ear_spin.value()
        cfg.eye_sound_alert_enabled = self.eye_sound_chk.isChecked()
        cfg.body_movement_threshold = self.body_sens_spin.value()
        cfg.head_movement_threshold = self.head_sens_spin.value()
        cfg.process_every_n_frames = self.frame_skip_spin.value()
        cfg.noise_moderate_abs = self.noise_mod_spin.value()
        cfg.noise_high_abs = self.noise_high_spin.value()
        cfg.auto_export_pdf = self.auto_pdf_chk.isChecked()
        cfg.auto_export_excel = self.auto_excel_chk.isChecked()
        cfg.require_consent_prompt = self.consent_chk.isChecked()

        self.state_manager.update_config(cfg)
        QMessageBox.information(self, "Settings Saved", "Configuration updated and saved locally.")

    def _reset_defaults(self) -> None:
        reply = QMessageBox.question(
            self,
            "Reset Settings",
            "Restore all detection thresholds and export settings to defaults?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply != QMessageBox.StandardButton.Yes:
            return
        defaults = AppConfig()
        self.load_from_config(defaults)
        self.state_manager.update_config(defaults)
