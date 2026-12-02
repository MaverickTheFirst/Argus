"""Application bootstrap for the Argus PySide6 desktop GUI."""

import argparse
import sys

from PySide6.QtWidgets import QApplication

from .theme import APP_STYLESHEET
from .window import ArgusMainWindow


def launch_gui(baseline="baseline.json", key="argus.key", log="argus.log"):
    """Create the Qt application (if needed), show ArgusMainWindow, and enter the event loop."""
    app = QApplication.instance()
    owns_app = app is None
    if owns_app:
        app = QApplication(sys.argv)
    app.setApplicationName("Argus")
    app.setStyleSheet(APP_STYLESHEET)

    window = ArgusMainWindow(baseline_path=baseline, key_path=key, log_path=log)
    window.show()
    return app.exec()


def main(argv=None):
    """Parse optional GUI path arguments and launch the desktop interface."""
    parser = argparse.ArgumentParser(description="Argus: desktop graphical interface")
    parser.add_argument("--baseline", default="baseline.json", help="baseline file path")
    parser.add_argument("--key", default="argus.key", help="HMAC key file path")
    parser.add_argument("--log", default="argus.log", help="log file path")
    args = parser.parse_args(argv)
    return launch_gui(baseline=args.baseline, key=args.key, log=args.log)
