"""Planner and reporting business logic."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

from lifeforge.data.database import Database


class PlanManager:
    """Higher-level operations for goals, reflections, reports, and matrix tasks."""

    def __init__(self, database: Database) -> None:
        self.database = database

    def add_daily_task(
        self,
        title: str,
        target_date: date,
        due_time: str = "",
        priority: str = "Medium",
        estimated_pomodoros: int = 1,
    ) -> int:
        """Add a daily task."""

        return self.database.add_goal(
            "daily",
            title,
            target_date=target_date.isoformat(),
            due_time=due_time or None,
            priority=priority,
            estimated_pomodoros=estimated_pomodoros,
        )

    def daily_tasks(self, target_date: date) -> List[Dict[str, Any]]:
        """Return daily tasks for a date."""

        return self.database.list_goals(goal_type="daily", target_date=target_date.isoformat())

    def set_task_completed(self, task_id: int, completed: bool) -> None:
        """Mark a task complete or incomplete."""

        self.database.update_goal(task_id, completed=int(completed), progress=100.0 if completed else 0.0)

    def completion_percent(self, target_date: date) -> int:
        """Return daily task completion percent."""

        tasks = self.daily_tasks(target_date)
        if not tasks:
            return 0
        complete = sum(1 for task in tasks if task["completed"])
        return int(round(complete / len(tasks) * 100))

    def weekly_progress(self, week_day: date | None = None) -> Dict[str, int]:
        """Return completion percentage for each day of a week."""

        current = week_day or date.today()
        monday = current - timedelta(days=current.weekday())
        return {
            (monday + timedelta(days=offset)).isoformat(): self.completion_percent(monday + timedelta(days=offset))
            for offset in range(7)
        }

    def add_monthly_goal(self, title: str, month_date: date, description: str = "") -> int:
        """Add a monthly big-picture goal."""

        return self.database.add_goal(
            "monthly",
            title,
            description=description,
            target_date=month_date.replace(day=1).isoformat(),
        )

    def monthly_goals(self, month_date: date) -> List[Dict[str, Any]]:
        """List monthly goals for a month."""

        return self.database.list_goals(goal_type="monthly", target_date=month_date.replace(day=1).isoformat())

    def monthly_completion_map(self, month_date: date) -> Dict[str, str]:
        """Return calendar dot status for each tracked day in a month."""

        first = month_date.replace(day=1)
        if first.month == 12:
            next_month = first.replace(year=first.year + 1, month=1)
        else:
            next_month = first.replace(month=first.month + 1)
        current = first
        status: Dict[str, str] = {}
        while current < next_month:
            tasks = self.daily_tasks(current)
            if tasks:
                complete = sum(1 for task in tasks if task["completed"])
                if complete == len(tasks):
                    status[current.isoformat()] = "done"
                elif complete > 0:
                    status[current.isoformat()] = "partial"
                elif current < date.today():
                    status[current.isoformat()] = "missed"
            current += timedelta(days=1)
        return status

    def generate_daily_reflection(self, target_date: date, habit_summary: List[Dict[str, Any]]) -> int:
        """Create a note summarizing daily progress."""

        tasks = self.daily_tasks(target_date)
        completed = [task["title"] for task in tasks if task["completed"]]
        pending = [task["title"] for task in tasks if not task["completed"]]
        done_habits = [habit["name"] for habit in habit_summary if habit.get("completed_today")]
        missed_habits = [habit["name"] for habit in habit_summary if not habit.get("completed_today")]
        body_lines = [
            f"Daily Reflection - {target_date.isoformat()}",
            "",
            f"Completion: {self.completion_percent(target_date)}%",
            "",
            "Completed tasks:",
            *(f"- {item}" for item in completed),
            "",
            "Pending tasks:",
            *(f"- {item}" for item in pending),
            "",
            "Completed habits:",
            *(f"- {item}" for item in done_habits),
            "",
            "Habits to revisit:",
            *(f"- {item}" for item in missed_habits),
        ]
        text = "\n".join(body_lines)
        html = "<br>".join(line.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;") for line in body_lines)
        return self.database.upsert_note(f"Daily Reflection {target_date.isoformat()}", html, text)

    def weekly_report_data(self, week_day: date | None = None) -> Dict[str, Any]:
        """Collect weekly report data."""

        start, end = self.database.week_bounds(week_day)
        goals = self.database.list_goals(start_date=start, end_date=end)
        habits = self.database.habit_logs_between(start, end)
        sessions = self.database.pomodoro_sessions_between(start, end)
        return {"start": start, "end": end, "goals": goals, "habits": habits, "sessions": sessions}

    def generate_weekly_report_pdf(self, output_dir: str | Path, week_day: date | None = None) -> Path:
        """Generate a weekly report PDF with reportlab."""

        try:
            from reportlab.lib.pagesizes import letter  # type: ignore
            from reportlab.pdfgen import canvas  # type: ignore
        except ImportError as exc:
            raise RuntimeError("reportlab is required to generate PDF reports.") from exc

        data = self.weekly_report_data(week_day)
        output = Path(output_dir) / f"LifeForge-weekly-report-{data['start']}-to-{data['end']}.pdf"
        output.parent.mkdir(parents=True, exist_ok=True)
        pdf = canvas.Canvas(str(output), pagesize=letter)
        width, height = letter
        y = height - 54
        pdf.setFont("Helvetica-Bold", 16)
        pdf.drawString(54, y, "LifeForge Weekly Report")
        y -= 24
        pdf.setFont("Helvetica", 10)
        pdf.drawString(54, y, f"{data['start']} to {data['end']}")
        y -= 30

        def write_line(line: str, bold: bool = False) -> None:
            nonlocal y
            if y < 72:
                pdf.showPage()
                y = height - 54
            pdf.setFont("Helvetica-Bold" if bold else "Helvetica", 10)
            pdf.drawString(54, y, line[:105])
            y -= 16

        completed_goals = [goal for goal in data["goals"] if goal["completed"]]
        focus_minutes = sum(int(session["duration_minutes"]) for session in data["sessions"] if session["completed"])
        habit_done = sum(1 for habit in data["habits"] if habit["completed"])
        write_line(f"Completed goals/tasks: {len(completed_goals)}", True)
        write_line(f"Completed habit check-ins: {habit_done}", True)
        write_line(f"Focused minutes: {focus_minutes}", True)
        y -= 12
        write_line("Highlights", True)
        for goal in completed_goals[:20]:
            write_line(f"- {goal['title']}")
        pdf.save()
        return output

    def matrix_tasks(self) -> List[Dict[str, Any]]:
        """Return Eisenhower matrix tasks."""

        return self.database.list_matrix_tasks()

    def add_matrix_task(self, title: str, quadrant: str, source_goal_id: Optional[int] = None) -> int:
        """Add an Eisenhower matrix task."""

        return self.database.add_matrix_task(title, quadrant, source_goal_id)
