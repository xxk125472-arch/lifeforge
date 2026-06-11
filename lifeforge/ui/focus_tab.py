"""Pomodoro focus mode and Eisenhower matrix tab."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Dict

from PyQt6.QtCore import QTimer, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from lifeforge.core.plan_manager import PlanManager
from lifeforge.data.database import Database
from lifeforge.data.settings import AppSettings


QUADRANTS = {
    "urgent_important": "Urgent / Important",
    "not_urgent_important": "Not Urgent / Important",
    "urgent_not_important": "Urgent / Not Important",
    "not_urgent_not_important": "Not Urgent / Not Important",
}


class MatrixListWidget(QListWidget):
    """List widget that notifies the tab after drag/drop changes."""

    changed = pyqtSignal()

    def __init__(self, quadrant: str) -> None:
        super().__init__()
        self.quadrant = quadrant
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setDragDropMode(QListWidget.DragDropMode.DragDrop)

    def dropEvent(self, event: Any) -> None:
        """Persist item moves after Qt handles the drop."""

        super().dropEvent(event)
        self.changed.emit()


class FocusTab(QWidget):
    """Pomodoro timer with optional lockdown and Eisenhower matrix."""

    def __init__(self, database: Database, settings: AppSettings, main_window: Any) -> None:
        super().__init__()
        self.database = database
        self.settings = settings
        self.main_window = main_window
        self.plan_manager = PlanManager(database)
        self.remaining_seconds = 0
        self.running = False
        self.session_type = "focus"
        self.session_started_at: datetime | None = None
        self.timer = QTimer(self)
        self.timer.setInterval(1000)
        self.timer.timeout.connect(self._tick)
        self.matrix_lists: Dict[str, MatrixListWidget] = {}
        self._build_ui()
        self._load_matrix()

    def _build_ui(self) -> None:
        """Create focus mode layout."""

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        title = QLabel("Focus Mode")
        title.setObjectName("PageTitle")
        layout.addWidget(title)

        timer_group = QGroupBox("Pomodoro Timer")
        timer_layout = QVBoxLayout(timer_group)
        self.countdown = QLabel("25:00")
        self.countdown.setObjectName("Countdown")
        self.countdown.setAlignment(Qt.AlignmentFlag.AlignCenter)
        timer_layout.addWidget(self.countdown)
        settings_row = QHBoxLayout()
        self.focus_minutes = QSpinBox()
        self.focus_minutes.setRange(1, 240)
        self.focus_minutes.setValue(int(self.settings.get("pomodoro_focus_minutes", 25)))
        self.break_minutes = QSpinBox()
        self.break_minutes.setRange(1, 120)
        self.break_minutes.setValue(int(self.settings.get("pomodoro_break_minutes", 5)))
        self.lockdown = QCheckBox("Lockdown mode")
        self.lockdown.setChecked(bool(self.settings.get("lockdown_default", False)))
        for label, widget in (("Focus", self.focus_minutes), ("Break", self.break_minutes)):
            settings_row.addWidget(QLabel(label))
            settings_row.addWidget(widget)
        settings_row.addWidget(self.lockdown)
        settings_row.addStretch(1)
        timer_layout.addLayout(settings_row)
        controls = QHBoxLayout()
        self.start_button = QPushButton("Start")
        pause = QPushButton("Pause")
        reset = QPushButton("Reset")
        controls.addWidget(self.start_button)
        controls.addWidget(pause)
        controls.addWidget(reset)
        timer_layout.addLayout(controls)
        layout.addWidget(timer_group)

        matrix_group = QGroupBox("Eisenhower Matrix")
        matrix_layout = QVBoxLayout(matrix_group)
        add_row = QHBoxLayout()
        self.matrix_title = QLineEdit()
        self.matrix_title.setPlaceholderText("Task")
        self.matrix_quadrant = QComboBox()
        for key, label in QUADRANTS.items():
            self.matrix_quadrant.addItem(label, key)
        add_task = QPushButton("Add")
        import_daily = QPushButton("Import Today's Tasks")
        add_row.addWidget(self.matrix_title, 1)
        add_row.addWidget(self.matrix_quadrant)
        add_row.addWidget(add_task)
        add_row.addWidget(import_daily)
        matrix_layout.addLayout(add_row)
        grid = QGridLayout()
        for index, (key, label) in enumerate(QUADRANTS.items()):
            box = MatrixListWidget(key)
            box.changed.connect(self._persist_matrix_from_lists)
            self.matrix_lists[key] = box
            grid.addWidget(QLabel(label), index // 2 * 2, index % 2)
            grid.addWidget(box, index // 2 * 2 + 1, index % 2)
        matrix_layout.addLayout(grid)
        layout.addWidget(matrix_group, 1)

        self.start_button.clicked.connect(self._start)
        pause.clicked.connect(self._pause)
        reset.clicked.connect(self._reset)
        add_task.clicked.connect(self._add_matrix_task)
        import_daily.clicked.connect(self._import_daily_tasks)
        self.focus_minutes.valueChanged.connect(lambda value: self.settings.set("pomodoro_focus_minutes", value))
        self.break_minutes.valueChanged.connect(lambda value: self.settings.set("pomodoro_break_minutes", value))
        self.lockdown.toggled.connect(lambda value: self.settings.set("lockdown_default", value))
        self._reset()

    def _start(self) -> None:
        """Start or resume the timer."""

        if self.remaining_seconds <= 0:
            self.session_type = "focus"
            self.remaining_seconds = self.focus_minutes.value() * 60
        self.running = True
        self.session_started_at = self.session_started_at or datetime.now()
        self.timer.start()
        self.start_button.setText("Resume")
        if self.lockdown.isChecked():
            self.main_window.set_focus_lockdown(True)

    def _pause(self) -> None:
        """Pause the timer."""

        self.running = False
        self.timer.stop()

    def _reset(self) -> None:
        """Reset to the configured focus duration."""

        self.timer.stop()
        self.running = False
        self.session_type = "focus"
        self.remaining_seconds = self.focus_minutes.value() * 60
        self.session_started_at = None
        self._render_time()
        self.main_window.set_focus_lockdown(False)

    def _tick(self) -> None:
        """Advance countdown by one second."""

        if not self.running:
            return
        self.remaining_seconds -= 1
        self._render_time()
        if self.remaining_seconds <= 0:
            self._complete_session()

    def _render_time(self) -> None:
        """Render countdown label."""

        minutes, seconds = divmod(max(0, self.remaining_seconds), 60)
        self.countdown.setText(f"{minutes:02d}:{seconds:02d}")

    def _complete_session(self) -> None:
        """Persist completed session and switch modes."""

        self.timer.stop()
        ended = datetime.now()
        started = self.session_started_at or ended
        duration = self.focus_minutes.value() if self.session_type == "focus" else self.break_minutes.value()
        self.database.add_pomodoro_session(
            self.session_type,
            started.isoformat(timespec="seconds"),
            ended.isoformat(timespec="seconds"),
            duration,
            True,
        )
        QApplication.beep()
        if self.session_type == "focus":
            self.session_type = "break"
            self.remaining_seconds = self.break_minutes.value() * 60
            self.session_started_at = datetime.now()
            self.running = True
            self.timer.start()
            QMessageBox.information(self, "Focus Complete", "Break started.")
        else:
            self.running = False
            self.session_type = "focus"
            self.remaining_seconds = self.focus_minutes.value() * 60
            self.session_started_at = None
            self.main_window.set_focus_lockdown(False)
            QMessageBox.information(self, "Break Complete", "Ready for the next focus session.")
        self._render_time()

    def _add_matrix_task(self) -> None:
        """Add a matrix task."""

        title = self.matrix_title.text().strip()
        if not title:
            return
        quadrant = str(self.matrix_quadrant.currentData())
        task_id = self.plan_manager.add_matrix_task(title, quadrant)
        self._add_matrix_item(task_id, title, quadrant)
        self.matrix_title.clear()

    def _add_matrix_item(self, task_id: int, title: str, quadrant: str) -> None:
        """Add an item widget to a quadrant list."""

        item = QListWidgetItem(title)
        item.setData(Qt.ItemDataRole.UserRole, int(task_id))
        self.matrix_lists[quadrant].addItem(item)

    def _load_matrix(self) -> None:
        """Load persisted matrix tasks."""

        for box in self.matrix_lists.values():
            box.clear()
        for task in self.plan_manager.matrix_tasks():
            quadrant = task["quadrant"] if task["quadrant"] in self.matrix_lists else "urgent_important"
            self._add_matrix_item(int(task["id"]), task["title"], quadrant)

    def _persist_matrix_from_lists(self) -> None:
        """Persist current quadrant for every visible matrix item."""

        for quadrant, box in self.matrix_lists.items():
            for index in range(box.count()):
                item = box.item(index)
                task_id = int(item.data(Qt.ItemDataRole.UserRole))
                self.database.update_matrix_task(task_id, quadrant=quadrant, title=item.text())

    def _import_daily_tasks(self) -> None:
        """Import today's daily planner tasks into the matrix."""

        existing_source_ids = {task.get("source_goal_id") for task in self.plan_manager.matrix_tasks()}
        count = 0
        for task in self.plan_manager.daily_tasks(date.today()):
            if task["id"] in existing_source_ids:
                continue
            quadrant = "urgent_important" if task["priority"] == "High" else "not_urgent_important"
            task_id = self.plan_manager.add_matrix_task(task["title"], quadrant, int(task["id"]))
            self._add_matrix_item(task_id, task["title"], quadrant)
            count += 1
        QMessageBox.information(self, "Import Complete", f"Imported {count} tasks.")
