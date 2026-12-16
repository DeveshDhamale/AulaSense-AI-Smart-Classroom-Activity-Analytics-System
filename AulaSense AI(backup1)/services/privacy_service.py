"""Privacy policy enforcement and buffer sanitization service."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, MutableSequence

from utils.logger import get_logger

logger = get_logger("privacy_service")


@dataclass(frozen=True)
class PrivacyStatus:
    """Read-only summary of active offline privacy guarantees."""

    offline_mode: bool = True
    raw_video_saved: bool = False
    raw_audio_saved: bool = False
    speech_recognition_enabled: bool = False
    student_identification_enabled: bool = False
    individual_timestamps_saved: bool = False


class PrivacyService:
    """Enforces consent notice text and clears ephemeral in-memory processing buffers."""

    CONSENT_TITLE = "Privacy & Consent Notice — AulaSense AI"
    CONSENT_TEXT = (
        "AulaSense AI operates 100% locally and offline for transparent, consent-based "
        "classroom activity demonstrations.\n\n"
        "What this application processes in memory:\n"
        "• Temporary camera frames for aggregate posture, movement, and eye-closure duration checks.\n"
        "• Temporary microphone sound intensity (RMS energy) classified into LOW / MODERATE / HIGH.\n\n"
        "What this application NEVER stores or transmits:\n"
        "• No raw video frames or recordings are permanently saved.\n"
        "• No raw audio or classroom conversations are recorded or transcribed.\n"
        "• No student identities, face images, or biometric templates are stored.\n"
        "• No cloud uploads or external analytics connections are used.\n\n"
        "Only aggregate numerical session summaries are stored in the local SQLite database. "
        "Confirm that participating individuals have provided consent before starting monitoring."
    )

    LIMITATIONS_TEXT = (
        "Activity analytics reflect aggregate, observable posture, movement, eye-closure duration, "
        "and relative sound intensity under current camera/microphone visibility and lighting conditions. "
        "Measurements do not infer attention, learning, sleep confirmation, or individual identities."
    )

    def get_status(self) -> PrivacyStatus:
        return PrivacyStatus()

    def purge_buffers(self, *buffers: Any) -> None:
        """Clear in-memory temporary buffers at session end."""
        cleared = 0
        for buf in buffers:
            if isinstance(buf, MutableSequence) or hasattr(buf, "clear"):
                try:
                    buf.clear()
                    cleared += 1
                except Exception as exc:
                    logger.warning("Failed clearing ephemeral buffer: %s", exc)
        logger.info("Purged %d temporary in-memory processing buffers.", cleared)
