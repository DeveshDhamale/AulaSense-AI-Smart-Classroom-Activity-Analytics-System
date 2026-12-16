"""Unit tests for SQLite DatabaseManager and schema versioning."""

from __future__ import annotations

from pathlib import Path

import pytest

from config import SCHEMA_PATH
from database.db_manager import DatabaseManager
from database.models import SessionRecord
from utils.error_handler import DatabaseError


def test_database_initialization_and_version(tmp_path: Path) -> None:
    db_file = tmp_path / "test_classmate.db"
    db = DatabaseManager(db_path=db_file, schema_path=SCHEMA_PATH)
    assert db_file.exists()
    assert db.get_schema_version() == 1
    assert db.count_sessions() == 0


def test_insert_filter_and_delete_session(tmp_path: Path) -> None:
    db = DatabaseManager(db_path=tmp_path / "test.db", schema_path=SCHEMA_PATH)

    rec1 = SessionRecord(
        session_date="2026-12-10",
        start_time="09:00:00",
        end_time="09:15:00",
        duration_seconds=900.0,
        movement_summary="Sitting observed (100 obs vs 5 standing)",
        sitting_observation=100,
        standing_observation=5,
        head_movement_count=12,
        body_movement_count=4,
        posture_change_count=2,
        eye_event_count=1,
        eye_closure_duration=12.5,
        low_noise_duration=700.0,
        moderate_noise_duration=150.0,
        high_noise_duration=50.0,
        calibration_status="Ready",
        source_mode="Live Webcam",
        is_demo=False,
    )
    rec2 = SessionRecord(
        session_date="2026-12-09",
        start_time="14:00:00",
        end_time="14:05:00",
        duration_seconds=300.0,
        movement_summary="Insufficient posture visibility",
        calibration_status="Ready with Warnings",
        source_mode="Recorded Video",
        is_demo=True,
    )

    saved1 = db.insert_session(rec1)
    saved2 = db.insert_session(rec2)
    assert saved1.id is not None
    assert saved2.id is not None
    assert db.count_sessions() == 2

    by_date = db.list_sessions(date_filter="2026-12-10")
    assert len(by_date) == 1
    assert by_date[0].session_uid == saved1.session_uid

    by_source = db.list_sessions(source_filter="Recorded Video")
    assert len(by_source) == 1
    assert by_source[0].is_demo is True

    assert db.delete_session(saved1.id) is True
    assert db.count_sessions() == 1
    assert db.get_session_by_id(saved1.id) is None


def test_missing_schema_raises_database_error(tmp_path: Path) -> None:
    with pytest.raises(DatabaseError):
        DatabaseManager(db_path=tmp_path / "bad.db", schema_path=tmp_path / "missing.sql")
