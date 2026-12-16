"""Unit tests for SessionManager state machine and active-duration accounting."""

from __future__ import annotations

import pytest

from core.session_manager import SessionManager, SessionState
from utils.error_handler import ValidationError


def test_cannot_start_before_calibration() -> None:
    sm = SessionManager()
    assert sm.state == SessionState.IDLE
    with pytest.raises(ValidationError):
        sm.start_session(now_monotonic=10.0, consent_confirmed=True)


def test_cannot_start_without_consent() -> None:
    sm = SessionManager()
    sm.begin_calibration()
    sm.mark_ready("Ready")
    with pytest.raises(ValidationError):
        sm.start_session(now_monotonic=10.0, consent_confirmed=False)


def test_pause_resume_excludes_paused_duration_and_prevents_completed_resume() -> None:
    sm = SessionManager()
    sm.begin_calibration()
    sm.mark_ready("Ready", source_mode="Live Webcam", is_demo=False)

    sm.start_session(now_monotonic=100.0, consent_confirmed=True)
    assert sm.state == SessionState.RUNNING
    assert sm.is_accumulating is True
    assert sm.get_active_duration(110.0) == pytest.approx(10.0)

    sm.pause_session(110.0)
    assert sm.state == SessionState.PAUSED
    assert sm.is_accumulating is False
    # Time passes while paused -> duration must stay frozen at 10.0s
    assert sm.get_active_duration(150.0) == pytest.approx(10.0)

    sm.resume_session(150.0)
    assert sm.state == SessionState.RUNNING
    assert sm.get_active_duration(165.0) == pytest.approx(25.0)

    sm.begin_stopping(165.0)
    ctx = sm.complete_session()
    assert sm.state == SessionState.COMPLETED
    assert ctx.finalized is True
    assert ctx.active_seconds == pytest.approx(25.0)

    # Completed session cannot resume or finalize twice
    with pytest.raises(ValidationError):
        sm.resume_session(170.0)
    with pytest.raises(ValidationError):
        sm.complete_session()
