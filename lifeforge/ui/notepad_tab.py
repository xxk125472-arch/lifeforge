"""Rich text notepad with autosave, search, export, and clipboard history."""

from __future__ import annotations

import html
from pathlib import Path
from typing import Any, Optional

from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtGui import QAction, QColor, QTextCharFormat, QTextCursor, QTextListFormat
from PyQt6.QtWidgets import (
    QColorDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QComboBox,
    QSplitter,
    QTextEdit,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from lifeforge.core.text_analyzer import TextAnalyzer
from lifeforge.data.database import Database
from lifeforge.data.settings import AppSettings
from lifeforge.ui.main_window import safe_icon


class NotepadTab(QWidget):
    """Rich text note editor backed by SQLite."""

    def __init__(self, database: Database, settings: AppSettings, main_window: Any) -> None:
        super().__init__()
        self.database = database
        self.settings = settings
        self.main_window = main_window
        self.analyzer = TextAnalyzer()
        self.current_note_id: Optional[int] = None
        self._loading = False
        self._build_ui()
        self.refresh_notes()
        self.refresh_clipboard_history()
        latest = self.database.latest_note()
        if latest:
            self._load_note(latest["id"])
        self.autosave_timer = QTimer(self)
        self.autosave_timer.setInterval(30_000)
        self.autosave_timer.timeout.connect(self.save_current_note)
        self.autosave_timer.start()

    def _build_ui(self) -> None:
        """Create the notepad interface."""

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(12)
        title = QLabel("Rich Text Notepad")
        title.setObjectName("PageTitle")
        layout.addWidget(title)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        sidebar = QWidget()
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(0, 0, 0, 0)
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search notes")
        self.notes_list = QListWidget()
        new_note = QPushButton("New Note")
        sidebar_layout.addWidget(self.search)
        sidebar_layout.addWidget(self.notes_list, 3)
        sidebar_layout.addWidget(QLabel("Clipboard History"))
        self.clipboard_list = QListWidget()
        sidebar_layout.addWidget(self.clipboard_list, 2)
        sidebar_layout.addWidget(new_note)

        editor_panel = QWidget()
        editor_layout = QVBoxLayout(editor_panel)
        editor_layout.setContentsMargins(0, 0, 0, 0)
        self.toolbar = QToolBar()
        self._populate_toolbar()
        self.editor = QTextEdit()
        self.editor.setPlaceholderText("Start writing. Notes auto-save every 30 seconds.")
        self.editor.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.editor.customContextMenuRequested.connect(self._show_context_menu)
        export_layout = QHBoxLayout()
        export_txt = QPushButton("Export TXT")
        export_docx = QPushButton("Export DOCX")
        export_layout.addStretch(1)
        export_layout.addWidget(export_txt)
        export_layout.addWidget(export_docx)
        editor_layout.addWidget(self.toolbar)
        editor_layout.addWidget(self.editor, 1)
        editor_layout.addLayout(export_layout)

        splitter.addWidget(sidebar)
        splitter.addWidget(editor_panel)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 3)
        layout.addWidget(splitter, 1)

        self.search.textChanged.connect(lambda text: self.refresh_notes(query=text))
        self.notes_list.itemClicked.connect(lambda item: self._load_note(int(item.data(Qt.ItemDataRole.UserRole))))
        self.clipboard_list.itemDoubleClicked.connect(self._insert_clipboard_item)
        new_note.clicked.connect(self.new_note)
        export_txt.clicked.connect(self.export_txt)
        export_docx.clicked.connect(self.export_docx)

    def _populate_toolbar(self) -> None:
        """Add formatting actions to the toolbar."""

        bold = QAction(safe_icon("fa5s.bold"), "Bold", self)
        bold.triggered.connect(lambda: self._merge_format("fontWeight", 700))
        italic = QAction(safe_icon("fa5s.italic"), "Italic", self)
        italic.triggered.connect(lambda: self._merge_format("fontItalic", True))
        underline = QAction(safe_icon("fa5s.underline"), "Underline", self)
        underline.triggered.connect(lambda: self._merge_format("fontUnderline", True))
        bullet = QAction(safe_icon("fa5s.list-ul"), "Bullet List", self)
        bullet.triggered.connect(lambda: self._make_list(QTextListFormat.Style.ListDisc))
        numbered = QAction(safe_icon("fa5s.list-ol"), "Numbered List", self)
        numbered.triggered.connect(lambda: self._make_list(QTextListFormat.Style.ListDecimal))
        color = QAction(safe_icon("fa5s.palette"), "Text Color", self)
        color.triggered.connect(self._choose_color)

        self.size_combo = QComboBox()
        for size in ["10", "12", "14", "16", "18", "24", "32"]:
            self.size_combo.addItem(size)
        self.size_combo.setCurrentText("14")
        self.size_combo.currentTextChanged.connect(self._change_font_size)

        for action in (bold, italic, underline, bullet, numbered, color):
            self.toolbar.addAction(action)
        self.toolbar.addWidget(QLabel(" Size "))
        self.toolbar.addWidget(self.size_combo)

    def _merge_format(self, property_name: str, value: Any) -> None:
        """Merge a character format property into the current selection."""

        fmt = QTextCharFormat()
        if property_name == "fontWeight":
            fmt.setFontWeight(value)
        elif property_name == "fontItalic":
            fmt.setFontItalic(value)
        elif property_name == "fontUnderline":
            fmt.setFontUnderline(value)
        self.editor.textCursor().mergeCharFormat(fmt)
        self.editor.mergeCurrentCharFormat(fmt)

    def _change_font_size(self, text: str) -> None:
        """Apply selected font size."""

        fmt = QTextCharFormat()
        fmt.setFontPointSize(float(text))
        self.editor.textCursor().mergeCharFormat(fmt)
        self.editor.mergeCurrentCharFormat(fmt)

    def _choose_color(self) -> None:
        """Apply selected text color."""

        color = QColorDialog.getColor(QColor("#ffffff"), self, "Choose Text Color")
        if not color.isValid():
            return
        fmt = QTextCharFormat()
        fmt.setForeground(color)
        self.editor.textCursor().mergeCharFormat(fmt)
        self.editor.mergeCurrentCharFormat(fmt)

    def _make_list(self, style: QTextListFormat.Style) -> None:
        """Create a bullet or numbered list at the cursor."""

        cursor = self.editor.textCursor()
        list_format = QTextListFormat()
        list_format.setStyle(style)
        cursor.createList(list_format)

    def new_note(self) -> None:
        """Save current note and clear the editor for a new one."""

        self.save_current_note()
        self.current_note_id = None
        self.editor.clear()
        self.notes_list.clearSelection()
        self.editor.setFocus()

    def refresh_notes(self, query: str = "", select_note_id: Optional[int] = None) -> None:
        """Reload the note list."""

        self._loading = True
        self.notes_list.clear()
        for note in self.database.list_notes(query):
            item = QListWidgetItem(f"{note['title']}\n{note['updated_at']}")
            item.setData(Qt.ItemDataRole.UserRole, int(note["id"]))
            self.notes_list.addItem(item)
            if select_note_id and int(note["id"]) == select_note_id:
                self.notes_list.setCurrentItem(item)
        self._loading = False

    def _load_note(self, note_id: int) -> None:
        """Load a saved note into the editor."""

        if self._loading:
            return
        if self.current_note_id != note_id:
            self.save_current_note()
        note = self.database.get_note(note_id)
        if not note:
            return
        self._loading = True
        self.current_note_id = int(note["id"])
        self.editor.setHtml(note["body_html"])
        self._highlight_search(self.search.text())
        self._loading = False

    def save_current_note(self) -> None:
        """Persist the current editor content."""

        if self._loading:
            return
        body_text = self.editor.toPlainText()
        body_html = self.editor.toHtml()
        if not body_text.strip() and self.current_note_id is None:
            return
        title = body_text.strip().splitlines()[0][:80] if body_text.strip() else "Untitled Note"
        self.current_note_id = self.database.upsert_note(title, body_html, body_text, self.current_note_id)
        self.refresh_notes(query=self.search.text(), select_note_id=self.current_note_id)

    def _highlight_search(self, query: str) -> None:
        """Highlight search matches in the current editor."""

        selections = []
        if query.strip():
            document = self.editor.document()
            cursor = document.find(query)
            while not cursor.isNull():
                selection = QTextEdit.ExtraSelection()
                selection.cursor = cursor
                fmt = QTextCharFormat()
                fmt.setBackground(QColor("#4A90D9"))
                selection.format = fmt
                selections.append(selection)
                cursor = document.find(query, cursor)
        self.editor.setExtraSelections(selections)

    def export_txt(self) -> None:
        """Export current note as plain text."""

        path, _ = QFileDialog.getSaveFileName(self, "Export TXT", str(Path.home() / "note.txt"), "Text (*.txt)")
        if not path:
            return
        try:
            Path(path).write_text(self.editor.toPlainText(), encoding="utf-8")
            QMessageBox.information(self, "Export Complete", f"Saved {path}")
        except OSError as exc:
            self.main_window.show_error("Export Failed", str(exc))

    def export_docx(self) -> None:
        """Export current note as a DOCX file."""

        path, _ = QFileDialog.getSaveFileName(self, "Export DOCX", str(Path.home() / "note.docx"), "Word (*.docx)")
        if not path:
            return
        try:
            from docx import Document  # type: ignore

            document = Document()
            for line in self.editor.toPlainText().splitlines() or [""]:
                document.add_paragraph(line)
            document.save(path)
            QMessageBox.information(self, "Export Complete", f"Saved {path}")
        except Exception as exc:
            self.main_window.show_error("Export Failed", str(exc))

    def refresh_clipboard_history(self) -> None:
        """Reload clipboard history."""

        self.clipboard_list.clear()
        for row in self.database.clipboard_history(50):
            preview = row["text"].replace("\n", " ")
            item = QListWidgetItem(f"{preview[:90]}\n{row['created_at']}")
            item.setData(Qt.ItemDataRole.UserRole, row["text"])
            self.clipboard_list.addItem(item)

    def _insert_clipboard_item(self, item: QListWidgetItem) -> None:
        """Insert a clipboard item into the note."""

        self.editor.insertPlainText(str(item.data(Qt.ItemDataRole.UserRole)))

    def _show_context_menu(self, position: Any) -> None:
        """Add translation support to editor context menu."""

        menu = self.editor.createStandardContextMenu(position)
        selected = self.editor.textCursor().selectedText().strip()
        if selected:
            menu.addSeparator()
            action = QAction("Translate Selection", self)
            action.triggered.connect(lambda: self._translate_selection(selected))
            menu.addAction(action)
        menu.exec(self.editor.mapToGlobal(position))

    def _translate_selection(self, selected: str) -> None:
        """Translate selected text with a worker."""

        self.main_window.statusBar().showMessage("Translating...")
        self.main_window.start_worker(
            self.analyzer.translate,
            selected,
            on_finished=lambda result: QMessageBox.information(self, "Translation", html.unescape(str(result))),
            on_failed=lambda error: self.main_window.show_error("Translation Failed", error),
        )
