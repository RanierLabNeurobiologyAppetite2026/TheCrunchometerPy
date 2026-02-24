"""
Audio Extractor Dialog - PyQt5 GUI for batch audio extraction.

Python port of TheCrunchometerAudioExtractor.m UI.
Provides a visual interface for batch extraction of audio from video files.

Author: Ranier Gutiérrez (Python Port)
"""

import os
from pathlib import Path
from datetime import datetime
from typing import List, Optional

from qtpy.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout,
    QPushButton, QLabel, QListWidget, QTextEdit,
    QProgressBar, QFileDialog, QMessageBox, QComboBox,
    QSpinBox, QGroupBox, QFrame, QListWidgetItem, QApplication,
    QSizePolicy, QWidget
)
from qtpy.QtCore import Qt, QThread, Signal, QSize
from qtpy.QtGui import QFont, QPixmap, QColor, QIcon, QPainter, QPen, QBrush

from audio_extractor import (
    AudioExtractor, ExtractionResult, ExtractionStatus, BatchProgress
)
from app_paths import resource_path


class ExtractionWorker(QThread):
    """
    Background worker for batch audio extraction.

    Runs extraction in a separate thread to keep UI responsive.

    Signals
    -------
    progress : BatchProgress
        Emitted for each file processed
    file_completed : ExtractionResult
        Emitted when a single file completes
    finished : list
        Emitted when batch completes with all results
    error : str
        Emitted on fatal error
    """

    progress = Signal(object)          # BatchProgress
    file_completed = Signal(object)    # ExtractionResult
    finished = Signal(list)            # List[ExtractionResult]
    error = Signal(str)                # Error message

    def __init__(
        self,
        extractor: AudioExtractor,
        video_files: List[str],
        output_dir: str,
        audio_format: str = 'ogg',
        quality: str = 'maximum',
        sample_rate: int = 44100,
        channels: int = 1,
        max_workers: int = 4,
        skip_existing: bool = True
    ):
        super().__init__()
        self.extractor = extractor
        self.video_files = video_files
        self.output_dir = output_dir
        self.audio_format = audio_format
        self.quality = quality
        self.sample_rate = sample_rate
        self.channels = channels
        self.max_workers = max_workers
        self.skip_existing = skip_existing

    def run(self):
        """Execute batch extraction in background thread."""
        try:
            results = self.extractor.extract_batch(
                self.video_files,
                self.output_dir,
                audio_format=self.audio_format,
                quality=self.quality,
                sample_rate=self.sample_rate,
                channels=self.channels,
                max_workers=self.max_workers,
                skip_existing=self.skip_existing,
                progress_callback=self._on_progress
            )
            self.finished.emit(results)
        except Exception as e:
            self.error.emit(str(e))

    def _on_progress(self, progress: BatchProgress):
        """Callback for progress updates."""
        self.progress.emit(progress)


class GaugeWidget(QProgressBar):
    """
    Custom gauge-style progress bar similar to MATLAB's linear gauge.
    Shows tick marks and percentage.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setRange(0, 100)
        self.setValue(0)
        self.setTextVisible(True)
        self.setMinimumHeight(25)
        self.setStyleSheet("""
            QProgressBar {
                border: 1px solid #555555;
                border-radius: 3px;
                text-align: right;
                padding-right: 10px;
                background-color: #E0E0E0;
                color: #000000;
                font-size: 10px;
            }
            QProgressBar::chunk {
                background-color: #4CAF50;
                border-radius: 2px;
            }
        """)

    def setFormat(self, format_str):
        """Override to show custom format."""
        super().setFormat(format_str)


class AudioExtractorDialog(QDialog):
    """
    Audio Extractor Dialog Window.

    Replicates TheCrunchometerAudioExtractor.m UI in PyQt5.
    Provides batch audio extraction functionality with progress tracking.

    Parameters
    ----------
    parent : QWidget, optional
        Parent widget
    """

    # Color scheme matching MATLAB original
    COLORS = {
        'background': '#262626',      # Dark gray background
        'button_bg': '#333333',       # Button background
        'button_text': '#FFFFFF',     # White text
        'title': '#FFFFFF',           # White title
        'label': '#CCCCCC',           # Light gray labels
        'log_bg': '#000000',          # Black log background
        'log_text': '#00FF00',        # Green terminal text
        'extract_btn': '#0078D7',     # Blue extract button
        'list_bg': '#FFFFFF',         # White list background
        'list_text': '#000000',       # Black list text
    }

    def __init__(self, parent=None):
        super().__init__(parent)

        # Initialize state
        self.extractor = None
        self.video_files: List[Path] = []
        self.input_folder = ""
        self.output_folder = ""
        self.worker: Optional[ExtractionWorker] = None

        # Build UI
        self.init_ui()

        # Check system requirements
        self.check_system()

    # --- Readable message boxes (override dark background) ---
    # Use * selector to force light theme on ALL internal widgets
    # (macOS ignores QMessageBox selector for the dialog background)
    _MSG_STYLE = (
        "* { background-color: #F0F0F0; color: #000000; }"
        "QPushButton { background-color: #E0E0E0; color: #000000;"
        "  border: 1px solid #AAAAAA; border-radius: 3px;"
        "  padding: 5px 15px; min-width: 60px; }"
        "QPushButton:hover { background-color: #D0D0D0; }"
    )

    def _show_msg(self, icon, title, text):
        """Show a QMessageBox with explicit light styling."""
        box = QMessageBox(icon, title, text, QMessageBox.Ok, self)
        box.setStyleSheet(self._MSG_STYLE)
        box.exec_()

    def _show_question(self, title, text):
        """Show a Yes/No question with explicit light styling."""
        box = QMessageBox(QMessageBox.Question, title, text,
                          QMessageBox.Yes | QMessageBox.No, self)
        box.setDefaultButton(QMessageBox.No)
        box.setStyleSheet(self._MSG_STYLE)
        return box.exec_()

    def init_ui(self):
        """Build the UI matching MATLAB layout."""
        self.setWindowTitle("The Crunchometer Audio Extractor")
        self.setFixedSize(500, 600)
        self.setStyleSheet(f"""
            background-color: {self.COLORS['background']};
            QMessageBox {{
                background-color: #F0F0F0;
                color: #000000;
            }}
            QMessageBox QLabel {{
                color: #000000;
            }}
            QMessageBox QPushButton {{
                background-color: #E0E0E0;
                color: #000000;
                border: 1px solid #AAAAAA;
                border-radius: 3px;
                padding: 5px 15px;
                min-width: 60px;
            }}
            QMessageBox QPushButton:hover {{
                background-color: #D0D0D0;
            }}
        """)

        # Main layout
        layout = QVBoxLayout()
        layout.setSpacing(10)
        layout.setContentsMargins(20, 15, 20, 15)

        # === BRANDING SECTION (Logo + Title) ===
        self._create_branding(layout)

        # === FOLDER BUTTONS SECTION ===
        self._create_folder_section(layout)

        # === FILE LIST ===
        self._create_file_list(layout)

        # === EXTRACT BUTTON ===
        self._create_extract_button(layout)

        # === STATUS & GAUGE ===
        self._create_status_section(layout)

        # === LOG AREA ===
        self._create_log_area(layout)

        self.setLayout(layout)

    def _create_branding(self, layout: QVBoxLayout):
        """Create logo and title section - MATLAB style."""
        # Logo container
        logo_container = QWidget()
        logo_container.setStyleSheet("background-color: transparent;")
        logo_layout = QVBoxLayout()
        logo_layout.setContentsMargins(0, 0, 0, 0)
        logo_layout.setSpacing(5)

        # Try to load logo
        logo_label = QLabel()
        logo_path = resource_path('logo_crunchometer.png')

        if os.path.exists(logo_path):
            pixmap = QPixmap(logo_path)
            # Scale to fit within bounds while keeping aspect ratio
            pixmap = pixmap.scaled(280, 120, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            logo_label.setPixmap(pixmap)
        else:
            # Fallback: text logo
            logo_label.setText(
                '<div style="text-align: center;">'
                '<span style="font-size: 14px; color: white; font-weight: bold;">THE</span><br>'
                '<span style="font-size: 28px; color: #FF8C00; font-weight: bold;">CRUNCHOMETER</span>'
                '</div>'
            )

        logo_label.setAlignment(Qt.AlignCenter)
        logo_layout.addWidget(logo_label)

        # Subtitle: AUDIO EXTRACTOR TURBO
        subtitle = QLabel("AUDIO EXTRACTOR TURBO")
        subtitle.setFont(QFont('Arial', 16, QFont.Bold))
        subtitle.setStyleSheet(f"color: {self.COLORS['title']};")
        subtitle.setAlignment(Qt.AlignCenter)
        logo_layout.addWidget(subtitle)

        logo_container.setLayout(logo_layout)
        layout.addWidget(logo_container)

        layout.addSpacing(10)

    def _create_folder_section(self, layout: QVBoxLayout):
        """Create input/output folder buttons - MATLAB style."""
        # Source Video Folder row
        input_row = QHBoxLayout()
        input_row.setSpacing(15)

        btn_input = QPushButton("Source Video Folder")
        btn_input.setFixedWidth(150)
        btn_input.setFixedHeight(30)
        btn_input.setStyleSheet(f"""
            QPushButton {{
                background-color: {self.COLORS['button_bg']};
                color: {self.COLORS['button_text']};
                border: 1px solid #555555;
                border-radius: 3px;
                font-size: 11px;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background-color: #444444;
            }}
            QPushButton:pressed {{
                background-color: #222222;
            }}
        """)
        btn_input.setCursor(Qt.PointingHandCursor)
        btn_input.clicked.connect(self.select_input_folder)
        input_row.addWidget(btn_input)

        self.label_input = QLabel("No folder selected")
        self.label_input.setStyleSheet(f"color: {self.COLORS['label']}; font-size: 11px;")
        self.label_input.setWordWrap(True)
        input_row.addWidget(self.label_input, 1)

        layout.addLayout(input_row)

        # Output Audio Folder row
        output_row = QHBoxLayout()
        output_row.setSpacing(15)

        btn_output = QPushButton("Output Audio Folder")
        btn_output.setFixedWidth(150)
        btn_output.setFixedHeight(30)
        btn_output.setStyleSheet(f"""
            QPushButton {{
                background-color: {self.COLORS['button_bg']};
                color: {self.COLORS['button_text']};
                border: 1px solid #555555;
                border-radius: 3px;
                font-size: 11px;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background-color: #444444;
            }}
            QPushButton:pressed {{
                background-color: #222222;
            }}
        """)
        btn_output.setCursor(Qt.PointingHandCursor)
        btn_output.clicked.connect(self.select_output_folder)
        output_row.addWidget(btn_output)

        self.label_output = QLabel("No folder selected")
        self.label_output.setStyleSheet(f"color: {self.COLORS['label']}; font-size: 11px;")
        self.label_output.setWordWrap(True)
        output_row.addWidget(self.label_output, 1)

        layout.addLayout(output_row)

        layout.addSpacing(5)

    def _create_file_list(self, layout: QVBoxLayout):
        """Create file list widget - MATLAB style with white background."""
        self.file_list = QListWidget()
        self.file_list.setStyleSheet(f"""
            QListWidget {{
                background-color: {self.COLORS['list_bg']};
                color: {self.COLORS['list_text']};
                border: 1px solid #888888;
                border-radius: 0px;
                font-size: 11px;
            }}
            QListWidget::item {{
                padding: 3px 5px;
            }}
            QListWidget::item:selected {{
                background-color: #0078D7;
                color: white;
            }}
        """)
        self.file_list.setMinimumHeight(100)
        self.file_list.setMaximumHeight(120)

        # Add placeholder items like MATLAB
        for i in range(1, 5):
            self.file_list.addItem(f"Item {i}")

        layout.addWidget(self.file_list)

        layout.addSpacing(5)

    def _create_extract_button(self, layout: QVBoxLayout):
        """Create main extraction button - MATLAB style blue button."""
        self.btn_extract = QPushButton("START BATCH EXTRACTION (.OGG)")
        self.btn_extract.setFont(QFont('Arial', 12, QFont.Bold))
        self.btn_extract.setFixedHeight(45)
        self.btn_extract.setCursor(Qt.PointingHandCursor)
        self.btn_extract.setStyleSheet(f"""
            QPushButton {{
                background-color: {self.COLORS['extract_btn']};
                color: white;
                border: none;
                border-radius: 3px;
                font-size: 13px;
                font-weight: bold;
            }}
            QPushButton:hover {{
                background-color: #0088E8;
            }}
            QPushButton:pressed {{
                background-color: #0068C7;
            }}
            QPushButton:disabled {{
                background-color: #555555;
                color: #888888;
            }}
        """)
        self.btn_extract.clicked.connect(self.start_extraction)
        self.btn_extract.setEnabled(False)
        layout.addWidget(self.btn_extract)

        layout.addSpacing(5)

    def _create_status_section(self, layout: QVBoxLayout):
        """Create status label and gauge - MATLAB style."""
        status_layout = QHBoxLayout()
        status_layout.setSpacing(15)

        # Status label
        self.status_label = QLabel("Ready to crunch.")
        self.status_label.setStyleSheet(f"color: {self.COLORS['label']}; font-size: 11px;")
        self.status_label.setMinimumWidth(150)
        status_layout.addWidget(self.status_label)

        # Gauge-style progress bar (like MATLAB linear gauge)
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setTextVisible(True)
        self.progress_bar.setFormat("%p%")
        self.progress_bar.setFixedHeight(22)
        self.progress_bar.setStyleSheet("""
            QProgressBar {
                border: 1px solid #666666;
                border-radius: 2px;
                text-align: center;
                background-color: #D0D0D0;
                color: #000000;
                font-size: 9px;
            }
            QProgressBar::chunk {
                background-color: #4CAF50;
            }
        """)
        status_layout.addWidget(self.progress_bar, 1)

        # Tick marks label (simulating gauge ticks)
        ticks_label = QLabel("0   20   40   60   80  100")
        ticks_label.setStyleSheet("color: #888888; font-size: 8px;")
        ticks_label.setAlignment(Qt.AlignRight)

        layout.addLayout(status_layout)

    def _create_log_area(self, layout: QVBoxLayout):
        """Create terminal-style log output area - MATLAB style."""
        self.log_area = QTextEdit()
        self.log_area.setReadOnly(True)
        self.log_area.setFont(QFont('Courier', 10))
        self.log_area.setStyleSheet(f"""
            QTextEdit {{
                background-color: {self.COLORS['log_bg']};
                color: {self.COLORS['log_text']};
                border: 1px solid #555555;
                border-radius: 0px;
                padding: 5px;
            }}
        """)
        self.log_area.setMinimumHeight(120)
        layout.addWidget(self.log_area)

    # === CALLBACKS ===

    def check_system(self):
        """Check ffmpeg availability on startup - MATLAB style messages."""
        self.log_message("Initializing Crunchometer Audio System...")

        try:
            self.extractor = AudioExtractor()
            self.log_message(">> SYSTEM CHECK: FFmpeg DETECTED.")
            self.log_message(">> MODE: Turbo Parallel Extraction Enabled.")
        except RuntimeError as e:
            self.log_message(f">> ERROR: FFmpeg NOT FOUND!")
            self.log_message(f">> {str(e)}")
            self._show_msg(
                QMessageBox.Critical,
                "FFmpeg Not Found",
                f"FFmpeg is required for audio extraction.\n\n{str(e)}"
            )

    def select_input_folder(self):
        """Handle input folder selection."""
        folder = QFileDialog.getExistingDirectory(
            self,
            "Select Video Source Folder",
            self.input_folder or ""
        )

        if folder:
            self.input_folder = folder
            # Show shortened path
            display_path = folder
            if len(display_path) > 40:
                display_path = "..." + display_path[-37:]
            self.label_input.setText(display_path)
            self.label_input.setStyleSheet(f"color: {self.COLORS['title']}; font-size: 11px;")

            # Scan for videos
            if self.extractor:
                self.video_files = self.extractor.scan_folder(folder)
                self.update_file_list()

                # Auto-set output folder if not set
                if not self.output_folder:
                    self.output_folder = folder
                    display_output = folder
                    if len(display_output) > 40:
                        display_output = "..." + display_output[-37:]
                    self.label_output.setText(display_output)
                    self.label_output.setStyleSheet(f"color: {self.COLORS['title']}; font-size: 11px;")

                self.update_extract_button()

    def select_output_folder(self):
        """Handle output folder selection."""
        folder = QFileDialog.getExistingDirectory(
            self,
            "Select Output Audio Folder",
            self.output_folder or self.input_folder or ""
        )

        if folder:
            self.output_folder = folder
            display_path = folder
            if len(display_path) > 40:
                display_path = "..." + display_path[-37:]
            self.label_output.setText(display_path)
            self.label_output.setStyleSheet(f"color: {self.COLORS['title']}; font-size: 11px;")
            self.update_extract_button()

    def update_file_list(self):
        """Update the file list widget."""
        self.file_list.clear()

        for video_file in self.video_files:
            self.file_list.addItem(video_file.name)

        self.log_message(f">> Found {len(self.video_files)} video file(s).")

    def update_extract_button(self):
        """Enable/disable extract button based on state."""
        can_extract = (
            self.extractor is not None and
            len(self.video_files) > 0 and
            self.output_folder != ""
        )
        self.btn_extract.setEnabled(can_extract)

    def start_extraction(self):
        """Start batch extraction process."""
        if self.worker is not None and self.worker.isRunning():
            # Cancel current extraction
            self.extractor.cancel()
            self.btn_extract.setText("START BATCH EXTRACTION (.OGG)")
            return

        # Prepare extraction
        self.log_message("")
        self.log_message("=" * 50)
        self.log_message(">> Starting batch extraction...")
        self.log_message(f">> Files to process: {len(self.video_files)}")
        self.log_message("=" * 50)

        # Update button
        self.btn_extract.setText("STOP EXTRACTION")
        self.status_label.setText("Processing...")

        # Create worker
        self.worker = ExtractionWorker(
            extractor=self.extractor,
            video_files=[str(f) for f in self.video_files],
            output_dir=self.output_folder,
            audio_format='ogg',
            quality='maximum',
            sample_rate=44100,
            channels=1,  # Mono
            max_workers=4,
            skip_existing=True
        )

        # Connect signals
        self.worker.progress.connect(self.on_progress)
        self.worker.finished.connect(self.on_extraction_finished)
        self.worker.error.connect(self.on_extraction_error)

        # Start
        self.worker.start()

    def on_progress(self, progress: BatchProgress):
        """Update progress bar and log."""
        self.progress_bar.setValue(int(progress.percent))
        self.status_label.setText(f"Processing {progress.current}/{progress.total}")

        # Log based on status
        status_icon = "✓" if "COMPLETED" in progress.status.upper() else (
            "⏭" if "SKIPPED" in progress.status.upper() else "✗"
        )
        self.log_message(f"  {status_icon} {progress.current_file}")

    def on_extraction_finished(self, results: List[ExtractionResult]):
        """Handle extraction completion."""
        # Count results
        completed = sum(1 for r in results if r.status == ExtractionStatus.COMPLETED)
        skipped = sum(1 for r in results if r.status == ExtractionStatus.SKIPPED)
        errors = sum(1 for r in results if r.status == ExtractionStatus.ERROR)

        # Log summary
        self.log_message("")
        self.log_message("=" * 50)
        self.log_message("EXTRACTION COMPLETE")
        self.log_message(f"  ✓ Completed: {completed}")
        self.log_message(f"  ⏭ Skipped: {skipped}")
        self.log_message(f"  ✗ Errors: {errors}")
        self.log_message("=" * 50)

        # Reset UI
        self.progress_bar.setValue(100)
        self.status_label.setText(f"Done! {completed} files extracted")
        self.btn_extract.setText("START BATCH EXTRACTION (.OGG)")

        # Show completion message
        self._show_msg(
            QMessageBox.Information,
            "Extraction Complete",
            f"Batch extraction finished!\n\n"
            f"✓ Completed: {completed}\n"
            f"⏭ Skipped: {skipped}\n"
            f"✗ Errors: {errors}\n\n"
            f"Output folder:\n{self.output_folder}"
        )

    def on_extraction_error(self, error_message: str):
        """Handle extraction error."""
        self.log_message(f"\n>> ERROR: {error_message}")
        self.status_label.setText("Error occurred")
        self.btn_extract.setText("START BATCH EXTRACTION (.OGG)")

        self._show_msg(
            QMessageBox.Critical,
            "Extraction Error",
            f"An error occurred during extraction:\n\n{error_message}"
        )

    def log_message(self, text: str):
        """Append message to log area."""
        self.log_area.append(text)

        # Auto-scroll to bottom
        scrollbar = self.log_area.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def closeEvent(self, event):
        """Handle dialog close - cancel any running extraction."""
        if self.worker is not None and self.worker.isRunning():
            reply = self._show_question(
                "Extraction in Progress",
                "An extraction is still running. Cancel and close?",
            )

            if reply == QMessageBox.Yes:
                self.extractor.cancel()
                self.worker.wait(2000)  # Wait up to 2 seconds
                event.accept()
            else:
                event.ignore()
        else:
            event.accept()


def launch_audio_extractor(parent=None):
    """
    Launch the Audio Extractor dialog.

    Convenience function for integration with main app.

    Parameters
    ----------
    parent : QWidget, optional
        Parent widget for the dialog

    Returns
    -------
    int
        Dialog result (QDialog.Accepted or QDialog.Rejected)
    """
    dialog = AudioExtractorDialog(parent)
    return dialog.exec_()


if __name__ == "__main__":
    # Test standalone
    import sys

    app = QApplication(sys.argv)

    # Apply dark theme to application
    app.setStyle('Fusion')

    dialog = AudioExtractorDialog()
    dialog.show()

    sys.exit(app.exec_())
