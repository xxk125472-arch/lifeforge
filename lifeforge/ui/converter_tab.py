"""Format conversion tab for Word and image workflows."""

from __future__ import annotations

from pathlib import Path
from typing import Any, List, Set

from PyQt6.QtCore import QFileSystemWatcher, Qt
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import (
    QCheckBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QProgressBar,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from lifeforge.core.converter import Converter
from lifeforge.data.settings import AppSettings


IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg"}
WORD_EXTENSIONS = {".docx"}


class ImageListWidget(QListWidget):
    """Drag-reorderable image list that stores source paths."""

    def __init__(self) -> None:
        super().__init__()
        self.setDragDropMode(QListWidget.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setSelectionMode(QListWidget.SelectionMode.ExtendedSelection)

    def add_path(self, path: Path) -> None:
        """Add an image path if it is not already present."""

        existing = {self.item(index).data(Qt.ItemDataRole.UserRole) for index in range(self.count())}
        if str(path) in existing:
            return
        item = QListWidgetItem(path.name)
        item.setToolTip(str(path))
        item.setData(Qt.ItemDataRole.UserRole, str(path))
        self.addItem(item)

    def paths(self) -> List[Path]:
        """Return paths in their current visual order."""

        return [Path(self.item(index).data(Qt.ItemDataRole.UserRole)) for index in range(self.count())]


class ConverterTab(QWidget):
    """UI for Word-to-PDF, image-to-PDF, and batch conversion."""

    def __init__(self, settings: AppSettings, main_window: Any) -> None:
        super().__init__()
        self.settings = settings
        self.main_window = main_window
        self.converter = Converter()
        self.batch_watcher = QFileSystemWatcher(self)
        self.batch_seen: Set[str] = set()
        self.batch_output_dir: Path | None = None
        self._build_ui()
        self.batch_watcher.directoryChanged.connect(self._batch_directory_changed)

    def _build_ui(self) -> None:
        """Create conversion controls."""

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(12)
        title = QLabel("Format Converter")
        title.setObjectName("PageTitle")
        layout.addWidget(title)

        word_group = QGroupBox("Word to PDF")
        word_layout = QHBoxLayout(word_group)
        self.word_input = QLineEdit()
        self.word_input.setPlaceholderText("Select a .docx file")
        word_pick = QPushButton("Browse")
        word_convert = QPushButton("Convert")
        word_layout.addWidget(self.word_input, 1)
        word_layout.addWidget(word_pick)
        word_layout.addWidget(word_convert)
        layout.addWidget(word_group)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        image_panel = QGroupBox("Image to PDF")
        image_layout = QVBoxLayout(image_panel)
        image_buttons = QHBoxLayout()
        add_images = QPushButton("Add Images")
        remove_images = QPushButton("Remove Selected")
        clear_images = QPushButton("Clear")
        image_buttons.addWidget(add_images)
        image_buttons.addWidget(remove_images)
        image_buttons.addWidget(clear_images)
        image_layout.addLayout(image_buttons)
        self.image_list = ImageListWidget()
        image_layout.addWidget(self.image_list, 1)
        self.enhance_checkbox = QCheckBox("Auto-enhance contrast and sharpness")
        self.enhance_checkbox.setChecked(True)
        image_convert = QPushButton("Create PDF")
        image_layout.addWidget(self.enhance_checkbox)
        image_layout.addWidget(image_convert)

        preview_panel = QGroupBox("Preview")
        preview_layout = QVBoxLayout(preview_panel)
        self.preview = QLabel("Select an image to preview")
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumHeight(260)
        self.preview.setScaledContents(False)
        preview_layout.addWidget(self.preview, 1)

        splitter.addWidget(image_panel)
        splitter.addWidget(preview_panel)
        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 1)
        layout.addWidget(splitter, 1)

        batch_group = QGroupBox("Batch Convert Folder")
        batch_layout = QHBoxLayout(batch_group)
        self.batch_folder = QLineEdit()
        self.batch_folder.setPlaceholderText("Monitor a folder for new DOCX or image files")
        batch_pick = QPushButton("Choose Folder")
        self.batch_toggle = QPushButton("Start Monitoring")
        batch_layout.addWidget(self.batch_folder, 1)
        batch_layout.addWidget(batch_pick)
        batch_layout.addWidget(self.batch_toggle)
        layout.addWidget(batch_group)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        layout.addWidget(self.progress)

        word_pick.clicked.connect(self._pick_word)
        word_convert.clicked.connect(self._convert_word)
        add_images.clicked.connect(self._add_images)
        remove_images.clicked.connect(self._remove_selected_images)
        clear_images.clicked.connect(self.image_list.clear)
        image_convert.clicked.connect(self._convert_images)
        self.image_list.currentItemChanged.connect(self._preview_current_image)
        batch_pick.clicked.connect(self._pick_batch_folder)
        self.batch_toggle.clicked.connect(self._toggle_batch)

    def _pick_word(self) -> None:
        """Select a Word document."""

        path, _ = QFileDialog.getOpenFileName(self, "Select Word Document", str(Path.home()), "Word (*.docx)")
        if path:
            self.word_input.setText(path)

    def _convert_word(self) -> None:
        """Convert selected Word document to PDF."""

        source = Path(self.word_input.text().strip())
        if not source.exists():
            self.main_window.show_error("Word to PDF", "Select an existing .docx file.")
            return
        target, _ = QFileDialog.getSaveFileName(self, "Save PDF", str(source.with_suffix(".pdf")), "PDF (*.pdf)")
        if not target:
            return
        self._set_busy(True)
        self.main_window.start_worker(
            self.converter.convert_word_to_pdf,
            source,
            Path(target),
            _inject_progress=True,
            on_progress=self._update_progress,
            on_finished=self._conversion_finished,
            on_failed=self._conversion_failed,
        )

    def _add_images(self) -> None:
        """Add images to the ordered conversion list."""

        paths, _ = QFileDialog.getOpenFileNames(
            self,
            "Select Images",
            str(Path.home()),
            "Images (*.png *.jpg *.jpeg)",
        )
        for raw_path in paths:
            self.image_list.add_path(Path(raw_path))
        if self.image_list.count() and self.image_list.currentRow() < 0:
            self.image_list.setCurrentRow(0)

    def _remove_selected_images(self) -> None:
        """Remove selected images from the list."""

        for item in self.image_list.selectedItems():
            self.image_list.takeItem(self.image_list.row(item))

    def _preview_current_image(self, current: QListWidgetItem | None, previous: QListWidgetItem | None = None) -> None:
        """Show the selected image preview."""

        if current is None:
            self.preview.setText("Select an image to preview")
            self.preview.setPixmap(QPixmap())
            return
        path = Path(current.data(Qt.ItemDataRole.UserRole))
        pixmap = QPixmap(str(path))
        if pixmap.isNull():
            self.preview.setText("Preview unavailable")
            return
        self.preview.setPixmap(
            pixmap.scaled(
                self.preview.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        )

    def _convert_images(self) -> None:
        """Convert ordered images to one PDF."""

        paths = self.image_list.paths()
        if not paths:
            self.main_window.show_error("Image to PDF", "Add at least one image.")
            return
        target, _ = QFileDialog.getSaveFileName(self, "Save PDF", str(Path.home() / "images.pdf"), "PDF (*.pdf)")
        if not target:
            return
        self._set_busy(True)
        self.main_window.start_worker(
            self.converter.convert_images_to_pdf,
            paths,
            Path(target),
            self.enhance_checkbox.isChecked(),
            _inject_progress=True,
            on_progress=self._update_progress,
            on_finished=self._conversion_finished,
            on_failed=self._conversion_failed,
        )

    def _pick_batch_folder(self) -> None:
        """Choose a folder to monitor."""

        path = QFileDialog.getExistingDirectory(self, "Choose Batch Folder", str(Path.home()))
        if path:
            self.batch_folder.setText(path)

    def _toggle_batch(self) -> None:
        """Start or stop folder monitoring."""

        if self.batch_watcher.directories():
            self.batch_watcher.removePaths(self.batch_watcher.directories())
            self.batch_toggle.setText("Start Monitoring")
            self.main_window.statusBar().showMessage("Batch monitoring stopped.", 4000)
            return
        folder = Path(self.batch_folder.text().strip())
        if not folder.exists() or not folder.is_dir():
            self.main_window.show_error("Batch Convert", "Choose an existing folder to monitor.")
            return
        self.batch_output_dir = folder / "lifeforge-output"
        self.batch_output_dir.mkdir(exist_ok=True)
        self.batch_seen = {str(path) for path in folder.iterdir() if path.is_file()}
        self.batch_watcher.addPath(str(folder))
        self.batch_toggle.setText("Stop Monitoring")
        self.main_window.statusBar().showMessage(f"Monitoring {folder}", 4000)

    def _batch_directory_changed(self, folder: str) -> None:
        """Auto-convert new files added to the monitored folder."""

        directory = Path(folder)
        if self.batch_output_dir is None:
            return
        for path in directory.iterdir():
            if not path.is_file() or str(path) in self.batch_seen:
                continue
            self.batch_seen.add(str(path))
            suffix = path.suffix.lower()
            if suffix in WORD_EXTENSIONS:
                target = self.batch_output_dir / path.with_suffix(".pdf").name
                self.main_window.start_worker(
                    self.converter.convert_word_to_pdf,
                    path,
                    target,
                    on_finished=lambda result: self.main_window.statusBar().showMessage(f"Batch converted {result}", 5000),
                    on_failed=lambda error: self.main_window.statusBar().showMessage(error, 8000),
                )
            elif suffix in IMAGE_EXTENSIONS:
                target = self.batch_output_dir / path.with_suffix(".pdf").name
                self.main_window.start_worker(
                    self.converter.convert_images_to_pdf,
                    [path],
                    target,
                    True,
                    on_finished=lambda result: self.main_window.statusBar().showMessage(f"Batch converted {result}", 5000),
                    on_failed=lambda error: self.main_window.statusBar().showMessage(error, 8000),
                )

    def _update_progress(self, value: int, message: str) -> None:
        """Update progress bar and status text."""

        self.progress.setValue(max(0, min(100, value)))
        if message:
            self.main_window.statusBar().showMessage(message)

    def _conversion_finished(self, result: Any) -> None:
        """Show conversion result."""

        self._set_busy(False)
        self.progress.setValue(100)
        QMessageBox.information(self, "Conversion Complete", f"Saved PDF:\n{result}")

    def _conversion_failed(self, message: str) -> None:
        """Show conversion failure."""

        self._set_busy(False)
        self.main_window.show_error("Conversion Failed", message)

    def _set_busy(self, busy: bool) -> None:
        """Toggle progress state."""

        if busy:
            self.progress.setValue(0)
        else:
            self.progress.setValue(max(self.progress.value(), 0))
