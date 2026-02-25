"""
Converter Dialog - PyQt5 GUI for batch video format conversion.

Python port of TheCrunchometerConverter.m
Converts various video formats to MP4 using FFmpeg.

Author: Ranier Gutiérrez (Python Port)
"""

import os
import subprocess
import platform
from pathlib import Path
from typing import List, Optional
from dataclasses import dataclass

from qtpy.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout,
    QPushButton, QLabel, QListWidget, QTextEdit,
    QProgressBar, QFileDialog, QMessageBox, QListWidgetItem,
    QApplication, QWidget, QComboBox
)
from qtpy.QtCore import Qt, QThread, Signal
from qtpy.QtGui import QFont, QPixmap

from app_paths import ffmpeg_path as _get_ffmpeg, subprocess_args as _sp_args


# =============================================================================
# DATA STRUCTURES
# =============================================================================

@dataclass
class ConversionResult:
    """Result of a single file conversion."""
    input_file: str
    output_file: str
    success: bool
    message: str


# =============================================================================
# CONVERSION WORKER THREAD
# =============================================================================

class ConversionWorker(QThread):
    """
    Background worker for batch video conversion.
    """

    progress = Signal(int, int, str)  # current, total, filename
    file_completed = Signal(object)    # ConversionResult
    finished = Signal(int, int)        # success_count, error_count
    error = Signal(str)

    def __init__(
        self,
        ffmpeg_path: str,
        video_files: List[Path],
        output_format: str = 'mp4',
        crf: int = 17,
        preset: str = 'fast',
        copy_mode: bool = False
    ):
        super().__init__()
        self.ffmpeg_path = ffmpeg_path
        self.video_files = video_files
        self.output_format = output_format
        self.crf = crf
        self.preset = preset
        self.copy_mode = copy_mode
        self.cancelled = False

    def run(self):
        """Execute batch conversion."""
        success_count = 0
        error_count = 0
        total = len(self.video_files)

        for i, video_file in enumerate(self.video_files):
            if self.cancelled:
                break

            self.progress.emit(i + 1, total, video_file.name)

            # Build output path
            output_file = video_file.with_suffix(f'.{self.output_format}')

            # Skip if input is already target format
            if video_file.suffix.lower() == f'.{self.output_format}':
                result = ConversionResult(
                    str(video_file), str(output_file),
                    True, "Skipped (already MP4)"
                )
                self.file_completed.emit(result)
                continue

            # Build FFmpeg command based on conversion mode
            if self.copy_mode:
                # Fast remux: copy all streams without re-encoding
                cmd = [
                    self.ffmpeg_path, '-y',
                    '-i', str(video_file),
                    '-c', 'copy',
                    str(output_file)
                ]
            else:
                # High quality re-encode with libx264
                cmd = [
                    self.ffmpeg_path, '-y',
                    '-i', str(video_file),
                    '-c:v', 'libx264',
                    '-crf', str(self.crf),
                    '-preset', self.preset,
                    '-c:a', 'aac', '-b:a', '192k',
                    str(output_file)
                ]

            try:
                process = subprocess.run(
                    cmd,
                    capture_output=True,
                    check=True,
                    **_sp_args()
                )
                result = ConversionResult(
                    str(video_file), str(output_file),
                    True, "Conversion successful"
                )
                success_count += 1
            except subprocess.CalledProcessError as e:
                result = ConversionResult(
                    str(video_file), str(output_file),
                    False, f"Error: {e.stderr.decode()[:100]}"
                )
                error_count += 1
            except Exception as e:
                result = ConversionResult(
                    str(video_file), str(output_file),
                    False, f"Error: {str(e)}"
                )
                error_count += 1

            self.file_completed.emit(result)

        self.finished.emit(success_count, error_count)

    def cancel(self):
        """Request cancellation."""
        self.cancelled = True


# =============================================================================
# CONVERTER DIALOG
# =============================================================================

class ConverterDialog(QDialog):
    """
    Converter Dialog - Python port of TheCrunchometerConverter.m

    Converts various video formats to MP4 using FFmpeg with high quality
    encoding (libx264 crf 17).
    """

    # Supported input formats
    SUPPORTED_FORMATS = {'.mkv', '.avi', '.mov', '.mp4', '.wmv', '.flv', '.webm', '.m4v', '.mts'}

    # Color scheme
    COLORS = {
        'background': '#262626',
        'button_bg': '#404040',
        'button_text': '#FFFFFF',
        'title': '#FFA500',      # Orange
        'label': '#E5E5E5',
        'log_bg': '#000000',
        'log_text': '#00FF00',   # Green
        'convert_btn': '#0073BC', # Blue
        'list_bg': '#F0F0F0',
    }

    def __init__(self, parent=None):
        super().__init__(parent)

        self.ffmpeg_path = ""
        self.video_files: List[Path] = []
        self.source_folder = ""
        self.worker: Optional[ConversionWorker] = None

        self.init_ui()
        self.check_ffmpeg()

    # --- Readable message boxes (override dark background) ---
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
        self.setWindowTitle("The Crunchometer Converter")
        self.setFixedSize(640, 520)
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

        layout = QVBoxLayout()
        layout.setSpacing(10)
        layout.setContentsMargins(20, 15, 20, 15)

        # === TITLE ===
        title_label = QLabel("THE CRUNCHOMETER")
        title_label.setFont(QFont('Arial', 24, QFont.Bold))
        title_label.setStyleSheet(f"color: {self.COLORS['title']};")
        title_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(title_label)

        # Subtitle
        subtitle = QLabel("VIDEO FORMAT CONVERTER")
        subtitle.setFont(QFont('Arial', 12))
        subtitle.setStyleSheet(f"color: {self.COLORS['label']};")
        subtitle.setAlignment(Qt.AlignCenter)
        layout.addWidget(subtitle)

        layout.addSpacing(10)

        # === FOLDER SELECTION ===
        folder_row = QHBoxLayout()

        self.btn_select = QPushButton("Select Folder")
        self.btn_select.setFixedWidth(120)
        self.btn_select.setFixedHeight(35)
        self.btn_select.setStyleSheet(f"""
            QPushButton {{
                background-color: {self.COLORS['button_bg']};
                color: {self.COLORS['button_text']};
                border: none;
                border-radius: 3px;
                font-weight: bold;
            }}
            QPushButton:hover {{ background-color: #505050; }}
            QPushButton:pressed {{ background-color: #303030; }}
        """)
        self.btn_select.clicked.connect(self.select_folder)
        folder_row.addWidget(self.btn_select)

        self.label_folder = QLabel("No folder selected")
        self.label_folder.setStyleSheet(f"color: {self.COLORS['label']}; padding-left: 10px;")
        folder_row.addWidget(self.label_folder, 1)

        layout.addLayout(folder_row)

        # === CONVERSION MODE SELECTOR ===
        mode_row = QHBoxLayout()

        mode_label = QLabel("Mode:")
        mode_label.setFixedWidth(50)
        mode_label.setStyleSheet(f"color: {self.COLORS['label']}; font-weight: bold;")
        mode_row.addWidget(mode_label)

        self.combo_mode = QComboBox()
        self.combo_mode.addItems([
            "High Quality (re-encode)",
            "Fast Copy (remux, no re-encode)"
        ])
        self.combo_mode.setStyleSheet(f"""
            QComboBox {{
                background-color: {self.COLORS['button_bg']};
                color: {self.COLORS['button_text']};
                border: 1px solid #666666;
                border-radius: 3px;
                padding: 5px 10px;
                font-size: 11px;
            }}
            QComboBox:hover {{ border-color: #0073BC; }}
            QComboBox::drop-down {{
                border: none;
                width: 20px;
            }}
            QComboBox QAbstractItemView {{
                background-color: {self.COLORS['button_bg']};
                color: {self.COLORS['button_text']};
                selection-background-color: #0073BC;
            }}
        """)
        self.combo_mode.currentIndexChanged.connect(self._on_mode_changed)
        mode_row.addWidget(self.combo_mode, 1)

        layout.addLayout(mode_row)

        # === FILE LIST AND CONVERT BUTTON ===
        content_row = QHBoxLayout()

        # File list
        self.file_list = QListWidget()
        self.file_list.setStyleSheet(f"""
            QListWidget {{
                background-color: {self.COLORS['list_bg']};
                color: #000000;
                border: 1px solid #888888;
                border-radius: 3px;
            }}
            QListWidget::item {{
                padding: 3px;
            }}
            QListWidget::item:selected {{
                background-color: #0078D7;
                color: white;
            }}
        """)
        self.file_list.setMinimumHeight(120)
        content_row.addWidget(self.file_list, 2)

        # Convert button
        self.btn_convert = QPushButton("CONVERT\nTO MP4")
        self.btn_convert.setFixedWidth(120)
        self.btn_convert.setFont(QFont('Arial', 14, QFont.Bold))
        self.btn_convert.setStyleSheet(f"""
            QPushButton {{
                background-color: {self.COLORS['convert_btn']};
                color: white;
                border: none;
                border-radius: 5px;
                padding: 15px;
            }}
            QPushButton:hover {{ background-color: #0088DD; }}
            QPushButton:pressed {{ background-color: #005599; }}
            QPushButton:disabled {{ background-color: #555555; color: #888888; }}
        """)
        self.btn_convert.setEnabled(False)
        self.btn_convert.clicked.connect(self.start_conversion)
        content_row.addWidget(self.btn_convert)

        layout.addLayout(content_row)

        # === STATUS ===
        self.status_label = QLabel("Waiting...")
        self.status_label.setStyleSheet(f"color: {self.COLORS['label']};")
        layout.addWidget(self.status_label)

        # === PROGRESS BAR ===
        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setFixedHeight(25)
        self.progress_bar.setStyleSheet("""
            QProgressBar {
                border: 1px solid #555555;
                border-radius: 3px;
                text-align: center;
                background-color: #404040;
                color: white;
            }
            QProgressBar::chunk {
                background-color: #0073BC;
            }
        """)
        layout.addWidget(self.progress_bar)

        # === LOG AREA ===
        log_label = QLabel("System Log:")
        log_label.setStyleSheet(f"color: {self.COLORS['label']};")
        layout.addWidget(log_label)

        self.log_area = QTextEdit()
        self.log_area.setReadOnly(True)
        self.log_area.setFont(QFont('Courier', 10))
        self.log_area.setStyleSheet(f"""
            QTextEdit {{
                background-color: {self.COLORS['log_bg']};
                color: {self.COLORS['log_text']};
                border: 1px solid #555555;
                border-radius: 3px;
                padding: 5px;
            }}
        """)
        self.log_area.setMinimumHeight(100)
        layout.addWidget(self.log_area)

        self.setLayout(layout)

    def check_ffmpeg(self):
        """Check FFmpeg availability using centralized app_paths detection."""
        self.log_message("Initializing FFmpeg detection...")

        ff = _get_ffmpeg()
        try:
            subprocess.run([ff, '-version'], capture_output=True, check=True, **_sp_args())
            self.ffmpeg_path = ff
            self.log_message(f"FFmpeg detected: {ff}")
            return
        except (subprocess.CalledProcessError, FileNotFoundError):
            pass

        # Not found
        self.log_message("ERROR: FFmpeg not found!")
        self._show_msg(
            QMessageBox.Critical, "FFmpeg Not Found",
            "FFmpeg is required for video conversion.\n\n"
            "Please install FFmpeg:\n"
            "  macOS: brew install ffmpeg\n"
            "  Ubuntu: sudo apt install ffmpeg\n"
            "  Windows: Download from ffmpeg.org"
        )
        self.btn_select.setEnabled(False)

    def select_folder(self):
        """Select source folder with videos."""
        folder = QFileDialog.getExistingDirectory(
            self, "Select Source Folder",
            self.source_folder or ""
        )

        if not folder:
            return

        self.source_folder = folder

        # Shorten display path
        display_path = folder
        if len(display_path) > 50:
            display_path = "..." + display_path[-47:]
        self.label_folder.setText(f"Folder: {display_path}")

        # Scan for videos
        self.video_files = []
        folder_path = Path(folder)

        for ext in self.SUPPORTED_FORMATS:
            self.video_files.extend(folder_path.glob(f'*{ext}'))
            self.video_files.extend(folder_path.glob(f'*{ext.upper()}'))

        # Remove duplicates and sort
        self.video_files = sorted(set(self.video_files))

        # Update list
        self.file_list.clear()
        for vf in self.video_files:
            self.file_list.addItem(vf.name)

        if not self.video_files:
            self._show_msg(
                QMessageBox.Information, "No Files",
                "No compatible video files found in this folder."
            )
            self.btn_convert.setEnabled(False)
            self.status_label.setText("No files found.")
        else:
            self.btn_convert.setEnabled(True)
            self.status_label.setText(f"{len(self.video_files)} files found.")
            self.log_message(f"Folder loaded. {len(self.video_files)} videos queued.")

    def start_conversion(self):
        """Start batch conversion."""
        if not self.video_files or not self.ffmpeg_path:
            return

        if self.worker is not None and self.worker.isRunning():
            # Cancel running conversion
            self.worker.cancel()
            self._update_convert_button_text()
            return

        # Determine conversion mode from dropdown
        use_copy = self.combo_mode.currentIndex() == 1
        mode_name = "Fast Copy (remux)" if use_copy else "High Quality (re-encode)"

        self.log_message("=" * 40)
        self.log_message(f"Starting batch conversion — {mode_name}")
        self.log_message("=" * 40)

        # Disable controls during conversion
        self.btn_select.setEnabled(False)
        self.combo_mode.setEnabled(False)
        self.btn_convert.setText("CANCEL")

        # Create worker with the selected mode
        self.worker = ConversionWorker(
            ffmpeg_path=self.ffmpeg_path,
            video_files=self.video_files,
            output_format='mp4',
            crf=17,
            preset='fast',
            copy_mode=use_copy
        )

        self.worker.progress.connect(self.on_progress)
        self.worker.file_completed.connect(self.on_file_completed)
        self.worker.finished.connect(self.on_finished)

        self.worker.start()

    def on_progress(self, current: int, total: int, filename: str):
        """Handle progress update."""
        percent = int((current / total) * 100)
        self.progress_bar.setValue(percent)
        self.status_label.setText(f"Processing {current} of {total}: {filename}")
        self.log_message(f"--> Processing: {filename}")

    def on_file_completed(self, result: ConversionResult):
        """Handle single file completion."""
        if result.success:
            self.log_message(f"   [OK] {result.message}")
        else:
            self.log_message(f"   [ERROR] {result.message}")

    def on_finished(self, success_count: int, error_count: int):
        """Handle batch completion."""
        total = success_count + error_count

        self.log_message("=" * 40)
        self.log_message("PROCESS FINISHED")
        self.log_message(f"  Total: {total}")
        self.log_message(f"  Success: {success_count}")
        self.log_message(f"  Failed: {error_count}")
        self.log_message("=" * 40)

        # Reset UI
        self.progress_bar.setValue(100)
        self.status_label.setText("Process Completed.")
        self.btn_select.setEnabled(True)
        self.combo_mode.setEnabled(True)
        self._update_convert_button_text()

        self._show_msg(
            QMessageBox.Information, "Conversion Complete",
            f"Batch conversion finished!\n\n"
            f"Total: {total}\n"
            f"Success: {success_count}\n"
            f"Failed: {error_count}"
        )

    def _on_mode_changed(self, index: int):
        """Handle conversion mode dropdown change."""
        self._update_convert_button_text()
        if index == 0:
            self.log_message("Mode: High Quality (libx264 re-encode, CRF 17)")
        else:
            self.log_message("Mode: Fast Copy (stream remux, no re-encoding)")

    def _update_convert_button_text(self):
        """Update the convert button label based on the selected mode."""
        if self.combo_mode.currentIndex() == 1:
            self.btn_convert.setText("FAST COPY\nTO MP4")
        else:
            self.btn_convert.setText("CONVERT\nTO MP4")

    def log_message(self, text: str):
        """Append message to log."""
        self.log_area.append(text)
        scrollbar = self.log_area.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())

    def closeEvent(self, event):
        """Handle close - cancel any running conversion."""
        if self.worker is not None and self.worker.isRunning():
            reply = self._show_question(
                "Conversion in Progress",
                "A conversion is still running. Cancel and close?",
            )
            if reply == QMessageBox.Yes:
                self.worker.cancel()
                self.worker.wait(2000)
                event.accept()
            else:
                event.ignore()
        else:
            event.accept()


# =============================================================================
# LAUNCH FUNCTION
# =============================================================================

def launch_converter(parent=None):
    """Launch the Converter dialog."""
    dialog = ConverterDialog(parent)
    return dialog.exec_()


if __name__ == "__main__":
    import sys
    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    dialog = ConverterDialog()
    dialog.show()
    sys.exit(app.exec_())
