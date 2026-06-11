"""Document text extraction services."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import List

from .ocr_engine import OCREngine


SUPPORTED_EXTENSIONS = {".docx", ".pdf", ".png", ".jpg", ".jpeg"}


@dataclass
class DocumentReadResult:
    """Structured result returned after reading a document."""

    path: Path
    kind: str
    text: str
    warnings: List[str] = field(default_factory=list)


class DocumentReader:
    """Read DOCX, PDF, and image documents without blocking UI code."""

    def __init__(self, ocr_engine: OCREngine | None = None) -> None:
        self.ocr_engine = ocr_engine or OCREngine()

    def read(self, file_path: str | Path) -> DocumentReadResult:
        """Read a supported file and return extracted text."""

        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"File not found: {path}")
        extension = path.suffix.lower()
        if extension not in SUPPORTED_EXTENSIONS:
            raise ValueError(f"Unsupported file type: {extension}")
        if extension == ".docx":
            return self._read_docx(path)
        if extension == ".pdf":
            return self._read_pdf(path)
        return self._read_image(path)

    def _read_docx(self, path: Path) -> DocumentReadResult:
        """Extract text from a DOCX file while preserving paragraph breaks."""

        try:
            from docx import Document  # type: ignore
        except ImportError as exc:
            raise RuntimeError("python-docx is required to read DOCX files.") from exc

        document = Document(str(path))
        paragraphs = [paragraph.text for paragraph in document.paragraphs]
        return DocumentReadResult(path=path, kind="docx", text="\n\n".join(paragraphs).strip())

    def _read_pdf(self, path: Path) -> DocumentReadResult:
        """Extract PDF text and OCR pages when the PDF has no text layer."""

        try:
            import fitz  # type: ignore
            from PIL import Image  # type: ignore
        except ImportError as exc:
            raise RuntimeError("PyMuPDF and Pillow are required to read PDF files.") from exc

        warnings: List[str] = []
        text_parts: List[str] = []
        with fitz.open(str(path)) as document:
            for page in document:
                page_text = page.get_text("text").strip()
                if page_text:
                    text_parts.append(page_text)

            extracted = "\n\n".join(text_parts).strip()
            if extracted:
                return DocumentReadResult(path=path, kind="pdf", text=extracted, warnings=warnings)

            warnings.append("No PDF text layer was found; OCR was used for each page.")
            ocr_parts: List[str] = []
            for page in document:
                pixmap = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
                image = Image.frombytes("RGB", [pixmap.width, pixmap.height], pixmap.samples)
                ocr_text = self.ocr_engine.extract_text_from_pil_image(image)
                if ocr_text:
                    ocr_parts.append(ocr_text)

        return DocumentReadResult(path=path, kind="pdf", text="\n\n".join(ocr_parts).strip(), warnings=warnings)

    def _read_image(self, path: Path) -> DocumentReadResult:
        """Run OCR on an image file."""

        text = self.ocr_engine.extract_text_from_image(path)
        return DocumentReadResult(path=path, kind="image", text=text)
