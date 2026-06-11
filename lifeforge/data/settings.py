"""Application settings stored as JSON.

The settings layer is deliberately small and dependency-free so it can be
loaded before Qt is initialized. Values are written atomically enough for a
single-user desktop app: write to a temporary file, then replace the target.
"""

from __future__ import annotations

import json
import os
import platform
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict


APP_NAME = "LifeForge"


DEFAULT_SETTINGS: Dict[str, Any] = {
    "language": "en",
    "default_save_directory": "",
    "ocr_languages": "chi_sim+eng",
    "pomodoro_focus_minutes": 25,
    "pomodoro_break_minutes": 5,
    "pomodoro_long_break_minutes": 15,
    "pomodoro_long_break_interval": 4,
    "lockdown_default": False,
    "batch_output_directory": "",
    "weekly_report_enabled": True,
    "weekly_report_day": 6,
    "weekly_report_hour": 20,
    "last_weekly_report_date": "",
    "daily_reflection_hour": 21,
    "last_daily_reflection_date": "",
    "clipboard_limit": 100,
}


def get_app_data_dir() -> Path:
    """Return a writable per-user application data directory.

    `LIFEFORGE_HOME` is honored for tests and portable deployments. If the
    platform-specific location cannot be created, the user's home directory is
    used as a final fallback.
    """

    override = os.environ.get("LIFEFORGE_HOME")
    if override:
        base = Path(override).expanduser()
    elif platform.system() == "Windows":
        base = Path(os.environ.get("APPDATA", Path.home())) / APP_NAME
    elif platform.system() == "Darwin":
        base = Path.home() / "Library" / "Application Support" / APP_NAME
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")) / APP_NAME

    try:
        base.mkdir(parents=True, exist_ok=True)
        return base
    except OSError:
        fallback = Path.home() / f".{APP_NAME.lower()}"
        fallback.mkdir(parents=True, exist_ok=True)
        return fallback


@dataclass
class AppSettings:
    """JSON-backed settings manager.

    The manager keeps unknown keys when loading existing files so future
    versions can add settings without losing data when an older build runs.
    """

    path: Path | None = None
    data: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.path is None:
            self.path = get_app_data_dir() / "settings.json"
        self.path = Path(self.path)
        self.load()

    def load(self) -> Dict[str, Any]:
        """Load settings from disk and merge them with defaults."""

        merged = dict(DEFAULT_SETTINGS)
        if self.path.exists():
            try:
                loaded = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    merged.update(loaded)
            except (OSError, json.JSONDecodeError):
                # Keep defaults when the settings file is damaged. The next
                # save rewrites a valid JSON file.
                pass
        self.data = merged
        self.save()
        return self.data

    def save(self) -> None:
        """Persist settings to disk."""

        assert self.path is not None
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self.path.with_suffix(".tmp")
        tmp_path.write_text(json.dumps(self.data, indent=2, sort_keys=True), encoding="utf-8")
        tmp_path.replace(self.path)

    def get(self, key: str, default: Any = None) -> Any:
        """Return a setting value."""

        return self.data.get(key, default)

    def set(self, key: str, value: Any) -> None:
        """Set and immediately persist a value."""

        self.data[key] = value
        self.save()

    def update(self, values: Dict[str, Any]) -> None:
        """Update multiple settings and persist once."""

        self.data.update(values)
        self.save()

    @property
    def app_data_dir(self) -> Path:
        """Directory used for local LifeForge data."""

        assert self.path is not None
        return self.path.parent

    @property
    def database_path(self) -> Path:
        """SQLite database path."""

        return self.app_data_dir / "lifeforge.sqlite3"

    @property
    def reports_dir(self) -> Path:
        """Directory for generated weekly reports."""

        path = self.app_data_dir / "reports"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def recordings_dir(self) -> Path:
        """Directory for temporary or saved audio recordings."""

        path = self.app_data_dir / "recordings"
        path.mkdir(parents=True, exist_ok=True)
        return path

    def default_save_directory(self) -> Path:
        """Return the configured save directory, falling back to Documents."""

        configured = str(self.get("default_save_directory") or "").strip()
        if configured:
            path = Path(configured).expanduser()
        else:
            path = Path.home() / "Documents"
        path.mkdir(parents=True, exist_ok=True)
        return path
