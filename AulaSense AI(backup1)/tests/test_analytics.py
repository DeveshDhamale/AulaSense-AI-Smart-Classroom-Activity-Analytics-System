"""Unit tests for AnalyticsEngine, EyeActivityTracker, MovementTracker, and Noise classification."""

from __future__ import annotations

import pytest

from core.analytics_engine import AnalyticsEngine, MovementFrameResult, NoiseSample
from core.eye_detector import EyeActivityTracker, compute_ear
from core.movement_detector import MovementTracker, classify_posture_from_landmarks
from core.noise_monitor import classify_noise_level
from core.session_manager import ActiveSessionContext


def test_compute_ear_open_vs_closed() -> None:
    open_eye = [(0.0, 0.0), (0.3, 0.25), (0.7, 0.25), (1.0, 0.0), (0.7, -0.25), (0.3, -0.25)]
    closed_eye = [(0.0, 0.0), (0.3, 0.03), (0.7, 0.03), (1.0, 0.0), (0.7, -0.03), (0.3, -0.03)]
    assert compute_ear(open_eye) > 0.40
    assert compute_ear(closed_eye) < 0.10


def test_eye_tracker_pause_reset_and_10s_threshold() -> None:
    tracker = EyeActivityTracker(closure_threshold_sec=10.0, ear_threshold=0.21)

    # Start open at t=0
    res0 = tracker.update(0.0, face_visible=True, ear=0.30)
    assert res0.status_label == "Eyes Open"

    # Closed from t=1 to t=5 (4s closed)
    for t in range(1, 6):
        res = tracker.update(float(t), face_visible=True, ear=0.14)
        assert res.threshold_event_triggered is False
    assert res.current_closure_streak_sec == pytest.approx(5.0)  # t=0->1 was closed (dt=1) => 5s

    # Face disappears at t=6..7 -> timer pauses without resetting or triggering
    res_hidden = tracker.update(6.0, face_visible=False, ear=None)
    assert res_hidden.status_label == "Face Not Reliably Visible"
    assert res_hidden.current_closure_streak_sec == pytest.approx(5.0)
    assert res_hidden.threshold_event_triggered is False

    # Face returns closed -> continues from 5s and crosses 10s
    triggered_count = 0
    for t in range(7, 15):
        res = tracker.update(float(t), face_visible=True, ear=0.14)
        if res.threshold_event_triggered:
            triggered_count += 1
    assert triggered_count == 1
    assert res.status_label == "Prolonged Eye Closure Detected"

    # Opening eyes resets streak cleanly
    res_open = tracker.update(15.0, face_visible=True, ear=0.29)
    assert res_open.current_closure_streak_sec == 0.0
    assert res_open.status_label == "Eyes Open"


def test_posture_classification_and_movement_tracker() -> None:
    assert (
        classify_posture_from_landmarks(
            shoulders_mid=(0.5, 0.2),
            hips_mid=(0.5, 0.5),
            knees_mid=None,
            shoulders_visible=True,
            hips_visible=True,
            knees_visible=False,
        )
        == "Insufficient visibility"
    )
    assert (
        classify_posture_from_landmarks(
            shoulders_mid=(0.5, 0.2),
            hips_mid=(0.5, 0.5),
            knees_mid=(0.5, 0.65),
            shoulders_visible=True,
            hips_visible=True,
            knees_visible=True,
        )
        == "Sitting"
    )
    assert (
        classify_posture_from_landmarks(
            shoulders_mid=(0.5, 0.2),
            hips_mid=(0.5, 0.5),
            knees_mid=(0.5, 0.80),
            shoulders_visible=True,
            hips_visible=True,
            knees_visible=True,
        )
        == "Standing"
    )

    mt = MovementTracker(body_movement_threshold=0.03, head_movement_threshold=0.02, posture_change_cooldown_sec=1.0)
    r1 = mt.update(0.0, "Sitting", (0.5, 0.1), (0.5, 0.2))
    assert r1.posture_changed is False
    r2 = mt.update(2.0, "Standing", (0.55, 0.1), (0.56, 0.2))
    assert r2.head_moved is True
    assert r2.body_moved is True
    assert r2.posture_changed is True


def test_noise_classification_levels() -> None:
    lvl_low, _ = classify_noise_level(0.006, baseline_rms=0.005)
    lvl_mod, _ = classify_noise_level(0.035, baseline_rms=0.005)
    lvl_high, _ = classify_noise_level(0.120, baseline_rms=0.005)
    assert lvl_low == "LOW"
    assert lvl_mod == "MODERATE"
    assert lvl_high == "HIGH"


def test_analytics_engine_respects_accumulate_flag() -> None:
    engine = AnalyticsEngine()
    engine.record_movement(MovementFrameResult(posture="Sitting", head_moved=True), elapsed_sec=1.0, accumulate=False)
    assert engine.sitting_observation == 0
    assert engine.head_movement_count == 0
    assert engine.current_posture == "Sitting"

    engine.record_movement(MovementFrameResult(posture="Sitting", head_moved=True), elapsed_sec=2.0, accumulate=True)
    engine.record_noise(NoiseSample(level="MODERATE", relative_rms=0.04, normalized_index=4.5, duration_sec=2.5), 2.0, True)
    snap = engine.get_snapshot()
    assert snap.sitting_observation == 1
    assert snap.head_movement_count == 1
    assert snap.moderate_noise_duration == pytest.approx(2.5)

    ctx = ActiveSessionContext(start_time="10:00:00", end_time="10:00:10", calibration_status="Ready")
    rec = engine.build_session_record(ctx, duration_seconds=10.0)
    assert rec.sitting_observation == 1
    assert rec.moderate_noise_duration == pytest.approx(2.5)
