"""File conversion services for LifeForge."""

from __future__ import annotations

import platform
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Callable, Iterable, List, Optional


ProgressCallback = Optional[Callable[[int, str], None]]


class Converter:
    """Convert Word and image files to PDF with platform-aware fallbacks."""

    def convert_word_to_pdf(
        self,
        input_path: str | Path,
        output_path: str | Path | None = None,
        progress: ProgressCallback = None,
    ) -> Path:
        """Convert a DOCX file to PDF using docx2pdf or LibreOffice."""

        source = Path(input_path)
        if not source.exists():
            raise FileNotFoundError(f"Word file not found: {source}")
        target = Path(output_path) if output_path else source.with_suffix(".pdf")
        target.parent.mkdir(parents=True, exist_ok=True)

        if progress:
            progress(10, "Preparing Word to PDF conversion")
        errors: List[str] = []

        if platform.system() == "Windows":
            try:
                from docx2pdf import convert  # type: ignore

                if progress:
                    progress(30, "Using docx2pdf")
                convert(str(source), str(target))
                if target.exists():
                    if progress:
                        progress(100, "Conversion complete")
                    return target
            except Exception as exc:
                errors.append(f"docx2pdf failed: {exc}")

        try:
            if progress:
                progress(40, "Using LibreOffice headless")
            self._convert_with_libreoffice(source, target)
            if progress:
                progress(100, "Conversion complete")
            return target
        except Exception as exc:
            errors.append(f"LibreOffice failed: {exc}")

        raise RuntimeError("Word to PDF conversion failed. " + " | ".join(errors))

    def _convert_with_libreoffice(self, source: Path, target: Path) -> None:
        """Run LibreOffice in headless conversion mode."""

        executable = self._find_libreoffice()
        if executable is None:
            raise RuntimeError("LibreOffice executable was not found.")
        with tempfile.TemporaryDirectory(prefix="lifeforge-lo-") as tmp_dir:
            subprocess.run(
                [
                    executable,
                    "--headless",
                    "--convert-to",
                    "pdf",
                    "--outdir",
                    tmp_dir,
                    str(source),
                ],
                check=True,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            generated = Path(tmp_dir) / source.with_suffix(".pdf").name
            if not generated.exists():
                raise RuntimeError("LibreOffice did not produce a PDF file.")
            shutil.move(str(generated), str(target))

    def _find_libreoffice(self) -> Optional[str]:
        """Find a LibreOffice executable on common platforms."""

        names = ["soffice", "libreoffice"]
        for name in names:
            found = shutil.which(name)
            if found:
                return found
        windows_candidates = [
            Path("C:/Program Files/LibreOffice/program/soffice.exe"),
            Path("C:/Program Files (x86)/LibreOffice/program/soffice.exe"),
        ]
        for candidate in windows_candidates:
            if candidate.exists():
                return str(candidate)
        return None

    def enhance_image(self, input_path: str | Path, output_path: str | Path) -> Path:
        """Apply contrast and sharpness enhancement and save a copy."""

        try:
            from PIL import Image, ImageEnhance  # type: ignore
        except ImportError as exc:
            raise RuntimeError("Pillow is required for image enhancement.") from exc

        source = Path(input_path)
        target = Path(output_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        with Image.open(source) as image:
            image = image.convert("RGB")
            image = ImageEnhance.Contrast(image).enhance(1.18)
            image = ImageEnhance.Sharpness(image).enhance(1.25)
            image.save(target)
        return target

    def convert_images_to_pdf(
        self,
        image_paths: Iterable[str | Path],
        output_path: str | Path,
        enhance: bool = True,
        progress: ProgressCallback = None,
    ) -> Path:
        """Convert ordered images into a single PDF."""

        try:
            import img2pdf  # type: ignore
        except ImportError as exc:
            raise RuntimeError("img2pdf is required for image to PDF conversion.") from exc

        sources = [Path(path) for path in image_paths]
        if not sources:
            raise ValueError("Select at least one image.")
        for source in sources:
            if not source.exists():
                raise FileNotFoundError(f"Image not found: {source}")

        target = Path(output_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="lifeforge-img-") as tmp_dir:
            pdf_inputs: List[str] = []
            for index, source in enumerate(sources, start=1):
                if progress:
                    progress(int(index / max(1, len(sources)) * 70), f"Preparing {source.name}")
                if enhance:
                    enhanced = Path(tmp_dir) / f"{index:04d}-{source.stem}.jpg"
                    self.enhance_image(source, enhanced)
                    pdf_inputs.append(str(enhanced))
                else:
                    pdf_inputs.append(str(source))
            if progress:
                progress(85, "Writing PDF")
            with target.open("wb") as handle:
                handle.write(img2pdf.convert(pdf_inputs))
        if progress:
            progress(100, "PDF created")
        return target
