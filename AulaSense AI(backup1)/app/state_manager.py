"""Central application coordinator connecting UI, workers, detectors, and persistence."""

from __future__ import annotations

import shutil
import time
from pathlib import Path
from typing import List, Optional, Tuple

import numpy as np
from PySide6.QtCore import QObject, QThread, QTimer, Qt, Signal

from config import CONFIG_PATH, AppConfig, REPORTS_DIR, SUPPORTED_VIDEO_EXTENSIONS, load_config, save_config
from core.analytics_engine import AnalyticsEngine, AnalyticsSnapshot, NoiseSample
from core.calibration import CalibrationResult, CalibrationWorker
from core.camera_manager import (
    CameraSourceInfo,
    CameraWorker,
    probe_local_cameras,
    read_video_preview_frame,
    verify_video_readable,
)
from core.eye_detector import EyeDetector
from core.movement_detector import MovementDetector
from core.noise_monitor import AudioInputDevice, NoiseMonitorWorker, list_audio_input_devices
from core.session_manager import SessionManager, SessionState
from core.video_processor import ProcessedFrameOutput, VideoProcessorWorker
from database.db_manager import DatabaseManager
from database.models import SessionRecord
from services.alert_service import AlertCategory, AlertItem, AlertService, AlertSeverity
from services.export_service import ExportService
from services.privacy_service import PrivacyService
from services.report_service import ReportService
from utils.error_handler import (
    CameraError,
    ClassmateAIError,
    DiskSpaceError,
    ErrorHandler,
    ErrorRecord,
    ValidationError,
)
from utils.helpers import format_duration, has_sufficient_disk_space
from utils.logger import get_logger
from utils.validators import validate_stream_url, validate_video_file

logger = get_logger("state_manager")


def _is_qt_obj_valid(obj: Optional[QObject]) -> bool:
    """Safely check whether an underlying C++ QObject still exists."""
    if obj is None:
        return False
    try:
        from shiboken6 import isValid

        return bool(isValid(obj))
    except Exception:
        return True


class AppStateManager(QObject):
    """Application/Service Layer facade owning worker lifecycles and session state."""

    session_state_changed = Signal(str)
    analytics_updated = Signal(object)       # AnalyticsSnapshot
    frame_ready = Signal(object)             # ProcessedFrameOutput
    camera_status_changed = Signal(str, str, str)  # status, source_label, resolution
    mic_status_changed = Signal(str)
    calibration_progress = Signal(int, str)
    calibration_finished = Signal(object)    # CalibrationResult
    alert_added = Signal(object)             # AlertItem
    history_changed = Signal()
    reports_changed = Signal()
    duration_tick = Signal(str)
    error_banner = Signal(str, str)          # category, message

    def __init__(
        self,
        db_manager: Optional[DatabaseManager] = None,
        config: Optional[AppConfig] = None,
        config_path: Optional[Path] = None,
    ) -> None:
        super().__init__()
        self._config_path: Optional[Path] = config_path if config_path is not None else (CONFIG_PATH if config is None else None)
        self.config: AppConfig = config or load_config(self._config_path or CONFIG_PATH)
        self.config.ensure_directories()

        self.error_handler = ErrorHandler(on_error=self._on_handled_error)
        self.db = db_manager or DatabaseManager()
        self.session_manager = SessionManager()
        self.analytics = AnalyticsEngine()
        self.alert_service = AlertService()
        self.alert_service.set_sound_enabled(self.config.eye_sound_alert_enabled)
        self.alert_service.subscribe(lambda item: self.alert_added.emit(item))
        self.privacy_service = PrivacyService()
        self.report_service = ReportService()
        self.export_service = ExportService(self.report_service)

        self.eye_detector = EyeDetector(
            closure_threshold_sec=self.config.eye_closure_threshold_sec,
            ear_threshold=self.config.ear_threshold,
        )
        self.movement_detector = MovementDetector(
            min_visibility=self.config.pose_min_visibility,
            body_movement_threshold=self.config.body_movement_threshold,
            head_movement_threshold=self.config.head_movement_threshold,
            posture_change_cooldown_sec=self.config.posture_change_cooldown_sec,
        )

        # Active source selection (restore last uploaded video if still valid)
        self._selected_source = self._restore_initial_source()
        self._cached_cameras: Optional[List[CameraSourceInfo]] = None
        self._monitoring_active = False
        self._audio_active = False
        self._is_shut_down = False
        self._last_calibration: Optional[CalibrationResult] = None
        self._last_high_noise_alert_ts: float = -30.0
        self._last_poor_lighting_alert_ts: float = -30.0
        self._last_completed_session: Optional[SessionRecord] = None

        # Managed worker threads
        self._camera_thread: Optional[QThread] = None
        self._camera_worker: Optional[CameraWorker] = None

        self._processor_thread: Optional[QThread] = None
        self._processor_worker: Optional[VideoProcessorWorker] = None

        self._audio_thread: Optional[QThread] = None
        self._audio_worker: Optional[NoiseMonitorWorker] = None

        self._calibration_thread: Optional[QThread] = None
        self._calibration_worker: Optional[CalibrationWorker] = None

        # Periodic UI sync timer (duration + analytics snapshot)
        self._ui_timer = QTimer(self)
        self._ui_timer.setInterval(500)
        self._ui_timer.timeout.connect(self._on_ui_tick)
        self._ui_timer.start()

    def _restore_initial_source(self) -> CameraSourceInfo:
        if self.config.camera_source_type == "video" and self.config.last_uploaded_video:
            candidate = Path(self.config.last_uploaded_video)
            if not candidate.is_absolute():
                candidate = self.config.resolve_uploaded_videos_dir() / candidate
            ok, _ = validate_video_file(candidate)
            if ok:
                return CameraSourceInfo(
                    source_type="video",
                    label=f"Recorded Video: {candidate.name}",
                    location=str(candidate.resolve()),
                )
            logger.warning("Previously selected video file is missing or invalid (%s); reverting to webcam.", candidate)

        if self.config.camera_source_type == "stream" and self.config.mobile_stream_url:
            ok, _ = validate_stream_url(self.config.mobile_stream_url)
            if ok:
                return CameraSourceInfo(
                    source_type="stream",
                    label=f"Mobile Stream ({self.config.mobile_stream_url})",
                    location=self.config.mobile_stream_url,
                )

        return CameraSourceInfo(
            source_type="webcam",
            label=f"Laptop / USB Webcam #{self.config.camera_index}",
            camera_index=self.config.camera_index,
        )

    # ------------------------------------------------------------------
    # Properties & Hardware Discovery
    # ------------------------------------------------------------------
    @property
    def selected_source(self) -> CameraSourceInfo:
        return self._selected_source

    @property
    def is_monitoring(self) -> bool:
        return self._monitoring_active

    @property
    def is_audio_monitoring(self) -> bool:
        return self._audio_active

    @property
    def last_calibration(self) -> Optional[CalibrationResult]:
        return self._last_calibration

    @property
    def last_completed_session(self) -> Optional[SessionRecord]:
        return self._last_completed_session

    def discover_cameras(self, force_refresh: bool = False) -> List[CameraSourceInfo]:
        if force_refresh or self._cached_cameras is None:
            self._cached_cameras = probe_local_cameras(max_index=4)
        return list(self._cached_cameras)

    def discover_microphones(self) -> List[AudioInputDevice]:
        return list_audio_input_devices()

    def list_uploaded_videos(self) -> List[Path]:
        """List valid uploaded videos stored in the project's uploaded_videos folder."""
        folder = self.config.resolve_uploaded_videos_dir()
        if not folder.exists():
            return []
        videos = [
            p
            for p in folder.iterdir()
            if p.is_file() and p.suffix.lower() in SUPPORTED_VIDEO_EXTENSIONS and p.stat().st_size > 0
        ]
        return sorted(videos, key=lambda p: p.stat().st_mtime, reverse=True)

    def _persist_config(self) -> None:
        if self._config_path is not None:
            save_config(self.config, self._config_path)

    def select_webcam(self, index: int, label: Optional[str] = None) -> None:
        self.config.camera_index = int(index)
        self.config.camera_source_type = "webcam"
        self._selected_source = CameraSourceInfo(
            source_type="webcam",
            label=label or f"Laptop / USB Webcam #{index}",
            camera_index=int(index),
        )
        self._persist_config()
        self.camera_status_changed.emit("Selected", self._selected_source.label, "Auto")

    def select_mobile_stream(self, url: str) -> None:
        ok, msg = validate_stream_url(url)
        if not ok:
            raise ValidationError(msg)
        cleaned = url.strip()
        self.config.mobile_stream_url = cleaned
        self.config.camera_source_type = "stream"
        self._selected_source = CameraSourceInfo(
            source_type="stream",
            label=f"Mobile Stream ({cleaned})",
            location=cleaned,
        )
        self._persist_config()
        self.camera_status_changed.emit("Selected", self._selected_source.label, "Stream")

    def select_video_file(self, file_path: str) -> None:
        ok, msg = validate_video_file(file_path)
        if not ok:
            raise ValidationError(msg)
        path = Path(file_path).resolve()
        self.config.camera_source_type = "video"
        self.config.last_uploaded_video = str(path)
        self._selected_source = CameraSourceInfo(
            source_type="video",
            label=f"Recorded Video: {path.name}",
            location=str(path),
        )
        self._persist_config()
        self.camera_status_changed.emit("Selected", self._selected_source.label, "Video File")

    def upload_video_file(self, source_path: str | Path) -> Path:
        """Validate, verify readability, copy into uploaded_videos/, and select the video."""
        ok, msg = validate_video_file(source_path)
        if not ok:
            raise ValidationError(msg)

        src = Path(source_path).resolve()
        readable, read_msg, res_text = verify_video_readable(src)
        if not readable:
            raise CameraError(read_msg)

        dest_dir = self.config.resolve_uploaded_videos_dir().resolve()
        try:
            dest_dir.mkdir(parents=True, exist_ok=True)
        except Exception as exc:
            raise ClassmateAIError(
                f"Cannot create uploaded_videos folder at '{dest_dir}': {exc}",
                category="Storage Error",
            ) from exc

        if src.parent == dest_dir:
            target_path = src
        else:
            file_mb = src.stat().st_size / (1024 * 1024)
            space_ok, free_mb = has_sufficient_disk_space(dest_dir, min_free_mb=int(file_mb) + 20)
            if not space_ok:
                raise DiskSpaceError(
                    f"Not enough disk space ({free_mb:.1f} MB free) to copy '{src.name}' ({file_mb:.1f} MB)."
                )

            target_path = self._build_unique_video_dest(dest_dir, src.name)
            try:
                shutil.copy2(str(src), str(target_path))
            except Exception as exc:
                if target_path.exists():
                    try:
                        target_path.unlink()
                    except Exception:
                        pass
                raise ClassmateAIError(
                    f"Failed copying '{src.name}' into '{dest_dir}': {exc}",
                    category="Storage Error",
                ) from exc

            if not target_path.exists() or target_path.stat().st_size == 0:
                raise ClassmateAIError(
                    f"Copied video '{target_path.name}' is missing or empty after copy.",
                    category="Storage Error",
                )

            copied_ok, copied_msg, _ = verify_video_readable(target_path)
            if not copied_ok:
                raise CameraError(f"Copied video could not be opened: {copied_msg}")

        self.select_video_file(str(target_path))
        self.camera_status_changed.emit("Selected", self._selected_source.label, res_text)
        logger.info("Uploaded video stored at %s", target_path)
        return target_path

    @staticmethod
    def _build_unique_video_dest(dest_dir: Path, filename: str) -> Path:
        candidate = dest_dir / filename
        if not candidate.exists():
            return candidate
        stem = Path(filename).stem
        suffix = Path(filename).suffix
        counter = 1
        while True:
            alt = dest_dir / f"{stem}_{counter}{suffix}"
            if not alt.exists():
                return alt
            counter += 1

    def get_video_preview_frame(self, file_path: str | Path) -> Tuple[Optional[np.ndarray], str]:
        """Load first frame of selected video for immediate preview without starting full session."""
        return read_video_preview_frame(file_path)

    # ------------------------------------------------------------------
    # Settings Update
    # ------------------------------------------------------------------
    def update_config(self, new_config: AppConfig) -> None:
        self.config = new_config
        self.config.ensure_directories()
        self._persist_config()
        self.alert_service.set_sound_enabled(self.config.eye_sound_alert_enabled)
        self.eye_detector.tracker.update_thresholds(
            self.config.eye_closure_threshold_sec,
            self.config.ear_threshold,
        )
        self.movement_detector.min_visibility = self.config.pose_min_visibility
        self.movement_detector.tracker.body_movement_threshold = self.config.body_movement_threshold
        self.movement_detector.tracker.head_movement_threshold = self.config.head_movement_threshold
        self.movement_detector.tracker.posture_change_cooldown_sec = self.config.posture_change_cooldown_sec
        if self._audio_worker is not None:
            self._audio_worker.update_calibration(
                self.config.noise_baseline_rms,
                self.config.noise_moderate_ratio,
                self.config.noise_high_ratio,
                self.config.noise_moderate_abs,
                self.config.noise_high_abs,
            )

    # ------------------------------------------------------------------
    # Calibration (7-Step Automated Sequence)
    # ------------------------------------------------------------------
    def start_calibration(self) -> None:
        if _is_qt_obj_valid(self._calibration_thread) and self._calibration_thread is not None:
            try:
                if self._calibration_thread.isRunning():
                    return
            except RuntimeError:
                self._clear_thread_ref("calibration")

        # Stop active monitoring stream cleanly before probing hardware
        if self._monitoring_active:
            self.stop_monitoring()

        if self.session_manager.state in {SessionState.IDLE, SessionState.COMPLETED, SessionState.ERROR, SessionState.READY}:
            self.session_manager.begin_calibration()
            self.session_state_changed.emit(self.session_manager.state.value)

        thread = QThread(self)
        worker = CalibrationWorker(
            source=self._selected_source,
            config=self.config,
            eye_detector=self.eye_detector,
            movement_detector=self.movement_detector,
        )
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.step_progress.connect(self.calibration_progress.emit)
        worker.completed.connect(self._on_calibration_completed)
        worker.finished.connect(thread.quit)
        worker.finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(lambda: self._clear_thread_ref("calibration"))

        self._calibration_thread = thread
        self._calibration_worker = worker
        thread.start()

    def _on_calibration_completed(self, result: CalibrationResult) -> None:
        self._last_calibration = result
        if result.microphone_status != "Failed":
            self.config.noise_baseline_rms = result.measured_noise_baseline
            self._persist_config()

        for warn in result.warnings:
            self.alert_service.emit_alert(
                AlertCategory.CALIBRATION,
                AlertSeverity.WARNING,
                "Calibration Warning",
                warn,
                play_sound=False,
            )

        if result.can_start_session:
            source_mode = self._source_mode_label()
            is_demo = self._selected_source.source_type == "video"
            if self.session_manager.state == SessionState.CALIBRATING:
                self.session_manager.mark_ready(result.overall_status, source_mode=source_mode, is_demo=is_demo)
        else:
            if self.session_manager.state == SessionState.CALIBRATING:
                self.session_manager.fail_session("Calibration failed: no working camera or microphone input.")

        self.session_state_changed.emit(self.session_manager.state.value)
        self.calibration_finished.emit(result)

    # ------------------------------------------------------------------
    # Live Video & Audio Monitoring Workers
    # ------------------------------------------------------------------
    def start_monitoring(self, restart: bool = False) -> None:
        """Start camera/video capture, AI processing worker, and audio intensity worker."""
        if self._monitoring_active:
            if not restart:
                return
            self.stop_monitoring()
        else:
            # Ensure any lingering background threads from a finished video are stopped
            self._stop_worker_threads(emit_disconnected=False)

        self._ensure_detectors_initialized()

        # 1. Start VideoProcessorWorker
        proc_thread = QThread(self)
        proc_worker = VideoProcessorWorker(
            eye_detector=self.eye_detector,
            movement_detector=self.movement_detector,
            min_brightness=self.config.lighting_min_brightness,
            max_brightness=self.config.lighting_max_brightness,
            process_every_n_frames=self.config.process_every_n_frames,
        )
        proc_worker.moveToThread(proc_thread)
        proc_thread.started.connect(proc_worker.run)
        proc_worker.frame_processed.connect(self._on_frame_processed)
        proc_worker.error_occurred.connect(self._on_processing_error)
        proc_worker.finished.connect(proc_thread.quit)
        proc_worker.finished.connect(proc_worker.deleteLater)
        proc_thread.finished.connect(proc_thread.deleteLater)
        proc_thread.finished.connect(lambda: self._clear_thread_ref("processor"))

        self._processor_thread = proc_thread
        self._processor_worker = proc_worker
        proc_thread.start()

        # 2. Start CameraWorker
        cam_thread = QThread(self)
        cam_worker = CameraWorker(
            source=self._selected_source,
            target_width=self.config.frame_width,
            target_height=self.config.frame_height,
            target_fps=self.config.target_fps,
        )
        cam_worker.moveToThread(cam_thread)
        cam_thread.started.connect(cam_worker.run)
        cam_worker.frame_captured.connect(proc_worker.submit_frame, Qt.ConnectionType.DirectConnection)
        cam_worker.connected.connect(lambda lbl, res: self.camera_status_changed.emit("Connected", lbl, res))
        cam_worker.status_changed.connect(
            lambda st: self.camera_status_changed.emit(st, self._selected_source.label, self._selected_source.resolution)
        )
        cam_worker.error_occurred.connect(self._on_camera_error)
        cam_worker.video_completed.connect(self._on_video_playback_completed)
        cam_worker.finished.connect(cam_thread.quit)
        cam_worker.finished.connect(cam_worker.deleteLater)
        cam_thread.finished.connect(cam_thread.deleteLater)
        cam_thread.finished.connect(lambda: self._clear_thread_ref("camera"))

        self._camera_thread = cam_thread
        self._camera_worker = cam_worker
        cam_thread.start()
        self._monitoring_active = True

        # 3. Start NoiseMonitorWorker
        self.start_audio_monitoring()

    def _safe_stop_thread(
        self,
        thread: Optional[QThread],
        worker: Optional[object],
        timeout_ms: int = 3000,
    ) -> None:
        if worker is not None and _is_qt_obj_valid(worker if isinstance(worker, QObject) else None):
            try:
                stop_fn = getattr(worker, "stop", None)
                if callable(stop_fn):
                    stop_fn()
            except RuntimeError:
                pass

        if thread is not None and _is_qt_obj_valid(thread):
            try:
                if thread.isRunning():
                    thread.quit()
                    thread.wait(timeout_ms)
            except RuntimeError:
                pass

    def _stop_worker_threads(self, emit_disconnected: bool = True) -> None:
        self._safe_stop_thread(self._camera_thread, self._camera_worker, 3000)
        self._safe_stop_thread(self._processor_thread, self._processor_worker, 3000)
        self.stop_audio_monitoring()
        self._monitoring_active = False
        if emit_disconnected:
            self.camera_status_changed.emit(
                "Disconnected",
                self._selected_source.label,
                self._selected_source.resolution,
            )

    def stop_monitoring(self) -> None:
        """Stop camera, processing, and audio workers safely and release devices."""
        self._stop_worker_threads(emit_disconnected=True)

    def start_audio_monitoring(self) -> None:
        if self._audio_active:
            return
        audio_thread = QThread(self)
        audio_worker = NoiseMonitorWorker(
            device_index=self.config.mic_device_index,
            sample_rate=self.config.audio_sample_rate,
            baseline_rms=self.config.noise_baseline_rms,
            moderate_ratio=self.config.noise_moderate_ratio,
            high_ratio=self.config.noise_high_ratio,
            moderate_abs=self.config.noise_moderate_abs,
            high_abs=self.config.noise_high_abs,
        )
        audio_worker.moveToThread(audio_thread)
        audio_thread.started.connect(audio_worker.run)
        audio_worker.sample_ready.connect(self._on_noise_sample)
        audio_worker.status_changed.connect(self.mic_status_changed.emit)
        audio_worker.error_occurred.connect(self._on_audio_error)
        audio_worker.finished.connect(audio_thread.quit)
        audio_worker.finished.connect(audio_worker.deleteLater)
        audio_thread.finished.connect(audio_thread.deleteLater)
        audio_thread.finished.connect(lambda: self._clear_thread_ref("audio"))

        self._audio_thread = audio_thread
        self._audio_worker = audio_worker
        audio_thread.start()
        self._audio_active = True

    def stop_audio_monitoring(self) -> None:
        self._safe_stop_thread(self._audio_thread, self._audio_worker, 2500)
        self._audio_active = False

    def _ensure_detectors_initialized(self) -> None:
        if not self.eye_detector.is_available:
            try:
                self.eye_detector.initialize()
            except Exception as exc:
                self.error_handler.handle(exc, context="EyeDetector")
        if not self.movement_detector.is_available:
            try:
                self.movement_detector.initialize()
            except Exception as exc:
                self.error_handler.handle(exc, context="MovementDetector")

    # ------------------------------------------------------------------
    # Session Controls
    # ------------------------------------------------------------------
    def start_session(self, consent_confirmed: bool, is_demo: Optional[bool] = None) -> None:
        """Start a monitoring session; enforces READY state and consent."""
        if not consent_confirmed:
            raise ValidationError("Privacy & consent notice must be confirmed before starting a session.")

        if self.session_manager.state != SessionState.READY:
            raise ValidationError(
                "Run calibration checks (Calibration -> Ready) before starting a session."
            )

        self.analytics.reset()
        self.eye_detector.reset()
        self.movement_detector.reset()
        demo_flag = (self._selected_source.source_type == "video") if is_demo is None else bool(is_demo)
        self.session_manager.start_session(
            now_monotonic=time.monotonic(),
            consent_confirmed=True,
            source_mode=self._source_mode_label(),
            is_demo=demo_flag,
        )
        self.session_state_changed.emit(self.session_manager.state.value)
        if not self._monitoring_active:
            self.start_monitoring()
        elif self._camera_worker is not None:
            self._camera_worker.set_paused(False)

    def pause_session(self) -> None:
        self.session_manager.pause_session(time.monotonic())
        if self._camera_worker is not None:
            self._camera_worker.set_paused(True)
        self.session_state_changed.emit(self.session_manager.state.value)

    def resume_session(self) -> None:
        self.session_manager.resume_session(time.monotonic())
        if self._camera_worker is not None:
            self._camera_worker.set_paused(False)
        self.session_state_changed.emit(self.session_manager.state.value)

    def end_session(self) -> Optional[SessionRecord]:
        """Finalize active session, persist aggregate summary, export reports, and purge buffers."""
        if self.session_manager.state not in {SessionState.RUNNING, SessionState.PAUSED}:
            raise ValidationError("No active RUNNING or PAUSED session to end.")

        now_mono = time.monotonic()
        self.session_manager.begin_stopping(now_mono)
        self.session_state_changed.emit(self.session_manager.state.value)

        self.stop_monitoring()

        duration_sec = self.session_manager.get_active_duration(now_mono)
        ctx = self.session_manager.complete_session()
        record = self.analytics.build_session_record(ctx, duration_sec)
        saved_record = self.db.insert_session(record)
        self._last_completed_session = saved_record

        # Automatic report generation at session end if configured
        out_dir = self.config.resolve_reports_dir()
        if self.config.auto_export_pdf:
            try:
                self.export_service.export_pdf(saved_record, output_dir=out_dir)
                self.reports_changed.emit()
            except Exception as exc:
                self.error_handler.handle(exc, context="Auto PDF Export")
        if self.config.auto_export_excel:
            try:
                self.export_service.export_excel(saved_record, output_dir=out_dir)
                self.reports_changed.emit()
            except Exception as exc:
                self.error_handler.handle(exc, context="Auto Excel Export")

        # Purge temporary in-memory buffers per privacy policy
        self.privacy_service.purge_buffers(*self.analytics.ephemeral_buffers)
        self.session_state_changed.emit(self.session_manager.state.value)
        self.history_changed.emit()
        self.analytics_updated.emit(self.analytics.get_snapshot())
        return saved_record

    # ------------------------------------------------------------------
    # Worker Signal Slots (Executed on Main Thread via Queued Connection)
    # ------------------------------------------------------------------
    def _on_frame_processed(self, output: ProcessedFrameOutput) -> None:
        accumulate = self.session_manager.is_accumulating
        elapsed = self.session_manager.get_active_duration(time.monotonic())

        self.analytics.record_movement(output.movement_result, elapsed, accumulate)
        self.analytics.record_eye_activity(output.eye_result, accumulate)

        if accumulate and output.eye_result.threshold_event_triggered:
            self.alert_service.notify_prolonged_eye_closure(
                output.eye_result.current_closure_streak_sec
            )

        if accumulate and output.lighting_status.startswith("Poor"):
            now = time.monotonic()
            if now - self._last_poor_lighting_alert_ts >= 30.0:
                self._last_poor_lighting_alert_ts = now
                self.alert_service.emit_alert(
                    AlertCategory.CALIBRATION,
                    AlertSeverity.WARNING,
                    "Poor Lighting Condition",
                    f"Frame lighting reported '{output.lighting_status}' (brightness {output.brightness:.0f}/255).",
                    play_sound=False,
                )

        self.frame_ready.emit(output)

    def _on_noise_sample(self, sample: NoiseSample) -> None:
        accumulate = self.session_manager.is_accumulating
        elapsed = self.session_manager.get_active_duration(time.monotonic())
        self.analytics.record_noise(sample, elapsed, accumulate)

        if accumulate and sample.level == "HIGH":
            now = time.monotonic()
            if now - self._last_high_noise_alert_ts >= 10.0:
                self._last_high_noise_alert_ts = now
                self.alert_service.notify_high_noise(sample.normalized_index)

    def _on_camera_error(self, message: str) -> None:
        self._stop_worker_threads(emit_disconnected=False)
        self.camera_status_changed.emit("Error", self._selected_source.label, self._selected_source.resolution)
        self.alert_service.emit_alert(
            AlertCategory.CAMERA,
            AlertSeverity.CRITICAL,
            "Camera Error",
            message,
            play_sound=False,
        )
        self.error_banner.emit("Camera Error", message)

    def _on_audio_error(self, message: str) -> None:
        self._audio_active = False
        self.alert_service.emit_alert(
            AlertCategory.MICROPHONE,
            AlertSeverity.WARNING,
            "Microphone Unavailable",
            message,
            play_sound=False,
        )

    def _on_processing_error(self, message: str) -> None:
        self.alert_service.emit_alert(
            AlertCategory.SYSTEM,
            AlertSeverity.CRITICAL,
            "Processing Error",
            message,
            play_sound=False,
        )
        self.error_banner.emit("Processing Error", message)

    def _on_video_playback_completed(self) -> None:
        self._stop_worker_threads(emit_disconnected=False)
        self.camera_status_changed.emit("Playback Completed", self._selected_source.label, self._selected_source.resolution)
        self.alert_service.emit_alert(
            AlertCategory.CAMERA,
            AlertSeverity.INFO,
            "Recorded Video Completed",
            "Playback of uploaded video file reached the end.",
            play_sound=False,
        )

    def _on_ui_tick(self) -> None:
        dur = self.session_manager.get_active_duration(time.monotonic())
        self.duration_tick.emit(format_duration(dur))
        self.analytics_updated.emit(self.analytics.get_snapshot())

    def _on_handled_error(self, record: ErrorRecord) -> None:
        self.alert_service.emit_alert(
            AlertCategory.SYSTEM,
            AlertSeverity.WARNING if record.recoverable else AlertSeverity.CRITICAL,
            record.category,
            record.message,
            play_sound=False,
        )
        self.error_banner.emit(record.category, record.message)

    def _source_mode_label(self) -> str:
        mapping = {
            "webcam": "Live Webcam",
            "stream": "Mobile Stream",
            "video": "Recorded Video",
        }
        return mapping.get(self._selected_source.source_type, "Live Camera")

    def _clear_thread_ref(self, name: str) -> None:
        if name == "camera":
            self._camera_thread = None
            self._camera_worker = None
        elif name == "processor":
            self._processor_thread = None
            self._processor_worker = None
        elif name == "audio":
            self._audio_thread = None
            self._audio_worker = None
        elif name == "calibration":
            self._calibration_thread = None
            self._calibration_worker = None

    # ------------------------------------------------------------------
    # Clean Shutdown
    # ------------------------------------------------------------------
    def shutdown(self) -> None:
        """Stop timers, workers, and hardware detectors cleanly on application exit."""
        if self._is_shut_down:
            return
        self._is_shut_down = True
        logger.info("Shutting down AppStateManager...")
        self._ui_timer.stop()

        self._safe_stop_thread(self._calibration_thread, None, 2000)
        self._stop_worker_threads(emit_disconnected=False)

        self.eye_detector.close()
        self.movement_detector.close()
        self.privacy_service.purge_buffers(*self.analytics.ephemeral_buffers)
        logger.info("Shutdown complete.")
