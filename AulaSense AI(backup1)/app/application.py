"""PySide6 QApplication bootstrap, splash intro, and global exception wiring."""

from __future__ import annotations

import os
import sys
import time
from typing import Optional

from config import APP_NAME, DATA_DIR, LOGO_PATH
from utils.logger import get_logger, setup_logging


def configure_environment() -> None:
    """Configure offline matplotlib cache directory before Matplotlib imports."""
    mpl_dir = DATA_DIR / "mplconfig"
    mpl_dir.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault("MPLCONFIGDIR", str(mpl_dir))


def run_application(argv: Optional[list[str]] = None) -> int:
    """Initialize logging, theme, startup splash, application state, and main PySide6 window."""
    configure_environment()
    setup_logging()
    logger = get_logger("application")
    logger.info("Starting %s...", APP_NAME)

    from PySide6.QtCore import QTimer
    from PySide6.QtGui import QFont, QIcon
    from PySide6.QtWidgets import QApplication, QMessageBox

    from app.state_manager import AppStateManager
    from ui.main_window import MainWindow
    from ui.splash_screen import SplashScreen
    from ui.styles import DARK_STYLESHEET

    qt_app = QApplication.instance() or QApplication(argv if argv is not None else sys.argv)
    qt_app.setApplicationName(APP_NAME)
    qt_app.setFont(QFont("Segoe UI", 10))
    qt_app.setStyleSheet(DARK_STYLESHEET)

    if LOGO_PATH.exists():
        qt_app.setWindowIcon(QIcon(str(LOGO_PATH)))

    splash = SplashScreen(logo_path=LOGO_PATH)
    splash.start_fade_in(duration_ms=500)
    splash_started_mono = time.monotonic()
    splash.set_progress(20, "Loading local configuration and database...")
    qt_app.processEvents()

    try:
        state_manager = AppStateManager()
    except Exception as exc:
        splash.close()
        logger.critical("Failed initializing application state: %s", exc, exc_info=True)
        QMessageBox.critical(None, f"{APP_NAME} Startup Error", str(exc))
        return 1

    splash.set_progress(55, "Preparing AI activity monitors and workspace...")
    qt_app.processEvents()

    def handle_uncaught(exc_type, exc_value, exc_tb) -> None:
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc_value, exc_tb)
            return
        logger.critical("Unhandled application exception", exc_info=(exc_type, exc_value, exc_tb))
        state_manager.error_handler.handle(exc_value, context="Unhandled Exception")

    sys.excepthook = handle_uncaught

    try:
        window = MainWindow(state_manager)
    except Exception as exc:
        splash.close()
        logger.critical("Failed creating main window: %s", exc, exc_info=True)
        QMessageBox.critical(None, f"{APP_NAME} Startup Error", str(exc))
        state_manager.shutdown()
        return 1

    splash.set_progress(85, "Ready — opening AulaSense AI dashboard...")
    qt_app.processEvents()

    qt_app.aboutToQuit.connect(state_manager.shutdown)

    # Keep splash visible for ~2.4 seconds total or until initialization completes
    min_splash_ms = 2400
    elapsed_ms = int((time.monotonic() - splash_started_mono) * 1000)
    remaining_ms = max(150, min_splash_ms - elapsed_ms)

    QTimer.singleShot(remaining_ms, lambda: splash.finish_to_window(window))
    return qt_app.exec()
