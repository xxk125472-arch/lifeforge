"""Module entry point for ``python -m lifeforge``."""

from __future__ import annotations

def main() -> int:
    """Run the GUI application, importing Qt only when invoked."""

    from .main import main as run_app

    return run_app()


if __name__ == "__main__":
    raise SystemExit(main())
