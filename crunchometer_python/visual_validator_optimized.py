#!/usr/bin/env python3
"""
Visual Validator (Montage) - OPTIMIZED VERSION
Fixes freeze issue by loading thumbnails asynchronously
"""

import sys
from pathlib import Path
import json
import cv2
import shutil
from qtpy.QtWidgets import (QApplication, QDialog, QWidget, QVBoxLayout,
                             QHBoxLayout, QGridLayout, QLabel, QPushButton,
                             QComboBox, QScrollArea, QFrame, QMessageBox,
                             QProgressDialog, QToolTip, QSlider, QShortcut)
from qtpy.QtCore import Qt, QSize, Signal, QThread, QTimer
from qtpy.QtGui import QPixmap, QImage, QFont, QColor, QPalette, QKeySequence
# Video rendering uses OpenCV + QTimer (not QVideoWidget) to avoid
# 'Internal data stream error' on systems without Qt multimedia plugins.
# QMediaPlayer is used ONLY for audio-only playback (no video output).
try:
    from qtpy.QtMultimedia import QMediaPlayer, QAudioOutput
    from qtpy.QtCore import QUrl
    HAS_AUDIO = True
except ImportError:
    HAS_AUDIO = False
from audio_player import AudioPlayer
from app_paths import subprocess_args as _sp_args
from crunchometer.core.colors import get_all_colors


class ThumbnailLoader(QThread):
    """Background thread for loading thumbnails without freezing UI."""

    thumbnail_ready = Signal(object, QPixmap)  # card, pixmap

    def __init__(self, card, snippet_file):
        super().__init__()
        self.card = card
        self.snippet_file = snippet_file

    def run(self):
        """Load thumbnail in background."""
        try:
            cap = cv2.VideoCapture(str(self.snippet_file))
            ret, frame = cap.read()
            cap.release()

            if ret:
                # Convert BGR to RGB
                frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                h, w, ch = frame_rgb.shape
                bytes_per_line = ch * w
                qt_image = QImage(frame_rgb.data, w, h, bytes_per_line,
                                 QImage.Format_RGB888)
                pixmap = QPixmap.fromImage(qt_image)
                scaled = pixmap.scaled(180, 150, Qt.KeepAspectRatio,
                                      Qt.SmoothTransformation)
                self.thumbnail_ready.emit(self.card, scaled)
        except Exception as e:
            print(f"Error loading thumbnail: {e}")


class VideoPlayerDialog(QDialog):
    """
    OpenCV-based video player dialog with autoplay.

    Uses QTimer + cv2.VideoCapture instead of QMediaPlayer to avoid
    'Internal data stream error' caused by missing Qt multimedia plugins.

    Features:
    - Autoplay on open (no extra clicks needed)
    - Press SPACE to pause/resume
    - Press ESCAPE or Q to close
    - Progress slider with seek support
    - Loops automatically at end
    """

    def __init__(self, video_path, snippet_number=0, parent=None):
        super().__init__(parent)
        self.video_path = video_path
        self.snippet_number = snippet_number
        self.cap = None
        self.timer = None
        self.is_playing = False
        self.total_frames = 0
        self.fps = 30.0
        self.current_frame = 0
        self._slider_pressed = False
        self.audio_player = None  # QMediaPlayer for audio-only playback
        self._audio_process = None  # Fallback subprocess for audio

        self.setup_ui()
        self.setup_shortcuts()
        self.load_video()

    def setup_ui(self):
        """Build the player UI."""
        self.setWindowTitle(f"Snippet #{self.snippet_number:03d}")
        self.setMinimumSize(800, 600)
        self.setStyleSheet("background-color: black;")

        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Video display label (replaces QVideoWidget)
        self.video_label = QLabel()
        self.video_label.setAlignment(Qt.AlignCenter)
        self.video_label.setStyleSheet("background-color: black;")
        layout.addWidget(self.video_label, stretch=1)

        # Control bar (minimal)
        control_bar = QWidget()
        control_bar.setFixedHeight(40)
        control_bar.setStyleSheet("background-color: #1a1a1a;")
        control_layout = QHBoxLayout()
        control_layout.setContentsMargins(10, 5, 10, 5)

        # Play/Pause button
        self.btn_play = QPushButton("⏸")
        self.btn_play.setFixedSize(30, 30)
        self.btn_play.clicked.connect(self.toggle_play)
        self.btn_play.setStyleSheet("""
            QPushButton {
                background-color: #333;
                color: white;
                border: none;
                border-radius: 15px;
                font-size: 14px;
            }
            QPushButton:hover { background-color: #555; }
        """)
        control_layout.addWidget(self.btn_play)

        # Progress slider
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setStyleSheet("""
            QSlider::groove:horizontal {
                background: #333;
                height: 6px;
                border-radius: 3px;
            }
            QSlider::handle:horizontal {
                background: #ff6600;
                width: 12px;
                margin: -3px 0;
                border-radius: 6px;
            }
            QSlider::sub-page:horizontal {
                background: #ff6600;
                border-radius: 3px;
            }
        """)
        self.slider.sliderPressed.connect(self._on_slider_pressed)
        self.slider.sliderReleased.connect(self._on_slider_released)
        control_layout.addWidget(self.slider, stretch=1)

        # Time label
        self.time_label = QLabel("0:00 / 0:00")
        self.time_label.setStyleSheet("color: #888; font-size: 11px;")
        control_layout.addWidget(self.time_label)

        # Close hint
        hint = QLabel("ESC to close")
        hint.setStyleSheet("color: #555; font-size: 10px; margin-left: 10px;")
        control_layout.addWidget(hint)

        control_bar.setLayout(control_layout)
        layout.addWidget(control_bar)

        self.setLayout(layout)

        # Frame update timer (replaces QMediaPlayer)
        self.timer = QTimer()
        self.timer.timeout.connect(self._next_frame)

    def _on_slider_pressed(self):
        """Pause frame updates while user drags slider."""
        self._slider_pressed = True

    def _on_slider_released(self):
        """Seek to slider position when user releases it."""
        self._slider_pressed = False
        self.seek_position(self.slider.value())

    def setup_shortcuts(self):
        """Setup keyboard shortcuts."""
        # SPACE to toggle play/pause
        QShortcut(QKeySequence(Qt.Key_Space), self, self.toggle_play)
        # Q to quit
        QShortcut(QKeySequence(Qt.Key_Q), self, self.close)
        # ESC already closes dialog by default

    def load_video(self):
        """Load video with OpenCV (frames) and QMediaPlayer (audio)."""
        try:
            self.cap = cv2.VideoCapture(str(self.video_path))
            if not self.cap.isOpened():
                print(f"[VALIDATOR] Could not open video: {self.video_path}")
                self._fallback_to_system_player()
                return

            self.fps = self.cap.get(cv2.CAP_PROP_FPS) or 30.0
            self.total_frames = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT))
            duration_ms = int((self.total_frames / self.fps) * 1000) if self.fps > 0 else 0
            self.slider.setRange(0, duration_ms)
            self.current_frame = 0

            # Update duration display
            self.time_label.setText(f"0:00 / {self._format_time(duration_ms)}")

            # Start audio playback (audio-only, no video output)
            self._start_audio()

            # Start video frame playback
            interval = max(1, int(1000 / self.fps))
            self.timer.start(interval)
            self.is_playing = True
            self.btn_play.setText("⏸")
        except Exception as e:
            print(f"[VALIDATOR] Error loading video with OpenCV: {e}")
            self._fallback_to_system_player()

    def _start_audio(self):
        """
        Start audio-only playback.

        Primary backend: AudioPlayer (macOS afplay / ffplay subprocess).
        Fallback: QMediaPlayer if Qt6 multimedia plugins are installed.
        """
        # Primary: AudioPlayer (subprocess-based, no Qt6 plugins needed)
        self._audio_helper = AudioPlayer()
        if self._audio_helper.play(str(self.video_path)):
            print("[VALIDATOR] Audio: AudioPlayer (afplay/ffplay)")
            return

        # Fallback: QMediaPlayer (only if Qt6 multimedia backend is present)
        if HAS_AUDIO and AudioPlayer.has_qt_multimedia_backend():
            try:
                self.audio_player = QMediaPlayer()
                self.audio_output = QAudioOutput()
                self.audio_player.setAudioOutput(self.audio_output)
                url = QUrl.fromLocalFile(str(self.video_path))
                self.audio_player.setSource(url)
                self.audio_player.play()
                print("[VALIDATOR] Audio: QMediaPlayer (audio-only)")
                return
            except Exception as e:
                print(f"[VALIDATOR] QMediaPlayer audio failed: {e}")
                self.audio_player = None

        print("[VALIDATOR] Audio: no audio backend available")

    def _next_frame(self):
        """Read and display the next frame from the video."""
        if not self.cap or not self.cap.isOpened() or self._slider_pressed:
            return

        ret, frame = self.cap.read()
        if not ret:
            # End of video - loop back to start
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            self.current_frame = 0
            # Also loop audio back to start
            if self.audio_player:
                self.audio_player.setPosition(0)
                self.audio_player.play()
            ret, frame = self.cap.read()
            if not ret:
                self.timer.stop()
                self.is_playing = False
                self.btn_play.setText("▶")
                return

        self.current_frame = int(self.cap.get(cv2.CAP_PROP_POS_FRAMES))

        # Convert BGR to RGB and display
        frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        h, w, ch = frame_rgb.shape
        bytes_per_line = ch * w
        qt_image = QImage(frame_rgb.data, w, h, bytes_per_line, QImage.Format_RGB888)

        # Scale to fit the label while keeping aspect ratio
        label_size = self.video_label.size()
        pixmap = QPixmap.fromImage(qt_image).scaled(
            label_size, Qt.KeepAspectRatio, Qt.SmoothTransformation
        )
        self.video_label.setPixmap(pixmap)

        # Update slider and time
        position_ms = int((self.current_frame / self.fps) * 1000) if self.fps > 0 else 0
        duration_ms = int((self.total_frames / self.fps) * 1000) if self.fps > 0 else 0
        self.slider.setValue(position_ms)
        self.time_label.setText(f"{self._format_time(position_ms)} / {self._format_time(duration_ms)}")

    def toggle_play(self):
        """Toggle between play and pause (video + audio)."""
        if self.is_playing:
            self.timer.stop()
            self.is_playing = False
            self.btn_play.setText("▶")
            # Pause audio
            if self.audio_player:
                self.audio_player.pause()
        else:
            if self.cap and self.cap.isOpened():
                interval = max(1, int(1000 / self.fps))
                self.timer.start(interval)
                self.is_playing = True
                self.btn_play.setText("⏸")
                # Resume audio
                if self.audio_player:
                    self.audio_player.play()

    def seek_position(self, position_ms):
        """Seek to position in video and audio (in milliseconds)."""
        if self.cap and self.cap.isOpened() and self.fps > 0:
            frame_num = int((position_ms / 1000.0) * self.fps)
            frame_num = max(0, min(frame_num, self.total_frames - 1))
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, frame_num)
            self.current_frame = frame_num

            # Sync audio to the same position
            if self.audio_player:
                self.audio_player.setPosition(position_ms)

            # Show the frame at the seek position immediately
            ret, frame = self.cap.read()
            if ret:
                frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                h, w, ch = frame_rgb.shape
                bytes_per_line = ch * w
                qt_image = QImage(frame_rgb.data, w, h, bytes_per_line, QImage.Format_RGB888)
                label_size = self.video_label.size()
                pixmap = QPixmap.fromImage(qt_image).scaled(
                    label_size, Qt.KeepAspectRatio, Qt.SmoothTransformation
                )
                self.video_label.setPixmap(pixmap)

    def _format_time(self, ms):
        """Format milliseconds to M:SS."""
        seconds = ms // 1000
        minutes = seconds // 60
        seconds = seconds % 60
        return f"{minutes}:{seconds:02d}"

    def _fallback_to_system_player(self):
        """Open video with system default player as fallback."""
        print(f"[VALIDATOR] Falling back to system video player")
        try:
            import subprocess
            import platform
            system = platform.system()
            if system == 'Darwin':
                subprocess.Popen(['open', str(self.video_path)], **_sp_args())
            elif system == 'Windows':
                subprocess.Popen(['start', str(self.video_path)], shell=True, **_sp_args())
            else:
                subprocess.Popen(['xdg-open', str(self.video_path)])
        except Exception as e:
            print(f"[VALIDATOR] System player also failed: {e}")
        self.close()

    def keyPressEvent(self, event):
        """Handle key presses."""
        if event.key() == Qt.Key_Escape:
            self.close()
        else:
            super().keyPressEvent(event)

    def closeEvent(self, event):
        """Clean up video and audio resources on close."""
        if self.timer:
            self.timer.stop()
        if self.cap:
            self.cap.release()
        # Stop audio
        if self.audio_player:
            self.audio_player.stop()
        if hasattr(self, '_audio_helper'):
            self._audio_helper.stop()
        if self._audio_process:
            try:
                self._audio_process.terminate()
            except Exception:
                pass
        super().closeEvent(event)


class SnippetCard(QFrame):
    """
    Snippet card with hover-to-play video preview using OpenCV.

    Uses QTimer + cv2.VideoCapture instead of QMediaPlayer to avoid
    'Internal data stream error' on systems without Qt multimedia plugins.

    Features:
    - Hover over card to auto-play video preview (no clicks needed!)
    - Mouse leave pauses and restores thumbnail
    - Click to select/deselect for reclassification
    - Shows snippet number from filename
    """

    clicked = Signal(str)
    double_clicked = Signal(str)

    def __init__(self, snippet_file, category, index=0, parent=None):
        super().__init__(parent)
        self.snippet_file = Path(snippet_file)
        self.category = category
        self.index = index
        self.selected = False
        self.thumbnail_loader = None
        self.thumbnail_pixmap = None  # Store thumbnail for restore after video
        self.is_playing = False
        self._audio_player = AudioPlayer()  # Subprocess audio (no Qt6 plugins needed)

        # OpenCV-based hover preview (replaces QMediaPlayer)
        self.hover_cap = None  # cv2.VideoCapture opened on hover
        self.hover_timer = QTimer()
        self.hover_timer.timeout.connect(self._animate_frame)

        self.setup_ui()
        self.load_thumbnail_async()

    def setup_ui(self):
        """Setup card UI with thumbnail label for hover playback."""
        self.setFrameStyle(QFrame.Box | QFrame.Raised)
        self.setLineWidth(2)
        self.setFixedSize(200, 200)
        self.setCursor(Qt.PointingHandCursor)
        self.setMouseTracking(True)

        layout = QVBoxLayout()
        layout.setContentsMargins(5, 5, 5, 5)
        layout.setSpacing(5)

        # Single label for both thumbnail and animated preview
        self.thumb_label = QLabel("Loading...")
        self.thumb_label.setFixedSize(180, 150)
        self.thumb_label.setAlignment(Qt.AlignCenter)
        self.thumb_label.setStyleSheet("background-color: black; color: #666;")
        layout.addWidget(self.thumb_label, alignment=Qt.AlignCenter)

        # Index label
        self.index_label = QLabel(f"#{self.index:03d}")
        self.index_label.setAlignment(Qt.AlignCenter)
        self.index_label.setStyleSheet("color: white; font-size: 14px; font-weight: bold;")
        layout.addWidget(self.index_label)

        self.setLayout(layout)
        self.update_style()

    def load_thumbnail_async(self):
        """Load thumbnail asynchronously."""
        self.thumbnail_loader = ThumbnailLoader(self, self.snippet_file)
        self.thumbnail_loader.thumbnail_ready.connect(self.set_thumbnail)
        self.thumbnail_loader.start()

    def set_thumbnail(self, card, pixmap):
        """Set thumbnail when loaded."""
        if card == self:
            self.thumbnail_pixmap = pixmap
            self.thumb_label.setPixmap(pixmap)
            self.thumb_label.setText("")

    def _animate_frame(self):
        """Read next frame from video and display it on the thumbnail label."""
        if not self.hover_cap or not self.hover_cap.isOpened():
            return

        ret, frame = self.hover_cap.read()
        if not ret:
            # End of video - loop back to start
            self.hover_cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            # Restart hover audio from beginning
            self._audio_player.play(str(self.snippet_file))
            ret, frame = self.hover_cap.read()
            if not ret:
                self.stop_video()
                return

        # Convert BGR to RGB and display on the thumbnail label
        frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        h, w, ch = frame_rgb.shape
        bytes_per_line = ch * w
        qt_image = QImage(frame_rgb.data, w, h, bytes_per_line, QImage.Format_RGB888)
        pixmap = QPixmap.fromImage(qt_image)
        scaled = pixmap.scaled(180, 150, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        self.thumb_label.setPixmap(scaled)

    def start_video(self):
        """Start OpenCV-based video preview with audio on hover."""
        if self.is_playing:
            return

        try:
            self.hover_cap = cv2.VideoCapture(str(self.snippet_file))
            if not self.hover_cap.isOpened():
                return

            fps = self.hover_cap.get(cv2.CAP_PROP_FPS) or 30.0
            interval = max(1, int(1000 / fps))
            self.is_playing = True
            self.hover_timer.start(interval)

            # Start audio playback via subprocess (no Qt6 multimedia plugins needed)
            self._audio_player.play(str(self.snippet_file))
        except Exception as e:
            print(f"[VALIDATOR] Hover preview error: {e}")

    def stop_video(self):
        """Stop video and audio preview, restore thumbnail."""
        if not self.is_playing:
            return

        self.is_playing = False
        self.hover_timer.stop()

        if self.hover_cap:
            self.hover_cap.release()
            self.hover_cap = None

        # Stop hover audio
        self._audio_player.stop()

        # Restore the original thumbnail
        if self.thumbnail_pixmap:
            self.thumb_label.setPixmap(self.thumbnail_pixmap)

    def toggle_selection(self):
        """Toggle selection state."""
        self.selected = not self.selected
        self.update_style()

    def update_style(self):
        """Update card style based on selection."""
        if self.selected:
            self.setStyleSheet("""
                QFrame {
                    background-color: #2a2a2a;
                    border: 3px solid #ff6600;
                }
            """)
            self.index_label.setStyleSheet("color: #ff6600; font-size: 14px; font-weight: bold;")
        else:
            self.setStyleSheet("""
                QFrame {
                    background-color: #1a1a1a;
                    border: 1px solid #444;
                }
                QFrame:hover {
                    border: 2px solid #666;
                }
            """)
            self.index_label.setStyleSheet("color: white; font-size: 14px; font-weight: bold;")

    def enterEvent(self, event):
        """Mouse enter - start video."""
        self.start_video()
        super().enterEvent(event)

    def leaveEvent(self, event):
        """Mouse leave - stop video."""
        self.stop_video()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        """Click to select/deselect."""
        if event.button() == Qt.LeftButton:
            self.toggle_selection()
            self.clicked.emit(str(self.snippet_file))

    def mouseDoubleClickEvent(self, event):
        """Double-click opens full player."""
        self.double_clicked.emit(str(self.snippet_file))


class VisualValidator(QDialog):
    """
    Visual validation interface for snippet classification.

    OPTIMIZED: Loads thumbnails asynchronously to prevent UI freeze.
    """

    def __init__(self, snippets_folder, parent=None):
        super().__init__(parent)
        self.setModal(True)  # Block parent window
        self.snippets_folder = Path(snippets_folder)

        if not self.snippets_folder.exists():
            QMessageBox.critical(None, "Error",
                f"Snippets folder not found:\n{snippets_folder}")
            sys.exit(1)

        self.categories = ['Artifact', 'Chow', 'HFD', 'Gnawing']
        self.cards = []
        self.current_category = 'Artifact'  # Match first category in combo box

        self.setup_ui()
        # Load first category (Artifact) to match combo box default selection
        self.load_category('Artifact')

    def showEvent(self, event):
        """
        Activate window on show so hover events work immediately.

        On macOS, modal dialogs don't receive mouse enter/leave events
        until the window is explicitly activated. Without this, hover
        previews only start working after the first click.
        """
        super().showEvent(event)
        self.activateWindow()
        self.raise_()

    def setup_ui(self):
        """Setup main UI."""
        self.setWindowTitle("The Crunchometer | Visual Validator")
        self.setGeometry(100, 100, 1400, 900)

        # Set dark theme
        palette = QPalette()
        palette.setColor(QPalette.Window, QColor(25, 25, 25))
        palette.setColor(QPalette.WindowText, Qt.white)
        self.setPalette(palette)

        # Main layout
        main_layout = QVBoxLayout()
        self.setLayout(main_layout)

        # Header
        header = self.create_header()
        main_layout.addWidget(header)

        # Scrollable grid area
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("background-color: #1a1a1a;")

        self.grid_widget = QWidget()
        self.grid_layout = QGridLayout()
        self.grid_widget.setLayout(self.grid_layout)
        scroll.setWidget(self.grid_widget)

        main_layout.addWidget(scroll)

        # Footer
        footer = self.create_footer()
        main_layout.addWidget(footer)

    def create_header(self):
        """Create header with controls (MATLAB-style design)."""
        header = QFrame()
        header.setStyleSheet("background-color: black; padding: 10px;")
        header.setFixedHeight(100)

        layout = QHBoxLayout()

        # Logo/Title (MATLAB-style)
        title = QLabel("🐭 THE CRUNCHOMETER")
        title.setFont(QFont('Arial', 20, QFont.Bold))
        title.setStyleSheet("color: #ff6600;")
        layout.addWidget(title)

        # Subtitle
        subtitle = QLabel("Visual Validator")
        subtitle.setFont(QFont('Arial', 14))
        subtitle.setStyleSheet("color: white; margin-left: 10px;")
        layout.addWidget(subtitle)

        layout.addStretch()

        # Category selector
        layout.addWidget(QLabel("Source Category:", styleSheet="color: white; font-weight: bold;"))
        self.category_combo = QComboBox()
        self.category_combo.addItems(self.categories)
        self.category_combo.currentTextChanged.connect(self.load_category)
        self.category_combo.setStyleSheet("""
            QComboBox {
                background-color: #333;
                color: white;
                padding: 8px 15px;
                min-width: 150px;
                font-size: 13px;
                border-radius: 4px;
            }
            QComboBox:hover {
                background-color: #444;
            }
            QComboBox::drop-down {
                border: none;
            }
        """)
        layout.addWidget(self.category_combo)

        # Refresh button
        btn_refresh = QPushButton("⟳ Refresh")
        btn_refresh.clicked.connect(self.refresh_current_category)
        btn_refresh.setStyleSheet("""
            QPushButton {
                background-color: #444;
                color: white;
                padding: 8px 15px;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #555;
            }
        """)
        layout.addWidget(btn_refresh)

        # Count label
        self.count_label = QLabel("0 Snippets")
        self.count_label.setStyleSheet("color: white; font-size: 14px; font-weight: bold;")
        layout.addWidget(self.count_label)

        # Help button (MATLAB-style)
        btn_help = QPushButton("?")
        btn_help.setFixedSize(30, 30)
        btn_help.setStyleSheet("""
            QPushButton {
                background-color: #666;
                color: white;
                font-weight: bold;
                font-size: 16px;
                border-radius: 15px;
            }
            QPushButton:hover {
                background-color: #888;
            }
        """)
        btn_help.clicked.connect(self.show_help)
        layout.addWidget(btn_help)

        header.setLayout(layout)
        return header

    def show_help(self):
        """Show help dialog (MATLAB-style)."""
        help_text = """
<h2>Visual Validator - Help</h2>
<p><b>Click</b> on a thumbnail to select/deselect it.</p>
<p><b>Double-click</b> on a thumbnail to play the video.</p>
<p>Use the <b>Move Selected To</b> buttons to reclassify selected snippets.</p>
<p>The view will stay in the current category after reclassification.</p>
<hr>
<p><b>Categories:</b></p>
<ul>
<li><span style="color:#666666">Artifact</span> - Non-feeding events</li>
<li><span style="color:#EDAF21">Chow</span> - Regular chow consumption</li>
<li><span style="color:#B23333">HFD</span> - High-fat diet consumption</li>
<li><span style="color:#333333">Gnawing</span> - Gnawing behavior</li>
</ul>
"""
        QMessageBox.information(self, "Visual Validator Help", help_text)

    def create_footer(self):
        """Create footer with reclassification buttons (MATLAB-style)."""
        footer = QFrame()
        footer.setStyleSheet("background-color: #2a2a2a; padding: 10px;")
        footer.setFixedHeight(80)

        layout = QHBoxLayout()

        # Select All / Deselect All button
        self.btn_select_all = QPushButton("☐ Select All")
        self.btn_select_all.setStyleSheet("""
            QPushButton {
                background-color: #555;
                color: white;
                padding: 10px 15px;
                font-weight: bold;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #666;
            }
        """)
        self.btn_select_all.clicked.connect(self.toggle_select_all)
        layout.addWidget(self.btn_select_all)

        layout.addWidget(QLabel("  Move Selected To:", styleSheet="color: white; font-weight: bold;"))

        # Reclassification buttons with standardized colors
        colors = get_all_colors('hex')
        # Map category names (capitalized) to color dict keys (uppercase)
        category_colors = {
            'Artifact': colors['ARTIFACT'],
            'Chow': colors['CHOW'],
            'HFD': colors['HFD'],
            'Gnawing': colors['GNAWING']
        }

        for category in self.categories:
            btn = QPushButton(f"→ {category}")
            btn.setStyleSheet(f"""
                QPushButton {{
                    background-color: {category_colors[category]};
                    color: white;
                    padding: 10px 20px;
                    font-weight: bold;
                    border-radius: 4px;
                    min-width: 100px;
                }}
                QPushButton:hover {{
                    filter: brightness(1.2);
                }}
            """)
            btn.clicked.connect(lambda checked, cat=category: self.reclassify_selected(cat))
            layout.addWidget(btn)

        layout.addStretch()

        # Close button
        btn_close = QPushButton("✓ Done & Close")
        btn_close.setStyleSheet("""
            QPushButton {
                background-color: #00aa00;
                color: white;
                padding: 10px 30px;
                font-weight: bold;
                font-size: 14px;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #00cc00;
            }
        """)
        btn_close.clicked.connect(self.accept)  # QDialog.accept() closes with Accepted status
        layout.addWidget(btn_close)

        footer.setLayout(layout)
        return footer

    def toggle_select_all(self):
        """Toggle select/deselect all snippets."""
        # Check if any card is selected
        any_selected = any(card.selected for card in self.cards)

        if any_selected:
            # Deselect all
            for card in self.cards:
                card.selected = False
                card.update_style()
            self.btn_select_all.setText("☐ Select All")
        else:
            # Select all
            for card in self.cards:
                card.selected = True
                card.update_style()
            self.btn_select_all.setText("☑ Deselect All")

    def refresh_current_category(self):
        """Refresh the currently displayed category."""
        # Get current category from combo box
        current = self.category_combo.currentText()
        print(f"[VALIDATOR] Refreshing category: {current}")
        self.load_category(current)

    def load_category(self, category):
        """Load snippets from selected category."""
        self.current_category = category

        # Clear existing cards
        for i in reversed(range(self.grid_layout.count())):
            widget = self.grid_layout.itemAt(i).widget()
            if widget:
                widget.deleteLater()
        self.cards.clear()

        # Find snippets
        category_folder = self.snippets_folder / category
        snippets = []

        if category_folder.exists():
            for ext in ['.mp4', '.avi', '.mov', '.mkv']:
                snippets.extend(list(category_folder.glob(f'*{ext}')))

        # Sort snippets numerically by snippet number
        import re
        def extract_snippet_number(path):
            """
            Extract snippet number from filename.

            Handles patterns like:
            - 'testvideo_Snippets_7.mp4' -> 7
            - 'VideoName_Snippet_003.mp4' -> 3
            - 'clip_snippet-15_audio.mp4' -> 15

            Falls back to last number in filename if no 'Snippet' pattern found.
            """
            # First try: look for Snippet/Snippets followed by number
            match = re.search(r'[Ss]nippets?[_-](\d+)', path.name)
            if match:
                return int(match.group(1))

            # Fallback: get the last number in the filename (before extension)
            numbers = re.findall(r'(\d+)', path.stem)
            if numbers:
                return int(numbers[-1])  # Return the last number found

            return 0  # Default if no number found

        snippets.sort(key=extract_snippet_number)

        # Debug: print what snippets were found
        print(f"[VALIDATOR] Category '{category}': Found {len(snippets)} snippets in {category_folder}")
        for s in snippets[:5]:  # Print first 5
            print(f"  - {s.name}")
        if len(snippets) > 5:
            print(f"  ... and {len(snippets) - 5} more")

        self.count_label.setText(f"{len(snippets)} Snippets")

        # Create cards in grid (5 columns)
        # Cards load thumbnails asynchronously now!
        cols = 5
        for i, snippet in enumerate(snippets):
            row = i // cols
            col = i % cols

            # Extract actual snippet number from filename (e.g., "testvideo_Snippets_7.mp4" -> 7)
            snippet_number = extract_snippet_number(snippet)
            card = SnippetCard(snippet, category, index=snippet_number)
            card.double_clicked.connect(self.play_snippet)
            self.grid_layout.addWidget(card, row, col)
            self.cards.append(card)

        print(f"[VALIDATOR] Loaded {len(snippets)} snippets from {category}/")
        print(f"[VALIDATOR] Thumbnails loading asynchronously in background...")

    def play_snippet(self, snippet_file):
        """
        Play snippet video with integrated player (autoplay, no extra clicks).

        Features:
        - Autoplay immediately
        - SPACE to pause/resume
        - ESC or Q to close
        """
        import re

        # Extract snippet number from filename for the title
        def get_snippet_number(filename):
            match = re.search(r'[Ss]nippets?[_-](\d+)', filename)
            if match:
                return int(match.group(1))
            numbers = re.findall(r'(\d+)', Path(filename).stem)
            if numbers:
                return int(numbers[-1])
            return 0

        snippet_number = get_snippet_number(snippet_file)

        try:
            # Use integrated video player with autoplay
            player = VideoPlayerDialog(snippet_file, snippet_number, parent=self)
            player.exec_()  # Modal - blocks until closed
        except Exception as e:
            # Fallback to system player if integrated player fails
            print(f"[VALIDATOR] Integrated player failed, using system player: {e}")
            try:
                import subprocess
                import platform
                system = platform.system()
                if system == 'Darwin':
                    subprocess.run(['open', snippet_file], **_sp_args())
                elif system == 'Windows':
                    subprocess.run(['start', snippet_file], shell=True, **_sp_args())
                else:
                    subprocess.run(['xdg-open', snippet_file])
            except Exception as e2:
                QMessageBox.warning(self, "Error", f"Could not play video:\n{str(e2)}")

    def reclassify_selected(self, new_category):
        """Move selected snippets to new category."""
        selected_cards = [c for c in self.cards if c.selected]

        if not selected_cards:
            QMessageBox.information(self, "No Selection",
                "Please select snippets to reclassify.")
            return

        # Move snippets directly (no confirmation needed - user already clicked the button)
        moved_count = 0
        for card in selected_cards:
            src = card.snippet_file
            dest_folder = self.snippets_folder / new_category
            dest_folder.mkdir(exist_ok=True)
            dest = dest_folder / src.name

            try:
                shutil.move(str(src), str(dest))
                moved_count += 1
            except Exception as e:
                QMessageBox.warning(self, "Error",
                    f"Failed to move {src.name}:\n{str(e)}")

        # Stay in current category and refresh to show remaining snippets
        if moved_count > 0:
            print(f"[VALIDATOR] Moved {moved_count} snippet(s) to {new_category}")
            print(f"[VALIDATOR] Staying in '{self.current_category}' - refreshing view")
            # Refresh current category to show remaining snippets (don't switch to destination)
            self.load_category(self.current_category)


def launch_visual_validator(snippets_folder, parent=None):
    """
    Launch the visual validator application.

    OPTIMIZED VERSION: Asynchronous thumbnail loading.
    """
    app = QApplication.instance()
    needs_app = app is None

    if needs_app:
        app = QApplication(sys.argv)

    validator = VisualValidator(snippets_folder, parent=parent)
    result = validator.exec_()  # Blocks until closed

    return result


if __name__ == '__main__':
    import sys

    if len(sys.argv) < 2:
        print("Usage: python visual_validator_optimized.py <snippets_folder>")
        sys.exit(1)

    launch_visual_validator(sys.argv[1])
