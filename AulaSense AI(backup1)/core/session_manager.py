"""Session lifecycle state machine for CLASSMATE AI."""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Dict, Optional, Set

from utils.error_handler import ValidationError
from utils.logger import get_logger

logger = get_logger("session_manager")


class SessionState(str, Enum):
    """Valid states for a classroom monitoring session."""

    IDLE = "IDLE"
    CALIBRATING = "CALIBRATING"
    READY = "READY"
    RUNNING = "RUNNING"
    PAUSED = "PAUSED"
    STOPPING = "STOPPING"
    COMPLETED = "COMPLETED"
    ERROR = "ERROR"


VALID_TRANSITIONS: Dict[SessionState, Set[SessionState]] = {
    SessionState.IDLE: {SessionState.CALIBRATING, SessionState.READY, SessionState.ERROR},
    SessionState.CALIBRATING: {SessionState.READY, SessionState.ERROR, SessionState.IDLE},
    SessionState.READY: {SessionState.RUNNING, SessionState.CALIBRATING, SessionState.IDLE, SessionState.ERROR},
    SessionState.RUNNING: {SessionState.PAUSED, SessionState.STOPPING, SessionState.ERROR},
    SessionState.PAUSED: {SessionState.RUNNING, SessionState.STOPPING, SessionState.ERROR},
    SessionState.STOPPING: {SessionState.COMPLETED, SessionState.ERROR},
    SessionState.COMPLETED: {SessionState.IDLE, SessionState.CALIBRATING},
    SessionState.ERROR: {SessionState.IDLE, SessionState.CALIBRATING},
}


@dataclass
class ActiveSessionContext:
    """In-memory metadata for the active session."""

    session_uid: str = field(default_factory=lambda: f"SES-{uuid.uuid4().hex[:8].upper()}")
    session_date: str = field(default_factory=lambda: datetime.now().strftime("%Y-%m-%d"))
    start_time: Optional[str] = None
    end_time: Optional[str] = None
    source_mode: str = "Live Camera"
    calibration_status: str = "Not Run"
    is_demo: bool = False
    consent_confirmed: bool = False
    finalized: bool = False
    active_seconds: float = 0.0
    _run_segment_start: Optional[float] = None


class SessionManager:
    """Enforces safe session state transitions and active-duration accounting."""

    def __init__(self) -> None:
        self._state: SessionState = SessionState.IDLE
        self._context: ActiveSessionContext = ActiveSessionContext()
        self._last_error: str = ""

    @property
    def state(self) -> SessionState:
        return self._state

    @property
    def context(self) -> ActiveSessionContext:
        return self._context

    @property
    def last_error(self) -> str:
        return self._last_error

    @property
    def is_accumulating(self) -> bool:
        """Metrics may only accumulate while the session is actively RUNNING."""
        return self._state == SessionState.RUNNING

    def can_transition(self, target: SessionState) -> bool:
        return target in VALID_TRANSITIONS.get(self._state, set())

    def _transition(self, target: SessionState) -> None:
        if not self.can_transition(target):
            raise ValidationError(
                f"Invalid session state transition: {self._state.value} -> {target.value}."
            )
        prev = self._state
        self._state = target
        logger.info("Session state transition: %s -> %s", prev.value, target.value)

    def reset_to_idle(self) -> None:
        """Reset session context for a fresh run."""
        if self._state in {SessionState.RUNNING, SessionState.PAUSED}:
            raise ValidationError("Stop the active session before resetting to IDLE.")
        if self._state != SessionState.IDLE:
            self._transition(SessionState.IDLE)
        self._context = ActiveSessionContext()
        self._last_error = ""

    def begin_calibration(self) -> None:
        """Move session into CALIBRATING state."""
        if self._state == SessionState.COMPLETED:
            self._context = ActiveSessionContext()
        self._transition(SessionState.CALIBRATING)

    def mark_ready(self, calibration_status: str, source_mode: str = "Live Camera", is_demo: bool = False) -> None:
        """Mark pre-session checks complete so session can start."""
        if self._state == SessionState.IDLE:
            # Allow explicit readiness transition only when checks were completed
            pass
        elif self._state not in {SessionState.CALIBRATING, SessionState.READY}:
            raise ValidationError(f"Cannot mark session READY from state {self._state.value}.")

        if self._state != SessionState.READY:
            self._transition(SessionState.READY)
        self._context.calibration_status = calibration_status
        self._context.source_mode = source_mode
        self._context.is_demo = is_demo

    def start_session(
        self,
        now_monotonic: float,
        consent_confirmed: bool = True,
        source_mode: Optional[str] = None,
        is_demo: Optional[bool] = None,
    ) -> ActiveSessionContext:
        """Start monitoring session from READY state only."""
        if not consent_confirmed:
            raise ValidationError("Monitoring consent must be acknowledged before starting a session.")
        if self._state != SessionState.READY:
            raise ValidationError(
                "Session cannot start before calibration/readiness checks complete (state must be READY)."
            )

        self._context.consent_confirmed = True
        if source_mode is not None:
            self._context.source_mode = source_mode
        if is_demo is not None:
            self._context.is_demo = is_demo

        now_dt = datetime.now()
        self._context.session_date = now_dt.strftime("%Y-%m-%d")
        self._context.start_time = now_dt.strftime("%H:%M:%S")
        self._context.end_time = None
        self._context.active_seconds = 0.0
        self._context.finalized = False
        self._context._run_segment_start = now_monotonic

        self._transition(SessionState.RUNNING)
        return self._context

    def pause_session(self, now_monotonic: float) -> None:
        """Pause a RUNNING session and freeze elapsed active time."""
        if self._state != SessionState.RUNNING:
            raise ValidationError("Only a RUNNING session can be paused.")
        if self._context._run_segment_start is not None:
            self._context.active_seconds += max(0.0, now_monotonic - self._context._run_segment_start)
            self._context._run_segment_start = None
        self._transition(SessionState.PAUSED)

    def resume_session(self, now_monotonic: float) -> None:
        """Resume a PAUSED session. Completed sessions cannot resume."""
        if self._state == SessionState.COMPLETED:
            raise ValidationError("A completed session cannot be resumed.")
        if self._state != SessionState.PAUSED:
            raise ValidationError("Only a PAUSED session can be resumed.")
        self._context._run_segment_start = now_monotonic
        self._transition(SessionState.RUNNING)

    def begin_stopping(self, now_monotonic: float) -> None:
        """Transition RUNNING or PAUSED session to STOPPING."""
        if self._state not in {SessionState.RUNNING, SessionState.PAUSED}:
            raise ValidationError("No active RUNNING or PAUSED session to stop.")
        if self._state == SessionState.RUNNING and self._context._run_segment_start is not None:
            self._context.active_seconds += max(0.0, now_monotonic - self._context._run_segment_start)
        self._context._run_segment_start = None
        self._transition(SessionState.STOPPING)

    def complete_session(self) -> ActiveSessionContext:
        """Finalize session exactly once and transition STOPPING -> COMPLETED."""
        if self._state != SessionState.STOPPING:
            raise ValidationError("Session must enter STOPPING before completing.")
        if self._context.finalized:
            raise ValidationError("Session is already finalized.")
        self._context.end_time = datetime.now().strftime("%H:%M:%S")
        self._context.finalized = True
        self._transition(SessionState.COMPLETED)
        return self._context

    def fail_session(self, reason: str, now_monotonic: Optional[float] = None) -> None:
        """Move session safely to ERROR state."""
        if self._state == SessionState.RUNNING and now_monotonic is not None and self._context._run_segment_start is not None:
            self._context.active_seconds += max(0.0, now_monotonic - self._context._run_segment_start)
            self._context._run_segment_start = None
        self._last_error = reason
        if self._state != SessionState.ERROR and self.can_transition(SessionState.ERROR):
            self._transition(SessionState.ERROR)

    def get_active_duration(self, now_monotonic: float) -> float:
        """Return active monitoring duration in seconds (excluding paused intervals)."""
        if self._state == SessionState.RUNNING and self._context._run_segment_start is not None:
            return self._context.active_seconds + max(0.0, now_monotonic - self._context._run_segment_start)
        return self._context.active_seconds
