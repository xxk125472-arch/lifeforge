"""Document reading, analysis, translation, and transcription tab."""

from __future__ import annotations

import html
from datetime import datetime
from pathlib import Path
from typing import Any, List

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QAction, QTextCharFormat, QTextCursor
from PyQt6.QtWidgets import (
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListWidget,
    QMenu,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from lifeforge.core.audio_transcriber import AudioTranscriber
from lifeforge.core.document_reader import DocumentReadResult, DocumentReader, SUPPORTED_EXTENSIONS
from lifeforge.core.ocr_engine import OCREngine
from lifeforge.core.text_analyzer import SpellingIssue, TextAnalyzer
from lifeforge.data.database import Database
from lifeforge.data.settings import AppSettings


class DropTextEdit(QTextEdit):
    """QTextEdit that emits file paths dropped onto it."""

    files_dropped = pyqtSignal(list)

    def __init__(self) -> None:
        super().__init__()
        self.setAcceptDrops(True)

    def dragEnterEvent(self, event: Any) -> None:
        """Accept supported file drops."""

        if event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            super().dragEnterEvent(event)

    def dropEvent(self, event: Any) -> None:
        """Emit local file paths from a drop."""

        paths = [url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()]
        if paths:
            self.files_dropped.emit(paths)
            event.acceptProposedAction()
        else:
            super().dropEvent(event)


class DocumentTab(QWidget):
    """UI for document loading, OCR, spell-checking, summaries, and audio."""

    def __init__(self, database: Database, settings: AppSettings, main_window: Any) -> None:
        super().__init__()
        self.database = database
        self.settings = settings
        self.main_window = main_window
        self.reader = DocumentReader(OCREngine(str(settings.get("ocr_languages", "chi_sim+eng"))))
        self.analyzer = TextAnalyzer()
        self.transcriber = AudioTranscriber()
        self.current_path: Path | None = None
        self._last_recording: Path | None = None
        self._build_ui()

    def _build_ui(self) -> None:
        """Create the document analysis layout."""

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(12)

        header = QHBoxLayout()
        title = QLabel("Document Reading & Analysis")
        title.setObjectName("PageTitle")
        self.load_button = QPushButton("Open Document")
        self.spell_button = QPushButton("Check Spelling")
        self.summary_button = QPushButton("Summarize")
        self.record_button = QPushButton("Record")
        self.transcribe_button = QPushButton("Transcribe WAV")
        header.addWidget(title, 1)
        for button in (
            self.load_button,
            self.spell_button,
            self.summary_button,
            self.record_button,
            self.transcribe_button,
        ):
            header.addWidget(button)
        layout.addLayout(header)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        self.editor = DropTextEdit()
        self.editor.setPlaceholderText("Drop a DOCX, PDF, PNG, JPG, or JPEG here.")
        self.editor.files_dropped.connect(self._load_first_supported_drop)
        self.editor.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.editor.customContextMenuRequested.connect(self._show_context_menu)

        side = QWidget()
        side_layout = QVBoxLayout(side)
        side_layout.setContentsMargins(0, 0, 0, 0)
        side_layout.addWidget(QLabel("Suggestions"))
        self.suggestions = QListWidget()
        side_layout.addWidget(self.suggestions, 1)

        self.summary_group = QGroupBox("Summary")
        self.summary_group.setCheckable(True)
        self.summary_group.setChecked(True)
        summary_layout = QVBoxLayout(self.summary_group)
        self.summary_edit = QTextEdit()
        self.summary_edit.setReadOnly(True)
        summary_layout.addWidget(self.summary_edit)
        self.summary_group.toggled.connect(self.summary_edit.setVisible)
        side_layout.addWidget(self.summary_group, 1)

        splitter.addWidget(self.editor)
        splitter.addWidget(side)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 1)
        layout.addWidget(splitter, 1)

        self.load_button.clicked.connect(self.open_document)
        self.spell_button.clicked.connect(self.check_spelling)
        self.summary_button.clicked.connect(self.summarize)
        self.record_button.clicked.connect(self.record_audio)
        self.transcribe_button.clicked.connect(self.transcribe_audio_file)

    def _load_first_supported_drop(self, paths: List[str]) -> None:
        """Load the first supported dropped file."""

        for raw_path in paths:
            path = Path(raw_path)
            if path.suffix.lower() in SUPPORTED_EXTENSIONS:
                self.load_document(path)
                return
        self.main_window.show_error("Unsupported Drop", "Drop a .docx, .pdf, .png, .jpg, or .jpeg file.")

    def open_document(self) -> None:
        """Open a file picker and read the selected document."""

        path, _ = QFileDialog.getOpenFileName(
            self,
            "Open Document",
            str(self.settings.default_save_directory()),
            "Documents (*.docx *.pdf *.png *.jpg *.jpeg)",
        )
        if path:
            self.load_document(Path(path))

    def load_document(self, path: Path) -> None:
        """Read a document in a background thread."""

        self._set_busy(True, f"Reading {path.name}...")
        self.main_window.start_worker(
            self.reader.read,
            path,
            on_finished=self._document_loaded,
            on_failed=self._operation_failed,
        )

    def _document_loaded(self, result: DocumentReadResult) -> None:
        """Display loaded document text."""

        self._set_busy(False)
        self.current_path = result.path
        self.editor.setPlainText(result.text)
        self.summary_edit.clear()
        self.suggestions.clear()
        self._clear_highlights()
        for warning in result.warnings:
            self.suggestions.addItem(f"Warning: {warning}")
        self.main_window.statusBar().showMessage(f"Loaded {result.path.name}", 4000)

    def check_spelling(self) -> None:
        """Run spelling analysis for the current text."""

        text = self.editor.toPlainText()
        if not text.strip():
            self.main_window.show_info("Check Spelling", "Load or enter text before checking spelling.")
            return
        self._set_busy(True, "Checking spelling...")
        self.main_window.start_worker(
            self.analyzer.check_spelling,
            text,
            on_finished=self._spelling_finished,
            on_failed=self._operation_failed,
        )

    def _spelling_finished(self, issues: List[SpellingIssue]) -> None:
        """Render spelling issues in the side panel and editor."""

        self._set_busy(False)
        self.suggestions.clear()
        if not issues:
            self.suggestions.addItem("No spelling issues found.")
        for issue in issues:
            suggestion = ", ".join(issue.replacements) if issue.replacements else "No suggestions"
            self.suggestions.addItem(f"{issue.language}: {issue.message} ({suggestion})")
        self._highlight_issues(issues)

    def summarize(self) -> None:
        """Generate a five-to-seven sentence summary."""

        text = self.editor.toPlainText()
        if not text.strip():
            self.main_window.show_info("Summarize", "Load or enter text before summarizing.")
            return
        self._set_busy(True, "Summarizing...")
        self.main_window.start_worker(
            self.analyzer.summarize,
            text,
            on_finished=self._summary_finished,
            on_failed=self._operation_failed,
        )

    def _summary_finished(self, summary: str) -> None:
        """Display generated summary."""

        self._set_busy(False)
        self.summary_group.setChecked(True)
        self.summary_edit.setPlainText(summary or "No summary could be generated.")

    def _show_context_menu(self, position: Any) -> None:
        """Add translation to the editor context menu."""

        menu: QMenu = self.editor.createStandardContextMenu(position)
        selected = self.editor.textCursor().selectedText().strip()
        if selected:
            menu.addSeparator()
            translate_action = QAction("Translate Selection", self)
            translate_action.triggered.connect(lambda: self.translate_selection(selected))
            menu.addAction(translate_action)
        menu.exec(self.editor.mapToGlobal(position))

    def translate_selection(self, selected: str) -> None:
        """Translate selected text and show it in a popup."""

        self._set_busy(True, "Translating...")
        self.main_window.start_worker(
            self.analyzer.translate,
            selected,
            on_finished=lambda translation: self._translation_finished(str(translation)),
            on_failed=self._operation_failed,
        )

    def _translation_finished(self, translation: str) -> None:
        """Show translated text."""

        self._set_busy(False)
        QMessageBox.information(self, "Translation", translation)

    def record_audio(self) -> None:
        """Record microphone audio and save it to the recordings directory."""

        seconds, ok = QInputDialog.getInt(self, "Record Audio", "Duration in seconds:", 30, 1, 3600)
        if not ok:
            return
        target = self.settings.recordings_dir / f"recording-{datetime.now().strftime('%Y%m%d-%H%M%S')}.wav"
        self._set_busy(True, "Recording...")
        self.main_window.start_worker(
            self.transcriber.record_microphone,
            target,
            seconds,
            on_finished=self._recording_finished,
            on_failed=self._operation_failed,
        )

    def _recording_finished(self, result: Any) -> None:
        """Store latest recording path after capture."""

        self._set_busy(False)
        self._last_recording = Path(result.path)
        self.main_window.statusBar().showMessage(f"Recording saved: {self._last_recording}. Transcribing...")
        self._set_busy(True, "Transcribing recording...")
        self.main_window.start_worker(
            self.transcriber.transcribe,
            self._last_recording,
            on_finished=self._transcription_finished,
            on_failed=self._operation_failed,
        )

    def transcribe_audio_file(self) -> None:
        """Pick a WAV file and transcribe it with Whisper."""

        default_dir = str(self._last_recording.parent if self._last_recording else self.settings.recordings_dir)
        path, _ = QFileDialog.getOpenFileName(self, "Transcribe Audio", default_dir, "Audio Files (*.wav *.mp3 *.m4a)")
        if not path:
            return
        self._set_busy(True, "Transcribing...")
        self.main_window.start_worker(
            self.transcriber.transcribe,
            Path(path),
            on_finished=self._transcription_finished,
            on_failed=self._operation_failed,
        )

    def _transcription_finished(self, text: str) -> None:
        """Insert a transcription into the document view and save it as a note."""

        self._set_busy(False)
        if not text.strip():
            self.main_window.show_info("Transcription", "Whisper returned no text.")
            return
        self.editor.append("\n\n--- Transcription ---\n" + text)
        safe = html.escape(text).replace("\n", "<br>")
        note_id = self.database.upsert_note("Audio Transcription", safe, text)
        if hasattr(self.main_window, "notepad_tab"):
            self.main_window.notepad_tab.refresh_notes(select_note_id=note_id)
        self.main_window.show_info("Transcription Saved", "The transcription was inserted and saved as a note.")

    def _highlight_issues(self, issues: List[SpellingIssue]) -> None:
        """Underline spelling issues inside the editor."""

        selections: List[QTextEdit.ExtraSelection] = []
        text_length = len(self.editor.toPlainText())
        for issue in issues:
            if issue.length <= 0 or issue.offset < 0 or issue.offset >= text_length:
                continue
            cursor = self.editor.textCursor()
            cursor.setPosition(issue.offset)
            cursor.movePosition(QTextCursor.MoveOperation.Right, QTextCursor.MoveMode.KeepAnchor, issue.length)
            fmt = QTextCharFormat()
            fmt.setUnderlineColor(Qt.GlobalColor.red)
            fmt.setUnderlineStyle(QTextCharFormat.UnderlineStyle.SpellCheckUnderline)
            selection = QTextEdit.ExtraSelection()
            selection.cursor = cursor
            selection.format = fmt
            selections.append(selection)
        self.editor.setExtraSelections(selections)

    def _clear_highlights(self) -> None:
        """Remove editor highlights."""

        self.editor.setExtraSelections([])

    def _set_busy(self, busy: bool, message: str = "") -> None:
        """Toggle busy state for action buttons."""

        for button in (
            self.load_button,
            self.spell_button,
            self.summary_button,
            self.record_button,
            self.transcribe_button,
        ):
            button.setEnabled(not busy)
        if message:
            self.main_window.statusBar().showMessage(message)

    def _operation_failed(self, message: str) -> None:
        """Show operation failure and restore controls."""

        self._set_busy(False)
        self.main_window.show_error("Document Operation Failed", message)
