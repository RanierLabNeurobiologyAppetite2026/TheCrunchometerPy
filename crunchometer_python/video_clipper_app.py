"""
Video Clipper App - PyQt5 GUI for video clipping and segment export.

Python port of TheCrunchometerVideoClipperApp.m
Provides video playback, segment marking, and FFmpeg-based export.

Author: Ranier Gutiérrez (Python Port)
"""

import os
import subprocess
import tempfile
import platform
from pathlib import Path
from typing import List, Tuple, Optional
from dataclasses import dataclass, field

import cv2
import numpy as np

from qtpy.QtWidgets import (
    QDialog, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QPushButton, QLabel, QTableWidget, QTableWidgetItem, QHeaderView,
    QFileDialog, QMessageBox, QDoubleSpinBox, QGroupBox, QSplitter,
    QProgressDialog, QApplication, QSizePolicy, QFrame
)
from qtpy.QtCore import Qt, QTimer, Signal, QRect, QPoint
from qtpy.QtGui import QFont, QPixmap, QImage, QPainter, QPen, QBrush, QColor

from app_paths import resource_path, ffmpeg_path as _get_ffmpeg, subprocess_args as _sp_args
from audio_player import AudioPlayer

try:
    import scipy.io as sio
    HAS_SCIPY = True
except ImportError:
    HAS_SCIPY = False


# =============================================================================
# DATA STRUCTURES
# =============================================================================

@dataclass
class VideoSegment:
    """Represents a video segment with start, end times and label."""
    start: float
    end: float
    label_code: int = 99  # 1=Chow, 2=HFD, 3=Gnawing, 99=Manual

    @property
    def duration(self) -> float:
        return self.end - self.start

    @property
    def label_name(self) -> str:
        labels = {1: "Chow", 2: "HFD", 3: "Gnawing", 99: "Manual"}
        return labels.get(self.label_code, "Unknown")


# Colors matching crunchometer/core/colors.py (RGB format #RRGGBB for FFmpeg)
LABEL_COLORS = {
    1: "#EDAF21",   # Chow - Mustard yellow/gold
    2: "#B23333",   # HFD - Dark red
    3: "#333333",   # Gnawing - Very dark gray
    99: "#FFFFFF",  # Manual - White
}


# =============================================================================
# CUSTOM TIMELINE WIDGET
# =============================================================================

class TimelineWidget(QWidget):
    """
    Custom timeline widget with playhead, selection, and click-to-seek.
    """

    # Signals
    time_changed = Signal(float)
    seek_requested = Signal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.duration = 1.0
        self.current_time = 0.0
        self.selection_start = None
        self.selection_end = None
        self.segments: List[VideoSegment] = []
        self.is_dragging = False

        self.setMinimumHeight(50)
        self.setMaximumHeight(50)
        self.setCursor(Qt.PointingHandCursor)

        # Colors
        self.color_track = QColor(64, 64, 64)
        self.color_playhead = QColor(255, 153, 0)  # Orange
        self.color_selection = QColor(51, 153, 204, 150)  # Blue transparent
        self.color_segment = QColor(100, 180, 100, 100)  # Green for segments

    def set_duration(self, duration: float):
        """Set total duration in seconds."""
        self.duration = max(duration, 0.001)
        self.update()

    def set_time(self, time_sec: float):
        """Set current playhead position."""
        self.current_time = max(0, min(time_sec, self.duration))
        self.update()

    def set_selection(self, start: Optional[float], end: Optional[float]):
        """Set selection range."""
        self.selection_start = start
        self.selection_end = end
        self.update()

    def set_segments(self, segments: List[VideoSegment]):
        """Set segments to display."""
        self.segments = segments
        self.update()

    def time_to_x(self, time_sec: float) -> int:
        """Convert time to x coordinate."""
        if self.duration <= 0:
            return 0
        return int((time_sec / self.duration) * self.width())

    def x_to_time(self, x: int) -> float:
        """Convert x coordinate to time."""
        if self.width() <= 0:
            return 0
        return (x / self.width()) * self.duration

    def paintEvent(self, event):
        """Draw timeline."""
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        w, h = self.width(), self.height()
        track_y = h // 2
        track_height = 10

        # Draw track background
        painter.fillRect(0, track_y - track_height // 2, w, track_height, self.color_track)

        # Draw segments
        for seg in self.segments:
            x1 = self.time_to_x(seg.start)
            x2 = self.time_to_x(seg.end)
            painter.fillRect(x1, track_y - track_height // 2, x2 - x1, track_height, self.color_segment)

        # Draw selection
        if self.selection_start is not None and self.selection_end is not None:
            x1 = self.time_to_x(self.selection_start)
            x2 = self.time_to_x(self.selection_end)
            painter.fillRect(x1, 5, x2 - x1, h - 10, self.color_selection)

        # Draw playhead
        playhead_x = self.time_to_x(self.current_time)
        pen = QPen(self.color_playhead)
        pen.setWidth(4)
        painter.setPen(pen)
        painter.drawLine(playhead_x, 5, playhead_x, h - 5)

        painter.end()

    def mousePressEvent(self, event):
        """Handle click to seek."""
        if event.button() == Qt.LeftButton:
            self.is_dragging = True
            time = self.x_to_time(event.x())
            time = max(0, min(time, self.duration))
            self.seek_requested.emit(time)

    def mouseMoveEvent(self, event):
        """Handle drag to seek."""
        if self.is_dragging:
            time = self.x_to_time(event.x())
            time = max(0, min(time, self.duration))
            self.seek_requested.emit(time)

    def mouseReleaseEvent(self, event):
        """End drag."""
        self.is_dragging = False


# =============================================================================
# MAIN VIDEO CLIPPER DIALOG
# =============================================================================

class VideoClipperDialog(QDialog):
    """
    Video Clipper Dialog - Python port of TheCrunchometerVideoClipperApp.m

    Features:
    - Video playback with OpenCV
    - Timeline with playhead
    - Segment marking (Start/End)
    - Load Matrix_Data from .mat files
    - Export split snippets or joined video via FFmpeg
    """

    def __init__(self, parent=None):
        super().__init__(parent)

        # Video state
        self.video_path = ""
        self.cap: Optional[cv2.VideoCapture] = None
        self.duration = 0.0
        self.fps = 30.0
        self.frame_count = 0
        self.current_time = 0.0

        # Marking state
        self.mark_in = 0.0
        self.mark_out = 0.0
        self.marking_start = False

        # Segments
        self.segments: List[VideoSegment] = []
        self.is_data_loaded = False

        # Playback
        self.is_playing = False
        self.playback_timer = QTimer()
        self.playback_timer.timeout.connect(self.on_timer_tick)

        # Audio playback via subprocess (no Qt6 multimedia plugins needed)
        self._audio_player = AudioPlayer()

        # FFmpeg
        self.ffmpeg_path = self._detect_ffmpeg()

        # Build UI
        self.init_ui()

    def _detect_ffmpeg(self) -> str:
        """Detect FFmpeg installation using centralized app_paths module.
        Checks bundled binary first, then system PATH, then platform paths."""
        return _get_ffmpeg()

    def init_ui(self):
        """Build the UI matching MATLAB layout."""
        self.setWindowTitle("The Crunchometer")
        self.setMinimumSize(1100, 750)
        self.setStyleSheet("background-color: #262626;")

        # Main layout: horizontal split
        main_layout = QHBoxLayout()
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # === LEFT PANEL (Video + Controls) ===
        left_panel = QWidget()
        left_panel.setStyleSheet("background-color: #000000;")
        left_layout = QVBoxLayout()
        left_layout.setContentsMargins(10, 10, 10, 10)
        left_layout.setSpacing(5)

        # Video preview
        self.video_label = QLabel()
        self.video_label.setAlignment(Qt.AlignCenter)
        self.video_label.setMinimumSize(640, 400)
        self.video_label.setStyleSheet("background-color: #000000; border: none;")
        self.video_label.setText("No video loaded")
        self.video_label.setStyleSheet("color: #666666; font-size: 18px; background-color: #000000;")
        left_layout.addWidget(self.video_label, 1)

        # Timeline
        self.timeline = TimelineWidget()
        self.timeline.seek_requested.connect(self.seek_to)
        left_layout.addWidget(self.timeline)

        # Time label
        self.time_label = QLabel("0.00 / 0.00 s")
        self.time_label.setAlignment(Qt.AlignCenter)
        self.time_label.setStyleSheet("color: white; font-size: 12px;")
        left_layout.addWidget(self.time_label)

        # Controls panel
        controls_group = QGroupBox("Playback & Clipping")
        controls_group.setStyleSheet("""
            QGroupBox {
                color: white;
                border: 1px solid #555555;
                border-radius: 5px;
                margin-top: 10px;
                padding-top: 10px;
                background-color: #404040;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px;
            }
        """)
        controls_layout = QGridLayout()
        controls_layout.setSpacing(8)

        # Button style
        btn_style_gray = """
            QPushButton {
                background-color: #666666;
                color: white;
                border: none;
                border-radius: 3px;
                padding: 8px;
                font-weight: bold;
            }
            QPushButton:hover { background-color: #777777; }
            QPushButton:pressed { background-color: #555555; }
            QPushButton:disabled { background-color: #444444; color: #888888; }
        """

        btn_style_play = """
            QPushButton {
                background-color: #3399CC;
                color: white;
                border: none;
                border-radius: 3px;
                padding: 8px;
                font-weight: bold;
            }
            QPushButton:hover { background-color: #44AADD; }
            QPushButton:pressed { background-color: #2288BB; }
            QPushButton:disabled { background-color: #444444; color: #888888; }
        """

        btn_style_start = """
            QPushButton {
                background-color: #3366CC;
                color: white;
                border: none;
                border-radius: 3px;
                padding: 8px;
                font-weight: bold;
            }
            QPushButton:hover { background-color: #4477DD; }
            QPushButton:pressed { background-color: #2255BB; }
            QPushButton:disabled { background-color: #444444; color: #888888; }
        """

        btn_style_end = """
            QPushButton {
                background-color: #CC6633;
                color: white;
                border: none;
                border-radius: 3px;
                padding: 8px;
                font-weight: bold;
            }
            QPushButton:hover { background-color: #DD7744; }
            QPushButton:pressed { background-color: #BB5522; }
            QPushButton:disabled { background-color: #444444; color: #888888; }
        """

        # Row 1: Transport controls
        self.btn_jump_back = QPushButton("<< 5s")
        self.btn_jump_back.setStyleSheet(btn_style_gray)
        self.btn_jump_back.setEnabled(False)
        self.btn_jump_back.clicked.connect(self.jump_back_5s)
        controls_layout.addWidget(self.btn_jump_back, 0, 0)

        self.btn_step_back = QPushButton("|< Frame")
        self.btn_step_back.setStyleSheet(btn_style_gray)
        self.btn_step_back.setEnabled(False)
        self.btn_step_back.clicked.connect(self.step_back)
        controls_layout.addWidget(self.btn_step_back, 0, 1)

        self.btn_play = QPushButton("▶ Play")
        self.btn_play.setStyleSheet(btn_style_play)
        self.btn_play.setEnabled(False)
        self.btn_play.clicked.connect(self.toggle_playback)
        controls_layout.addWidget(self.btn_play, 0, 2, 1, 2)

        self.btn_step_fwd = QPushButton("Frame >|")
        self.btn_step_fwd.setStyleSheet(btn_style_gray)
        self.btn_step_fwd.setEnabled(False)
        self.btn_step_fwd.clicked.connect(self.step_forward)
        controls_layout.addWidget(self.btn_step_fwd, 0, 4)

        self.btn_jump_fwd = QPushButton("5s >>")
        self.btn_jump_fwd.setStyleSheet(btn_style_gray)
        self.btn_jump_fwd.setEnabled(False)
        self.btn_jump_fwd.clicked.connect(self.jump_forward_5s)
        controls_layout.addWidget(self.btn_jump_fwd, 0, 5)

        # Row 2: Load, time input, marks
        self.btn_load = QPushButton("Load Video")
        self.btn_load.setStyleSheet("""
            QPushButton {
                background-color: #555555;
                color: white;
                border: none;
                border-radius: 3px;
                padding: 8px;
                font-weight: bold;
            }
            QPushButton:hover { background-color: #666666; }
        """)
        self.btn_load.clicked.connect(self.load_video)
        controls_layout.addWidget(self.btn_load, 1, 0)

        self.spin_time = QDoubleSpinBox()
        self.spin_time.setRange(0, 99999)
        self.spin_time.setDecimals(3)
        self.spin_time.setSuffix(" s")
        self.spin_time.setEnabled(False)
        self.spin_time.setStyleSheet("""
            QDoubleSpinBox {
                background-color: #333333;
                color: white;
                border: 1px solid #555555;
                border-radius: 3px;
                padding: 5px;
            }
        """)
        controls_layout.addWidget(self.spin_time, 1, 1)

        self.btn_start = QPushButton("[ Start")
        self.btn_start.setStyleSheet(btn_style_start)
        self.btn_start.setEnabled(False)
        self.btn_start.clicked.connect(self.mark_start)
        controls_layout.addWidget(self.btn_start, 1, 2, 1, 2)

        self.btn_end = QPushButton("End ]")
        self.btn_end.setStyleSheet(btn_style_end)
        self.btn_end.setEnabled(False)
        self.btn_end.clicked.connect(self.mark_end)
        controls_layout.addWidget(self.btn_end, 1, 4, 1, 2)

        # Row 3: Clear, Go, Labels
        self.btn_clear = QPushButton("Clear List")
        self.btn_clear.setStyleSheet(btn_style_gray)
        self.btn_clear.setEnabled(False)
        self.btn_clear.clicked.connect(self.clear_segments)
        controls_layout.addWidget(self.btn_clear, 2, 0)

        self.btn_go = QPushButton("Go")
        self.btn_go.setStyleSheet("""
            QPushButton {
                background-color: #3366CC;
                color: white;
                border: none;
                border-radius: 3px;
                padding: 8px;
                font-weight: bold;
            }
            QPushButton:hover { background-color: #4477DD; }
            QPushButton:disabled { background-color: #444444; color: #888888; }
        """)
        self.btn_go.setEnabled(False)
        self.btn_go.clicked.connect(self.jump_to_time)
        controls_layout.addWidget(self.btn_go, 2, 1)

        self.label_start = QLabel("Start: --")
        self.label_start.setStyleSheet("color: #00FFFF; font-size: 11px;")
        self.label_start.setAlignment(Qt.AlignCenter)
        controls_layout.addWidget(self.label_start, 2, 2, 1, 2)

        self.label_end = QLabel("End: --")
        self.label_end.setStyleSheet("color: #FFA600; font-size: 11px;")
        self.label_end.setAlignment(Qt.AlignCenter)
        controls_layout.addWidget(self.label_end, 2, 4, 1, 2)

        controls_group.setLayout(controls_layout)
        left_layout.addWidget(controls_group)

        left_panel.setLayout(left_layout)

        # === RIGHT PANEL (Logo + Clip Queue) ===
        right_panel = QWidget()
        right_panel.setFixedWidth(320)
        right_panel.setStyleSheet("background-color: #333333;")
        right_layout = QVBoxLayout()
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)

        # Logo panel
        logo_panel = QWidget()
        logo_panel.setFixedHeight(150)
        logo_panel.setStyleSheet("background-color: #000000;")
        logo_layout = QVBoxLayout()
        logo_layout.setAlignment(Qt.AlignCenter)

        logo_label = QLabel()
        logo_path = resource_path('logo_crunchometer.png')
        if os.path.exists(logo_path):
            pixmap = QPixmap(logo_path)
            pixmap = pixmap.scaled(280, 130, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            logo_label.setPixmap(pixmap)
        else:
            logo_label.setText("🐭 THE CRUNCHOMETER")
            logo_label.setStyleSheet("color: #FF8C00; font-size: 16px; font-weight: bold;")
        logo_label.setAlignment(Qt.AlignCenter)
        logo_layout.addWidget(logo_label)
        logo_panel.setLayout(logo_layout)
        right_layout.addWidget(logo_panel)

        # Clip Queue panel
        queue_group = QGroupBox("Clip Queue")
        queue_group.setStyleSheet("""
            QGroupBox {
                color: white;
                border: 1px solid #555555;
                border-radius: 0px;
                margin-top: 0px;
                padding-top: 15px;
                background-color: #333333;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px;
            }
        """)
        queue_layout = QVBoxLayout()
        queue_layout.setSpacing(5)

        # Load Data button
        self.btn_load_data = QPushButton("LOAD DATA MATRIX (.mat)")
        self.btn_load_data.setStyleSheet("""
            QPushButton {
                background-color: #803380;
                color: white;
                border: none;
                border-radius: 3px;
                padding: 10px;
                font-weight: bold;
            }
            QPushButton:hover { background-color: #904490; }
        """)
        self.btn_load_data.clicked.connect(self.load_data_matrix)
        queue_layout.addWidget(self.btn_load_data)

        # Segment table
        self.segment_table = QTableWidget()
        self.segment_table.setColumnCount(4)
        self.segment_table.setHorizontalHeaderLabels(["Start", "End", "Dur", "Label"])
        self.segment_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.segment_table.setStyleSheet("""
            QTableWidget {
                background-color: #E5E5E5;
                color: black;
                border: 1px solid #888888;
            }
            QHeaderView::section {
                background-color: #CCCCCC;
                color: black;
                padding: 4px;
                border: 1px solid #999999;
            }
        """)
        queue_layout.addWidget(self.segment_table, 1)

        # Export buttons
        self.btn_export_split = QPushButton("EXPORT SPLIT SNIPPETS")
        self.btn_export_split.setStyleSheet("""
            QPushButton {
                background-color: #3380B3;
                color: white;
                border: none;
                border-radius: 3px;
                padding: 10px;
                font-weight: bold;
            }
            QPushButton:hover { background-color: #4490C3; }
            QPushButton:disabled { background-color: #555555; color: #888888; }
        """)
        self.btn_export_split.setEnabled(False)
        self.btn_export_split.clicked.connect(self.export_split_snippets)
        queue_layout.addWidget(self.btn_export_split)

        self.btn_export_join = QPushButton("EXPORT JOINED VIDEO")
        self.btn_export_join.setStyleSheet("""
            QPushButton {
                background-color: #009933;
                color: white;
                border: none;
                border-radius: 3px;
                padding: 10px;
                font-weight: bold;
            }
            QPushButton:hover { background-color: #00AA44; }
            QPushButton:disabled { background-color: #555555; color: #888888; }
        """)
        self.btn_export_join.setEnabled(False)
        self.btn_export_join.clicked.connect(self.export_joined_video)
        queue_layout.addWidget(self.btn_export_join)

        queue_group.setLayout(queue_layout)
        right_layout.addWidget(queue_group, 1)

        right_panel.setLayout(right_layout)

        # Add panels to main layout
        main_layout.addWidget(left_panel, 1)
        main_layout.addWidget(right_panel)

        self.setLayout(main_layout)

    # =========================================================================
    # VIDEO LOADING
    # =========================================================================

    def load_video(self):
        """Load video file."""
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Select Video File", "",
            "Video Files (*.mp4 *.mkv *.mov *.avi);;All Files (*.*)"
        )

        if not file_path:
            return

        # Stop any playback
        self.stop_playback()

        # Release previous capture
        if self.cap is not None:
            self.cap.release()

        self.video_path = file_path
        self.cap = cv2.VideoCapture(file_path)

        if not self.cap.isOpened():
            QMessageBox.critical(self, "Error", "Failed to open video file.")
            return

        # Get video properties
        self.fps = self.cap.get(cv2.CAP_PROP_FPS) or 30.0
        self.frame_count = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT))
        self.duration = self.frame_count / self.fps if self.fps > 0 else 0

        # Update UI
        self.timeline.set_duration(self.duration)
        self.spin_time.setRange(0, self.duration)
        self.setWindowTitle(f"The Crunchometer - {Path(file_path).name}")

        # Enable controls
        self.enable_controls(True)
        self.btn_end.setEnabled(False)

        # Show first frame
        self.seek_to(0)

    def update_frame(self):
        """Update video frame display."""
        if self.cap is None:
            return

        # Set position
        frame_num = int(self.current_time * self.fps)
        self.cap.set(cv2.CAP_PROP_POS_FRAMES, frame_num)

        ret, frame = self.cap.read()
        if ret:
            # Convert BGR to RGB
            frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            h, w, ch = frame_rgb.shape

            # Create QImage
            bytes_per_line = ch * w
            q_img = QImage(frame_rgb.data, w, h, bytes_per_line, QImage.Format_RGB888)

            # Scale to fit label while keeping aspect ratio
            pixmap = QPixmap.fromImage(q_img)
            scaled = pixmap.scaled(
                self.video_label.size(),
                Qt.KeepAspectRatio,
                Qt.SmoothTransformation
            )
            self.video_label.setPixmap(scaled)

        # Update time display
        self.time_label.setText(f"{self.current_time:.2f} / {self.duration:.2f} s")
        self.timeline.set_time(self.current_time)

    def seek_to(self, time_sec: float):
        """Seek to specific time and reset audio.

        Stops the audio subprocess so that when playback resumes it
        will restart from the new position via play_from().
        """
        self._audio_player.stop()
        self.current_time = max(0, min(time_sec, self.duration - 0.001))
        self.update_frame()

    # =========================================================================
    # PLAYBACK CONTROL
    # =========================================================================

    def toggle_playback(self):
        """Toggle play/pause."""
        if self.is_playing:
            self.stop_playback()
        else:
            self.start_playback()

    def start_playback(self):
        """Start video playback with synchronized audio.

        Uses AudioPlayer.play_from() to start audio at the current video
        position.  The audio acts as the master clock — on_timer_tick()
        reads AudioPlayer.position to keep the video in sync.
        """
        if self.cap is None:
            return

        # If at end, restart
        if self.current_time >= self.duration - 0.1:
            self.current_time = 0

        self.is_playing = True
        self.btn_play.setText("⏸ Pause")
        self.btn_play.setStyleSheet("""
            QPushButton {
                background-color: #CC9933;
                color: white;
                border: none;
                border-radius: 3px;
                padding: 8px;
                font-weight: bold;
            }
            QPushButton:hover { background-color: #DDAA44; }
        """)

        # Start synced audio from current position (ffplay -ss)
        if self.video_path:
            self._audio_player.play_from(self.video_path, self.current_time)

        # Start timer (~30 fps)
        self.playback_timer.start(33)

    def stop_playback(self):
        """Pause video playback and remember audio position.

        Uses pause() instead of stop() so the current position is
        preserved.  Pressing Play again will resume from this point.
        """
        self.is_playing = False
        self.playback_timer.stop()
        self._audio_player.pause()
        self.btn_play.setText("▶ Play")
        self.btn_play.setStyleSheet("""
            QPushButton {
                background-color: #3399CC;
                color: white;
                border: none;
                border-radius: 3px;
                padding: 8px;
                font-weight: bold;
            }
            QPushButton:hover { background-color: #44AADD; }
            QPushButton:disabled { background-color: #444444; color: #888888; }
        """)

    def on_timer_tick(self):
        """Timer callback for playback — audio is the master clock.

        Instead of blindly adding 0.033 s each tick, we read the audio
        player's wall-clock position and derive the video frame from it.
        This keeps video and audio tightly synchronized (~10-20 ms).
        If the audio process has already finished (short file, error),
        we fall back to the simple +0.033 s increment.
        """
        if not self.is_playing or self.cap is None:
            return

        # Use audio position as master clock when available
        if self._audio_player.is_playing:
            self.current_time = self._audio_player.position
        else:
            # Fallback: free-running timer (no audio or audio ended)
            self.current_time += 0.033  # ~30 fps

        if self.current_time >= self.duration:
            self.current_time = self.duration
            self.stop_playback()

        self.update_frame()

    # =========================================================================
    # NAVIGATION
    # =========================================================================

    def step_back(self):
        """Step back one frame."""
        if self.is_playing:
            self.stop_playback()
        self.seek_to(self.current_time - (1.0 / self.fps))

    def step_forward(self):
        """Step forward one frame."""
        if self.is_playing:
            self.stop_playback()
        self.seek_to(self.current_time + (1.0 / self.fps))

    def jump_back_5s(self):
        """Jump back 5 seconds."""
        if self.is_playing:
            self.stop_playback()
        self.seek_to(self.current_time - 5.0)

    def jump_forward_5s(self):
        """Jump forward 5 seconds."""
        if self.is_playing:
            self.stop_playback()
        self.seek_to(self.current_time + 5.0)

    def jump_to_time(self):
        """Jump to time specified in spinbox."""
        if self.is_playing:
            self.stop_playback()
        self.seek_to(self.spin_time.value())

    # =========================================================================
    # SEGMENT MARKING
    # =========================================================================

    def mark_start(self):
        """Mark start point."""
        self.mark_in = self.current_time
        self.label_start.setText(f"Start: {self.mark_in:.2f}")
        self.marking_start = True
        self.btn_start.setEnabled(False)
        self.btn_end.setEnabled(True)

    def mark_end(self):
        """Mark end point and add segment."""
        if self.current_time <= self.mark_in + 0.001:
            QMessageBox.warning(self, "Error", "End point must be after Start point.")
            return

        self.mark_out = self.current_time
        self.label_end.setText(f"End: {self.mark_out:.2f}")

        # Show selection briefly
        self.timeline.set_selection(self.mark_in, self.mark_out)
        QTimer.singleShot(500, lambda: self.timeline.set_selection(None, None))

        # Add segment
        segment = VideoSegment(self.mark_in, self.mark_out, 99)
        self.segments.append(segment)
        self.refresh_table()

        # Reset marking
        self.marking_start = False
        self.btn_start.setEnabled(True)
        self.btn_end.setEnabled(False)

    def clear_segments(self):
        """Clear all segments."""
        self.segments.clear()
        self.refresh_table()
        self.is_data_loaded = False
        self.btn_start.setEnabled(True)
        self.btn_end.setEnabled(False)
        self.label_start.setText("Start: --")
        self.label_end.setText("End: --")

    def refresh_table(self):
        """Update segment table."""
        self.segment_table.setRowCount(len(self.segments))

        for i, seg in enumerate(self.segments):
            self.segment_table.setItem(i, 0, QTableWidgetItem(f"{seg.start:.3f}"))
            self.segment_table.setItem(i, 1, QTableWidgetItem(f"{seg.end:.3f}"))
            self.segment_table.setItem(i, 2, QTableWidgetItem(f"{seg.duration:.3f}"))
            self.segment_table.setItem(i, 3, QTableWidgetItem(seg.label_name))

        # Update timeline
        self.timeline.set_segments(self.segments)

        # Enable/disable export buttons
        has_segments = len(self.segments) > 0
        self.btn_export_split.setEnabled(has_segments)
        self.btn_export_join.setEnabled(has_segments)
        self.btn_clear.setEnabled(has_segments)

    # =========================================================================
    # DATA LOADING
    # =========================================================================

    def load_data_matrix(self):
        """Load Matrix_Data from .mat or .xlsx file."""
        file_path, _ = QFileDialog.getOpenFileName(
            self, "Select Data Matrix", "",
            "Data Files (*.mat *.xlsx);;MAT Files (*.mat);;Excel Files (*.xlsx)"
        )

        if not file_path:
            return

        try:
            ext = Path(file_path).suffix.lower()

            if ext == '.mat':
                if not HAS_SCIPY:
                    QMessageBox.critical(self, "Error", "scipy is required to load .mat files")
                    return

                data = sio.loadmat(file_path)
                if 'Matrix_Data' not in data:
                    QMessageBox.critical(self, "Error",
                        "The .mat file does not contain 'Matrix_Data' variable.")
                    return

                matrix = data['Matrix_Data']

            elif ext == '.xlsx':
                import pandas as pd
                df = pd.read_excel(file_path, header=None)
                matrix = df.values

            else:
                QMessageBox.critical(self, "Error", "Unsupported file format.")
                return

            # Transpose if needed (should have 6 columns)
            if matrix.shape[0] == 6 and matrix.shape[1] != 6:
                matrix = matrix.T

            if matrix.shape[1] != 6:
                QMessageBox.critical(self, "Error",
                    "Matrix_Data must have 6 columns.")
                return

            # Extract segments (column 6 > 0 means valid)
            valid_mask = matrix[:, 5] > 0
            starts = matrix[valid_mask, 0]
            ends = matrix[valid_mask, 1]
            labels = matrix[valid_mask, 5].astype(int)

            if len(starts) == 0:
                QMessageBox.warning(self, "Warning", "No valid feeding bouts found.")
                return

            # Add segments
            for s, e, l in zip(starts, ends, labels):
                self.segments.append(VideoSegment(float(s), float(e), int(l)))

            self.is_data_loaded = True
            self.refresh_table()

            QMessageBox.information(self, "Success",
                f"Imported {len(starts)} events.\nOverlays activated.")

        except Exception as e:
            QMessageBox.critical(self, "Import Error", str(e))

    # =========================================================================
    # OVERLAY HELPERS
    # =========================================================================

    def _get_system_font(self) -> str:
        """Get a system font path for ffmpeg drawtext."""
        system = platform.system()

        if system == 'Darwin':
            fonts = [
                '/Library/Fonts/Arial.ttf',
                '/Library/Fonts/Verdana.ttf',
                '/System/Library/Fonts/Supplemental/Arial.ttf',
                '/System/Library/Fonts/Helvetica.ttc',
            ]
        elif system == 'Windows':
            fonts = [
                'C:/Windows/Fonts/arial.ttf',
                'C:/Windows/Fonts/verdana.ttf',
            ]
        else:
            fonts = [
                '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
                '/usr/share/fonts/TTF/DejaVuSans.ttf',
            ]

        for font in fonts:
            if Path(font).exists():
                return font

        return ""

    def _build_overlay_filter(
        self,
        segment: VideoSegment,
        bout_index: int,
        total_bouts: int,
        counters: dict
    ) -> str:
        """
        Build FFmpeg video filter for text overlays.

        Parameters
        ----------
        segment : VideoSegment
            Current video segment
        bout_index : int
            Index of current bout (1-based)
        total_bouts : int
            Total number of bouts
        counters : dict
            Current counts per condition {"Chow": n, "HFD": n, "Gnawing": n}

        Returns
        -------
        str
            FFmpeg filter string
        """
        filters = []
        font_path = self._get_system_font()

        # Font command - escape path for FFmpeg
        if font_path:
            escaped_font = font_path.replace("\\", "\\\\").replace(":", "\\:")
            font_cmd = f"fontfile='{escaped_font}':"
        else:
            font_cmd = ""

        # Helper to escape text for FFmpeg drawtext filter
        def escape_text(text):
            return text.replace("\\", "\\\\").replace("'", "\\'").replace(":", "\\:")

        # Get color for this segment's label
        color = LABEL_COLORS.get(segment.label_code, "#FFFFFF")

        # Top-left: Label type
        label_text = escape_text(segment.label_name)
        filters.append(
            f"drawtext={font_cmd}text='{label_text}':"
            f"fontcolor={color}:fontsize=36:x=20:y=20:"
            f"borderw=3:bordercolor=black"
        )

        # Top-right: Feeding bout counter with border
        counter_text = escape_text(f"Feeding Bout {bout_index}/{total_bouts}")
        filters.append(
            f"drawtext={font_cmd}text='{counter_text}':"
            f"fontcolor=white:fontsize=24:x=w-270:y=20:"
            f"borderw=2:bordercolor=black"
        )

        # Detailed counters
        y_pos = 55
        for label_name in ["Chow", "HFD", "Gnawing"]:
            count = counters.get(label_name, 0)
            detail_text = escape_text(f"{label_name} {count}")
            filters.append(
                f"drawtext={font_cmd}text='{detail_text}':"
                f"fontcolor=white:fontsize=20:x=w-270:y={y_pos}:"
                f"borderw=2:bordercolor=black"
            )
            y_pos += 30

        return ",".join(filters)

    # =========================================================================
    # EXPORT
    # =========================================================================

    def export_split_snippets(self):
        """Export each segment as separate video file."""
        if not self.segments or not self.video_path:
            return

        self.stop_playback()

        output_folder = QFileDialog.getExistingDirectory(
            self, "Select Output Folder for Snippets"
        )

        if not output_folder:
            return

        source_name = Path(self.video_path).stem

        progress = QProgressDialog("Exporting snippets...", "Cancel", 0, len(self.segments), self)
        progress.setWindowModality(Qt.WindowModal)
        progress.show()

        try:
            for i, seg in enumerate(self.segments):
                if progress.wasCanceled():
                    break

                progress.setValue(i)
                progress.setLabelText(f"Exporting clip {i+1}/{len(self.segments)}...")
                QApplication.processEvents()

                output_file = os.path.join(output_folder, f"{source_name}_snippet_{i+1:03d}.mp4")
                duration = seg.end - seg.start

                cmd = [
                    self.ffmpeg_path, '-y',
                    '-ss', f'{seg.start:.4f}',
                    '-i', self.video_path,
                    '-t', f'{duration:.4f}',
                    '-c:v', 'libx264', '-crf', '17', '-preset', 'slow',
                    '-c:a', 'aac', '-b:a', '192k',
                    output_file
                ]

                subprocess.run(cmd, capture_output=True, check=True, **_sp_args())

            progress.setValue(len(self.segments))
            QMessageBox.information(self, "Success",
                f"Successfully exported {len(self.segments)} snippets to:\n{output_folder}")

        except subprocess.CalledProcessError as e:
            QMessageBox.critical(self, "Export Error", f"FFmpeg error:\n{e.stderr.decode()}")
        except Exception as e:
            QMessageBox.critical(self, "Error", str(e))
        finally:
            progress.close()

    def export_joined_video(self):
        """Export all segments as single joined video with overlays."""
        if not self.segments or not self.video_path:
            return

        self.stop_playback()

        # Suggest saving to parent directory of Video_Data if video is in Video_Data folder
        video_dir = Path(self.video_path).parent
        if video_dir.name == "Video_Data":
            default_dir = str(video_dir.parent)
        else:
            default_dir = str(video_dir)

        source_name = Path(self.video_path).stem
        default_output = os.path.join(default_dir, f"{source_name}_joined.mp4")

        output_file, _ = QFileDialog.getSaveFileName(
            self, "Save Joined Video", default_output,
            "MP4 Files (*.mp4);;All Files (*.*)"
        )

        if not output_file:
            return

        progress = QProgressDialog("Processing...", None, 0, len(self.segments) + 1, self)
        progress.setWindowModality(Qt.WindowModal)
        progress.show()

        temp_files = []
        output_dir = os.path.dirname(output_file)

        # Initialize counters for overlays
        counters = {"Chow": 0, "HFD": 0, "Gnawing": 0}
        total_bouts = len(self.segments)

        try:
            # Create temp clips (with overlays if data was loaded)
            for i, seg in enumerate(self.segments):
                progress.setValue(i)
                progress.setLabelText(f"Creating clip {i+1}/{len(self.segments)}...")
                QApplication.processEvents()

                temp_file = os.path.join(output_dir, f"{source_name}_tmp_{i:03d}.mp4")
                temp_files.append(temp_file)
                duration = seg.end - seg.start

                # Update counters for this segment
                if seg.label_name in counters:
                    counters[seg.label_name] += 1

                # Build FFmpeg command
                cmd = [
                    self.ffmpeg_path, '-y',
                    '-ss', f'{seg.start:.4f}',
                    '-i', self.video_path,
                    '-t', f'{duration:.4f}',
                ]

                # Add overlay filter if data was loaded from .mat file
                if self.is_data_loaded and seg.label_code != 99:
                    overlay_filter = self._build_overlay_filter(
                        seg, i + 1, total_bouts, counters.copy()
                    )
                    cmd.extend(['-vf', overlay_filter])

                # Encoding options
                cmd.extend([
                    '-c:v', 'libx264', '-crf', '18', '-preset', 'fast',
                    '-c:a', 'aac', '-b:a', '192k',
                    temp_file
                ])

                result = subprocess.run(cmd, capture_output=True, **_sp_args())
                if result.returncode != 0:
                    # Log error but try without overlay
                    print(f"[DEBUG] Overlay failed for clip {i+1}, retrying without overlay")
                    cmd_simple = [
                        self.ffmpeg_path, '-y',
                        '-ss', f'{seg.start:.4f}',
                        '-i', self.video_path,
                        '-t', f'{duration:.4f}',
                        '-c:v', 'libx264', '-crf', '18', '-preset', 'fast',
                        '-c:a', 'aac', '-b:a', '192k',
                        temp_file
                    ]
                    subprocess.run(cmd_simple, capture_output=True, check=True, **_sp_args())

            # Create concat list
            progress.setLabelText("Joining clips...")
            progress.setValue(len(self.segments))
            QApplication.processEvents()

            list_file = os.path.join(output_dir, 'concat_list.txt')
            with open(list_file, 'w') as f:
                for temp_file in temp_files:
                    escaped_path = temp_file.replace("'", "'\\''")
                    f.write(f"file '{escaped_path}'\n")

            # Concat
            cmd = [
                self.ffmpeg_path, '-y',
                '-f', 'concat', '-safe', '0',
                '-i', list_file,
                '-c', 'copy',
                output_file
            ]

            subprocess.run(cmd, capture_output=True, check=True, **_sp_args())

            # Cleanup
            os.remove(list_file)
            for temp_file in temp_files:
                if os.path.exists(temp_file):
                    os.remove(temp_file)

            progress.setValue(len(self.segments) + 1)
            overlay_msg = " (with overlays)" if self.is_data_loaded else ""
            QMessageBox.information(self, "Success", f"Video exported{overlay_msg} to:\n{output_file}")

        except subprocess.CalledProcessError as e:
            QMessageBox.critical(self, "Export Error", f"FFmpeg error:\n{e.stderr.decode()}")
        except Exception as e:
            QMessageBox.critical(self, "Error", str(e))
        finally:
            progress.close()
            # Cleanup on error
            for temp_file in temp_files:
                if os.path.exists(temp_file):
                    try:
                        os.remove(temp_file)
                    except:
                        pass

    # =========================================================================
    # HELPERS
    # =========================================================================

    def enable_controls(self, enabled: bool):
        """Enable/disable playback controls."""
        self.btn_play.setEnabled(enabled)
        self.btn_step_back.setEnabled(enabled)
        self.btn_step_fwd.setEnabled(enabled)
        self.btn_jump_back.setEnabled(enabled)
        self.btn_jump_fwd.setEnabled(enabled)
        self.btn_start.setEnabled(enabled)
        self.btn_go.setEnabled(enabled)
        self.spin_time.setEnabled(enabled)

    def closeEvent(self, event):
        """Cleanup on close."""
        self.stop_playback()
        self._audio_player.stop()
        if self.cap is not None:
            self.cap.release()
        event.accept()


# =============================================================================
# LAUNCH FUNCTION
# =============================================================================

def launch_video_clipper(parent=None):
    """
    Launch the Video Clipper dialog.

    Parameters
    ----------
    parent : QWidget, optional
        Parent widget

    Returns
    -------
    int
        Dialog result
    """
    dialog = VideoClipperDialog(parent)
    return dialog.exec_()


if __name__ == "__main__":
    import sys
    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    dialog = VideoClipperDialog()
    dialog.show()
    sys.exit(app.exec_())
