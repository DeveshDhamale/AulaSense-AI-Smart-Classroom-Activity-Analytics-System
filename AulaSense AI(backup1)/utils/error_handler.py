"""Centralized exception types and error handling for CLASSMATE AI."""

from __future__ import annotations

import traceback
from dataclasses import dataclass
from datetime import datetime
from typing import Callable, Optional

from utils.logger import get_logger

logger = get_logger("error_handler")


class ClassmateAIError(Exception):
    """Base application exception."""

    def __init__(self, message: str, category: str = "Application Error", recoverable: bool = True) -> None:
        super().__init__(message)
        self.message = message
        self.category = category
        self.recoverable = recoverable


class DependencyError(ClassmateAIError):
    def __init__(self, message: str) -> None:
        super().__init__(message, category="Dependency Error", recoverable=False)


class CameraError(ClassmateAIError):
    def __init__(self, message: str) -> None:
        super().__init__(message, category="Camera Error", recoverable=True)


class AudioDeviceError(ClassmateAIError):
    def __init__(self, message: str) -> None:
        super().__init__(message, category="Microphone Error", recoverable=True)


class DatabaseError(ClassmateAIError):
    def __init__(self, message: str) -> None:
        super().__init__(message, category="Database Error", recoverable=True)


class ReportExportError(ClassmateAIError):
    def __init__(self, message: str) -> None:
        super().__init__(message, category="Report Export Error", recoverable=True)


class ValidationError(ClassmateAIError):
    def __init__(self, message: str) -> None:
        super().__init__(message, category="Validation Error", recoverable=True)


class ModelLoadError(ClassmateAIError):
    def __init__(self, message: str) -> None:
        super().__init__(message, category="Model Load Error", recoverable=True)


class DiskSpaceError(ClassmateAIError):
    def __init__(self, message: str) -> None:
        super().__init__(message, category="Storage Error", recoverable=True)


@dataclass(frozen=True)
class ErrorRecord:
    """Structured error summary safe for UI alerts and diagnostics."""

    timestamp: str
    category: str
    message: str
    context: str
    recoverable: bool


class ErrorHandler:
    """Centralized error dispatcher that logs safely and notifies listeners."""

    def __init__(self, on_error: Optional[Callable[[ErrorRecord], None]] = None) -> None:
        self._on_error = on_error

    def set_listener(self, on_error: Callable[[ErrorRecord], None]) -> None:
        """Attach a callback (e.g., signal emitter) to receive handled errors."""
        self._on_error = on_error

    def handle(
        self,
        exc: Exception,
        context: str = "",
        notify_ui: bool = True,
    ) -> ErrorRecord:
        """Log an exception without sensitive payload data and emit an ErrorRecord."""
        if isinstance(exc, ClassmateAIError):
            category = exc.category
            message = exc.message
            recoverable = exc.recoverable
        else:
            category = type(exc).__name__
            message = str(exc) or "An unexpected error occurred."
            recoverable = True

        ctx_label = f"[{context}] " if context else ""
        logger.error("%s%s: %s", ctx_label, category, message)
        logger.debug("Traceback for %s%s:\n%s", ctx_label, category, traceback.format_exc())

        record = ErrorRecord(
            timestamp=datetime.now().strftime("%H:%M:%S"),
            category=category,
            message=message,
            context=context,
            recoverable=recoverable,
        )
        if notify_ui and self._on_error is not None:
            try:
                self._on_error(record)
            except Exception as callback_exc:
                logger.error("Failed delivering error notification to UI listener: %s", callback_exc)
        return record
