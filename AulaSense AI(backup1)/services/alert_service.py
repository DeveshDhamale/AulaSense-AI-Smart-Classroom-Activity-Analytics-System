"""Alert management service for dashboard notifications and threshold rules."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Callable, List, Optional

from utils.helpers import play_alert_sound
from utils.logger import get_logger

logger = get_logger("alert_service")


class AlertSeverity(str, Enum):
    INFO = "INFO"
    WARNING = "WARNING"
    CRITICAL = "CRITICAL"


class AlertCategory(str, Enum):
    EYE_CLOSURE = "Eye Activity"
    HIGH_NOISE = "Noise Level"
    CAMERA = "Camera"
    MICROPHONE = "Microphone"
    CALIBRATION = "Calibration"
    SYSTEM = "System"


@dataclass(frozen=True)
class AlertItem:
    """Single UI alert entry (ephemeral; not permanently saved with individual timestamps)."""

    timestamp: str
    category: AlertCategory
    severity: AlertSeverity
    title: str
    message: str
    sound_played: bool = False


class AlertService:
    """Coordinates system, hardware, noise, and prolonged eye-closure notifications."""

    def __init__(self, max_items: int = 200) -> None:
        self._alerts: List[AlertItem] = []
        self._max_items = max_items
        self._listeners: List[Callable[[AlertItem], None]] = []
        self._sound_enabled: bool = True

    def set_sound_enabled(self, enabled: bool) -> None:
        self._sound_enabled = bool(enabled)

    def subscribe(self, listener: Callable[[AlertItem], None]) -> None:
        if listener not in self._listeners:
            self._listeners.append(listener)

    def get_alerts(self) -> List[AlertItem]:
        return list(self._alerts)

    def clear_alerts(self) -> None:
        self._alerts.clear()

    def emit_alert(
        self,
        category: AlertCategory,
        severity: AlertSeverity,
        title: str,
        message: str,
        play_sound: bool = False,
    ) -> AlertItem:
        """Create and dispatch an alert according to policy rules."""
        sound_played = False
        if play_sound and self._sound_enabled:
            sound_played = play_alert_sound()

        item = AlertItem(
            timestamp=datetime.now().strftime("%H:%M:%S"),
            category=category,
            severity=severity,
            title=title,
            message=message,
            sound_played=sound_played,
        )
        self._alerts.insert(0, item)
        if len(self._alerts) > self._max_items:
            self._alerts = self._alerts[: self._max_items]

        logger.info("Alert [%s/%s]: %s — %s", severity.value, category.value, title, message)
        for listener in self._listeners:
            try:
                listener(item)
            except Exception as exc:
                logger.warning("Alert listener failed: %s", exc)
        return item

    def notify_prolonged_eye_closure(self, duration_seconds: float) -> AlertItem:
        """Trigger dashboard alert + sound for prolonged eye closure (never labeled as sleeping)."""
        return self.emit_alert(
            category=AlertCategory.EYE_CLOSURE,
            severity=AlertSeverity.CRITICAL,
            title="Prolonged Eye Closure Detected",
            message=f"Continuous eye closure reached {duration_seconds:.1f}s threshold.",
            play_sound=True,
        )

    def notify_high_noise(self, relative_level: float) -> AlertItem:
        """Trigger dashboard indicator ONLY for high noise (no sound alert per policy)."""
        return self.emit_alert(
            category=AlertCategory.HIGH_NOISE,
            severity=AlertSeverity.WARNING,
            title="High Classroom Noise Level",
            message=f"Sound intensity reached HIGH level (relative index {relative_level:.2f}).",
            play_sound=False,
        )
