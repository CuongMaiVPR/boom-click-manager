"""Application entry point for Boom Online Background Click Manager."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication, QDialog

from core.config_manager import get_app_base_dir
from core.window_manager import enable_dpi_awareness
from ui.login_dialog import LoginDialog
from ui.main_window import MainWindow
from ui.simple_window import SimpleRunnerWindow
from ui.styles import DARK_THEME_QSS


def configure_logging(log_dir: Path) -> None:
    """Configure console and file logging."""
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "app.log"

    handlers: list[logging.Handler] = [
        logging.FileHandler(log_file, encoding="utf-8"),
    ]
    if sys.stdout is not None:
        handlers.append(logging.StreamHandler(sys.stdout))

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        handlers=handlers,
    )


def main() -> int:
    """Initialize DPI awareness, logging, authenticate user, and launch main menu."""
    base_dir = get_app_base_dir()
    configure_logging(base_dir / "data")
    logger = logging.getLogger(__name__)

    enable_dpi_awareness()
    use_editor = "--editor" in sys.argv
    logger.info(
        "Starting Boom Online Background Click Manager (mode=%s)",
        "editor" if use_editor else "simple",
    )

    app = QApplication(sys.argv)
    app.setApplicationName("Boom Online Background Click Manager")
    app.setOrganizationName("BoomClickManager")
    app.setStyleSheet(DARK_THEME_QSS)

    login = LoginDialog()
    if login.exec() != QDialog.DialogCode.Accepted:
        logger.info("Login cancelled by user; exiting application.")
        return 0

    window = MainWindow() if use_editor else SimpleRunnerWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
