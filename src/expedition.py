"""
Expedition — the team's time off, on one shared timeline.

A window onto the Google Sheet the team already keeps: everyone sees who is
out when, adds their own dates, and gets the stats; the manager can change
anyone's.

Run from source (from the repo root):
    pip install -r requirements.txt
    python src/expedition.py

Build a double-clickable app:
    ./scripts/build_mac.sh
"""

import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))     # so "ui" and "data" import

from PyQt5.QtWidgets import QApplication
from PyQt5.QtCore import Qt

from app_info import APP_TITLE, APP_VERSION
from ui import theme


def main():
    # A headless check of this exact build, for when someone's updates fail:
    #   "/Applications/Expedition.app/Contents/MacOS/Expedition" --check-github
    if "--check-github" in sys.argv:
        from ui import updates
        sys.exit(updates.self_check())

    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_TITLE)
    app.setApplicationVersion(APP_VERSION)
    app.setStyle("Fusion")             # the same look on every Mac
    app.setPalette(theme.palette())
    app.setStyleSheet(theme.STYLESHEET)

    from ui.main_window import MainWindow
    window = MainWindow()
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
