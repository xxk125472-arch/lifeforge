"""Tesseract OCR adapter used by document reading and image analysis."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any


class OCREngine:
    """Thin wrapper around pytesseract with friendly dependency errors."""

    def __init__(self, languages: str = "chi_sim+eng") -> None:
        self.languages = languages

    def is_available(self) -> bool:
        """Return True when pytesseract and the Tesseract executable work."""

        try:
            import pytesseract  # type: ignore

            if shutil.which("tesseract") is None:
                return False
            pytesseract.get_tesseract_version()
            return True
        except Exception:
            return False

    def assert_available(self) -> None:
        """Raise a user-readable error if OCR cannot run."""

        if not self.is_available():
            raise RuntimeError(
                "Tesseract OCR is not available. Install the Tesseract executable "
                "and the chi_sim/eng language packs, then restart LifeForge."
            )

    def extract_text_from_image(self, image_path: str | Path, languages: str | None = None) -> str:
        """Extract text from an image file."""

        try:
            from PIL import Image  # type: ignore
            import pytesseract  # type: ignore
        except ImportError as exc:
            raise RuntimeError("OCR dependencies are missing. Install Pillow and pytesseract.") from exc

        self.assert_available()
        with Image.open(image_path) as image:
            return pytesseract.image_to_string(image, lang=languages or self.languages).strip()

    def extract_text_from_pil_image(self, image: Any, languages: str | None = None) -> str:
        """Extract text from an in-memory Pillow image."""

        try:
            import pytesseract  # type: ignore
        except ImportError as exc:
            raise RuntimeError("OCR dependency pytesseract is missing.") from exc

        self.assert_available()
        return pytesseract.image_to_string(image, lang=languages or self.languages).strip()
