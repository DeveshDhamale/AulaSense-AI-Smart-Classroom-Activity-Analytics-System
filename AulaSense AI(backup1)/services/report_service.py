"""Report payload assembly and validation for PDF/Excel generation."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, List

from config import APP_NAME, APP_SUBTITLE, REPORTS_DIR
from database.models import SessionRecord
from services.privacy_service import PrivacyService
from utils.helpers import format_duration, has_sufficient_disk_space
from utils.error_handler import DiskSpaceError, ValidationError


@dataclass
class SessionReportData:
    """Structured, non-fabricated report payload derived strictly from a SessionRecord."""

    application_name: str
    session_id: str
    session_date: str
    start_time: str
    end_time: str
    duration_formatted: str
    duration_seconds: float
    source_mode: str
    data_origin_label: str
    calibration_status: str
    movement_summary: str
    sitting_observation: int
    standing_observation: int
    head_movement_count: int
    body_movement_count: int
    posture_change_count: int
    eye_event_count: int
    eye_closure_duration: float
    low_noise_duration: float
    moderate_noise_duration: float
    high_noise_duration: float
    noise_percentages: Dict[str, float]
    data_limitations: str
    generated_at: str


class ReportService:
    """Builds validated report payloads and resolves safe output paths."""

    def build_report_data(self, session: SessionRecord) -> SessionReportData:
        if session is None:
            raise ValidationError("No session selected for report generation.")

        origin_label = (
            "Demonstration / Staged Footage Session"
            if session.is_demo
            else "Live / Recorded Classroom Measurement Session"
        )
        return SessionReportData(
            application_name=f"{APP_NAME} — {APP_SUBTITLE}",
            session_id=session.session_uid,
            session_date=session.session_date,
            start_time=session.start_time,
            end_time=session.end_time,
            duration_formatted=format_duration(session.duration_seconds),
            duration_seconds=round(session.duration_seconds, 2),
            source_mode=session.source_mode,
            data_origin_label=origin_label,
            calibration_status=session.calibration_status,
            movement_summary=session.movement_summary,
            sitting_observation=session.sitting_observation,
            standing_observation=session.standing_observation,
            head_movement_count=session.head_movement_count,
            body_movement_count=session.body_movement_count,
            posture_change_count=session.posture_change_count,
            eye_event_count=session.eye_event_count,
            eye_closure_duration=round(session.eye_closure_duration, 2),
            low_noise_duration=round(session.low_noise_duration, 2),
            moderate_noise_duration=round(session.moderate_noise_duration, 2),
            high_noise_duration=round(session.high_noise_duration, 2),
            noise_percentages=session.noise_percentages(),
            data_limitations=PrivacyService.LIMITATIONS_TEXT,
            generated_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        )

    def resolve_output_path(
        self,
        session: SessionRecord,
        extension: str,
        output_dir: Path = REPORTS_DIR,
        custom_path: Path | None = None,
    ) -> Path:
        target = custom_path if custom_path is not None else output_dir / f"{session.session_uid}_report.{extension.lstrip('.')}"
        target.parent.mkdir(parents=True, exist_ok=True)
        ok, free_mb = has_sufficient_disk_space(target, min_free_mb=20)
        if not ok:
            raise DiskSpaceError(f"Insufficient disk space ({free_mb:.1f} MB free) to export report.")
        return target

    def list_generated_reports(self, output_dir: Path = REPORTS_DIR) -> List[Path]:
        """Return existing PDF/XLSX report files ordered by newest modification time."""
        if not output_dir.exists():
            return []
        files = [
            p for p in output_dir.iterdir()
            if p.is_file() and p.suffix.lower() in {".pdf", ".xlsx"}
        ]
        return sorted(files, key=lambda p: p.stat().st_mtime, reverse=True)
