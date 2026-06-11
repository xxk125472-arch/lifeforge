"""LifeForge entry point."""

from __future__ import annotations

import sys
from pathlib import Path


if __package__ is None or __package__ == "":
    # Support `python lifeforge/main.py` from the project root.
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PyQt6.QtWidgets import QApplication, QMessageBox

from lifeforge.data.database import Database
from lifeforge.data.settings import AppSettings
from lifeforge.ui.main_window import MainWindow


def custom_dark_theme() -> str:
    """Return the LifeForge QSS fallback theme."""

    return """
    QWidget {
        background: #11161c;
        color: #e7edf5;
        font-family: "Segoe UI", "Inter", "Arial";
        font-size: 14px;
    }
    QMainWindow, #ContentStack {
        background: #11161c;
    }
    #Sidebar {
        background: #171f29;
        border-right: 1px solid #243244;
    }
    #AppTitle {
        color: #ffffff;
        font-size: 26px;
        font-weight: 700;
        padding: 8px 4px 18px 4px;
    }
    #SidebarHint {
        color: #8ea2b8;
        padding: 12px 4px;
    }
    QPushButton#NavButton {
        text-align: left;
        padding: 12px 14px;
        border: 0;
        border-radius: 8px;
        background: transparent;
        color: #d7e8f7;
    }
    QPushButton#NavButton:hover {
        background: #213044;
    }
    QPushButton#NavButton:checked {
        background: #4A90D9;
        color: #ffffff;
    }
    QPushButton {
        background: #263449;
        border: 1px solid #34475f;
        border-radius: 8px;
        padding: 8px 12px;
        color: #eef6ff;
    }
    QPushButton:hover {
        background: #31506f;
    }
    QPushButton:disabled {
        color: #7f8a96;
        background: #1b242f;
    }
    QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QDateEdit,
    QTimeEdit, QComboBox, QListWidget, QTableWidget {
        background: #18212c;
        border: 1px solid #2c3d51;
        border-radius: 8px;
        padding: 6px;
        selection-background-color: #4A90D9;
    }
    QTabWidget::pane {
        border: 1px solid #2c3d51;
        border-radius: 8px;
    }
    QTabBar::tab {
        background: #1a2430;
        padding: 9px 14px;
        border-top-left-radius: 8px;
        border-top-right-radius: 8px;
        margin-right: 2px;
    }
    QTabBar::tab:selected {
        background: #4A90D9;
        color: #ffffff;
    }
    QGroupBox {
        border: 1px solid #2c3d51;
        border-radius: 8px;
        margin-top: 14px;
        padding: 14px;
        font-weight: 600;
    }
    QGroupBox::title {
        subcontrol-origin: margin;
        left: 12px;
        padding: 0 6px;
    }
    QProgressBar {
        border: 1px solid #2c3d51;
        border-radius: 8px;
        text-align: center;
        background: #18212c;
    }
    QProgressBar::chunk {
        background: #4A90D9;
        border-radius: 8px;
    }
    QStatusBar {
        background: #171f29;
        color: #b9c8d8;
    }
    """


def apply_theme(app: QApplication) -> None:
    """Apply QDarkStyleSheet when installed, otherwise use the built-in QSS."""

    try:
        import qdarkstyle  # type: ignore

        app.setStyleSheet(qdarkstyle.load_stylesheet(qt_api="pyqt6") + custom_dark_theme())
    except Exception:
        app.setStyleSheet(custom_dark_theme())


def main() -> int:
    """Initialize storage and launch the LifeForge main window."""

    app = QApplication(sys.argv)
    app.setApplicationName("LifeForge")
    app.setOrganizationName("LifeForge")
    apply_theme(app)

    try:
        settings = AppSettings()
        database = Database(settings.database_path)
        database.initialize()
    except Exception as exc:
        QMessageBox.critical(None, "LifeForge Startup Error", str(exc))
        return 1

    window = MainWindow(database, settings)
    window.showMaximized()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
