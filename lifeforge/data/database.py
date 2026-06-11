"""SQLite persistence for LifeForge.

This module centralizes schema creation and small CRUD operations. It avoids
keeping a long-lived connection open across UI tabs, which makes it friendlier
to worker threads and platform-specific SQLite locking behavior.
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Dict, Iterable, Iterator, List, Optional


def _now() -> str:
    """Return an ISO timestamp in local time."""

    return datetime.now().replace(microsecond=0).isoformat()


class Database:
    """Small SQLite data access layer for the application."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = str(db_path)
        self._memory_connection: sqlite3.Connection | None = None

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        """Yield a configured SQLite connection and commit on success."""

        if self.db_path == ":memory:":
            if self._memory_connection is None:
                self._memory_connection = sqlite3.connect(self.db_path)
                self._memory_connection.row_factory = sqlite3.Row
                self._memory_connection.execute("PRAGMA foreign_keys = ON")
            connection = self._memory_connection
            try:
                yield connection
                connection.commit()
            finally:
                pass
            return

        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        try:
            yield connection
            connection.commit()
        finally:
            connection.close()

    def initialize(self) -> None:
        """Create the database schema if it does not already exist."""

        with self.connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS notes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    body_html TEXT NOT NULL DEFAULT '',
                    body_text TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS goals (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    goal_type TEXT NOT NULL CHECK(goal_type IN ('daily', 'weekly', 'monthly')),
                    title TEXT NOT NULL,
                    description TEXT NOT NULL DEFAULT '',
                    target_date TEXT,
                    due_time TEXT,
                    priority TEXT NOT NULL DEFAULT 'Medium',
                    estimated_pomodoros INTEGER NOT NULL DEFAULT 0,
                    completed INTEGER NOT NULL DEFAULT 0,
                    progress REAL NOT NULL DEFAULT 0,
                    parent_id INTEGER,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(parent_id) REFERENCES goals(id) ON DELETE SET NULL
                );

                CREATE TABLE IF NOT EXISTS habits (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    active INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS habit_logs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    habit_id INTEGER NOT NULL,
                    log_date TEXT NOT NULL,
                    completed INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    UNIQUE(habit_id, log_date),
                    FOREIGN KEY(habit_id) REFERENCES habits(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS pomodoro_sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    task_id INTEGER,
                    session_type TEXT NOT NULL DEFAULT 'focus',
                    started_at TEXT NOT NULL,
                    ended_at TEXT NOT NULL,
                    duration_minutes INTEGER NOT NULL,
                    completed INTEGER NOT NULL DEFAULT 1,
                    notes TEXT NOT NULL DEFAULT '',
                    FOREIGN KEY(task_id) REFERENCES goals(id) ON DELETE SET NULL
                );

                CREATE TABLE IF NOT EXISTS clipboard (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    text TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS matrix_tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    source_goal_id INTEGER,
                    quadrant TEXT NOT NULL,
                    completed INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(source_goal_id) REFERENCES goals(id) ON DELETE SET NULL
                );

                CREATE INDEX IF NOT EXISTS idx_notes_updated ON notes(updated_at);
                CREATE INDEX IF NOT EXISTS idx_goals_type_date ON goals(goal_type, target_date);
                CREATE INDEX IF NOT EXISTS idx_habit_logs_date ON habit_logs(log_date);
                CREATE INDEX IF NOT EXISTS idx_clipboard_created ON clipboard(created_at);
                """
            )

    def table_names(self) -> List[str]:
        """Return user table names sorted alphabetically."""

        with self.connect() as connection:
            rows = connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
        return sorted(row["name"] for row in rows)

    @staticmethod
    def _rows_to_dicts(rows: Iterable[sqlite3.Row]) -> List[Dict[str, Any]]:
        return [dict(row) for row in rows]

    # Notes -----------------------------------------------------------------
    def upsert_note(
        self,
        title: str,
        body_html: str,
        body_text: str,
        note_id: Optional[int] = None,
    ) -> int:
        """Create or update a note and return its id."""

        timestamp = _now()
        title = title.strip() or "Untitled Note"
        with self.connect() as connection:
            if note_id:
                connection.execute(
                    """
                    UPDATE notes
                    SET title = ?, body_html = ?, body_text = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (title, body_html, body_text, timestamp, note_id),
                )
                return note_id
            cursor = connection.execute(
                """
                INSERT INTO notes (title, body_html, body_text, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (title, body_html, body_text, timestamp, timestamp),
            )
            return int(cursor.lastrowid)

    def list_notes(self, query: str = "") -> List[Dict[str, Any]]:
        """List notes, optionally filtered by full-text-like substring search."""

        with self.connect() as connection:
            if query.strip():
                like = f"%{query.strip()}%"
                rows = connection.execute(
                    """
                    SELECT * FROM notes
                    WHERE title LIKE ? OR body_text LIKE ?
                    ORDER BY updated_at DESC
                    """,
                    (like, like),
                ).fetchall()
            else:
                rows = connection.execute("SELECT * FROM notes ORDER BY updated_at DESC").fetchall()
        return self._rows_to_dicts(rows)

    def get_note(self, note_id: int) -> Optional[Dict[str, Any]]:
        """Return one note by id."""

        with self.connect() as connection:
            row = connection.execute("SELECT * FROM notes WHERE id = ?", (note_id,)).fetchone()
        return dict(row) if row else None

    def latest_note(self) -> Optional[Dict[str, Any]]:
        """Return the most recently modified note."""

        with self.connect() as connection:
            row = connection.execute("SELECT * FROM notes ORDER BY updated_at DESC LIMIT 1").fetchone()
        return dict(row) if row else None

    def delete_note(self, note_id: int) -> None:
        """Delete a note."""

        with self.connect() as connection:
            connection.execute("DELETE FROM notes WHERE id = ?", (note_id,))

    # Goals -----------------------------------------------------------------
    def add_goal(
        self,
        goal_type: str,
        title: str,
        description: str = "",
        target_date: Optional[str] = None,
        due_time: Optional[str] = None,
        priority: str = "Medium",
        estimated_pomodoros: int = 0,
        parent_id: Optional[int] = None,
    ) -> int:
        """Create a goal or task."""

        timestamp = _now()
        with self.connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO goals (
                    goal_type, title, description, target_date, due_time, priority,
                    estimated_pomodoros, parent_id, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    goal_type,
                    title.strip() or "Untitled",
                    description,
                    target_date,
                    due_time,
                    priority,
                    int(estimated_pomodoros),
                    parent_id,
                    timestamp,
                    timestamp,
                ),
            )
            return int(cursor.lastrowid)

    def update_goal(self, goal_id: int, **fields: Any) -> None:
        """Update selected fields for a goal."""

        allowed = {
            "title",
            "description",
            "target_date",
            "due_time",
            "priority",
            "estimated_pomodoros",
            "completed",
            "progress",
            "parent_id",
        }
        updates = {k: v for k, v in fields.items() if k in allowed}
        if not updates:
            return
        updates["updated_at"] = _now()
        assignments = ", ".join(f"{key} = ?" for key in updates)
        values = list(updates.values()) + [goal_id]
        with self.connect() as connection:
            connection.execute(f"UPDATE goals SET {assignments} WHERE id = ?", values)

    def list_goals(
        self,
        goal_type: Optional[str] = None,
        target_date: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """List goals filtered by type and date range."""

        clauses: List[str] = []
        values: List[Any] = []
        if goal_type:
            clauses.append("goal_type = ?")
            values.append(goal_type)
        if target_date:
            clauses.append("target_date = ?")
            values.append(target_date)
        if start_date:
            clauses.append("target_date >= ?")
            values.append(start_date)
        if end_date:
            clauses.append("target_date <= ?")
            values.append(end_date)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self.connect() as connection:
            rows = connection.execute(
                f"SELECT * FROM goals {where} ORDER BY target_date, due_time, priority",
                values,
            ).fetchall()
        return self._rows_to_dicts(rows)

    def delete_goal(self, goal_id: int) -> None:
        """Delete a goal."""

        with self.connect() as connection:
            connection.execute("DELETE FROM goals WHERE id = ?", (goal_id,))

    # Habits ----------------------------------------------------------------
    def add_habit(self, name: str) -> int:
        """Create or reactivate a habit."""

        timestamp = _now()
        with self.connect() as connection:
            existing = connection.execute("SELECT id FROM habits WHERE name = ?", (name,)).fetchone()
            if existing:
                connection.execute("UPDATE habits SET active = 1 WHERE id = ?", (existing["id"],))
                return int(existing["id"])
            cursor = connection.execute(
                "INSERT INTO habits (name, active, created_at) VALUES (?, 1, ?)",
                (name.strip(), timestamp),
            )
            return int(cursor.lastrowid)

    def list_habits(self, active_only: bool = True) -> List[Dict[str, Any]]:
        """Return habits."""

        with self.connect() as connection:
            if active_only:
                rows = connection.execute("SELECT * FROM habits WHERE active = 1 ORDER BY id").fetchall()
            else:
                rows = connection.execute("SELECT * FROM habits ORDER BY id").fetchall()
        return self._rows_to_dicts(rows)

    def set_habit_active(self, habit_id: int, active: bool) -> None:
        """Enable or disable a habit."""

        with self.connect() as connection:
            connection.execute("UPDATE habits SET active = ? WHERE id = ?", (int(active), habit_id))

    def log_habit(self, habit_id: int, log_date: str, completed: bool) -> None:
        """Upsert a habit completion log."""

        with self.connect() as connection:
            connection.execute(
                """
                INSERT INTO habit_logs (habit_id, log_date, completed, created_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(habit_id, log_date)
                DO UPDATE SET completed = excluded.completed
                """,
                (habit_id, log_date, int(completed), _now()),
            )

    def habit_logs_for_date(self, log_date: str) -> Dict[int, bool]:
        """Return habit completion state for a date keyed by habit id."""

        with self.connect() as connection:
            rows = connection.execute(
                "SELECT habit_id, completed FROM habit_logs WHERE log_date = ?",
                (log_date,),
            ).fetchall()
        return {int(row["habit_id"]): bool(row["completed"]) for row in rows}

    def completed_habit_dates(self, habit_id: int) -> List[str]:
        """Return dates where a habit was completed."""

        with self.connect() as connection:
            rows = connection.execute(
                """
                SELECT log_date FROM habit_logs
                WHERE habit_id = ? AND completed = 1
                ORDER BY log_date DESC
                """,
                (habit_id,),
            ).fetchall()
        return [str(row["log_date"]) for row in rows]

    # Pomodoro ---------------------------------------------------------------
    def add_pomodoro_session(
        self,
        session_type: str,
        started_at: str,
        ended_at: str,
        duration_minutes: int,
        completed: bool = True,
        task_id: Optional[int] = None,
        notes: str = "",
    ) -> int:
        """Record a focus or break session."""

        with self.connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO pomodoro_sessions (
                    task_id, session_type, started_at, ended_at,
                    duration_minutes, completed, notes
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (task_id, session_type, started_at, ended_at, duration_minutes, int(completed), notes),
            )
            return int(cursor.lastrowid)

    def pomodoro_sessions_between(self, start_date: str, end_date: str) -> List[Dict[str, Any]]:
        """Return sessions whose start date falls within a range."""

        with self.connect() as connection:
            rows = connection.execute(
                """
                SELECT * FROM pomodoro_sessions
                WHERE date(started_at) BETWEEN ? AND ?
                ORDER BY started_at
                """,
                (start_date, end_date),
            ).fetchall()
        return self._rows_to_dicts(rows)

    # Clipboard --------------------------------------------------------------
    def add_clipboard_text(self, text: str, limit: int = 100) -> None:
        """Store text clipboard content, skipping empty and duplicate entries."""

        cleaned = text.strip()
        if not cleaned:
            return
        with self.connect() as connection:
            latest = connection.execute(
                "SELECT text FROM clipboard ORDER BY created_at DESC, id DESC LIMIT 1"
            ).fetchone()
            if latest and latest["text"] == cleaned:
                return
            connection.execute(
                "INSERT INTO clipboard (text, created_at) VALUES (?, ?)",
                (cleaned, _now()),
            )
            ids = connection.execute(
                "SELECT id FROM clipboard ORDER BY created_at DESC, id DESC LIMIT -1 OFFSET ?",
                (limit,),
            ).fetchall()
            if ids:
                connection.executemany("DELETE FROM clipboard WHERE id = ?", [(row["id"],) for row in ids])

    def clipboard_history(self, limit: int = 50) -> List[Dict[str, Any]]:
        """Return recent clipboard items."""

        with self.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM clipboard ORDER BY created_at DESC, id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return self._rows_to_dicts(rows)

    # Matrix ----------------------------------------------------------------
    def add_matrix_task(self, title: str, quadrant: str, source_goal_id: Optional[int] = None) -> int:
        """Create an Eisenhower matrix task."""

        timestamp = _now()
        with self.connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO matrix_tasks (title, source_goal_id, quadrant, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (title.strip() or "Untitled", source_goal_id, quadrant, timestamp, timestamp),
            )
            return int(cursor.lastrowid)

    def list_matrix_tasks(self) -> List[Dict[str, Any]]:
        """Return matrix tasks."""

        with self.connect() as connection:
            rows = connection.execute("SELECT * FROM matrix_tasks ORDER BY updated_at DESC").fetchall()
        return self._rows_to_dicts(rows)

    def update_matrix_task(self, task_id: int, **fields: Any) -> None:
        """Update matrix task title, quadrant, or completed state."""

        allowed = {"title", "quadrant", "completed"}
        updates = {k: v for k, v in fields.items() if k in allowed}
        if not updates:
            return
        updates["updated_at"] = _now()
        assignments = ", ".join(f"{key} = ?" for key in updates)
        values = list(updates.values()) + [task_id]
        with self.connect() as connection:
            connection.execute(f"UPDATE matrix_tasks SET {assignments} WHERE id = ?", values)

    def delete_matrix_task(self, task_id: int) -> None:
        """Delete a matrix task."""

        with self.connect() as connection:
            connection.execute("DELETE FROM matrix_tasks WHERE id = ?", (task_id,))

    # Reports ---------------------------------------------------------------
    def week_bounds(self, day: Optional[date] = None) -> tuple[str, str]:
        """Return Monday and Sunday ISO dates for the week containing day."""

        current = day or date.today()
        monday = current - timedelta(days=current.weekday())
        sunday = monday + timedelta(days=6)
        return monday.isoformat(), sunday.isoformat()

    def habit_logs_between(self, start_date: str, end_date: str) -> List[Dict[str, Any]]:
        """Return habit logs for weekly reports."""

        with self.connect() as connection:
            rows = connection.execute(
                """
                SELECT habit_logs.*, habits.name
                FROM habit_logs
                JOIN habits ON habits.id = habit_logs.habit_id
                WHERE log_date BETWEEN ? AND ?
                ORDER BY log_date, habits.name
                """,
                (start_date, end_date),
            ).fetchall()
        return self._rows_to_dicts(rows)
