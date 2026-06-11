"""Daily, weekly, monthly planner and habit tracking tab."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Dict

from PyQt6.QtCore import QDate, Qt
from PyQt6.QtGui import QColor, QTextCharFormat
from PyQt6.QtWidgets import (
    QCalendarWidget,
    QCheckBox,
    QComboBox,
    QDateEdit,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from lifeforge.core.habit_tracker import HabitTracker
from lifeforge.core.plan_manager import PlanManager
from lifeforge.data.database import Database
from lifeforge.data.settings import AppSettings


class PlannerTab(QWidget):
    """Planner UI for goals, task progress, habits, and reflections."""

    def __init__(self, database: Database, settings: AppSettings, main_window: Any) -> None:
        super().__init__()
        self.database = database
        self.settings = settings
        self.main_window = main_window
        self.plan_manager = PlanManager(database)
        self.habit_tracker = HabitTracker(database)
        self._loading = False
        self._build_ui()
        self.refresh_all()

    def _build_ui(self) -> None:
        """Create planner views."""

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        title = QLabel("Smart Planner")
        title.setObjectName("PageTitle")
        layout.addWidget(title)
        self.tabs = QTabWidget()
        self.tabs.addTab(self._daily_page(), "Daily")
        self.tabs.addTab(self._weekly_page(), "Weekly")
        self.tabs.addTab(self._monthly_page(), "Monthly")
        layout.addWidget(self.tabs, 1)

    def _daily_page(self) -> QWidget:
        """Build daily task and habit controls."""

        page = QWidget()
        layout = QVBoxLayout(page)
        top = QHBoxLayout()
        self.daily_date = QDateEdit()
        self.daily_date.setCalendarPopup(True)
        self.daily_date.setDate(QDate.currentDate())
        self.completion_label = QLabel("Completion: 0%")
        top.addWidget(QLabel("Date"))
        top.addWidget(self.daily_date)
        top.addWidget(self.completion_label)
        top.addStretch(1)
        layout.addLayout(top)

        add = QHBoxLayout()
        self.task_title = QLineEdit()
        self.task_title.setPlaceholderText("Task title")
        self.task_due = QLineEdit()
        self.task_due.setPlaceholderText("Due time, e.g. 14:30")
        self.task_priority = QComboBox()
        self.task_priority.addItems(["High", "Medium", "Low"])
        self.task_pomodoros = QSpinBox()
        self.task_pomodoros.setRange(0, 20)
        self.task_pomodoros.setValue(1)
        add_task = QPushButton("Add Task")
        for widget in (self.task_title, self.task_due, self.task_priority, self.task_pomodoros, add_task):
            add.addWidget(widget)
        layout.addLayout(add)

        self.task_table = QTableWidget(0, 5)
        self.task_table.setHorizontalHeaderLabels(["Done", "Task", "Due", "Priority", "Pomodoros"])
        self.task_table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.task_table, 1)

        habits = QGroupBox("Daily Habits")
        self.habit_layout = QVBoxLayout(habits)
        habit_add = QHBoxLayout()
        self.habit_name = QLineEdit()
        self.habit_name.setPlaceholderText("New habit, max 5 active")
        add_habit = QPushButton("Add Habit")
        habit_add.addWidget(self.habit_name, 1)
        habit_add.addWidget(add_habit)
        self.habit_layout.addLayout(habit_add)
        layout.addWidget(habits)

        reflection = QPushButton("Generate Daily Reflection Note")
        layout.addWidget(reflection)

        self.daily_date.dateChanged.connect(lambda _: self.refresh_all())
        add_task.clicked.connect(self._add_task)
        add_habit.clicked.connect(self._add_habit)
        reflection.clicked.connect(self._generate_reflection)
        self.task_table.itemChanged.connect(self._task_item_changed)
        return page

    def _weekly_page(self) -> QWidget:
        """Build weekly progress view."""

        page = QWidget()
        layout = QGridLayout(page)
        self.week_bars: Dict[str, QProgressBar] = {}
        for row, label in enumerate(["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]):
            progress = QProgressBar()
            progress.setRange(0, 100)
            layout.addWidget(QLabel(label), row, 0)
            layout.addWidget(progress, row, 1)
            self.week_bars[label] = progress
        return page

    def _monthly_page(self) -> QWidget:
        """Build monthly goals and completion calendar."""

        page = QWidget()
        layout = QHBoxLayout(page)
        self.calendar = QCalendarWidget()
        self.calendar.setGridVisible(True)
        goals_group = QGroupBox("Monthly Goals")
        goals_layout = QVBoxLayout(goals_group)
        self.month_goal_title = QLineEdit()
        self.month_goal_title.setPlaceholderText("Big-picture monthly goal")
        self.month_goal_description = QTextEdit()
        self.month_goal_description.setPlaceholderText("Details")
        add_goal = QPushButton("Add Monthly Goal")
        self.month_goals = QTextEdit()
        self.month_goals.setReadOnly(True)
        goals_layout.addWidget(self.month_goal_title)
        goals_layout.addWidget(self.month_goal_description)
        goals_layout.addWidget(add_goal)
        goals_layout.addWidget(self.month_goals, 1)
        layout.addWidget(self.calendar, 1)
        layout.addWidget(goals_group, 1)
        self.calendar.currentPageChanged.connect(lambda _year, _month: self.refresh_all())
        add_goal.clicked.connect(self._add_monthly_goal)
        return page

    def selected_date(self) -> date:
        """Return selected daily date."""

        qdate = self.daily_date.date()
        return date(qdate.year(), qdate.month(), qdate.day())

    def refresh_all(self) -> None:
        """Refresh daily, weekly, monthly, and habit views."""

        self._refresh_daily()
        self._refresh_weekly()
        self._refresh_monthly()
        self._refresh_habits()

    def _refresh_daily(self) -> None:
        """Reload daily task table."""

        self._loading = True
        tasks = self.plan_manager.daily_tasks(self.selected_date())
        self.task_table.setRowCount(0)
        for task in tasks:
            row = self.task_table.rowCount()
            self.task_table.insertRow(row)
            done = QTableWidgetItem()
            done.setFlags(done.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            done.setCheckState(Qt.CheckState.Checked if task["completed"] else Qt.CheckState.Unchecked)
            done.setData(Qt.ItemDataRole.UserRole, int(task["id"]))
            self.task_table.setItem(row, 0, done)
            for column, key in enumerate(["title", "due_time", "priority", "estimated_pomodoros"], start=1):
                item = QTableWidgetItem(str(task.get(key) or ""))
                item.setData(Qt.ItemDataRole.UserRole, int(task["id"]))
                self.task_table.setItem(row, column, item)
        self.completion_label.setText(f"Completion: {self.plan_manager.completion_percent(self.selected_date())}%")
        self._loading = False

    def _refresh_weekly(self) -> None:
        """Refresh weekly progress bars."""

        progress = self.plan_manager.weekly_progress(self.selected_date())
        labels = list(self.week_bars.keys())
        for index, value in enumerate(progress.values()):
            self.week_bars[labels[index]].setValue(value)

    def _refresh_monthly(self) -> None:
        """Refresh calendar colors and monthly goal list."""

        qdate = self.calendar.selectedDate()
        month_date = date(qdate.year(), qdate.month(), 1)
        self.month_goals.setPlainText(
            "\n\n".join(
                f"- {goal['title']}\n{goal['description']}" for goal in self.plan_manager.monthly_goals(month_date)
            )
        )
        default_format = QTextCharFormat()
        for day, status in self.plan_manager.monthly_completion_map(month_date).items():
            parsed = datetime.fromisoformat(day).date()
            fmt = QTextCharFormat(default_format)
            color = {"done": "#3fb950", "partial": "#d6a736", "missed": "#d85c5c"}.get(status, "#263449")
            fmt.setBackground(QColor(color))
            self.calendar.setDateTextFormat(QDate(parsed.year, parsed.month, parsed.day), fmt)

    def _refresh_habits(self) -> None:
        """Refresh habit checkboxes."""

        while self.habit_layout.count() > 1:
            item = self.habit_layout.takeAt(1)
            widget = item.widget()
            if widget:
                widget.deleteLater()
        for habit in self.habit_tracker.list_habits_with_state(self.selected_date()):
            checkbox = QCheckBox(f"{habit['name']}  (streak: {habit['streak']})")
            checkbox.setChecked(bool(habit["completed_today"]))
            checkbox.toggled.connect(lambda checked, hid=int(habit["id"]): self._log_habit(hid, checked))
            self.habit_layout.addWidget(checkbox)

    def _add_task(self) -> None:
        """Add a daily task from input fields."""

        title = self.task_title.text().strip()
        if not title:
            return
        self.plan_manager.add_daily_task(
            title,
            self.selected_date(),
            self.task_due.text().strip(),
            self.task_priority.currentText(),
            self.task_pomodoros.value(),
        )
        self.task_title.clear()
        self.refresh_all()

    def _task_item_changed(self, item: QTableWidgetItem) -> None:
        """Persist checkbox changes."""

        if self._loading or item.column() != 0:
            return
        task_id = int(item.data(Qt.ItemDataRole.UserRole))
        self.plan_manager.set_task_completed(task_id, item.checkState() == Qt.CheckState.Checked)
        self.refresh_all()

    def _add_habit(self) -> None:
        """Add a habit."""

        name = self.habit_name.text().strip()
        if not name:
            return
        try:
            self.habit_tracker.add_habit(name)
            self.habit_name.clear()
            self.refresh_all()
        except ValueError as exc:
            self.main_window.show_error("Habit Limit", str(exc))

    def _log_habit(self, habit_id: int, checked: bool) -> None:
        """Persist a habit checkbox."""

        self.habit_tracker.log_habit(habit_id, checked, self.selected_date())
        self.refresh_all()

    def _add_monthly_goal(self) -> None:
        """Add a monthly goal."""

        title = self.month_goal_title.text().strip()
        if not title:
            return
        qdate = self.calendar.selectedDate()
        self.plan_manager.add_monthly_goal(
            title,
            date(qdate.year(), qdate.month(), 1),
            self.month_goal_description.toPlainText(),
        )
        self.month_goal_title.clear()
        self.month_goal_description.clear()
        self.refresh_all()

    def _generate_reflection(self) -> None:
        """Generate a daily reflection note."""

        habits = self.habit_tracker.list_habits_with_state(self.selected_date())
        note_id = self.plan_manager.generate_daily_reflection(self.selected_date(), habits)
        if self.selected_date() == date.today():
            self.settings.set("last_daily_reflection_date", self.selected_date().isoformat())
        if hasattr(self.main_window, "notepad_tab"):
            self.main_window.notepad_tab.refresh_notes(select_note_id=note_id)
        QMessageBox.information(self, "Reflection Created", "Daily reflection was saved as a note.")
