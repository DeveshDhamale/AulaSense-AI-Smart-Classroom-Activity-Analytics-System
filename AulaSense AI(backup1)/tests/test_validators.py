"""Unit tests for input and configuration validators."""

from __future__ import annotations

from pathlib import Path

from utils.validators import (
    validate_camera_index,
    validate_date_string,
    validate_ear_threshold,
    validate_eye_threshold,
    validate_noise_thresholds,
    validate_stream_url,
    validate_video_file,
)


def test_validate_video_file(tmp_path: Path) -> None:
    empty_mp4 = tmp_path / "empty.mp4"
    empty_mp4.write_bytes(b"")
    ok, _ = validate_video_file(empty_mp4)
    assert ok is False

    bad_ext = tmp_path / "notes.txt"
    bad_ext.write_text("hello", encoding="utf-8")
    ok, _ = validate_video_file(bad_ext)
    assert ok is False

    valid_mp4 = tmp_path / "sample.mp4"
    valid_mp4.write_bytes(b"fake_video_bytes")
    ok, _ = validate_video_file(valid_mp4)
    assert ok is True


def test_validate_stream_url() -> None:
    assert validate_stream_url("http://192.168.1.50:8080/video")[0] is True
    assert validate_stream_url("rtsp://192.168.1.50:8554/live")[0] is True
    assert validate_stream_url("ftp://192.168.1.50/file")[0] is False
    assert validate_stream_url("")[0] is False


def test_validate_thresholds_and_dates() -> None:
    assert validate_camera_index(0)[0] is True
    assert validate_camera_index(-1)[0] is False
    assert validate_eye_threshold(10.0)[0] is True
    assert validate_eye_threshold(0.5)[0] is False
    assert validate_ear_threshold(0.21)[0] is True
    assert validate_ear_threshold(0.80)[0] is False
    assert validate_noise_thresholds(0.02, 0.08)[0] is True
    assert validate_noise_thresholds(0.10, 0.05)[0] is False
    assert validate_date_string("2026-12-10")[0] is True
    assert validate_date_string("2026-99-99")[0] is False
