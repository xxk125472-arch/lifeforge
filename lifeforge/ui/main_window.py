"""Main application window and shared Qt worker infrastructure."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Callable, Dict, Optional

from PyQt6.QtCore import QObject, QThread, QTimer, Qt, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QCloseEvent, QIcon
from PyQt6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QStatusBar,
    QVBoxLayout,
    QWidget,
)

from lifeforge.core.habit_tracker import HabitTracker
from lifeforge.core.plan_manager import PlanManager
from lifeforge.data.database import Database
from lifeforge.data.settings import AppSettings


def safe_icon(name: str, color: str = "#d7e8f7") -> QIcon:
    """Return a QtAwesome icon when available, otherwise an empty icon."""

    try:
        import qtawesome as qta  # type: ignore

        return qta.icon(name, color=color)
    except Exception:
        return QIcon()


class FunctionWorker(QObject):
    """Run a Python callable inside a QThread and report a structured result."""

    finished = pyqtSignal(object)
    failed = pyqtSignal(str)
    progress = pyqtSignal(int, str)

    def __init__(self, func: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
        super().__init__()
        self.func = func
        self.args = args
        self.kwargs = kwargs

    @pyqtSlot()
    def run(self) -> None:
        """Execute the callable and emit either result or error text."""

        try:
            kwargs = dict(self.kwargs)
            if kwargs.pop("_inject_progress", False):
                kwargs["progress"] = lambda value, message="": self.progress.emit(int(value), str(message))
            result = self.func(*self.args, **kwargs)
            self.finished.emit(result)
        except Exception as exc:
            self.failed.emit(str(exc))


class MainWindow(QMainWindow):
    """Top-level LifeForge window with sidebar navigation."""

    def __init__(self, database: Database, settings: AppSettings) -> None:
        super().__init__()
        self.database = database
        self.settings = settings
        self.plan_manager = PlanManager(database)
        self.habit_tracker = HabitTracker(database)
        self._threads: list[QThread] = []
        self._workers: list[FunctionWorker] = []
        self._nav_buttons: Dict[int, QPushButton] = {}
        self._focus_index = 4
        self._lockdown = False
        self._last_clipboard_text = ""

        self.setWindowTitle("LifeForge")
        self.resize(1440, 900)
        self._build_ui()
        self._connect_clipboard()
        self._start_weekly_report_timer()

    def _build_ui(self) -> None:
        """Create sidebar navigation and tab stack."""

        root = QWidget(self)
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        sidebar = QFrame(root)
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(220)
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(16, 20, 16, 20)
        sidebar_layout.setSpacing(8)

        title = QLabel("LifeForge")
        title.setObjectName("AppTitle")
        sidebar_layout.addWidget(title)

        nav_items = [
            ("fa5s.file-alt", "Documents"),
            ("fa5s.exchange-alt", "Converter"),
            ("fa5s.sticky-note", "Notepad"),
            ("fa5s.calendar-check", "Planner"),
            ("fa5s.stopwatch", "Focus"),
        ]
        for index, (icon_name, label) in enumerate(nav_items):
            button = QPushButton(safe_icon(icon_name), label)
            button.setCheckable(True)
            button.setObjectName("NavButton")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda checked=False, idx=index: self._switch_tab(idx))
            sidebar_layout.addWidget(button)
            self._nav_buttons[index] = button

        sidebar_layout.addStretch(1)
        hint = QLabel("Local-first productivity")
        hint.setObjectName("SidebarHint")
        hint.setWordWrap(True)
        sidebar_layout.addWidget(hint)

        self.stack = QStackedWidget(root)
        self.stack.setObjectName("ContentStack")
        self.stack.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._build_tabs()

        layout.addWidget(sidebar)
        layout.addWidget(self.stack, 1)
        self.setCentralWidget(root)
        self.setStatusBar(QStatusBar(self))
        self._switch_tab(0, force=True)

    def _build_tabs(self) -> None:
        """Import and instantiate tab widgets after FunctionWorker is available."""

        from lifeforge.ui.converter_tab import ConverterTab
        from lifeforge.ui.document_tab import DocumentTab
        from lifeforge.ui.focus_tab import FocusTab
        from lifeforge.ui.notepad_tab import NotepadTab
        from lifeforge.ui.planner_tab import PlannerTab

        self.document_tab = DocumentTab(self.database, self.settings, self)
        self.converter_tab = ConverterTab(self.settings, self)
        self.notepad_tab = NotepadTab(self.database, self.settings, self)
        self.planner_tab = PlannerTab(self.database, self.settings, self)
        self.focus_tab = FocusTab(self.database, self.settings, self)

        for tab in (
            self.document_tab,
            self.converter_tab,
            self.notepad_tab,
            self.planner_tab,
            self.focus_tab,
        ):
            self.stack.addWidget(tab)

    def _switch_tab(self, index: int, force: bool = False) -> None:
        """Switch tabs, respecting focus lockdown."""

        if self._lockdown and index != self._focus_index and not force:
            QMessageBox.information(self, "Focus Lockdown", "Finish or stop the focus session before switching tabs.")
            self._sync_nav_buttons(self.stack.currentIndex())
            return
        self.stack.setCurrentIndex(index)
        self._sync_nav_buttons(index)
        self.statusBar().showMessage(self._nav_buttons[index].text(), 2500)

    def _sync_nav_buttons(self, active_index: int) -> None:
        """Keep sidebar button checked state in sync with the stack."""

        for index, button in self._nav_buttons.items():
            button.blockSignals(True)
            button.setChecked(index == active_index)
            button.blockSignals(False)

    def set_focus_lockdown(self, active: bool) -> None:
        """Enable or disable navigation lockdown from the focus tab."""

        self._lockdown = active
        if active:
            self._switch_tab(self._focus_index, force=True)
            self.statusBar().showMessage("Focus lockdown is active.")
        else:
            self.statusBar().showMessage("Focus lockdown is off.", 3000)

    def show_error(self, title: str, message: str) -> None:
        """Display a blocking error dialog."""

        QMessageBox.critical(self, title, message)

    def show_info(self, title: str, message: str) -> None:
        """Display an informational dialog."""

        QMessageBox.information(self, title, message)

    def start_worker(
        self,
        func: Callable[..., Any],
        *args: Any,
        on_finished: Optional[Callable[[Any], None]] = None,
        on_failed: Optional[Callable[[str], None]] = None,
        on_progress: Optional[Callable[[int, str], None]] = None,
        **kwargs: Any,
    ) -> FunctionWorker:
        """Run a callable in a background thread owned by the window."""

        thread = QThread(self)
        worker = FunctionWorker(func, *args, **kwargs)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.finished.connect(thread.quit)
        worker.failed.connect(thread.quit)
        worker.finished.connect(worker.deleteLater)
        worker.failed.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)

        def cleanup() -> None:
            if thread in self._threads:
                self._threads.remove(thread)
            if worker in self._workers:
                self._workers.remove(worker)

        thread.finished.connect(cleanup)
        if on_finished:
            worker.finished.connect(on_finished)
        if on_failed:
            worker.failed.connect(on_failed)
        else:
            worker.failed.connect(lambda error: self.show_error("LifeForge", error))
        if on_progress:
            worker.progress.connect(on_progress)
        self._threads.append(thread)
        self._workers.append(worker)
        thread.start()
        return worker

    def _connect_clipboard(self) -> None:
        """Capture text clipboard history for the notepad tab."""

        clipboard = QApplication.clipboard()
        clipboard.dataChanged.connect(self._capture_clipboard)

    def _capture_clipboard(self) -> None:
        """Store new text clipboard content."""

        text = QApplication.clipboard().text().strip()
        if not text or text == self._last_clipboard_text:
            return
        self._last_clipboard_text = text
        try:
            self.database.add_clipboard_text(text, int(self.settings.get("clipboard_limit", 100)))
            if hasattr(self, "notepad_tab"):
                self.notepad_tab.refresh_clipboard_history()
        except Exception as exc:
            self.statusBar().showMessage(f"Clipboard capture failed: {exc}", 5000)

    def _start_weekly_report_timer(self) -> None:
        """Start periodic checks for Sunday evening weekly reports."""

        self.report_timer = QTimer(self)
        self.report_timer.setInterval(60_000)
        self.report_timer.timeout.connect(self._maybe_generate_weekly_report)
        self.report_timer.timeout.connect(self._maybe_generate_daily_reflection)
        self.report_timer.start()
        QTimer.singleShot(2000, self._maybe_generate_weekly_report)
        QTimer.singleShot(2500, self._maybe_generate_daily_reflection)

    def _maybe_generate_weekly_report(self) -> None:
        """Generate a weekly report when due."""

        if not self.settings.get("weekly_report_enabled", True):
            return
        now = datetime.now()
        report_day = int(self.settings.get("weekly_report_day", 6))
        report_hour = int(self.settings.get("weekly_report_hour", 20))
        if now.weekday() != report_day or now.hour < report_hour:
            return
        today_key = date.today().isoformat()
        if self.settings.get("last_weekly_report_date") == today_key:
            return

        def generate() -> Any:
            return self.plan_manager.generate_weekly_report_pdf(self.settings.reports_dir)

        def complete(path: Any) -> None:
            self.settings.set("last_weekly_report_date", today_key)
            self.statusBar().showMessage(f"Weekly report saved: {path}", 8000)

        self.start_worker(generate, on_finished=complete, on_failed=lambda error: self.statusBar().showMessage(error, 8000))

    def _maybe_generate_daily_reflection(self) -> None:
        """Generate one end-of-day reflection note when the app is open."""

        now = datetime.now()
        reflection_hour = int(self.settings.get("daily_reflection_hour", 21))
        today = date.today()
        today_key = today.isoformat()
        if now.hour < reflection_hour:
            return
        if self.settings.get("last_daily_reflection_date") == today_key:
            return
        has_tasks = bool(self.plan_manager.daily_tasks(today))
        has_habits = bool(self.habit_tracker.list_habits_with_state(today))
        if not has_tasks and not has_habits:
            return

        def generate() -> int:
            habits = self.habit_tracker.list_habits_with_state(today)
            return self.plan_manager.generate_daily_reflection(today, habits)

        def complete(note_id: Any) -> None:
            self.settings.set("last_daily_reflection_date", today_key)
            if hasattr(self, "notepad_tab"):
                self.notepad_tab.refresh_notes(select_note_id=int(note_id))
            self.statusBar().showMessage("Daily reflection note generated.", 6000)

        self.start_worker(generate, on_finished=complete, on_failed=lambda error: self.statusBar().showMessage(error, 8000))

    def closeEvent(self, event: QCloseEvent) -> None:
        """Give tabs a chance to persist state before closing."""

        if hasattr(self, "notepad_tab"):
            self.notepad_tab.save_current_note()
        event.accept()
