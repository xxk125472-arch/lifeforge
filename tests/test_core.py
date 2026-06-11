from __future__ import annotations

import importlib

from lifeforge.core.text_analyzer import TextAnalyzer
from lifeforge.data.database import Database
from lifeforge.data.settings import AppSettings


def test_database_initializes_required_tables() -> None:
    db = Database(":memory:")
    db.initialize()

    assert set(db.table_names()) == {
        "clipboard",
        "goals",
        "habit_logs",
        "habits",
        "matrix_tasks",
        "notes",
        "pomodoro_sessions",
    }


def test_settings_honors_lifeforge_home(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("LIFEFORGE_HOME", str(tmp_path))

    settings = AppSettings()

    assert settings.app_data_dir == tmp_path
    assert settings.database_path == tmp_path / "lifeforge.sqlite3"
    assert settings.path == tmp_path / "settings.json"
    assert settings.path.exists()


def test_fallback_summary_splits_english_and_chinese_sentences() -> None:
    analyzer = TextAnalyzer()
    text = "First sentence. Second sentence? 第三句。第四句！第五句？"

    assert analyzer._fallback_summary(text, 3) == "First sentence. Second sentence? 第三句。"


def test_package_module_entrypoint_exists() -> None:
    module = importlib.import_module("lifeforge.__main__")

    assert callable(module.main)
