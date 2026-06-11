"""Habit tracking business logic."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Dict, List

from lifeforge.data.database import Database


class HabitTracker:
    """Manage daily habits, check-offs, and streaks."""

    def __init__(self, database: Database) -> None:
        self.database = database

    def add_habit(self, name: str) -> int:
        """Add a habit, enforcing the five-active-habit product limit."""

        active = self.database.list_habits(active_only=True)
        if len(active) >= 5 and name not in {habit["name"] for habit in active}:
            raise ValueError("LifeForge supports up to five active daily habits.")
        return self.database.add_habit(name.strip())

    def list_habits_with_state(self, day: date | None = None) -> List[Dict[str, Any]]:
        """Return active habits with completion and streak state."""

        target = day or date.today()
        logs = self.database.habit_logs_for_date(target.isoformat())
        habits = self.database.list_habits(active_only=True)
        for habit in habits:
            habit["completed_today"] = logs.get(int(habit["id"]), False)
            habit["streak"] = self.streak_for_habit(int(habit["id"]), target)
        return habits

    def log_habit(self, habit_id: int, completed: bool, day: date | None = None) -> None:
        """Record completion state for a habit on a day."""

        self.database.log_habit(habit_id, (day or date.today()).isoformat(), completed)

    def streak_for_habit(self, habit_id: int, end_day: date | None = None) -> int:
        """Calculate consecutive completed days ending at end_day."""

        completed_dates = set(self.database.completed_habit_dates(habit_id))
        current = end_day or date.today()
        streak = 0
        while current.isoformat() in completed_dates:
            streak += 1
            current -= timedelta(days=1)
        return streak
