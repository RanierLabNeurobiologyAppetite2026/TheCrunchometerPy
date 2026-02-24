#!/usr/bin/env python3
"""
The Crunchometer Master App - Python Edition (PyQt6 via qtpy)
=============================================================
GUI application for acoustic analysis of feeding microstructure in rodents.

Python port of TheCrunchometerMasterApp.m with PyQt6 interface (using qtpy
compatibility layer for cross-version Qt support).
"""

import sys
import os
from pathlib import Path
from datetime import datetime
import numpy as np
import matplotlib
matplotlib.use('QtAgg')
import matplotlib.pyplot as plt
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.backends.backend_qtagg import NavigationToolbar2QT as NavigationToolbar
from matplotlib.figure import Figure

from qtpy.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
                             QHBoxLayout, QTabWidget, QPushButton, QLabel,
                             QComboBox, QCheckBox, QSpinBox, QDoubleSpinBox,
                             QTextEdit, QFileDialog, QMessageBox, QTableWidget,
                             QTableWidgetItem, QGroupBox, QGridLayout, QFrame,
                             QDialog, QProgressDialog, QSizePolicy)
from qtpy.QtCore import Qt, QTimer
from qtpy.QtGui import QFont, QIcon

# Add crunchometer module to path
sys.path.insert(0, str(Path(__file__).parent))
from crunchometer import Crunchometer
from crunchometer.core.audio import AudioProcessor
from crunchometer.core.detection import EventLabel
from crunchometer.core.colors import get_all_colors
from app_paths import resource_path

# Default ROI coordinates (from MATLAB original values)
# Format: [x, y, width, height] in pixels
DEFAULT_ROI_CHOW = [383, 523, 87, 100]  # Chow feeding zone
DEFAULT_ROI_HFD = [658, 523, 87, 100]   # HFD feeding zone


class InteractiveROI:
    """
    Interactive ROI rectangle that can be moved, resized, and deleted.

    Features:
    - Left-click and drag to move the ROI
    - Drag edges/corners to resize
    - Right-click to delete and redraw
    """

    EDGE_THRESHOLD = 10  # Pixels from edge to trigger resize mode

    def __init__(self, ax, coords, color, name, on_change_callback=None, on_delete_callback=None):
        """
        Initialize an interactive ROI.

        Args:
            ax: Matplotlib axes
            coords: [x, y, width, height]
            color: Edge color for the rectangle
            name: ROI name (e.g., 'CHOW', 'HFD')
            on_change_callback: Called when ROI is moved/resized with (name, new_coords)
            on_delete_callback: Called when ROI is deleted with (name,)
        """
        from matplotlib.patches import Rectangle

        self.ax = ax
        self.name = name
        self.color = color
        self.on_change = on_change_callback
        self.on_delete = on_delete_callback

        # Store coordinates
        self.x, self.y, self.width, self.height = coords

        # Create rectangle patch
        self.rect = Rectangle(
            (self.x, self.y), self.width, self.height,
            linewidth=2, edgecolor=color, facecolor='none',
            linestyle='-', label=name
        )
        ax.add_patch(self.rect)

        # Add label text
        self.label = ax.text(
            self.x + self.width/2, self.y - 5, name,
            ha='center', va='bottom', color=color,
            fontsize=10, fontweight='bold',
            bbox=dict(boxstyle='round,pad=0.2', facecolor='black', alpha=0.7)
        )

        # Interaction state
        self.dragging = False
        self.resizing = False
        self.resize_edge = None  # 'left', 'right', 'top', 'bottom', or corner combinations
        self.drag_start = None

        # Connect events
        self.cid_press = ax.figure.canvas.mpl_connect('button_press_event', self.on_press)
        self.cid_release = ax.figure.canvas.mpl_connect('button_release_event', self.on_release)
        self.cid_motion = ax.figure.canvas.mpl_connect('motion_notify_event', self.on_motion)

    def get_coords(self):
        """Return current coordinates as [x, y, width, height]."""
        return [int(self.x), int(self.y), int(self.width), int(self.height)]

    def set_coords(self, coords):
        """Set new coordinates and update visual."""
        self.x, self.y, self.width, self.height = coords
        self.rect.set_xy((self.x, self.y))
        self.rect.set_width(self.width)
        self.rect.set_height(self.height)
        self.label.set_position((self.x + self.width/2, self.y - 5))
        self.ax.figure.canvas.draw_idle()

    def contains_point(self, x, y):
        """Check if point is inside the ROI."""
        return (self.x <= x <= self.x + self.width and
                self.y <= y <= self.y + self.height)

    def get_edge_at_point(self, x, y):
        """Determine which edge/corner the point is near, if any."""
        if not self.contains_point(x, y) and not self._near_rect(x, y):
            return None

        edges = []
        t = self.EDGE_THRESHOLD

        # Check proximity to each edge
        if abs(x - self.x) < t:
            edges.append('left')
        if abs(x - (self.x + self.width)) < t:
            edges.append('right')
        if abs(y - self.y) < t:
            edges.append('top')
        if abs(y - (self.y + self.height)) < t:
            edges.append('bottom')

        if edges:
            return '_'.join(sorted(edges))
        elif self.contains_point(x, y):
            return 'inside'
        return None

    def _near_rect(self, x, y):
        """Check if point is near the rectangle edges."""
        t = self.EDGE_THRESHOLD
        return (self.x - t <= x <= self.x + self.width + t and
                self.y - t <= y <= self.y + self.height + t)

    def on_press(self, event):
        """Handle mouse press."""
        if event.inaxes != self.ax:
            return
        if event.xdata is None or event.ydata is None:
            return

        x, y = event.xdata, event.ydata

        # Right-click to delete
        if event.button == 3:
            if self.contains_point(x, y) or self._near_rect(x, y):
                if self.on_delete:
                    self.on_delete(self.name)
                return

        # Left-click to move or resize
        if event.button == 1:
            edge = self.get_edge_at_point(x, y)
            if edge == 'inside':
                self.dragging = True
                self.drag_start = (x, y, self.x, self.y)
            elif edge:
                self.resizing = True
                self.resize_edge = edge
                self.drag_start = (x, y, self.x, self.y, self.width, self.height)

    def on_release(self, event):
        """Handle mouse release."""
        if self.dragging or self.resizing:
            self.dragging = False
            self.resizing = False
            self.resize_edge = None
            self.drag_start = None
            # Notify change
            if self.on_change:
                self.on_change(self.name, self.get_coords())

    def on_motion(self, event):
        """Handle mouse motion."""
        if event.inaxes != self.ax:
            return
        if event.xdata is None or event.ydata is None:
            return

        x, y = event.xdata, event.ydata

        if self.dragging and self.drag_start:
            # Move the rectangle
            dx = x - self.drag_start[0]
            dy = y - self.drag_start[1]
            self.x = self.drag_start[2] + dx
            self.y = self.drag_start[3] + dy
            self.rect.set_xy((self.x, self.y))
            self.label.set_position((self.x + self.width/2, self.y - 5))
            self.ax.figure.canvas.draw_idle()

        elif self.resizing and self.drag_start and self.resize_edge:
            # Resize the rectangle
            start_x, start_y, orig_x, orig_y, orig_w, orig_h = self.drag_start
            dx = x - start_x
            dy = y - start_y

            new_x, new_y, new_w, new_h = orig_x, orig_y, orig_w, orig_h

            if 'left' in self.resize_edge:
                new_x = orig_x + dx
                new_w = orig_w - dx
            if 'right' in self.resize_edge:
                new_w = orig_w + dx
            if 'top' in self.resize_edge:
                new_y = orig_y + dy
                new_h = orig_h - dy
            if 'bottom' in self.resize_edge:
                new_h = orig_h + dy

            # Ensure minimum size
            if new_w >= 10 and new_h >= 10:
                self.x, self.y, self.width, self.height = new_x, new_y, new_w, new_h
                self.rect.set_xy((self.x, self.y))
                self.rect.set_width(self.width)
                self.rect.set_height(self.height)
                self.label.set_position((self.x + self.width/2, self.y - 5))
                self.ax.figure.canvas.draw_idle()

    def remove(self):
        """Remove the ROI from the plot and disconnect events."""
        self.rect.remove()
        self.label.remove()
        self.ax.figure.canvas.mpl_disconnect(self.cid_press)
        self.ax.figure.canvas.mpl_disconnect(self.cid_release)
        self.ax.figure.canvas.mpl_disconnect(self.cid_motion)


class CrunchometerMasterApp(QMainWindow):
    """
    Main GUI Application for The Crunchometer (PyQt5).

    Provides 6-tab interface for complete feeding behavior analysis.
    """

    def __init__(self):
        super().__init__()

        # Data storage
        self.audio_file = None
        self.video_file = None
        self.video_path = None

        self.crunchometer = None
        self.results = None
        self.spectrogram = None

        # ROI data - Initialize with defaults
        self.roi_chow_coords = DEFAULT_ROI_CHOW.copy()  # [x, y, width, height]
        self.roi_hfd_coords = DEFAULT_ROI_HFD.copy()
        self.video_frame = None
        self.roi_selector = None  # For interactive ROI selection
        self.lock_roi_sizes = False  # Lock W/H sync between ROIs

        # Interactive ROI objects
        self.interactive_roi_chow = None
        self.interactive_roi_hfd = None
        self.drawing_new_roi = None  # 'chow' or 'hfd' when drawing new ROI

        # Analysis results data
        self.matrix_data = None  # Feeding events matrix from Full Pipeline
        self.trajectory_results = None  # Trajectory tracking results

        # Auto-detection timer (debounce threshold changes)
        self.detection_timer = QTimer()
        self.detection_timer.setSingleShot(True)  # Fire only once
        self.detection_timer.timeout.connect(self.auto_detect)

        # Draggable threshold line
        self.threshold_line = None
        self.dragging_threshold = False

        # Initialize UI
        self.init_ui()
        self.log("🐭 Application started. Welcome to The Crunchometer!")

    def init_ui(self):
        """Initialize the user interface."""
        self.setWindowTitle("The Crunchometer - Master Application v2.0 (Python)")
        self.setGeometry(100, 100, 1400, 900)

        # Central widget
        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        # Main layout
        layout = QVBoxLayout()
        central_widget.setLayout(layout)

        # Create tab widget
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs)

        # Create tabs
        self.create_preprocessing_tab()
        self.create_detection_tab()
        self.create_snippets_tab()
        self.create_results_tab()
        self.create_trajectory_tab()
        self.create_group_analysis_tab()
        self.create_license_tab()

    def create_preprocessing_tab(self):
        """Tab 1: Preprocessing tools - Welcome screen with branding."""
        # Main tab widget with white frame (like MATLAB)
        tab = QWidget()
        tab.setStyleSheet("background-color: #FFFFFF;")  # White background for frame

        # Outer layout with small margins for white frame effect
        outer_layout = QVBoxLayout()
        outer_layout.setContentsMargins(2, 2, 2, 2)  # White border/frame (2px like Tab 6)

        # Inner black content area
        inner_widget = QWidget()
        inner_widget.setStyleSheet("background-color: #000000; border-radius: 5px;")

        layout = QVBoxLayout()
        layout.setContentsMargins(40, 60, 40, 40)

        # Add top spacing
        layout.addStretch(1)

        # Logo - Load the official Crunchometer logo (SMALLER size like MATLAB)
        logo_label = QLabel()
        logo_path = resource_path('logo_crunchometer.png')

        if os.path.exists(logo_path):
            # Load actual logo image - SMALLER size to match MATLAB
            from qtpy.QtGui import QPixmap
            pixmap = QPixmap(logo_path)
            pixmap = pixmap.scaledToWidth(300, Qt.SmoothTransformation)  # Reduced from 450 to 300
            logo_label.setPixmap(pixmap)
            logo_label.setAlignment(Qt.AlignCenter)
            layout.addWidget(logo_label)
        else:
            # Fallback: smaller emoji and text
            logo_label.setText(
                '<div style="text-align: center;">'
                '<span style="font-size: 48px; color: white;">🐭</span>'
                '</div>'
            )
            logo_label.setAlignment(Qt.AlignCenter)
            layout.addWidget(logo_label)

            layout.addSpacing(15)

            # "THE CRUNCHOMETER" text in orange (fallback)
            title_label = QLabel()
            title_label.setText(
                '<div style="text-align: center;">'
                '<span style="font-size: 14px; font-weight: bold; color: #FF8C00; letter-spacing: 2px;">THE</span><br>'
                '<span style="font-size: 22px; font-weight: bold; color: #FF8C00; letter-spacing: 3px;">CRUNCHOMETER</span>'
                '</div>'
            )
            title_label.setAlignment(Qt.AlignCenter)
            layout.addWidget(title_label)

        layout.addSpacing(40)

        # Welcome message
        welcome_label = QLabel("WELCOME TO THE CRUNCHOMETER")
        welcome_label.setFont(QFont('Arial', 20, QFont.Bold))
        welcome_label.setStyleSheet("color: #FF8C00;")
        welcome_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(welcome_label)

        layout.addSpacing(60)

        # HORIZONTAL button layout (like MATLAB)
        button_container = QWidget()
        button_container.setStyleSheet("background-color: transparent;")
        button_layout = QHBoxLayout()  # HORIZONTAL layout
        button_layout.setSpacing(20)

        # Button styling - more compact
        button_style = """
            QPushButton {
                background-color: #FFFFFF;
                color: #000000;
                border: 1px solid #CCCCCC;
                border-radius: 5px;
                padding: 12px 30px;
                font-size: 13px;
                font-weight: bold;
                min-width: 180px;
            }
            QPushButton:hover {
                background-color: #FF8C00;
                color: #FFFFFF;
                border: 1px solid #FF8C00;
            }
            QPushButton:pressed {
                background-color: #CC7000;
            }
        """

        # Button 1: Audio Extractor
        btn_extract = QPushButton("1. Audio Extractor")
        btn_extract.setStyleSheet(button_style)
        btn_extract.clicked.connect(self.extract_audio)
        btn_extract.setMinimumHeight(45)
        btn_extract.setCursor(Qt.PointingHandCursor)
        button_layout.addWidget(btn_extract)

        # Button 2: Video Clipper
        btn_clip = QPushButton("2. Video Clipper")
        btn_clip.setStyleSheet(button_style)
        btn_clip.clicked.connect(self.clip_video)
        btn_clip.setMinimumHeight(45)
        btn_clip.setCursor(Qt.PointingHandCursor)
        button_layout.addWidget(btn_clip)

        # Button 3: Converter
        btn_convert = QPushButton("3. Converter")
        btn_convert.setStyleSheet(button_style)
        btn_convert.clicked.connect(self.convert_format)
        btn_convert.setMinimumHeight(45)
        btn_convert.setCursor(Qt.PointingHandCursor)
        button_layout.addWidget(btn_convert)

        button_container.setLayout(button_layout)
        layout.addWidget(button_container, alignment=Qt.AlignCenter)

        # Add bottom spacing
        layout.addStretch(2)

        # Version info at bottom
        version_label = QLabel("v3.30 Python Edition")
        version_label.setFont(QFont('Arial', 10))
        version_label.setStyleSheet("color: #555555;")
        version_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(version_label)

        layout.addSpacing(10)

        inner_widget.setLayout(layout)
        outer_layout.addWidget(inner_widget)
        tab.setLayout(outer_layout)

        self.tabs.addTab(tab, "1. Preprocessing Tools")

    def create_detection_tab(self):
        """Tab 2: Audio Detection - Main analysis tab."""
        tab = QWidget()

        # Apply black background with white text theme
        tab.setStyleSheet("""
            QWidget {
                background-color: #000000;
                color: #FFFFFF;
            }
            QLabel {
                color: #FFFFFF;
            }
            QGroupBox {
                color: #FFFFFF;
                border: 1px solid #555555;
                border-radius: 5px;
                margin-top: 10px;
                padding-top: 10px;
            }
            QGroupBox::title {
                color: #FFFFFF;
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px;
            }
            QPushButton {
                background-color: #333333;
                color: #FFFFFF;
                border: 1px solid #555555;
                border-radius: 3px;
                padding: 5px;
            }
            QPushButton:hover {
                background-color: #444444;
            }
            QPushButton:pressed {
                background-color: #222222;
            }
            QComboBox {
                background-color: #333333;
                color: #FFFFFF;
                border: 1px solid #555555;
                border-radius: 3px;
                padding: 3px;
            }
            QComboBox:drop-down {
                border: none;
            }
            QComboBox:down-arrow {
                image: none;
                border-left: 5px solid transparent;
                border-right: 5px solid transparent;
                border-top: 5px solid #FFFFFF;
            }
            QLineEdit {
                background-color: #222222;
                color: #FFFFFF;
                border: 1px solid #555555;
                border-radius: 3px;
                padding: 3px;
            }
            QSpinBox, QDoubleSpinBox {
                background-color: #222222;
                color: #FFFFFF;
                border: 1px solid #555555;
                border-radius: 3px;
                padding: 3px;
            }
        """)

        main_layout = QVBoxLayout()
        main_layout.setSpacing(5)  # Compact spacing between sections
        main_layout.setContentsMargins(5, 5, 5, 5)

        # File loading section - Compact design
        file_group = QGroupBox("1. Load Files")
        file_group.setStyleSheet("""
            QGroupBox {
                font-size: 12px;
                font-weight: bold;
                border: 1px solid #444;
                border-radius: 6px;
                margin-top: 8px;
                padding: 8px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 12px;
                padding: 0 5px;
                color: #00AAFF;
            }
        """)
        file_layout = QGridLayout()
        file_layout.setSpacing(6)
        file_layout.setContentsMargins(8, 5, 8, 5)
        file_layout.setColumnStretch(1, 1)

        # Compact button style
        btn_style = """
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #4A4A4A, stop:0.5 #3A3A3A, stop:1 #2A2A2A);
                color: #FFFFFF;
                border: 1px solid #666;
                border-radius: 4px;
                font-size: 12px;
                font-weight: bold;
                padding: 6px 12px;
                text-align: left;
            }
            QPushButton:hover { background: #4A4A4A; border: 1px solid #888; }
        """

        # Audio file button
        btn_audio = QPushButton("🎵 Load Audio")
        btn_audio.clicked.connect(self.load_audio_file)
        btn_audio.setFixedHeight(32)
        btn_audio.setMinimumWidth(130)
        btn_audio.setStyleSheet(btn_style)
        file_layout.addWidget(btn_audio, 0, 0)

        # Audio filename label
        self.label_audio = QLabel("  No audio loaded")
        self.label_audio.setStyleSheet("""
            QLabel {
                color: #777;
                font-size: 11px;
                font-style: italic;
                padding: 6px 10px;
                background-color: #1A1A1A;
                border: 1px solid #333;
                border-radius: 3px;
            }
        """)
        self.label_audio.setFixedHeight(32)
        file_layout.addWidget(self.label_audio, 0, 1)

        # Video file button
        btn_video = QPushButton("🎬 Load Video")
        btn_video.clicked.connect(self.load_video_file)
        btn_video.setFixedHeight(32)
        btn_video.setMinimumWidth(130)
        btn_video.setStyleSheet(btn_style)
        file_layout.addWidget(btn_video, 1, 0)

        # Video filename label
        self.label_video = QLabel("  No video loaded")
        self.label_video.setStyleSheet("""
            QLabel {
                color: #777;
                font-size: 11px;
                font-style: italic;
                padding: 6px 10px;
                background-color: #1A1A1A;
                border: 1px solid #333;
                border-radius: 3px;
            }
        """)
        self.label_video.setFixedHeight(32)
        file_layout.addWidget(self.label_video, 1, 1)

        file_group.setLayout(file_layout)
        file_group.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)  # Don't expand vertically
        main_layout.addWidget(file_group, 0)  # Stretch factor 0

        # Detection settings - COMPACT horizontal design
        settings_group = QGroupBox("2. Detection Settings")
        settings_group.setStyleSheet("""
            QGroupBox {
                font-size: 12px;
                font-weight: bold;
                border: 1px solid #444;
                border-radius: 6px;
                margin-top: 8px;
                padding: 8px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 12px;
                padding: 0 5px;
                color: #00AAFF;
            }
        """)

        # Use horizontal layout for compact display
        settings_layout = QHBoxLayout()
        settings_layout.setSpacing(15)
        settings_layout.setContentsMargins(10, 5, 10, 5)

        # Common styles
        label_style = "color: #AAAAAA; font-size: 11px; font-weight: bold;"
        spinbox_style = """
            QDoubleSpinBox {
                background-color: #1A1A1A;
                color: #FFFFFF;
                border: 1px solid #555;
                border-radius: 3px;
                padding: 4px 8px;
                font-size: 12px;
                min-width: 70px;
                max-height: 28px;
            }
            QDoubleSpinBox:hover { border: 1px solid #777; }
            QDoubleSpinBox:focus { border: 1px solid #00AAFF; }
        """

        # Method combo
        lbl_method = QLabel("Method:")
        lbl_method.setStyleSheet(label_style)
        settings_layout.addWidget(lbl_method)
        self.combo_method = QComboBox()
        self.combo_method.addItems(["Threshold Method", "SVM Method", "ResNet Method"])
        self.combo_method.currentIndexChanged.connect(self.method_changed)
        self.combo_method.setStyleSheet("""
            QComboBox {
                background-color: #1A1A1A;
                color: #FFFFFF;
                border: 1px solid #555;
                border-radius: 3px;
                padding: 4px 10px;
                font-size: 12px;
                min-width: 140px;
                max-height: 28px;
            }
            QComboBox:hover { border: 1px solid #777; }
            QComboBox::drop-down { border: none; width: 20px; }
            QComboBox::down-arrow {
                border-left: 4px solid transparent;
                border-right: 4px solid transparent;
                border-top: 5px solid #FFFFFF;
            }
        """)
        settings_layout.addWidget(self.combo_method)

        # Dynamic threshold checkbox
        self.check_dynamic = QCheckBox("Dynamic")
        self.check_dynamic.setChecked(False)
        self.check_dynamic.stateChanged.connect(self.dynamic_changed)
        self.check_dynamic.setStyleSheet("""
            QCheckBox { color: #AAAAAA; font-size: 11px; font-weight: bold; }
            QCheckBox::indicator { width: 14px; height: 14px; border-radius: 2px; border: 1px solid #666; background-color: #1A1A1A; }
            QCheckBox::indicator:checked { background-color: #0080CC; border: 1px solid #0080CC; }
        """)
        settings_layout.addWidget(self.check_dynamic)

        # Threshold value
        self.label_threshold = QLabel("Threshold (dB):")
        self.label_threshold.setStyleSheet(label_style)
        settings_layout.addWidget(self.label_threshold)
        self.spin_threshold = QDoubleSpinBox()
        self.spin_threshold.setRange(-140.0, 0.0)
        self.spin_threshold.setValue(-86.0)
        self.spin_threshold.setSingleStep(0.1)
        self.spin_threshold.valueChanged.connect(self.threshold_changed)
        self.spin_threshold.setStyleSheet(spinbox_style)
        settings_layout.addWidget(self.spin_threshold)

        # Min pause
        lbl_pause = QLabel("Min Pause:")
        lbl_pause.setStyleSheet(label_style)
        settings_layout.addWidget(lbl_pause)
        self.spin_pause = QDoubleSpinBox()
        self.spin_pause.setRange(0.1, 30.0)
        self.spin_pause.setValue(5.0)
        self.spin_pause.setSingleStep(0.5)
        self.spin_pause.setStyleSheet(spinbox_style)
        settings_layout.addWidget(self.spin_pause)

        # Session Duration
        lbl_duration = QLabel("Duration:")
        lbl_duration.setStyleSheet(label_style)
        settings_layout.addWidget(lbl_duration)
        self.spin_session_duration = QDoubleSpinBox()
        self.spin_session_duration.setRange(60.0, 36000.0)
        self.spin_session_duration.setValue(7200.0)
        self.spin_session_duration.setSingleStep(60.0)
        self.spin_session_duration.setToolTip("Session duration in seconds (used in ethogram)")
        self.spin_session_duration.setStyleSheet(spinbox_style)
        settings_layout.addWidget(self.spin_session_duration)

        settings_layout.addStretch()  # Push everything to the left

        settings_group.setLayout(settings_layout)
        settings_group.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)  # Don't expand vertically
        main_layout.addWidget(settings_group, 0)  # Stretch factor 0

        # Run button - Compact but visible
        btn_run = QPushButton("▶  RUN DETECTION")
        btn_run.clicked.connect(self.run_detection)
        btn_run.setFixedHeight(36)
        btn_run.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #0099DD, stop:0.5 #0080CC, stop:1 #0066AA);
                color: #FFFFFF;
                border: none;
                border-radius: 5px;
                font-size: 13px;
                font-weight: bold;
                padding: 6px;
                letter-spacing: 1px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #00AAEE, stop:0.5 #0099DD, stop:1 #0080CC);
            }
            QPushButton:pressed {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #005588, stop:0.5 #004477, stop:1 #003366);
            }
        """)
        main_layout.addWidget(btn_run, 0)  # Stretch factor 0 - don't expand

        # Visualization - Professional design (maximized space)
        viz_group = QGroupBox("3. Visualization")
        viz_group.setStyleSheet("""
            QGroupBox {
                font-size: 12px;
                font-weight: bold;
                border: 1px solid #444;
                border-radius: 6px;
                margin-top: 8px;
                padding: 5px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 12px;
                padding: 0 5px;
                color: #00AAFF;
            }
        """)
        viz_layout = QVBoxLayout()
        viz_layout.setContentsMargins(3, 3, 3, 3)
        viz_layout.setSpacing(3)

        self.fig_detection = Figure(figsize=(12, 8), facecolor='#1A1A1A')
        self.canvas_detection = FigureCanvas(self.fig_detection)
        self.canvas_detection.setStyleSheet("background-color: #1A1A1A;")
        viz_layout.addWidget(self.canvas_detection)

        toolbar = NavigationToolbar(self.canvas_detection, self)
        toolbar.setStyleSheet("""
            QToolBar {
                background-color: #2A2A2A;
                border: 1px solid #444;
                border-radius: 4px;
                padding: 2px;
            }
        """)
        viz_layout.addWidget(toolbar)

        viz_group.setLayout(viz_layout)
        main_layout.addWidget(viz_group, 1)  # Stretch factor 1 to take all available space

        tab.setLayout(main_layout)
        self.tabs.addTab(tab, "2. Audio Detection")

    def create_snippets_tab(self):
        """Tab 3: ROI definition and classification."""
        tab = QWidget()

        # Apply black background with white text theme
        tab.setStyleSheet("""
            QWidget {
                background-color: #000000;
                color: #FFFFFF;
            }
            QLabel {
                color: #FFFFFF;
            }
            QGroupBox {
                color: #FFFFFF;
                border: 1px solid #555555;
                border-radius: 5px;
                margin-top: 10px;
                padding-top: 10px;
            }
            QGroupBox::title {
                color: #FFFFFF;
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px;
            }
            QPushButton {
                background-color: #333333;
                color: #FFFFFF;
                border: 1px solid #555555;
                border-radius: 3px;
                padding: 5px;
            }
            QPushButton:hover {
                background-color: #444444;
            }
            QPushButton:pressed {
                background-color: #222222;
            }
            QComboBox {
                background-color: #333333;
                color: #FFFFFF;
                border: 1px solid #555555;
                border-radius: 3px;
                padding: 3px;
            }
            QComboBox:drop-down {
                border: none;
            }
            QComboBox:down-arrow {
                image: none;
                border-left: 5px solid transparent;
                border-right: 5px solid transparent;
                border-top: 5px solid #FFFFFF;
            }
            QLineEdit {
                background-color: #222222;
                color: #FFFFFF;
                border: 1px solid #555555;
                border-radius: 3px;
                padding: 3px;
            }
            QSpinBox, QDoubleSpinBox {
                background-color: #222222;
                color: #FFFFFF;
                border: 1px solid #555555;
                border-radius: 3px;
                padding: 3px;
            }
        """)

        layout = QVBoxLayout()

        title = QLabel("Define ROIs (Regions of Interest) for Event Classification")
        title.setFont(QFont('Arial', 12, QFont.Bold))
        layout.addWidget(title)

        # Content layout
        content_layout = QHBoxLayout()

        # Left: Controls
        controls = QGroupBox("ROI Controls")
        controls_layout = QVBoxLayout()

        # Get standardized colors
        colors = get_all_colors('hex')

        # Draw CHOW Zone button - uses CHOW color (#EDAF21)
        btn_chow = QPushButton("⬜ Draw CHOW Zone")
        btn_chow.clicked.connect(self.draw_chow_roi)
        btn_chow.setMinimumHeight(45)
        btn_chow.setStyleSheet(f"""
            QPushButton {{
                background-color: {colors['CHOW']};
                color: #000000;
                border: none;
                border-radius: 8px;
                font-size: 13px;
                font-weight: bold;
                padding: 10px 15px;
            }}
            QPushButton:hover {{
                background-color: #C99A1C;
                border: 2px solid #FFFFFF;
            }}
            QPushButton:pressed {{
                background-color: #A88318;
            }}
        """)
        btn_chow.setToolTip("Draw the region where CHOW food is located")
        controls_layout.addWidget(btn_chow)

        # Draw HFD Zone button - uses HFD color (#B23333)
        btn_hfd = QPushButton("⬜ Draw HFD Zone")
        btn_hfd.clicked.connect(self.draw_hfd_roi)
        btn_hfd.setMinimumHeight(45)
        btn_hfd.setStyleSheet(f"""
            QPushButton {{
                background-color: {colors['HFD']};
                color: #FFFFFF;
                border: none;
                border-radius: 8px;
                font-size: 13px;
                font-weight: bold;
                padding: 10px 15px;
            }}
            QPushButton:hover {{
                background-color: #8B2828;
                border: 2px solid #FFFFFF;
            }}
            QPushButton:pressed {{
                background-color: #6B1F1F;
            }}
        """)
        btn_hfd.setToolTip("Draw the region where HFD (High Fat Diet) food is located")
        controls_layout.addWidget(btn_hfd)

        controls_layout.addSpacing(15)

        # ===== ROI Coordinate Controls =====
        roi_coords_group = QGroupBox("ROI Coordinates")
        roi_coords_group.setStyleSheet("""
            QGroupBox {
                font-weight: bold;
                font-size: 10px;
                border: 1px solid #666;
                border-radius: 5px;
                margin-top: 8px;
                padding-top: 10px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px;
            }
        """)
        roi_coords_layout = QGridLayout()
        roi_coords_layout.setSpacing(5)

        # Spinbox style
        spinbox_style = """
            QSpinBox {
                background-color: #2a2a2a;
                color: white;
                border: 1px solid #555;
                border-radius: 3px;
                padding: 2px;
                min-width: 55px;
            }
            QSpinBox:hover {
                border: 1px solid #888;
            }
        """

        # CHOW ROI coordinates row
        chow_label = QLabel("CHOW:")
        chow_label.setStyleSheet(f"color: {colors['CHOW']}; font-weight: bold;")
        roi_coords_layout.addWidget(chow_label, 0, 0)

        roi_coords_layout.addWidget(QLabel("X:"), 0, 1)
        self.spin_chow_x = QSpinBox()
        self.spin_chow_x.setRange(0, 2000)
        self.spin_chow_x.setValue(self.roi_chow_coords[0])
        self.spin_chow_x.setStyleSheet(spinbox_style)
        self.spin_chow_x.valueChanged.connect(lambda v: self.on_roi_spinbox_changed('chow'))
        roi_coords_layout.addWidget(self.spin_chow_x, 0, 2)

        roi_coords_layout.addWidget(QLabel("Y:"), 0, 3)
        self.spin_chow_y = QSpinBox()
        self.spin_chow_y.setRange(0, 2000)
        self.spin_chow_y.setValue(self.roi_chow_coords[1])
        self.spin_chow_y.setStyleSheet(spinbox_style)
        self.spin_chow_y.valueChanged.connect(lambda v: self.on_roi_spinbox_changed('chow'))
        roi_coords_layout.addWidget(self.spin_chow_y, 0, 4)

        roi_coords_layout.addWidget(QLabel("W:"), 0, 5)
        self.spin_chow_w = QSpinBox()
        self.spin_chow_w.setRange(1, 1000)
        self.spin_chow_w.setValue(self.roi_chow_coords[2])
        self.spin_chow_w.setStyleSheet(spinbox_style)
        self.spin_chow_w.valueChanged.connect(lambda v: self.on_roi_spinbox_changed('chow', is_size=True))
        roi_coords_layout.addWidget(self.spin_chow_w, 0, 6)

        roi_coords_layout.addWidget(QLabel("H:"), 0, 7)
        self.spin_chow_h = QSpinBox()
        self.spin_chow_h.setRange(1, 1000)
        self.spin_chow_h.setValue(self.roi_chow_coords[3])
        self.spin_chow_h.setStyleSheet(spinbox_style)
        self.spin_chow_h.valueChanged.connect(lambda v: self.on_roi_spinbox_changed('chow', is_size=True))
        roi_coords_layout.addWidget(self.spin_chow_h, 0, 8)

        # HFD ROI coordinates row
        hfd_label = QLabel("HFD:")
        hfd_label.setStyleSheet(f"color: {colors['HFD']}; font-weight: bold;")
        roi_coords_layout.addWidget(hfd_label, 1, 0)

        roi_coords_layout.addWidget(QLabel("X:"), 1, 1)
        self.spin_hfd_x = QSpinBox()
        self.spin_hfd_x.setRange(0, 2000)
        self.spin_hfd_x.setValue(self.roi_hfd_coords[0])
        self.spin_hfd_x.setStyleSheet(spinbox_style)
        self.spin_hfd_x.valueChanged.connect(lambda v: self.on_roi_spinbox_changed('hfd'))
        roi_coords_layout.addWidget(self.spin_hfd_x, 1, 2)

        roi_coords_layout.addWidget(QLabel("Y:"), 1, 3)
        self.spin_hfd_y = QSpinBox()
        self.spin_hfd_y.setRange(0, 2000)
        self.spin_hfd_y.setValue(self.roi_hfd_coords[1])
        self.spin_hfd_y.setStyleSheet(spinbox_style)
        self.spin_hfd_y.valueChanged.connect(lambda v: self.on_roi_spinbox_changed('hfd'))
        roi_coords_layout.addWidget(self.spin_hfd_y, 1, 4)

        roi_coords_layout.addWidget(QLabel("W:"), 1, 5)
        self.spin_hfd_w = QSpinBox()
        self.spin_hfd_w.setRange(1, 1000)
        self.spin_hfd_w.setValue(self.roi_hfd_coords[2])
        self.spin_hfd_w.setStyleSheet(spinbox_style)
        self.spin_hfd_w.valueChanged.connect(lambda v: self.on_roi_spinbox_changed('hfd', is_size=True))
        roi_coords_layout.addWidget(self.spin_hfd_w, 1, 6)

        roi_coords_layout.addWidget(QLabel("H:"), 1, 7)
        self.spin_hfd_h = QSpinBox()
        self.spin_hfd_h.setRange(1, 1000)
        self.spin_hfd_h.setValue(self.roi_hfd_coords[3])
        self.spin_hfd_h.setStyleSheet(spinbox_style)
        self.spin_hfd_h.valueChanged.connect(lambda v: self.on_roi_spinbox_changed('hfd', is_size=True))
        roi_coords_layout.addWidget(self.spin_hfd_h, 1, 8)

        roi_coords_group.setLayout(roi_coords_layout)
        controls_layout.addWidget(roi_coords_group)

        # ===== ROI Control Buttons =====
        roi_buttons_layout = QHBoxLayout()

        btn_load_defaults = QPushButton("🔄 Load Defaults")
        btn_load_defaults.setToolTip("Restore default ROI coordinates from MATLAB")
        btn_load_defaults.setStyleSheet("""
            QPushButton {
                background-color: #555;
                color: white;
                border-radius: 4px;
                padding: 6px 10px;
                font-size: 11px;
            }
            QPushButton:hover {
                background-color: #666;
            }
        """)
        btn_load_defaults.clicked.connect(self.load_default_rois)
        roi_buttons_layout.addWidget(btn_load_defaults)

        btn_sync_sizes = QPushButton("📐 Sync Sizes")
        btn_sync_sizes.setToolTip("Copy CHOW dimensions (W/H) to HFD")
        btn_sync_sizes.setStyleSheet("""
            QPushButton {
                background-color: #1976D2;
                color: white;
                border-radius: 4px;
                padding: 6px 10px;
                font-size: 11px;
            }
            QPushButton:hover {
                background-color: #2196F3;
            }
        """)
        btn_sync_sizes.clicked.connect(self.sync_roi_sizes)
        roi_buttons_layout.addWidget(btn_sync_sizes)

        self.check_lock_sizes = QCheckBox("🔗 Lock Sizes")
        self.check_lock_sizes.setToolTip("Keep CHOW and HFD dimensions synchronized")
        self.check_lock_sizes.setStyleSheet("""
            QCheckBox {
                color: white;
                font-size: 11px;
            }
            QCheckBox::indicator {
                width: 14px;
                height: 14px;
            }
            QCheckBox::indicator:checked {
                background-color: #1976D2;
                border-radius: 3px;
            }
        """)
        self.check_lock_sizes.stateChanged.connect(self.on_lock_sizes_changed)
        roi_buttons_layout.addWidget(self.check_lock_sizes)

        controls_layout.addLayout(roi_buttons_layout)

        controls_layout.addSpacing(20)

        # MAIN PIPELINE BUTTON - Professional gradient style
        self.btn_run_pipeline = QPushButton("▶  RUN FULL PIPELINE")
        self.btn_run_pipeline.clicked.connect(self.run_full_pipeline)
        self.btn_run_pipeline.setMinimumHeight(65)
        self.btn_run_pipeline.setStyleSheet("""
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #00A86B, stop:0.5 #008F5B, stop:1 #007A4D);
                color: #FFFFFF;
                border: none;
                border-radius: 10px;
                font-size: 16px;
                font-weight: bold;
                padding: 12px 20px;
                letter-spacing: 1px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #00C77B, stop:0.5 #00A86B, stop:1 #008F5B);
                border: 2px solid #FFFFFF;
            }
            QPushButton:pressed {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #006B45, stop:0.5 #005A3A, stop:1 #004A30);
            }
            QPushButton:disabled {
                background-color: #555555;
                color: #888888;
            }
        """)
        self.btn_run_pipeline.setToolTip(
            "Complete pipeline:\n"
            "1. Generate snippets\n"
            "2. Sort by motion energy\n"
            "3. Human validation\n"
            "4. Sync changes\n"
            "5. Calculate metrics\n"
            "6. Auto-save & display results"
        )
        controls_layout.addWidget(self.btn_run_pipeline)

        controls_layout.addSpacing(20)

        # Advanced tools section (optional)
        advanced_label = QLabel("Advanced Options (Optional):")
        advanced_label.setFont(QFont('Arial', 9))
        advanced_label.setStyleSheet("color: gray;")
        controls_layout.addWidget(advanced_label)

        btn_review = QPushButton("🔍 Review Snippets")
        btn_review.clicked.connect(self.review_snippets)
        btn_review.setToolTip("Re-validate existing snippets and correct classifications")
        btn_review.setMinimumHeight(40)
        btn_review.setStyleSheet("""
            QPushButton {
                background-color: #4A4A4A;
                color: #FFFFFF;
                border: 1px solid #666666;
                border-radius: 6px;
                font-size: 12px;
                font-weight: bold;
                padding: 8px 12px;
            }
            QPushButton:hover {
                background-color: #5A5A5A;
                border: 1px solid #888888;
            }
            QPushButton:pressed {
                background-color: #3A3A3A;
            }
        """)
        controls_layout.addWidget(btn_review)

        controls_layout.addStretch()
        controls.setLayout(controls_layout)
        content_layout.addWidget(controls)

        # Right: Video preview
        preview = QGroupBox("Video Frame Preview")
        preview_layout = QVBoxLayout()

        self.fig_roi = Figure(figsize=(8, 6))
        self.canvas_roi = FigureCanvas(self.fig_roi)
        preview_layout.addWidget(self.canvas_roi)

        preview.setLayout(preview_layout)
        content_layout.addWidget(preview)

        layout.addLayout(content_layout)

        # Log area - Matrix style (green text on black background)
        log_group = QGroupBox("Processing Log")
        log_layout = QVBoxLayout()
        self.log_text = QTextEdit()
        self.log_text.setReadOnly(True)
        self.log_text.setMaximumHeight(150)
        # Font: Courier New, size 14, bold
        self.log_text.setFont(QFont('Courier New', 14, QFont.Bold))
        # Matrix style: green text (#00FF00) on black background
        self.log_text.setStyleSheet("""
            QTextEdit {
                background-color: rgb(0, 0, 0);
                color: rgb(0, 255, 0);
                border: 1px solid rgb(0, 255, 0);
                font-family: 'Courier New';
                font-size: 14pt;
                font-weight: bold;
            }
        """)
        log_layout.addWidget(self.log_text)
        log_group.setLayout(log_layout)
        layout.addWidget(log_group)

        tab.setLayout(layout)
        self.tabs.addTab(tab, "3. Snippets & ROIs")

    def create_results_tab(self):
        """Tab 4: Results visualization and export."""
        tab = QWidget()
        layout = QVBoxLayout()

        # Professional button styles
        info_btn_style = """
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #5A5A5A, stop:0.5 #4A4A4A, stop:1 #3A3A3A);
                color: #FFFFFF;
                border: 1px solid #666666;
                border-radius: 6px;
                font-size: 12px;
                font-weight: bold;
                padding: 8px 15px;
                min-width: 130px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #6A6A6A, stop:0.5 #5A5A5A, stop:1 #4A4A4A);
                border: 1px solid #888888;
            }
            QPushButton:pressed {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #3A3A3A, stop:0.5 #2A2A2A, stop:1 #1A1A1A);
            }
        """

        export_btn_style = """
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #2E7D32, stop:0.5 #1B5E20, stop:1 #145A14);
                color: #FFFFFF;
                border: none;
                border-radius: 6px;
                font-size: 12px;
                font-weight: bold;
                padding: 8px 15px;
                min-width: 120px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #43A047, stop:0.5 #2E7D32, stop:1 #1B5E20);
                border: 1px solid #81C784;
            }
            QPushButton:pressed {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #1B5E20, stop:0.5 #145A14, stop:1 #0D470D);
            }
        """

        action_btn_style = """
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #1976D2, stop:0.5 #1565C0, stop:1 #0D47A1);
                color: #FFFFFF;
                border: none;
                border-radius: 6px;
                font-size: 12px;
                font-weight: bold;
                padding: 8px 15px;
                min-width: 130px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #2196F3, stop:0.5 #1976D2, stop:1 #1565C0);
                border: 1px solid #64B5F6;
            }
            QPushButton:pressed {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #0D47A1, stop:0.5 #0A3A85, stop:1 #072D6A);
            }
        """

        checkbox_style = """
            QCheckBox {
                color: #FFFFFF;
                font-size: 11px;
                spacing: 5px;
            }
            QCheckBox::indicator {
                width: 16px;
                height: 16px;
                border-radius: 3px;
                border: 1px solid #888888;
                background-color: #3A3A3A;
            }
            QCheckBox::indicator:checked {
                background-color: #1976D2;
                border: 1px solid #1976D2;
            }
            QCheckBox::indicator:hover {
                border: 1px solid #AAAAAA;
            }
        """

        # Controls layout
        controls_layout = QHBoxLayout()
        controls_layout.setSpacing(10)

        # Information buttons group
        btn_metrics = QPushButton("📊 Show Metrics")
        btn_metrics.clicked.connect(self.show_metrics_table)
        btn_metrics.setStyleSheet(info_btn_style)
        btn_metrics.setToolTip("Display metrics summary table")
        controls_layout.addWidget(btn_metrics)

        btn_matrix = QPushButton("🕒 Matrix Data")
        btn_matrix.clicked.connect(self.show_matrix_data)
        btn_matrix.setStyleSheet(info_btn_style)
        btn_matrix.setToolTip("Show detailed start/end times for each feeding bout")
        controls_layout.addWidget(btn_matrix)

        controls_layout.addSpacing(20)

        # Export buttons group
        btn_excel = QPushButton("📊 Export Excel")
        btn_excel.clicked.connect(self.export_excel)
        btn_excel.setStyleSheet(export_btn_style)
        btn_excel.setToolTip("Export data to Excel spreadsheet")
        controls_layout.addWidget(btn_excel)

        btn_figure = QPushButton("📈 Export Figures")
        btn_figure.clicked.connect(self.export_figure)
        btn_figure.setStyleSheet(export_btn_style)
        btn_figure.setToolTip("Export as PNG, PDF, EPS, or TIFF")
        controls_layout.addWidget(btn_figure)

        btn_video = QPushButton("🎬 Export Video")
        btn_video.clicked.connect(self.export_feeding_bouts_video)
        btn_video.setStyleSheet(export_btn_style)
        btn_video.setToolTip("Generate summary video of all feeding bouts")
        controls_layout.addWidget(btn_video)

        controls_layout.addStretch()

        # Green-boxed checkbox style for ethogram toggle buttons
        green_checkbox_style = """
            QCheckBox {
                color: #FFFFFF;
                font-size: 11px;
                spacing: 5px;
                background-color: #2E7D32;
                border: 1px solid #4CAF50;
                border-radius: 4px;
                padding: 4px 8px;
            }
            QCheckBox:hover {
                background-color: #388E3C;
            }
            QCheckBox::indicator {
                width: 16px;
                height: 16px;
                border-radius: 3px;
                border: 1px solid #A5D6A7;
                background-color: #1B5E20;
            }
            QCheckBox::indicator:checked {
                background-color: #66BB6A;
                border: 1px solid #66BB6A;
            }
            QCheckBox::indicator:hover {
                border: 1px solid #C8E6C9;
            }
        """

        # Ethogram view mode toggle
        self.check_ethogram_collapsed = QCheckBox("Collapsed View")
        self.check_ethogram_collapsed.setChecked(False)  # Default: separated view
        self.check_ethogram_collapsed.setStyleSheet(green_checkbox_style)
        self.check_ethogram_collapsed.setToolTip("Show all behaviors in single timeline (collapsed) or separated by behavior")
        self.check_ethogram_collapsed.stateChanged.connect(self.on_ethogram_view_changed)
        controls_layout.addWidget(self.check_ethogram_collapsed)

        # Ethogram duration mode toggle
        self.check_use_session_duration = QCheckBox("Use Session Duration")
        self.check_use_session_duration.setChecked(True)  # Default: use session_duration
        self.check_use_session_duration.setStyleSheet(green_checkbox_style)
        self.check_use_session_duration.setToolTip(
            "Use Session Duration from Tab 2 (fixed duration)\n"
            "or actual data duration (ends at last event)"
        )
        self.check_use_session_duration.stateChanged.connect(self.on_ethogram_duration_changed)
        controls_layout.addWidget(self.check_use_session_duration)

        controls_layout.addSpacing(10)

        # Plot Ethogram button - main action
        btn_ethogram = QPushButton("📊 Plot Ethogram")
        btn_ethogram.clicked.connect(self.plot_ethogram)
        btn_ethogram.setStyleSheet(action_btn_style)
        btn_ethogram.setToolTip("Generate ethogram visualization")
        controls_layout.addWidget(btn_ethogram)

        layout.addLayout(controls_layout)

        # Visualization
        viz_group = QGroupBox("Results Visualization")
        viz_layout = QVBoxLayout()

        self.fig_results = Figure(figsize=(14, 10), facecolor='white')  # White for publication export
        self.canvas_results = FigureCanvas(self.fig_results)
        viz_layout.addWidget(self.canvas_results)

        toolbar = NavigationToolbar(self.canvas_results, self)
        viz_layout.addWidget(toolbar)

        viz_group.setLayout(viz_layout)
        layout.addWidget(viz_group)

        tab.setLayout(layout)
        self.tabs.addTab(tab, "4. Results")

    def create_trajectory_tab(self):
        """Tab 5: Trajectory analysis - Styled like MATLAB."""
        tab = QWidget()

        # Dark gray background like MATLAB
        tab.setStyleSheet("background-color: #3C3C3C;")

        layout = QVBoxLayout()
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(15)

        # ===== SECTION 1: Setup & Execution =====
        setup_group = QGroupBox("1. Setup & Execution")
        setup_group.setStyleSheet("""
            QGroupBox {
                font-weight: bold;
                font-size: 11px;
                border: 1px solid #666666;
                border-radius: 5px;
                margin-top: 10px;
                padding: 15px;
                background-color: #505050;
                color: #FFFFFF;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px 0 5px;
            }
        """)

        setup_layout = QVBoxLayout()
        setup_layout.setSpacing(15)

        # Algorithm selection
        algo_container = QWidget()
        algo_container.setStyleSheet("background-color: transparent;")
        algo_layout = QHBoxLayout()
        algo_layout.setContentsMargins(0, 0, 0, 0)

        algo_label = QLabel("Select Algorithm:")
        algo_label.setStyleSheet("color: #FFFFFF; font-weight: normal; font-size: 12px;")
        algo_layout.addWidget(algo_label)

        self.combo_tracking = QComboBox()
        self.combo_tracking.addItems([
            "Kalman Filter (Standard)",
            "Adaptive Method",
            "Adaptive GMM"
        ])
        self.combo_tracking.setStyleSheet("""
            QComboBox {
                background-color: #FFFFFF;
                color: #000000;
                border: 1px solid #CCCCCC;
                border-radius: 3px;
                padding: 5px;
                min-width: 250px;
            }
            QComboBox::drop-down {
                border: none;
            }
            QComboBox::down-arrow {
                image: none;
                border-left: 5px solid transparent;
                border-right: 5px solid transparent;
                border-top: 5px solid #000000;
                margin-right: 5px;
            }
        """)
        algo_layout.addWidget(self.combo_tracking)
        algo_layout.addStretch()

        algo_container.setLayout(algo_layout)
        setup_layout.addWidget(algo_container)

        # Big blue RUN button
        btn_run_traj = QPushButton("RUN TRAJECTORY ANALYSIS")
        btn_run_traj.clicked.connect(self.run_trajectory)
        btn_run_traj.setMinimumHeight(50)
        btn_run_traj.setStyleSheet("""
            QPushButton {
                background-color: #0080CC;
                color: #FFFFFF;
                border: none;
                border-radius: 5px;
                font-size: 13px;
                font-weight: bold;
                padding: 10px;
            }
            QPushButton:hover {
                background-color: #0064B4;
            }
            QPushButton:pressed {
                background-color: #005096;
            }
        """)
        setup_layout.addWidget(btn_run_traj)

        # Yellow note (like MATLAB)
        note_label = QLabel("Note: This process opens a calibration window. Please follow instructions there.")
        note_label.setWordWrap(True)
        note_label.setStyleSheet("""
            color: #FFFF00;
            font-style: italic;
            font-size: 11px;
            padding: 5px;
        """)
        setup_layout.addWidget(note_label)

        setup_group.setLayout(setup_layout)
        layout.addWidget(setup_group)

        # ===== SECTION 2: Visualization & Exploration =====
        viz_group = QGroupBox("2. Visualization & Exploration")
        viz_group.setStyleSheet("""
            QGroupBox {
                font-weight: bold;
                font-size: 11px;
                border: 1px solid #666666;
                border-radius: 5px;
                margin-top: 10px;
                padding: 15px;
                background-color: #505050;
                color: #FFFFFF;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px 0 5px;
            }
        """)

        viz_layout = QHBoxLayout()  # Horizontal layout for buttons
        viz_layout.setSpacing(20)

        # Button style for visualization buttons
        viz_button_style_gray = """
            QPushButton {
                background-color: #999999;
                color: #000000;
                border: 1px solid #666666;
                border-radius: 5px;
                font-size: 12px;
                font-weight: normal;
                padding: 15px 20px;
                min-width: 200px;
            }
            QPushButton:hover {
                background-color: #AAAAAA;
            }
        """

        viz_button_style_orange = """
            QPushButton {
                background-color: #CC8855;
                color: #FFFFFF;
                border: 1px solid #996644;
                border-radius: 5px;
                font-size: 12px;
                font-weight: normal;
                padding: 15px 20px;
                min-width: 200px;
            }
            QPushButton:hover {
                background-color: #DD9966;
            }
        """

        # Button 1: Show Static Plot (Report) - corresponds to Plot Trajectory Map
        btn_plot_trajectory = QPushButton("Show Static Plot (Report)")
        btn_plot_trajectory.clicked.connect(self.plot_trajectory_popup)
        btn_plot_trajectory.setMinimumHeight(60)
        btn_plot_trajectory.setStyleSheet(viz_button_style_gray)
        btn_plot_trajectory.setToolTip("Show mouse trajectory with ROIs in popup window")
        viz_layout.addWidget(btn_plot_trajectory)

        # Button 2: Launch Interactive Explorer - corresponds to Explore Trajectory
        btn_explore_traj = QPushButton("Launch Interactive Explorer")
        btn_explore_traj.clicked.connect(self.explore_mouse_trajectory)
        btn_explore_traj.setMinimumHeight(60)
        btn_explore_traj.setStyleSheet(viz_button_style_orange)
        btn_explore_traj.setToolTip("Interactive trajectory exploration with all metrics")
        viz_layout.addWidget(btn_explore_traj)

        # Button 3: Plot Interaction Results (additional visualization)
        btn_plot_interaction = QPushButton("Plot Interaction Results")
        btn_plot_interaction.clicked.connect(self.plot_interaction_results)
        btn_plot_interaction.setMinimumHeight(60)
        btn_plot_interaction.setStyleSheet(viz_button_style_gray)
        btn_plot_interaction.setToolTip("Show detailed interaction analysis with ROIs")
        viz_layout.addWidget(btn_plot_interaction)

        viz_group.setLayout(viz_layout)
        layout.addWidget(viz_group)

        # Hidden calibration section (can be accessed via menu or shortcut)
        # Not shown by default to match MATLAB simplicity

        layout.addStretch()

        tab.setLayout(layout)
        self.tabs.addTab(tab, "5. Trajectory Analysis")

    def create_group_analysis_tab(self):
        """Tab 6: Group Analysis - Multi-subject comparison across treatment groups."""
        tab = QWidget()
        tab.setStyleSheet("background-color: #000000;")

        layout = QVBoxLayout()
        layout.setSpacing(5)
        layout.setContentsMargins(5, 5, 5, 5)

        # ---- Input Section ----
        input_group = QGroupBox("Input")
        input_group.setStyleSheet("""
            QGroupBox {
                color: #FFFFFF;
                border: 1px solid #555555;
                border-radius: 4px;
                margin-top: 6px;
                padding-top: 10px;
                font-weight: bold;
                font-size: 12px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 3px;
            }
        """)
        input_layout = QGridLayout()

        # Button style for input actions (blue gradient)
        input_btn_style = """
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #1976D2, stop:1 #0D47A1);
                color: white; border: none; border-radius: 4px;
                padding: 8px 15px; font-weight: bold; font-size: 11px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #2196F3, stop:1 #1565C0);
            }
            QPushButton:pressed {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #0D47A1, stop:1 #0A3D91);
            }
        """

        # Experiment folder selection
        btn_select_folder = QPushButton("Select Experiment Folder")
        btn_select_folder.setStyleSheet(input_btn_style)
        btn_select_folder.setToolTip("Select the main experiment folder containing group subfolders")
        btn_select_folder.clicked.connect(self._ga_select_experiment_folder)
        input_layout.addWidget(btn_select_folder, 0, 0)

        self.ga_folder_label = QLabel("No folder selected")
        self.ga_folder_label.setStyleSheet("color: #AAAAAA; font-size: 10px; padding-left: 5px;")
        input_layout.addWidget(self.ga_folder_label, 0, 1)

        # Intake file selection
        btn_select_intake = QPushButton("Select Intake File")
        btn_select_intake.setStyleSheet(input_btn_style)
        btn_select_intake.setToolTip("Select ground truth intake Excel/CSV file (optional)")
        btn_select_intake.clicked.connect(self._ga_select_intake_file)
        input_layout.addWidget(btn_select_intake, 1, 0)

        self.ga_intake_label = QLabel("No intake file (optional)")
        self.ga_intake_label.setStyleSheet("color: #AAAAAA; font-size: 10px; padding-left: 5px;")
        input_layout.addWidget(self.ga_intake_label, 1, 1)

        # Generate template button (green)
        gen_btn_style = """
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #2E7D32, stop:1 #145A14);
                color: white; border: none; border-radius: 4px;
                padding: 8px 15px; font-weight: bold; font-size: 11px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #388E3C, stop:1 #1B5E20);
            }
            QPushButton:pressed {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #145A14, stop:1 #0E3E0E);
            }
        """
        btn_gen_template = QPushButton("Generate Intake Template")
        btn_gen_template.setStyleSheet(gen_btn_style)
        btn_gen_template.setToolTip("Create a pre-filled Excel template for manual intake entry")
        btn_gen_template.clicked.connect(self._ga_generate_template)
        input_layout.addWidget(btn_gen_template, 2, 0)

        input_group.setLayout(input_layout)
        layout.addWidget(input_group)

        # ---- Configuration Section ----
        config_group = QGroupBox("Configuration")
        config_group.setStyleSheet("""
            QGroupBox {
                color: #FFFFFF;
                border: 1px solid #555555;
                border-radius: 4px;
                margin-top: 6px;
                padding-top: 10px;
                font-weight: bold;
                font-size: 12px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 3px;
            }
        """)
        config_layout = QGridLayout()

        # Spinbox style
        spin_style = """
            QSpinBox, QDoubleSpinBox {
                background-color: #1A1A2E;
                color: #FFFFFF;
                border: 1px solid #555555;
                border-radius: 3px;
                padding: 3px;
                font-size: 11px;
            }
            QLabel {
                color: #CCCCCC;
                font-size: 11px;
            }
        """

        # Row 0: Bin Size + IBI Window
        lbl = QLabel("Bin Size (s):")
        lbl.setStyleSheet("color: #CCCCCC; font-size: 11px;")
        config_layout.addWidget(lbl, 0, 0)
        self.ga_spin_bin = QSpinBox()
        self.ga_spin_bin.setRange(1, 600)
        self.ga_spin_bin.setValue(60)
        self.ga_spin_bin.setStyleSheet(spin_style)
        config_layout.addWidget(self.ga_spin_bin, 0, 1)

        lbl = QLabel("IBI Window (s):")
        lbl.setStyleSheet("color: #CCCCCC; font-size: 11px;")
        config_layout.addWidget(lbl, 0, 2)
        self.ga_spin_ibi = QSpinBox()
        self.ga_spin_ibi.setRange(10, 3600)
        self.ga_spin_ibi.setValue(600)
        self.ga_spin_ibi.setStyleSheet(spin_style)
        config_layout.addWidget(self.ga_spin_ibi, 0, 3)

        # Row 1: Duration + Meal Gap
        lbl = QLabel("Duration (s):")
        lbl.setStyleSheet("color: #CCCCCC; font-size: 11px;")
        config_layout.addWidget(lbl, 1, 0)
        self.ga_spin_dur = QSpinBox()
        self.ga_spin_dur.setRange(60, 86400)
        self.ga_spin_dur.setValue(7200)
        self.ga_spin_dur.setStyleSheet(spin_style)
        config_layout.addWidget(self.ga_spin_dur, 1, 1)

        lbl = QLabel("Meal Gap (s):")
        lbl.setStyleSheet("color: #CCCCCC; font-size: 11px;")
        config_layout.addWidget(lbl, 1, 2)
        self.ga_spin_meal = QSpinBox()
        self.ga_spin_meal.setRange(1, 3600)
        self.ga_spin_meal.setValue(300)
        self.ga_spin_meal.setStyleSheet(spin_style)
        config_layout.addWidget(self.ga_spin_meal, 1, 3)

        # Row 2: Alpha Level
        lbl = QLabel("Alpha Level:")
        lbl.setStyleSheet("color: #CCCCCC; font-size: 11px;")
        config_layout.addWidget(lbl, 2, 0)
        self.ga_spin_alpha = QDoubleSpinBox()
        self.ga_spin_alpha.setRange(0.001, 0.5)
        self.ga_spin_alpha.setValue(0.05)
        self.ga_spin_alpha.setSingleStep(0.01)
        self.ga_spin_alpha.setDecimals(3)
        self.ga_spin_alpha.setStyleSheet(spin_style)
        config_layout.addWidget(self.ga_spin_alpha, 2, 1)

        config_group.setLayout(config_layout)
        layout.addWidget(config_group)

        # ---- RUN Button (big blue button) ----
        run_btn_style = """
            QPushButton {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #1565C0, stop:1 #0D47A1);
                color: white; border: none; border-radius: 6px;
                padding: 12px 30px; font-weight: bold; font-size: 14px;
                min-height: 30px;
            }
            QPushButton:hover {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #1E88E5, stop:1 #1565C0);
            }
            QPushButton:pressed {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #0D47A1, stop:1 #0A3D91);
            }
            QPushButton:disabled {
                background: #333333;
                color: #666666;
            }
        """
        self.btn_run_group = QPushButton("RUN GROUP ANALYSIS")
        self.btn_run_group.setStyleSheet(run_btn_style)
        self.btn_run_group.setToolTip("Run the complete group analysis pipeline")
        self.btn_run_group.clicked.connect(self._ga_run_analysis)
        layout.addWidget(self.btn_run_group)

        # ---- Log Section ----
        log_group = QGroupBox("Analysis Log")
        log_group.setStyleSheet("""
            QGroupBox {
                color: #FFFFFF;
                border: 1px solid #555555;
                border-radius: 4px;
                margin-top: 6px;
                padding-top: 10px;
                font-weight: bold;
                font-size: 12px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 3px;
            }
        """)
        log_layout = QVBoxLayout()

        self.ga_log_text = QTextEdit()
        self.ga_log_text.setReadOnly(True)
        self.ga_log_text.setStyleSheet("""
            QTextEdit {
                background-color: #0D0D1A;
                color: #00FF00;
                border: 1px solid #333333;
                border-radius: 4px;
                font-family: Courier;
                font-size: 10px;
                padding: 5px;
            }
        """)
        self.ga_log_text.setMinimumHeight(150)
        log_layout.addWidget(self.ga_log_text)

        log_group.setLayout(log_layout)
        layout.addWidget(log_group)

        # Initialize state variables
        self.ga_experiment_folder = ""
        self.ga_intake_file = ""

        tab.setLayout(layout)
        self.tabs.addTab(tab, "6. Group Analysis")

    # ---- Group Analysis Tab Handlers ----

    def _ga_select_experiment_folder(self):
        """Open dialog to select experiment folder for group analysis."""
        folder = QFileDialog.getExistingDirectory(
            self, "Select Experiment Folder", "",
            QFileDialog.ShowDirsOnly | QFileDialog.DontResolveSymlinks)
        if folder:
            self.ga_experiment_folder = folder
            self.ga_folder_label.setText(folder)
            self.ga_folder_label.setStyleSheet("color: #00FF00; font-size: 10px; padding-left: 5px;")
            self._ga_log(f"Experiment folder selected: {folder}")

            # Auto-scan for subfolders
            import os
            items = sorted(os.listdir(folder))
            sub_dirs = [d for d in items
                        if os.path.isdir(os.path.join(folder, d))
                        and d not in ('.', '..', 'Results', '__pycache__')]
            if sub_dirs:
                self._ga_log(f"Found {len(sub_dirs)} treatment groups: {', '.join(sub_dirs)}")
            else:
                self._ga_log("WARNING: No treatment group subfolders found!")

    def _ga_select_intake_file(self):
        """Open dialog to select intake ground truth file."""
        start_dir = self.ga_experiment_folder if self.ga_experiment_folder else ""
        filepath, _ = QFileDialog.getOpenFileName(
            self, "Select Intake File", start_dir,
            "Intake Files (*.xlsx *.xls *.csv);;All Files (*)")
        if filepath:
            self.ga_intake_file = filepath
            self.ga_intake_label.setText(os.path.basename(filepath))
            self.ga_intake_label.setStyleSheet("color: #00FF00; font-size: 10px; padding-left: 5px;")
            self._ga_log(f"Intake file selected: {filepath}")

    def _ga_generate_template(self):
        """Generate intake template Excel file from experiment folder."""
        if not self.ga_experiment_folder:
            QMessageBox.warning(self, "No Folder",
                                "Please select an experiment folder first.")
            return

        try:
            from generate_intake_template import generate_intake_template
            output_path = generate_intake_template(self.ga_experiment_folder)
            self._ga_log(f"Template generated: {output_path}")
            QMessageBox.information(self, "Template Generated",
                                    f"Intake template saved to:\n{output_path}\n\n"
                                    "Fill in the Intake_g column and save.")
        except Exception as e:
            self._ga_log(f"ERROR generating template: {e}")
            QMessageBox.critical(self, "Error", f"Failed to generate template:\n{e}")

    def _ga_run_analysis(self):
        """Run the complete group analysis pipeline."""
        if not self.ga_experiment_folder:
            QMessageBox.warning(self, "No Folder",
                                "Please select an experiment folder first.")
            return

        self.btn_run_group.setEnabled(False)
        self._ga_log("=" * 50)
        self._ga_log("Starting Group Analysis Pipeline...")
        self._ga_log("=" * 50)
        QApplication.processEvents()

        try:
            from group_analysis import GroupAnalyzer, GroupAnalysisConfig

            config = GroupAnalysisConfig(
                bin_size=self.ga_spin_bin.value(),
                ibi_window=self.ga_spin_ibi.value(),
                exp_duration=self.ga_spin_dur.value(),
                meal_gap=self.ga_spin_meal.value(),
                alpha_level=self.ga_spin_alpha.value(),
            )

            intake_path = self.ga_intake_file if self.ga_intake_file else None

            # Create progress dialog
            progress = QProgressDialog("Running Group Analysis...", "Cancel", 0, 100, self)
            progress.setWindowModality(Qt.WindowModal)
            progress.setMinimumDuration(0)
            progress.show()

            def on_progress(current, total, message):
                percent = int((current / total) * 100) if total > 0 else 0
                progress.setValue(percent)
                progress.setLabelText(message)
                self._ga_log(f"[{current}/{total}] {message}")
                QApplication.processEvents()

            analyzer = GroupAnalyzer(config, self.ga_experiment_folder, intake_path)
            results = analyzer.run_full_pipeline(progress_callback=on_progress)

            progress.close()

            # Show each figure in its own popup window (non-modal QDialog)
            self._ga_figure_windows = []  # Keep references to prevent garbage collection
            for fig in results.figures:
                self._ga_show_figure(fig)

            self._ga_log("")
            self._ga_log("=" * 50)
            self._ga_log(f"ANALYSIS COMPLETE")
            self._ga_log(f"Results saved to: {results.output_path}")
            self._ga_log(f"Summary Excel: {results.summary_excel}")
            self._ga_log(f"Deep Analysis: {results.deep_excel}")
            self._ga_log(f"Log file: {results.log_file}")
            self._ga_log(f"Figures: {len(results.figures)} generated and saved as PNG")
            self._ga_log("=" * 50)

            QMessageBox.information(self, "Analysis Complete",
                                    f"Group analysis finished successfully!\n\n"
                                    f"Results saved to:\n{results.output_path}\n\n"
                                    f"- {len(results.figures)} figures (PNG)\n"
                                    f"- 2 Excel reports\n"
                                    f"- Analysis log")

        except Exception as e:
            import traceback
            self._ga_log(f"ERROR: {e}")
            self._ga_log(traceback.format_exc())
            QMessageBox.critical(self, "Analysis Error",
                                 f"Group analysis failed:\n{e}")
        finally:
            self.btn_run_group.setEnabled(True)

    def _ga_log(self, message):
        """Add message to the group analysis log widget."""
        self.ga_log_text.append(message)
        # Auto-scroll to bottom
        scrollbar = self.ga_log_text.verticalScrollBar()
        scrollbar.setValue(scrollbar.maximum())
        QApplication.processEvents()

    def _ga_show_figure(self, fig):
        """Display a matplotlib figure in a resizable popup QDialog window."""
        from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
        from matplotlib.backends.backend_qtagg import NavigationToolbar2QT

        dialog = QDialog(self)
        dialog.setWindowTitle(fig.get_label() or fig.texts[0].get_text() if fig.texts else "Figure")
        dialog.setMinimumSize(900, 600)
        dialog.setAttribute(Qt.WA_DeleteOnClose, False)  # Prevent auto-delete

        dlg_layout = QVBoxLayout()
        dlg_layout.setContentsMargins(2, 2, 2, 2)

        # Embed the matplotlib canvas inside the QDialog
        canvas = FigureCanvasQTAgg(fig)
        canvas.setMinimumSize(800, 500)

        # Add the matplotlib navigation toolbar (zoom, pan, save)
        toolbar = NavigationToolbar2QT(canvas, dialog)
        dlg_layout.addWidget(toolbar)
        dlg_layout.addWidget(canvas)

        dialog.setLayout(dlg_layout)
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()

        # Keep a reference so the window stays open
        if not hasattr(self, '_ga_figure_windows'):
            self._ga_figure_windows = []
        self._ga_figure_windows.append(dialog)

    def create_license_tab(self):
        """Tab 7: License and citation - Styled like MATLAB with white frame."""
        tab = QWidget()

        # Black background
        tab.setStyleSheet("background-color: #000000;")

        # Outer layout for margins
        outer_layout = QVBoxLayout()
        outer_layout.setContentsMargins(30, 30, 30, 30)

        # White frame container that holds ALL content
        frame_container = QWidget()
        frame_container.setStyleSheet("""
            background-color: #000000;
            border: 2px solid #FFFFFF;
            border-radius: 8px;
        """)

        # Inner layout with content
        inner_layout = QVBoxLayout()
        inner_layout.setContentsMargins(40, 30, 40, 30)
        inner_layout.setSpacing(20)

        # Header section
        # "THE CRUNCHOMETER" in ORANGE (uppercase)
        title = QLabel("THE CRUNCHOMETER")
        title.setFont(QFont('Arial', 26, QFont.Bold))
        title.setStyleSheet("color: #FF8C00; border: none;")  # ORANGE
        title.setAlignment(Qt.AlignCenter)
        inner_layout.addWidget(title)

        # Logo between title and subtitle
        logo_label = QLabel()
        logo_label.setAlignment(Qt.AlignCenter)
        logo_label.setStyleSheet("border: none;")
        logo_path = resource_path('logo_crunchometer.png')
        if os.path.exists(logo_path):
            from qtpy.QtGui import QPixmap
            pixmap = QPixmap(logo_path)
            pixmap = pixmap.scaledToWidth(250, Qt.SmoothTransformation)  # Slightly smaller for Tab 6
            logo_label.setPixmap(pixmap)
        else:
            # Fallback to emoji if logo file not found
            logo_label.setText("🐭")
            logo_label.setFont(QFont('Arial', 60))
        inner_layout.addWidget(logo_label)

        # Subtitle in orange (increased font size from 14 to 17)
        subtitle = QLabel("Acoustic Analysis of Feeding Microstructure in Rodents")
        subtitle.setFont(QFont('Arial', 17))
        subtitle.setStyleSheet("color: #FF8C00; border: none;")
        subtitle.setAlignment(Qt.AlignCenter)
        inner_layout.addWidget(subtitle)

        inner_layout.addSpacing(20)

        # Citation and license text (fixed position, all visible, no scroll)
        citation_label = QLabel()
        citation_label.setText("""
<div style='color: #CCCCCC; line-height: 1.6;'>
<p><b>CITATION:</b><br>
If you use this software, please cite:</p>

<p>Gil-Lievana Elvi, Arroyo Benjamin, Pérez-Ortega Jesús, Lopez Axl,<br>
Rodriguez Blanco Luis Alfredo, Diaz Xarenny, Hernandez Gustavo, Coss Alam,<br>
Alway Emily, Reicher Naama, Lemus Enrique Hernández, Kaelberer Maya,<br>
Bohórquez Diego V, Gutierrez Ranier (2025) The Crunchometer: A Low-Cost,<br>
Open-Source Acoustic Analysis of Feeding Microstructure. eLife 14:RP108663<br>
<a href="https://doi.org/10.7554/eLife.108663.1" style="color: #0098DA;">https://doi.org/10.7554/eLife.108663.1</a></p>

<p><b>AUTHOR INFORMATION</b><br>
Optimization: Gemini & Dr. Ranier Gutierrez ranier@cinvestav.mx<br>
Laboratory Neurobiology of Appetite, CINVESTAV<br>
License: MIT<br>
Original code: Benjamin Arroyo, Axl Lopez, Jesús Pérez-Ortega & Ranier Gutierrez</p>

<p><b>VERSION:</b> 2.0 (Python - PyQt5)<br>
<b>Python Port by:</b> Dr. Ranier Gutierrez (ranier@cinvestav.mx) & Claude (Anthropic)<br>
<b>Original MATLAB version by:</b> Laboratory Neurobiology of Appetite, CINVESTAV</p>

<p><b>CONTACT:</b> Dr. Ranier Gutierrez - ranier@cinvestav.mx</p>
</div>
        """)
        citation_label.setWordWrap(True)
        citation_label.setTextFormat(Qt.RichText)
        citation_label.setStyleSheet("""
            QLabel {
                color: #CCCCCC;
                border: none;
                padding: 0px;
                font-size: 11px;
                font-family: Arial;
            }
        """)
        citation_label.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        citation_label.setOpenExternalLinks(True)  # Allow clicking links
        inner_layout.addWidget(citation_label)

        frame_container.setLayout(inner_layout)
        outer_layout.addWidget(frame_container)

        tab.setLayout(outer_layout)
        self.tabs.addTab(tab, "7. License & Citation")

    # ===== CALLBACK METHODS =====

    def log(self, message):
        """Add timestamped message to log with auto-scroll."""
        timestamp = datetime.now().strftime('%H:%M:%S')
        log_msg = f"[{timestamp}] {message}"
        if hasattr(self, 'log_text'):
            self.log_text.append(log_msg)
            # Auto-scroll to bottom to show movement (Matrix effect)
            scrollbar = self.log_text.verticalScrollBar()
            scrollbar.setValue(scrollbar.maximum())
        print(log_msg)

    def method_changed(self):
        """Update UI when detection method changes."""
        method = self.combo_method.currentText()
        enabled = method == "Threshold Method"
        self.check_dynamic.setEnabled(enabled)
        self.spin_threshold.setEnabled(enabled)
        if not enabled:
            self.label_threshold.setText("Model Driven")
        else:
            self.dynamic_changed()

    def dynamic_changed(self):
        """Update UI when dynamic threshold changes."""
        if self.check_dynamic.isChecked():
            self.label_threshold.setText("Std Dev (Dynamic):")
            self.spin_threshold.setRange(0.1, 10.0)  # Set range first
            self.spin_threshold.setValue(1.5)  # Then set value
            self.spin_threshold.setSingleStep(0.1)
        else:
            self.label_threshold.setText("Fixed Threshold (dB):")
            self.spin_threshold.setRange(-140.0, 0.0)  # Set range first
            self.spin_threshold.setValue(-86.0)  # Then set value
            self.spin_threshold.setSingleStep(1.0)

        # CRITICAL: Only auto-detect if using Threshold Method
        # SVM and ResNet don't use dynamic threshold, so don't recalculate
        if hasattr(self, 'spectrogram') and self.spectrogram is not None:
            method = self.combo_method.currentText()

            if method == "Threshold Method":
                self.detection_timer.stop()
                self.detection_timer.start(800)
            # else: SVM/ResNet methods don't use dynamic threshold

    def threshold_changed(self):
        """Update threshold line when spin value changes."""
        # Update threshold line position immediately for visual feedback
        if self.threshold_line is not None:
            if (self.check_dynamic.isChecked()
                    and hasattr(self, 'band_power_data')
                    and self.band_power_data is not None):
                # Dynamic mode: spin value is std_dev, NOT dB.
                # Detector formula: threshold = mean + std_dev * std
                # (threshold is ABOVE mean — detecting loud events)
                import numpy as np
                mean_p = np.mean(self.band_power_data)
                std_p = np.std(self.band_power_data)
                actual_db = mean_p + self.spin_threshold.value() * std_p
                self.threshold_line.set_ydata([actual_db, actual_db])
                self.threshold_line.set_label(
                    f'Threshold ({actual_db:.1f} dB, {self.spin_threshold.value():.2f} std)')
            else:
                # Fixed mode: spin value IS the dB threshold
                self.threshold_line.set_ydata(
                    [self.spin_threshold.value(), self.spin_threshold.value()])
                self.threshold_line.set_label(
                    f'Threshold ({self.spin_threshold.value():.1f} dB)')
            if hasattr(self, 'ax1') and self.ax1 is not None:
                self.ax1.legend(facecolor='#2A2A2A', edgecolor='#444444',
                                labelcolor='white')
            self.canvas_detection.draw_idle()

        # CRITICAL: Only auto-detect if using Threshold Method
        # SVM and ResNet don't use threshold, so don't recalculate
        if hasattr(self, 'spectrogram') and self.spectrogram is not None:
            method = self.combo_method.currentText()

            if method == "Threshold Method":
                # Use debounce timer to avoid multiple rapid detections
                # Wait 800ms after last change before running detection
                self.detection_timer.stop()  # Cancel previous timer
                self.detection_timer.start(800)  # Start new 800ms countdown
            # else: SVM/ResNet methods don't use threshold - no recalculation

    def auto_detect(self):
        """Auto-run detection when threshold changes (called by timer)."""
        if not self.audio_file:
            return

        self.log(f"🔄 Auto-detecting with threshold {self.spin_threshold.value():.1f} dB...")

        try:
            # Run detection with new threshold (silent mode, no dialog)
            self.run_detection(show_dialog=False)
        except Exception as e:
            self.log(f"❌ Auto-detection failed: {str(e)}")

    def extract_audio(self):
        """
        Launch the Audio Extractor dialog for batch audio extraction.

        Opens a dedicated dialog window (port of TheCrunchometerAudioExtractor.m)
        that provides batch extraction of audio from video files with parallel
        processing support.
        """
        try:
            from audio_extractor_dialog import AudioExtractorDialog

            self.log("🎵 Opening Audio Extractor...")

            # Launch the dialog
            dialog = AudioExtractorDialog(self)
            result = dialog.exec_()

            if result == QDialog.Accepted:
                self.log("✓ Audio Extractor completed")
            else:
                self.log("Audio Extractor closed")

        except ImportError as e:
            QMessageBox.critical(
                self, "Module Error",
                f"Could not load Audio Extractor module:\n\n{str(e)}\n\n"
                "Make sure audio_extractor_dialog.py exists in the project folder."
            )
            self.log(f"❌ Error: {str(e)}")
        except Exception as e:
            QMessageBox.critical(
                self, "Error",
                f"Unexpected error launching Audio Extractor:\n\n{str(e)}"
            )
            self.log(f"❌ Error: {str(e)}")

    def check_previous_session(self, video_path: str) -> dict:
        """
        Check if previous analysis results exist for this video/audio file.

        Returns dict with:
            'has_session': bool - True if any previous data found
            'mat_file': Path or None - Path to .mat file if exists
            'has_roi': bool - True if ROI preferences exist
            'num_events': int or None - Number of events in Matrix_Data
        """
        from pathlib import Path
        import scipy.io as sio
        import logging

        logger = logging.getLogger(__name__)
        file_path_obj = Path(video_path)
        file_stem = file_path_obj.stem

        # Determine where .mat file should be (same logic as _save_mat_file)
        parent_folder = file_path_obj.parent
        parent_folder_name = parent_folder.name.lower()

        # If file is in a folder containing "video" or "audio", look in parent directory
        if 'video' in parent_folder_name or 'audio' in parent_folder_name:
            mat_dir = parent_folder.parent
        else:
            mat_dir = parent_folder

        # Look for .mat file with detection results
        mat_file = mat_dir / f"{file_stem}_short.mat"
        has_mat = mat_file.exists()

        # Look for ROI preferences
        roi_prefs_file = Path(__file__).parent / "roi_preferences.json"
        has_roi = roi_prefs_file.exists()

        num_events = None
        if has_mat:
            try:
                mat_data = sio.loadmat(str(mat_file))
                if 'Matrix_Data' in mat_data:
                    num_events = len(mat_data['Matrix_Data'])
            except Exception as e:
                logger.warning(f"Could not read .mat file: {e}")
                has_mat = False

        return {
            'has_session': has_mat or has_roi,
            'mat_file': mat_file if has_mat else None,
            'has_roi': has_roi,
            'num_events': num_events
        }

    def load_previous_session(self, session_info: dict) -> bool:
        """
        Load previous session data from .mat file and ROI preferences.
        Reconstructs results and automatically plots in Tabs 2, 4, and 5.

        Args:
            session_info: Dict from check_previous_session()

        Returns:
            bool: True if successfully loaded
        """
        import scipy.io as sio
        from crunchometer.core.detection import DetectionResult
        from crunchometer.core.results import CrunchometerResults
        from crunchometer.core.tracker import TrackingResult

        try:
            loaded_detection = False
            loaded_tracking = False

            # Load data from .mat file
            if session_info['mat_file']:
                mat_data = sio.loadmat(str(session_info['mat_file']))

                # 1. Load Matrix_Data and reconstruct DetectionResult
                if 'Matrix_Data' in mat_data:
                    self.matrix_data = mat_data['Matrix_Data']
                    self.log(f"✓ Loaded detection data: {len(self.matrix_data)} events")

                    # Extract parameters if available
                    threshold = -88.0
                    method = "threshold"
                    if 'Parameters' in mat_data:
                        params = mat_data['Parameters']
                        if isinstance(params, np.ndarray) and params.size > 0:
                            # Extract from structured array
                            param_dict = {name: params[name][0, 0].flatten()[0]
                                        for name in params.dtype.names}
                            threshold = float(param_dict.get('Threshold', -88.0))
                            method = str(param_dict.get('Method', 'threshold'))

                    # Reconstruct DetectionResult from Matrix_Data
                    detection_result = DetectionResult.from_matrix(
                        self.matrix_data,
                        threshold=threshold,
                        method=method
                    )

                    # Create CrunchometerResults object
                    self.results = CrunchometerResults(
                        detection=detection_result,
                        audio_path=self.audio_file if self.audio_file else "",
                        video_path=self.video_file if self.video_file else "",
                        parameters={'threshold': threshold, 'method': method}
                    )

                    loaded_detection = True
                    self.log(f"✓ Reconstructed detection: {detection_result.n_bouts} bouts")

                # 2. Load resultsFoodZone and reconstruct TrackingResult
                if 'resultsFoodZone' in mat_data:
                    results_fz = mat_data['resultsFoodZone']

                    # Extract fields from structured array
                    if isinstance(results_fz, np.ndarray) and results_fz.size > 0:
                        # resultsFoodZone is a struct, extract fields
                        fz_dict = {}
                        for name in results_fz.dtype.names:
                            fz_dict[name] = results_fz[name][0, 0]

                        # Extract and convert parameters to dict if needed
                        params_raw = fz_dict.get('parameters', {})
                        if isinstance(params_raw, np.ndarray):
                            # Convert structured numpy array to dict
                            if params_raw.dtype.names:
                                params = {name: params_raw[name][0, 0].flatten()[0]
                                        if params_raw[name][0, 0].size > 0 else None
                                        for name in params_raw.dtype.names}
                            else:
                                params = {}
                        elif isinstance(params_raw, dict):
                            params = params_raw
                        else:
                            params = {}

                        # Reconstruct TrackingResult
                        self.trajectory_results = TrackingResult(
                            centroids=fz_dict.get('centroids', np.array([])),
                            timestamps=fz_dict.get('timestamps', np.array([])).flatten(),
                            velocities=fz_dict.get('velocities', np.array([])).flatten(),
                            eccentricity=fz_dict.get('eccentricity', np.array([])).flatten(),
                            roi_occupancy=fz_dict.get('roi_occupancy', np.array([])),
                            roi_pixels=fz_dict.get('roi_pixels', np.array([])).flatten(),
                            roi_interaction=fz_dict.get('roi_interaction', np.array([])),
                            angles=fz_dict.get('angles', np.array([])),
                            feeding_events=fz_dict.get('feeding_events', np.array([])),
                            roi_motion_energy=fz_dict.get('roi_motion_energy', np.array([])),
                            parameters=params
                        )

                        loaded_tracking = True
                        self.log(f"✓ Loaded trajectory data: {len(self.trajectory_results.timestamps)} frames")

                # 3. Load metrics tables (bite_tblth, intaketh, Crunchometer_feeding_table)
                if 'bite_tblth' in mat_data:
                    self.bite_table = mat_data['bite_tblth']
                    self.log(f"✓ Loaded bite_tblth: {len(self.bite_table)} rows")
                else:
                    self.log("  ⚠️ bite_tblth not found in .mat file")

                if 'intaketh' in mat_data:
                    self.intake_data = mat_data['intaketh']
                    self.log(f"✓ Loaded intaketh: {len(self.intake_data)} rows")
                else:
                    self.log("  ⚠️ intaketh not found in .mat file")

                if 'Crunchometer_feeding_table' in mat_data:
                    self.crunchometer_table = mat_data['Crunchometer_feeding_table']
                    self.log(f"✓ Loaded Crunchometer_feeding_table: {len(self.crunchometer_table)} rows")
                else:
                    self.log("  ⚠️ Crunchometer_feeding_table not found in .mat file")

            # Load ROI preferences
            if session_info['has_roi']:
                self.load_roi_preferences()
                if self.roi_chow_coords or self.roi_hfd_coords:
                    self.log("✓ Loaded ROI preferences")

            # Auto-plot results in appropriate tabs
            if loaded_detection:
                try:
                    # Plot detection in Tab 2 (only if we have spectrogram from audio processing)
                    if hasattr(self, 'spectrogram') and self.spectrogram is not None:
                        self.plot_detection()
                        self.log("✓ Tab 2: Detection plot updated")
                    else:
                        self.log("→ Tab 2: Skipped (no spectrogram, run detection to generate)")

                    # Plot ethogram in Tab 4
                    self.plot_ethogram(show_dialog=False)
                    self.log("✓ Tab 4: Ethogram updated")
                except Exception as plot_err:
                    self.log(f"⚠️ Could not auto-plot: {plot_err}")

            if loaded_tracking:
                # Trajectory data loaded - user can click "Show Static Plot" button when needed
                self.log("✓ Tab 5: Trajectory data loaded (click 'Show Static Plot' to visualize)")

            return loaded_detection or loaded_tracking

        except Exception as e:
            self.log(f"❌ Error loading session: {str(e)}")
            import traceback
            self.log(traceback.format_exc())
            return False

    def clip_video(self):
        """
        Launch the Video Clipper dialog for interactive video clipping.

        Opens a dedicated dialog window (port of TheCrunchometerVideoClipperApp.m)
        that provides video playback, segment marking, and export functionality.
        """
        try:
            from video_clipper_app import VideoClipperDialog

            self.log("🎬 Opening Video Clipper...")

            # Launch the dialog
            dialog = VideoClipperDialog(self)
            result = dialog.exec_()

            if result == QDialog.Accepted:
                self.log("✓ Video Clipper completed")
            else:
                self.log("Video Clipper closed")

        except ImportError as e:
            QMessageBox.critical(
                self, "Module Error",
                f"Could not load Video Clipper module:\n\n{str(e)}\n\n"
                "Make sure video_clipper_app.py exists and OpenCV is installed:\n"
                "  pip install opencv-python"
            )
            self.log(f"❌ Error: {str(e)}")
        except Exception as e:
            QMessageBox.critical(
                self, "Error",
                f"Unexpected error launching Video Clipper:\n\n{str(e)}"
            )
            self.log(f"❌ Error: {str(e)}")

    def convert_format(self):
        """
        Launch the Converter dialog for batch video format conversion.

        Opens a dedicated dialog window (port of TheCrunchometerConverter.m)
        that converts various video formats to MP4 using FFmpeg.
        """
        try:
            from converter_dialog import ConverterDialog

            self.log("🔄 Opening Video Converter...")

            dialog = ConverterDialog(self)
            result = dialog.exec_()

            if result == QDialog.Accepted:
                self.log("✓ Converter completed")
            else:
                self.log("Converter closed")

        except ImportError as e:
            QMessageBox.critical(
                self, "Module Error",
                f"Could not load Converter module:\n\n{str(e)}\n\n"
                "Make sure converter_dialog.py exists in the project folder."
            )
            self.log(f"❌ Error: {str(e)}")
        except Exception as e:
            QMessageBox.critical(
                self, "Error",
                f"Unexpected error launching Converter:\n\n{str(e)}"
            )
            self.log(f"❌ Error: {str(e)}")

    def load_audio_file(self):
        """Load audio file and optionally load previous session data."""
        from pathlib import Path
        from qtpy.QtWidgets import QMessageBox

        # Suggest Audio_Data folder if it exists
        start_dir = ""
        script_dir = Path(__file__).parent
        possible_paths = [
            script_dir / "Audio_Data",
            script_dir / "CrunchometerRunexample" / "Audio_Data",
            script_dir.parent / "Audio_Data",
            Path.cwd() / "Audio_Data",
        ]
        for p in possible_paths:
            if p.exists():
                start_dir = str(p)
                break

        filename, _ = QFileDialog.getOpenFileName(
            self, "Select Audio File", start_dir,
            "Audio Files (*.wav *.ogg *.mp3 *.flac);;All Files (*.*)"
        )

        if filename:
            self.audio_file = filename
            self.label_audio.setText(f"  ✓ {Path(filename).name}")
            self.label_audio.setStyleSheet("""
                QLabel {
                    color: #00DD00;
                    font-size: 11px;
                    font-weight: bold;
                    font-style: normal;
                    padding: 6px 10px;
                    background-color: #1A2A1A;
                    border: 1px solid #00AA00;
                    border-radius: 3px;
                }
            """)
            self.log(f"✓ Audio loaded: {Path(filename).name}")

            # Try to derive video path (assume same name with .mp4 extension)
            video_path = Path(filename).with_suffix('.mp4')

            if video_path.exists():
                self.video_file = str(video_path)
                self.video_path = str(video_path.parent)
                self.label_video.setText(f"  ✓ {video_path.name}")
                self.label_video.setStyleSheet("""
                    QLabel {
                        color: #00DD00;
                        font-size: 11px;
                        font-weight: bold;
                        font-style: normal;
                        padding: 6px 10px;
                        background-color: #1A2A1A;
                        border: 1px solid #00AA00;
                        border-radius: 3px;
                    }
                """)
                self.log(f"✓ Video auto-detected: {video_path.name}")

                # Load first frame for ROI visualization
                self.load_first_frame()

                # CHECK FOR PREVIOUS SESSION
                session_info = self.check_previous_session(str(video_path))

                if session_info['has_session']:
                    # Build message showing what was found
                    msg = "Previous Session Detected\n\n"
                    msg += "The following data was found for this video:\n"

                    if session_info['num_events']:
                        msg += f"✓ Detection results: {session_info['num_events']} events\n"
                    if session_info['has_roi']:
                        msg += "✓ ROI preferences saved\n"

                    msg += "\nLoad previous session data?"

                    reply = QMessageBox.question(
                        self,
                        'Load Previous Session?',
                        msg,
                        QMessageBox.Yes | QMessageBox.No,
                        QMessageBox.Yes
                    )

                    if reply == QMessageBox.Yes:
                        if self.load_previous_session(session_info):
                            self.log("✓ Previous session loaded successfully")
                            self.log("→ You can now go directly to Tab 5 (Trajectory)")
                        else:
                            self.log("⚠️ Could not load previous session completely")
            else:
                self.log(f"⚠️ Video file not found: {video_path.name}")
                self.log("   Please load video manually if needed")

    def load_video_file(self):
        """Load video file and extract first frame."""
        from pathlib import Path

        # Suggest Video_Data folder if it exists
        start_dir = ""
        script_dir = Path(__file__).parent
        possible_paths = [
            script_dir / "Video_Data",
            script_dir / "CrunchometerRunexample" / "Video_Data",
            script_dir.parent / "Video_Data",
            Path.cwd() / "Video_Data",
        ]
        for p in possible_paths:
            if p.exists():
                start_dir = str(p)
                break

        filename, _ = QFileDialog.getOpenFileName(
            self, "Select Video File", start_dir,
            "Video Files (*.mp4 *.avi *.mov *.mkv);;All Files (*.*)"
        )
        if filename:
            self.video_file = filename
            self.video_path = str(Path(filename).parent)
            self.label_video.setText(f"  ✓ {Path(filename).name}")
            self.label_video.setStyleSheet("""
                QLabel {
                    color: #00DD00;
                    font-size: 11px;
                    font-weight: bold;
                    font-style: normal;
                    padding: 6px 10px;
                    background-color: #1A2A1A;
                    border: 1px solid #00AA00;
                    border-radius: 3px;
                }
            """)
            self.log(f"Loaded video: {Path(filename).name}")

            # Get video duration and update session_duration field
            try:
                import cv2
                cap = cv2.VideoCapture(filename)
                fps = cap.get(cv2.CAP_PROP_FPS)
                frame_count = cap.get(cv2.CAP_PROP_FRAME_COUNT)
                cap.release()

                if fps > 0 and frame_count > 0:
                    video_duration = frame_count / fps
                    self.spin_session_duration.setValue(video_duration)
                    self.log(f"  Video duration: {video_duration:.1f} seconds ({video_duration/60:.1f} minutes)")
                    self.log(f"  Session Duration auto-set to video duration")
            except Exception as e:
                self.log(f"  Could not get video duration: {e}")
                self.log(f"  Session Duration remains at default: {self.spin_session_duration.value():.1f}s")

            # Extract first frame for ROI visualization
            self.load_first_frame()

            # CHECK FOR PREVIOUS SESSION
            session_info = self.check_previous_session(filename)

            if session_info['has_session']:
                # Build message showing what was found
                msg = "Previous Session Detected\n\n"
                msg += "The following data was found for this video:\n"

                if session_info['num_events']:
                    msg += f"✓ Detection results: {session_info['num_events']} events\n"
                if session_info['has_roi']:
                    msg += "✓ ROI preferences saved\n"

                msg += "\nLoad previous session data?"

                reply = QMessageBox.question(
                    self,
                    'Load Previous Session?',
                    msg,
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.Yes
                )

                if reply == QMessageBox.Yes:
                    if self.load_previous_session(session_info):
                        self.log("✓ Previous session loaded successfully")
                        self.log("→ You can now go directly to Tab 5 (Trajectory)")
                    else:
                        self.log("⚠️ Could not load previous session completely")

    def load_first_frame(self):
        """Extract and display first frame of video for ROI drawing."""
        if not self.video_file:
            return

        try:
            import cv2

            self.log("Loading video frame...")
            cap = cv2.VideoCapture(self.video_file)
            ret, frame = cap.read()
            cap.release()

            if ret:
                # Convert BGR to RGB
                frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                self.video_frame = frame_rgb

                # Display in ROI tab
                self.display_video_frame()
                self.log("✓ Video frame loaded")

                # Load saved ROIs if they exist
                self.load_roi_preferences()
            else:
                self.log("❌ Failed to read video frame")
                QMessageBox.warning(self, "Warning", "Could not read video frame")

        except ImportError:
            QMessageBox.critical(self, "Error",
                "OpenCV (cv2) not found!\n\n"
                "Please install: pip install opencv-python")
        except Exception as e:
            self.log(f"❌ Error loading frame: {str(e)}")
            QMessageBox.warning(self, "Warning", f"Error loading video frame:\n{str(e)}")

    def display_video_frame(self):
        """Display video frame in ROI tab with interactive ROIs."""
        if self.video_frame is None:
            return

        # Clean up existing interactive ROIs
        if self.interactive_roi_chow:
            try:
                self.interactive_roi_chow.remove()
            except:
                pass
            self.interactive_roi_chow = None

        if self.interactive_roi_hfd:
            try:
                self.interactive_roi_hfd.remove()
            except:
                pass
            self.interactive_roi_hfd = None

        self.fig_roi.clear()
        ax = self.fig_roi.add_subplot(111)
        ax.imshow(self.video_frame)
        ax.set_title("ROIs: Drag to move | Drag edges to resize | Right-click to delete")
        ax.axis('off')

        # Get colors
        colors = get_all_colors('hex')

        # Create interactive CHOW ROI
        if self.roi_chow_coords:
            self.interactive_roi_chow = InteractiveROI(
                ax, self.roi_chow_coords, colors['CHOW'], 'CHOW',
                on_change_callback=self.on_roi_changed,
                on_delete_callback=self.on_roi_deleted
            )

        # Create interactive HFD ROI
        if self.roi_hfd_coords:
            self.interactive_roi_hfd = InteractiveROI(
                ax, self.roi_hfd_coords, colors['HFD'], 'HFD',
                on_change_callback=self.on_roi_changed,
                on_delete_callback=self.on_roi_deleted
            )

        self.canvas_roi.draw()

    def on_roi_changed(self, roi_name, new_coords):
        """Called when an interactive ROI is moved or resized."""
        if roi_name == 'CHOW':
            self.roi_chow_coords = new_coords
            # If Lock Sizes is active, sync HFD
            if self.lock_roi_sizes and self.roi_hfd_coords:
                self.roi_hfd_coords[2] = new_coords[2]  # Width
                self.roi_hfd_coords[3] = new_coords[3]  # Height
                if self.interactive_roi_hfd:
                    self.interactive_roi_hfd.set_coords(self.roi_hfd_coords)
        else:  # HFD
            self.roi_hfd_coords = new_coords
            # If Lock Sizes is active, sync CHOW
            if self.lock_roi_sizes and self.roi_chow_coords:
                self.roi_chow_coords[2] = new_coords[2]  # Width
                self.roi_chow_coords[3] = new_coords[3]  # Height
                if self.interactive_roi_chow:
                    self.interactive_roi_chow.set_coords(self.roi_chow_coords)

        # Update spinboxes
        self.update_roi_spinboxes()
        self.save_roi_preferences()
        self.log(f"✓ {roi_name} ROI updated: ({new_coords[0]}, {new_coords[1]}) size {new_coords[2]}x{new_coords[3]}")

    def on_roi_deleted(self, roi_name):
        """Called when an interactive ROI is right-clicked to delete."""
        if roi_name == 'CHOW':
            self.log(f"🗑️ CHOW ROI deleted. Click 'Draw CHOW Zone' to create new one.")
            self.roi_chow_coords = None
            self.interactive_roi_chow = None
        else:  # HFD
            self.log(f"🗑️ HFD ROI deleted. Click 'Draw HFD Zone' to create new one.")
            self.roi_hfd_coords = None
            self.interactive_roi_hfd = None

        # Update spinboxes and redraw
        self.update_roi_spinboxes()
        self.save_roi_preferences()
        self.display_video_frame()

    def run_detection(self, show_dialog=True):
        """Run audio detection analysis.

        Args:
            show_dialog: If True, show success dialog when complete (default).
                        Set False for silent auto-detection.
        """
        if not self.audio_file:
            if show_dialog:
                QMessageBox.critical(self, "Error", "Please load an audio file first!")
            return

        try:
            self.log("Starting detection...")

            # Get selected method from combo box
            method = self.combo_method.currentText()
            self.log(f"Using method: {method}")

            # CRITICAL: Create AudioProcessor with method-specific parameters
            # ResNet handles its own audio processing, so skip AudioProcessor for it
            if method == "SVM Method":
                # SVM v2: Audio processing is handled internally by SVMDetector
                # Uses native sample rate with MATLAB-compatible spectrogram
                # (hamming(Fs) window, datawrap, power normalization)
                audio_processor = None
                self.log("  → SVM: Model-driven detection (native sample rate, MATLAB spectrogram)")
            elif method == "ResNet Method":
                # ResNet: Audio processing is handled internally by ResNetDetector
                # (Bark spectrum, 3-second segments, ONNX inference)
                # AudioProcessor is not needed here; it will be created later
                # only for the visualization spectrogram
                audio_processor = None
                self.log("  → ResNet: Model-driven detection (Bark spectrum + ONNX)")
            else:
                # Threshold method: choose window size based on file size.
                # For large files, use 1-second windows (matching MATLAB's
                # Parameters.win = Fs) to keep the spectrogram in memory.
                # For short files, use 100ms windows (original method).
                win_size = 0.1  # default: 100 ms
                try:
                    file_info = AudioProcessor._get_audio_file_info(
                        self.audio_file
                    )
                    if file_info is not None:
                        dur_s, native_sr, _ = file_info
                        # Estimate spectrogram size with 0.1s windows:
                        #   n_freq=4097, n_time=dur/win, dtype=float64(8B)
                        spec_bytes_01 = 4097 * (dur_s / 0.1) * 8
                        if spec_bytes_01 > 1_000_000_000:  # >1 GB
                            win_size = 1.0  # MATLAB-compatible 1s window
                            self.log(
                                f"  → Large file ({dur_s/60:.1f} min): "
                                f"switching to 1s windows "
                                f"(MATLAB-compatible, SVM-compatible)"
                            )
                except Exception:
                    pass  # If check fails, use default 0.1s

                audio_processor = AudioProcessor(
                    window_size=win_size,
                    overlap=0.0,
                    nfft=8192
                )
                if win_size == 0.1:
                    self.log("  → Threshold: Using 100ms windows, band 500-950 Hz")
                else:
                    self.log(f"  → Threshold: Using {win_size}s windows, band 500-950 Hz")

            # Create detector based on method
            if method == "Threshold Method":
                from crunchometer.core.detection import FeedingDetector

                detector = FeedingDetector(
                    threshold_db=self.spin_threshold.value() if not self.check_dynamic.isChecked() else -88.0,
                    dynamic_threshold=self.check_dynamic.isChecked(),
                    dynamic_std=self.spin_threshold.value() if self.check_dynamic.isChecked() else 1.5,
                    min_pause=self.spin_pause.value(),
                )

            elif method == "SVM Method":
                # SVM v2: Self-contained detection with MATLAB-compatible spectrogram
                # Uses native sample rate, hamming(Fs) window, datawrap, power normalization
                from crunchometer.core.svm_detector import SVMDetector
                from crunchometer.core.results import CrunchometerResults
                import os

                # Path to model
                model_path = resource_path(os.path.join('models', 'svm_model_data.json'))

                if not os.path.exists(model_path):
                    QMessageBox.critical(
                        self,
                        "Model Not Found",
                        f"SVM model not found at:\n{model_path}\n\n"
                        "Please ensure svm_model_data.json is in the models folder."
                    )
                    return

                svm_detector = SVMDetector(
                    model_path=model_path,
                    min_pause=self.spin_pause.value(),
                )
                self.log(f"  → Loaded SVM model from: {os.path.basename(model_path)}")

                # Load audio at NATIVE sample rate (no resampling!)
                # MATLAB uses: spectrogram(data, Fs, 0, 8192, Fs, 'power')
                # where Fs is the native rate (e.g. 44100 Hz)
                # SVM processes segments individually so memory is manageable,
                # but the initial load must fit in RAM.
                import librosa
                self.log("Loading audio for SVM (native sample rate)...")
                try:
                    audio_data, sr = librosa.load(self.audio_file, sr=None, mono=True)
                except ValueError as e:
                    if "too big" in str(e):
                        self.log("  ⚠ File too large for native rate, using safe rate...")
                        from crunchometer.core.audio import AudioProcessor as _AP
                        _loader = _AP(dtype=np.float32)
                        audio_data, sr = _loader.load_audio(self.audio_file)
                    else:
                        raise
                self.log(f"  → Audio: {len(audio_data)/sr:.1f}s, sr={sr} Hz")

                # Run SVM detection (handles spectrogram computation internally)
                self.log("Running SVM prediction with MATLAB-compatible spectrogram...")
                result = svm_detector.detect(
                    audio_data=audio_data,
                    sample_rate=sr,
                )

                # Store results
                self.results = CrunchometerResults(
                    detection=result,
                    audio_path=self.audio_file,
                    parameters={'method': 'svm'}
                )

                # Compute visualization spectrogram (separate from detection)
                audio_processor = AudioProcessor(
                    window_size=0.1,
                    overlap=0.0,
                    nfft=8192
                )
                _, _, self.spectrogram = audio_processor.process(self.audio_file)

                # Store Matrix_Data
                if hasattr(self.results, 'detection'):
                    self.matrix_data = self.results.detection.to_matrix()
                    self.log(f"✓ SVM detection complete: {len(self.matrix_data)} bouts")

                # Plot results
                self.plot_detection()
                self.plot_results()

                n_bouts = result.n_bouts
                total_dur = result.total_duration
                if show_dialog:
                    QMessageBox.information(
                        self,
                        "Detection Complete",
                        f"SVM detection complete!\n\n"
                        f"Detected {n_bouts} feeding bouts\n"
                        f"Total feeding time: {total_dur:.1f} seconds"
                    )
                return

            elif method == "ResNet Method":
                # ResNet: Uses ONNX model with Bark spectrogram features
                # The ResNetDetector handles its own audio processing internally
                # (segmentation, Bark spectrum, normalization, inference)
                import os

                # Check onnxruntime is installed before anything else
                try:
                    import onnxruntime
                except ImportError:
                    QMessageBox.critical(
                        self,
                        "Missing Dependency",
                        "The ResNet method requires 'onnxruntime'.\n\n"
                        "Please install it by running:\n"
                        "   pip install onnxruntime\n\n"
                        "Then restart the application."
                    )
                    self.log("❌ onnxruntime not installed. Run: pip install onnxruntime")
                    return

                from crunchometer.core.resnet_detector import ResNetDetector
                from crunchometer.core.results import CrunchometerResults

                # Path to ONNX model
                model_path = resource_path(os.path.join('models', 'trained_model.onnx'))

                if not os.path.exists(model_path):
                    QMessageBox.critical(
                        self,
                        "Model Not Found",
                        f"ONNX model not found at:\n{model_path}\n\n"
                        "Please ensure trained_model.onnx is in the models folder."
                    )
                    return

                resnet_detector = ResNetDetector(model_path=model_path)
                self.log(f"  → Loaded ResNet model from: {os.path.basename(model_path)}")
                self.log(f"  → Input shape: {resnet_detector.input_shape}")
                self.log(f"  → Classes: {resnet_detector.classes}")

                # Load audio at native sample rate (no resampling needed)
                # ResNet processes 3-second segments individually,
                # but the initial load must fit in RAM.
                import librosa
                self.log("Loading audio for ResNet...")
                try:
                    audio_data, sr = librosa.load(self.audio_file, sr=None, mono=True)
                except ValueError as e:
                    if "too big" in str(e):
                        self.log("  ⚠ File too large for native rate, using safe rate...")
                        from crunchometer.core.audio import AudioProcessor as _AP
                        _loader = _AP(dtype=np.float32)
                        audio_data, sr = _loader.load_audio(self.audio_file)
                    else:
                        raise
                self.log(f"  → Audio: {len(audio_data)/sr:.1f}s, sr={sr} Hz")

                # Run ResNet detection (handles everything internally)
                self.log("Running ResNet inference...")
                result = resnet_detector.detect(
                    audio_data, sr,
                    min_pause=self.spin_pause.value()
                )

                # Store results
                self.results = CrunchometerResults(
                    detection=result,
                    audio_path=self.audio_file,
                    parameters={'method': 'resnet'}
                )

                # We still need a spectrogram for visualization
                # Use standard AudioProcessor for the display spectrogram
                audio_processor = AudioProcessor(
                    window_size=0.1,
                    overlap=0.0,
                    nfft=8192
                )
                _, _, self.spectrogram = audio_processor.process(self.audio_file)

                # Store Matrix_Data
                if hasattr(self.results, 'detection'):
                    self.matrix_data = self.results.detection.to_matrix()
                    self.log(f"✓ ResNet detection complete: {len(self.matrix_data)} bouts")

                # Plot results
                self.plot_detection()
                self.plot_results()

                n_bouts = result.n_bouts
                total_dur = result.total_duration
                if show_dialog:
                    QMessageBox.information(
                        self,
                        "Detection Complete",
                        f"ResNet detection complete!\n\n"
                        f"Detected {n_bouts} feeding bouts\n"
                        f"Total feeding time: {total_dur:.1f} seconds"
                    )
                return

            else:
                QMessageBox.critical(self, "Error", f"Unknown method: {method}")
                return

            # Create Crunchometer with method-specific processor and detector
            self.crunchometer = Crunchometer(
                audio_processor=audio_processor,
                detector=detector,
                session_duration=self.spin_session_duration.value()
            )

            # Pre-check file size and inform user about loading strategy
            # Use ffprobe for reliable duration (sf.info is broken for OGG)
            try:
                file_info = audio_processor._get_audio_file_info(self.audio_file)
                if file_info is not None:
                    duration_s, native_sr, _ = file_info
                    est_f32_gb = duration_s * native_sr * 4 / 1e9
                    est_f64_gb = duration_s * native_sr * 8 / 1e9
                    self.log(f"Loading audio ({duration_s/60:.1f} min, {native_sr} Hz, ~{est_f32_gb:.2f} GB)...")
                    if est_f32_gb > 1.5:
                        self.log(f"  ⚠ Very large file — streaming in chunks")
                    elif est_f64_gb > 1.5:
                        self.log(f"  → Using direct float32 loading (single precision, like MATLAB)")
                else:
                    self.log("Loading audio...")
            except Exception:
                self.log("Loading audio...")

            self.crunchometer.load_audio(self.audio_file)

            self.log("Detecting feeding events...")
            self.crunchometer.detect_events()

            self.results = self.crunchometer.get_results()
            self.spectrogram = self.crunchometer._spectrogram

            # Store Matrix_Data (all events initially labeled as ARTIFACT before classification)
            if hasattr(self.results, 'detection'):
                self.matrix_data = self.results.detection.to_matrix()
                self.log(f"✓ Matrix_Data created: {len(self.matrix_data)} events (unclassified)")

            # Plot
            self.plot_detection()

            # Also update results tab
            self.plot_results()

            detection = self.results.detection
            total_events = sum(bout.event_count for bout in detection.bouts)
            self.log(f"✓ Detection complete: {detection.n_bouts} bouts, "
                    f"{detection.total_duration:.1f}s total, {total_events} events")

            if show_dialog:
                QMessageBox.information(self, "Success",
                    f"Detection complete!\n\n"
                    f"Method: {method}\n"
                    f"Detected {detection.n_bouts} feeding bouts\n"
                    f"Total feeding time: {detection.total_duration:.1f} seconds\n"
                    f"Total events: {total_events}\n\n"
                    f"Check Tab 4 (Results) for detailed visualization.")

        except Exception as e:
            self.log(f"❌ Error: {str(e)}")
            if show_dialog:
                QMessageBox.critical(self, "Error", f"Detection failed:\n{str(e)}")

    def plot_detection(self):
        """Plot detection results."""
        self.fig_detection.clear()

        spec = self.spectrogram
        band_power = spec.get_band_power(500, 950)
        times = spec.times
        detection = self.results.detection

        # Store band_power for dynamic threshold calculation during drag
        self.band_power_data = band_power

        # Create subplots with shared x-axis for proper alignment
        ax1 = self.fig_detection.add_subplot(211)
        ax2 = self.fig_detection.add_subplot(212, sharex=ax1)

        # Configure dark theme with white text for both axes
        for ax in [ax1, ax2]:
            ax.set_facecolor('#1A1A1A')
            ax.tick_params(colors='white', which='both')
            ax.xaxis.label.set_color('white')
            ax.yaxis.label.set_color('white')
            ax.title.set_color('white')
            for spine in ax.spines.values():
                spine.set_color('#444444')

        # Store ax1 reference for dragging
        self.ax1 = ax1

        # Determine time range from data
        time_min = times[0]
        time_max = times[-1]

        # Band power (Matrix green for dark theme)
        ax1.plot(times, band_power, color='#00FF41', linewidth=0.8)  # Matrix green

        # Create draggable threshold line
        self.threshold_line = ax1.axhline(
            y=detection.threshold, color='r', linestyle='--',
            linewidth=2.5, label=f'Threshold ({detection.threshold:.1f} dB)',
            picker=5  # Enable picking within 5 pixels
        )

        ax1.set_ylabel('Power (dB)')
        ax1.set_title('Bite Frequency Band Power (500-950 Hz) - Drag red line to adjust threshold')
        ax1.set_xlim([time_min, time_max])  # Align x-axis with data
        legend = ax1.legend(facecolor='#2A2A2A', edgecolor='#444444', labelcolor='white')
        ax1.grid(True, alpha=0.3, color='#444444')

        # Ethogram
        ax2.set_ylabel('Feeding')
        ax2.set_xlabel('Time (s)')
        ax2.set_title('Detected Events')
        ax2.set_ylim([0, 1])
        ax2.set_xlim([time_min, time_max])  # Align x-axis with data

        # Tab 2: All feeding events are gray (not yet classified by pellet type)
        for bout in detection.bouts:
            ax2.barh(0.5, bout.duration, left=bout.start_time, height=0.8,
                    color='gray', alpha=0.6, edgecolor='white', linewidth=0.5)

        ax2.set_yticks([])
        ax2.grid(True, alpha=0.3, axis='x', color='#444444')

        self.fig_detection.tight_layout()

        # Connect mouse events for draggable threshold.
        # Disconnect previous handlers first to avoid accumulation
        # (plot_detection is called on every auto-detect cycle).
        if hasattr(self, '_threshold_cids'):
            for cid in self._threshold_cids:
                self.canvas_detection.mpl_disconnect(cid)
        self._threshold_cids = [
            self.canvas_detection.mpl_connect('button_press_event', self.on_threshold_press),
            self.canvas_detection.mpl_connect('motion_notify_event', self.on_threshold_motion),
            self.canvas_detection.mpl_connect('button_release_event', self.on_threshold_release),
        ]

        self.canvas_detection.draw()

    def on_threshold_press(self, event):
        """Handle mouse press on threshold line."""
        if event.inaxes != self.ax1:
            return

        # Check if click is near the threshold line
        if self.threshold_line is None:
            return

        contains, _ = self.threshold_line.contains(event)
        if contains:
            self.dragging_threshold = True
            self.canvas_detection.setCursor(Qt.SizeVerCursor)  # Vertical resize cursor

    def on_threshold_motion(self, event):
        """Handle mouse motion while dragging threshold."""
        if not self.dragging_threshold or event.inaxes != self.ax1:
            return

        # Update threshold line position
        new_threshold = event.ydata
        if new_threshold is not None:
            self.threshold_line.set_ydata([new_threshold, new_threshold])

            # Update legend label - show units based on dynamic/fixed mode
            if self.check_dynamic.isChecked():
                # Dynamic mode: value is Std Dev (positive number)
                # Note: threshold line shows dB, but control is Std Dev
                self.threshold_line.set_label(f'Threshold ({new_threshold:.1f} dB)')
            else:
                # Fixed mode: value is dB threshold
                self.threshold_line.set_label(f'Threshold ({new_threshold:.1f} dB)')

            self.ax1.legend()

            # Redraw
            self.canvas_detection.draw_idle()

    def on_threshold_release(self, event):
        """Handle mouse release after dragging threshold."""
        if not self.dragging_threshold:
            return

        self.dragging_threshold = False
        self.canvas_detection.unsetCursor()

        if event.inaxes != self.ax1 or event.ydata is None:
            return

        # Get new threshold value (in dB)
        new_threshold_db = event.ydata

        # Check if we're in dynamic or fixed mode
        if self.check_dynamic.isChecked():
            # DYNAMIC MODE: Calculate std_dev that produces this threshold
            # Detector formula: threshold = mean + std_dev * std
            # Solving for std_dev: std_dev = (threshold - mean) / std
            if hasattr(self, 'band_power_data') and self.band_power_data is not None:
                import numpy as np
                mean_power = np.mean(self.band_power_data)
                std_power = np.std(self.band_power_data)

                if std_power > 0:
                    # Calculate required std_dev multiplier
                    new_std_dev = (new_threshold_db - mean_power) / std_power

                    # Clamp to valid range (0.1 to 10.0)
                    new_std_dev = max(0.1, min(10.0, new_std_dev))

                    # Update spinbox with new std_dev
                    self.spin_threshold.setValue(new_std_dev)
                    self.log(f"📍 Dynamic threshold adjusted: Std Dev = {new_std_dev:.2f} (threshold ~{new_threshold_db:.1f} dB)")
                else:
                    self.log("⚠️ Cannot calculate dynamic threshold (std = 0)")
            else:
                self.log("⚠️ Band power data not available")
        else:
            # FIXED MODE: Directly set threshold in dB
            self.spin_threshold.setValue(new_threshold_db)
            self.log(f"📍 Fixed threshold adjusted to {new_threshold_db:.1f} dB via drag")

    def draw_chow_roi(self):
        """Draw or redraw CHOW ROI interactively."""
        if self.video_frame is None:
            QMessageBox.warning(self, "Warning",
                "Please load a video file first (Tab 2)!")
            return

        # If ROI already exists, ask if user wants to redraw
        if self.roi_chow_coords:
            reply = QMessageBox.question(
                self, "Redraw CHOW ROI?",
                "CHOW ROI already exists.\n\n"
                "• Click 'Yes' to delete and redraw\n"
                "• Click 'No' to keep current (you can drag/resize it)\n"
                "• Right-click on ROI to delete it",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No
            )
            if reply == QMessageBox.No:
                return
            # Delete existing ROI
            self.roi_chow_coords = None

        self.log("Click and drag to draw CHOW zone")
        self._start_roi_drawing('CHOW')

    def _start_roi_drawing(self, roi_name):
        """Start drawing a new ROI with RectangleSelector."""
        from matplotlib.widgets import RectangleSelector

        colors = get_all_colors('hex')
        color = colors['CHOW'] if roi_name == 'CHOW' else colors['HFD']

        # Clean up interactive ROIs temporarily
        if self.interactive_roi_chow:
            try:
                self.interactive_roi_chow.remove()
            except:
                pass
            self.interactive_roi_chow = None
        if self.interactive_roi_hfd:
            try:
                self.interactive_roi_hfd.remove()
            except:
                pass
            self.interactive_roi_hfd = None

        self.fig_roi.clear()
        ax = self.fig_roi.add_subplot(111)
        ax.imshow(self.video_frame)
        ax.set_title(f"Draw {roi_name} Zone - Click and Drag, then release")
        ax.axis('off')

        def onselect(eclick, erelease):
            if eclick.xdata is None or erelease.xdata is None:
                return
            x1, y1 = int(eclick.xdata), int(eclick.ydata)
            x2, y2 = int(erelease.xdata), int(erelease.ydata)
            width = abs(x2 - x1)
            height = abs(y2 - y1)
            x = min(x1, x2)
            y = min(y1, y2)

            if width < 5 or height < 5:
                return  # Too small, ignore

            if roi_name == 'CHOW':
                self.roi_chow_coords = [x, y, width, height]
                # If Lock Sizes is active, sync HFD
                if self.lock_roi_sizes and self.roi_hfd_coords:
                    self.roi_hfd_coords[2] = width
                    self.roi_hfd_coords[3] = height
                    self.log(f"🔗 HFD size synced to {width}x{height}")
            else:  # HFD
                self.roi_hfd_coords = [x, y, width, height]
                # If Lock Sizes is active, sync CHOW
                if self.lock_roi_sizes and self.roi_chow_coords:
                    self.roi_chow_coords[2] = width
                    self.roi_chow_coords[3] = height
                    self.log(f"🔗 CHOW size synced to {width}x{height}")

            self.log(f"✓ {roi_name} ROI: ({x}, {y}) size {width}x{height}")
            self.update_roi_spinboxes()
            self.save_roi_preferences()
            # Return to interactive mode immediately
            self.display_video_frame()

        # Use interactive=False to avoid showing extra rectangle with handles
        # After drawing, display_video_frame() shows the interactive ROIs
        selector = RectangleSelector(ax, onselect,
                                     useblit=True,
                                     button=[1],
                                     minspanx=5, minspany=5,
                                     spancoords='pixels',
                                     interactive=False,
                                     props=dict(facecolor='none', edgecolor=color, linewidth=2))
        self.roi_selector = selector
        self.canvas_roi.draw()

    def draw_hfd_roi(self):
        """Draw or redraw HFD ROI interactively."""
        if self.video_frame is None:
            QMessageBox.warning(self, "Warning",
                "Please load a video file first (Tab 2)!")
            return

        # If ROI already exists, ask if user wants to redraw
        if self.roi_hfd_coords:
            reply = QMessageBox.question(
                self, "Redraw HFD ROI?",
                "HFD ROI already exists.\n\n"
                "• Click 'Yes' to delete and redraw\n"
                "• Click 'No' to keep current (you can drag/resize it)\n"
                "• Right-click on ROI to delete it",
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No
            )
            if reply == QMessageBox.No:
                return
            # Delete existing ROI
            self.roi_hfd_coords = None

        self.log("Click and drag to draw HFD zone")
        self._start_roi_drawing('HFD')

    def save_roi_preferences(self):
        """Save ROI positions and calibrated threshold to file."""
        try:
            import json
            prefs_file = Path(__file__).parent / "roi_preferences.json"

            # Load existing prefs to preserve calibrated threshold
            prefs = {}
            if prefs_file.exists():
                try:
                    with open(prefs_file, 'r') as f:
                        prefs = json.load(f)
                except:
                    prefs = {}

            # Update ROI coordinates
            if self.roi_chow_coords:
                prefs['roi_chow'] = self.roi_chow_coords
            if self.roi_hfd_coords:
                prefs['roi_hfd'] = self.roi_hfd_coords

            # Preserve optimal threshold if it exists in memory
            if hasattr(self, 'optimal_threshold'):
                prefs['optimal_motion_energy_threshold'] = self.optimal_threshold

            if prefs:
                with open(prefs_file, 'w') as f:
                    json.dump(prefs, f, indent=2)
                self.log("✓ ROI preferences saved")
        except Exception as e:
            self.log(f"Warning: Could not save ROI prefs: {e}")

    def load_roi_preferences(self):
        """Load saved ROI positions and calibrated threshold."""
        try:
            import json
            prefs_file = Path(__file__).parent / "roi_preferences.json"
            if prefs_file.exists():
                with open(prefs_file, 'r') as f:
                    prefs = json.load(f)
                if 'roi_chow' in prefs:
                    self.roi_chow_coords = prefs['roi_chow']
                if 'roi_hfd' in prefs:
                    self.roi_hfd_coords = prefs['roi_hfd']
                if 'optimal_motion_energy_threshold' in prefs:
                    self.optimal_threshold = prefs['optimal_motion_energy_threshold']
                    self.log(f"✓ Loaded calibrated threshold: {self.optimal_threshold:.2f}")
                if self.roi_chow_coords or self.roi_hfd_coords:
                    self.log("✓ Loaded saved ROI positions")
                    # Update spinboxes if they exist
                    if hasattr(self, 'spin_chow_x'):
                        self.update_roi_spinboxes()
                    self.display_video_frame()
        except Exception as e:
            self.log(f"Note: No saved ROI preferences found")

    # ===== ROI SPINBOX AND SYNC METHODS =====

    def load_default_rois(self):
        """Load default ROI coordinates from MATLAB original values."""
        self.roi_chow_coords = DEFAULT_ROI_CHOW.copy()
        self.roi_hfd_coords = DEFAULT_ROI_HFD.copy()
        self.update_roi_spinboxes()
        self.save_roi_preferences()
        self.display_video_frame()
        self.log("✓ Loaded default ROI coordinates (MATLAB values)")

    def sync_roi_sizes(self):
        """Copy CHOW dimensions (W/H) to HFD, keeping HFD position."""
        if self.roi_chow_coords and self.roi_hfd_coords:
            # Copy width and height from CHOW to HFD
            self.roi_hfd_coords[2] = self.roi_chow_coords[2]  # Width
            self.roi_hfd_coords[3] = self.roi_chow_coords[3]  # Height
            self.update_roi_spinboxes()
            self.save_roi_preferences()
            self.display_video_frame()
            self.log(f"✓ Synced ROI sizes: {self.roi_chow_coords[2]}x{self.roi_chow_coords[3]}")

    def on_roi_spinbox_changed(self, roi_name, is_size=False):
        """Update ROI coordinates when spinbox value changes."""
        # Block signals temporarily to avoid recursion when syncing
        if hasattr(self, '_updating_spinboxes') and self._updating_spinboxes:
            return

        # Don't create ROI from spinbox if values are all zero
        if roi_name == 'chow':
            x, y, w, h = self.spin_chow_x.value(), self.spin_chow_y.value(), \
                         self.spin_chow_w.value(), self.spin_chow_h.value()
            if w > 0 and h > 0:
                self.roi_chow_coords = [x, y, w, h]
                # If Lock Sizes is active and this is a size change, sync to HFD
                if is_size and self.lock_roi_sizes and self.roi_hfd_coords:
                    self._updating_spinboxes = True
                    self.spin_hfd_w.setValue(w)
                    self.spin_hfd_h.setValue(h)
                    self.roi_hfd_coords[2] = w
                    self.roi_hfd_coords[3] = h
                    self._updating_spinboxes = False
        else:  # hfd
            x, y, w, h = self.spin_hfd_x.value(), self.spin_hfd_y.value(), \
                         self.spin_hfd_w.value(), self.spin_hfd_h.value()
            if w > 0 and h > 0:
                self.roi_hfd_coords = [x, y, w, h]
                # If Lock Sizes is active and this is a size change, sync to CHOW
                if is_size and self.lock_roi_sizes and self.roi_chow_coords:
                    self._updating_spinboxes = True
                    self.spin_chow_w.setValue(w)
                    self.spin_chow_h.setValue(h)
                    self.roi_chow_coords[2] = w
                    self.roi_chow_coords[3] = h
                    self._updating_spinboxes = False

        self.save_roi_preferences()
        self.display_video_frame()

    def on_lock_sizes_changed(self, state):
        """Handle Lock Sizes checkbox state change."""
        self.lock_roi_sizes = (state == Qt.Checked)
        if self.lock_roi_sizes:
            # Immediately sync sizes (CHOW -> HFD)
            self.sync_roi_sizes()
            self.log("🔗 ROI sizes locked - dimensions will stay synchronized")
        else:
            self.log("🔓 ROI sizes unlocked - dimensions can differ")

    def update_roi_spinboxes(self):
        """Sync spinbox values with current ROI coordinates."""
        if not hasattr(self, 'spin_chow_x'):
            return  # Spinboxes not created yet

        self._updating_spinboxes = True
        try:
            if self.roi_chow_coords:
                self.spin_chow_x.setValue(self.roi_chow_coords[0])
                self.spin_chow_y.setValue(self.roi_chow_coords[1])
                self.spin_chow_w.setValue(self.roi_chow_coords[2])
                self.spin_chow_h.setValue(self.roi_chow_coords[3])
            else:
                # ROI deleted - show zeros
                self.spin_chow_x.setValue(0)
                self.spin_chow_y.setValue(0)
                self.spin_chow_w.setValue(0)
                self.spin_chow_h.setValue(0)

            if self.roi_hfd_coords:
                self.spin_hfd_x.setValue(self.roi_hfd_coords[0])
                self.spin_hfd_y.setValue(self.roi_hfd_coords[1])
                self.spin_hfd_w.setValue(self.roi_hfd_coords[2])
                self.spin_hfd_h.setValue(self.roi_hfd_coords[3])
            else:
                # ROI deleted - show zeros
                self.spin_hfd_x.setValue(0)
                self.spin_hfd_y.setValue(0)
                self.spin_hfd_w.setValue(0)
                self.spin_hfd_h.setValue(0)
        finally:
            self._updating_spinboxes = False

    def run_full_pipeline(self):
        """
        Run complete pipeline following EXACT MATLAB flow.

        Port of BtnRunFullPipelinePushed from TheCrunchometerMasterApp.m (lines 504-615)

        Pipeline steps:
        1. Lock UI
        2. Validate data (detection matrix, ROIs, video)
        3. Clean old snippet folder
        4. Generate snippets
        5. Sort by motion energy
        6. Launch human validation (modal/blocking)
        7. Sync user changes
        8. Calculate metrics
        9. Auto-save
        10. Display results in Tab 4
        11. Unlock UI
        """
        from full_pipeline import run_full_pipeline
        run_full_pipeline(self)

    # ===== HELPER METHODS FOR PIPELINE =====

    def _save_roi_preferences(self):
        """Save ROI coordinates to preferences file."""
        try:
            import json
            prefs = {
                'chow_roi': self.roi_chow_coords,
                'hfd_roi': self.roi_hfd_coords
            }
            prefs_file = Path('CrunchometerPrefs.json')
            with open(prefs_file, 'w') as f:
                json.dump(prefs, f)
            self.log("✓ ROI preferences saved")
        except Exception as e:
            self.log(f"Warning: Could not save ROI prefs: {str(e)}")

    def _calculate_tables(self):
        """Calculate metrics tables from detection matrix (MATLAB-compatible)."""
        # Validate we have results
        if not hasattr(self, 'results') or self.results is None:
            self.log("⚠️ Cannot calculate tables: No results available")
            return

        if not hasattr(self.results, 'detection'):
            self.log("⚠️ Cannot calculate tables: No detection data in results")
            return

        detection = self.results.detection
        matrix = detection.to_matrix()

        if len(matrix) == 0:
            self.log("⚠️ Cannot calculate tables: Matrix_Data is empty")
            return

        # Store Matrix_Data for trajectory analysis
        self.matrix_data = matrix
        self.log(f"✓ Matrix_Data stored: {len(matrix)} feeding events")

        # ===== 1. Calculate bite_tblth (Metrics Table) =====
        # Based on ethogramPlot.m lines 150-178
        behaviors = ['Chow', 'HFD', 'Chow+HFD', 'Gnawing', 'Artifact']
        codes = [1, 2, 99, 3, 0]  # 99 = combined Chow+HFD

        bite_table_data = []

        for behavior, code in zip(behaviors, codes):
            # Get events for this behavior
            if code == 99:  # Combined Chow+HFD
                events = matrix[np.isin(matrix[:, 5], [1, 2])]
            else:
                events = matrix[matrix[:, 5] == code]

            if len(events) == 0:
                bite_table_data.append({
                    'Behavior': behavior,
                    'n_Events': 0,
                    'TotalDuration_s': 0.0,
                    'MeanDuration_s': 0.0,
                    'MeanISI_s': np.nan,
                    'Latency_1st_s': np.nan
                })
                continue

            n_events = len(events)
            durations = events[:, 1] - events[:, 0]
            total_dur = np.sum(durations)
            mean_dur = np.mean(durations)
            latency = events[0, 0]

            # Calculate Mean ISI (Inter-Stimulus Interval)
            if n_events > 1:
                sorted_idx = np.argsort(events[:, 0])
                sorted_events = events[sorted_idx]
                # ISI = time between end of event(n) and start of event(n+1)
                isis = sorted_events[1:, 0] - sorted_events[:-1, 1]
                mean_isi = np.mean(isis)
            else:
                mean_isi = np.nan

            bite_table_data.append({
                'Behavior': behavior,
                'n_Events': n_events,
                'TotalDuration_s': total_dur,
                'MeanDuration_s': mean_dur,
                'MeanISI_s': mean_isi,
                'Latency_1st_s': latency
            })

        # Convert to structured array (MATLAB-compatible)
        self.bite_table = np.array(
            [(row['Behavior'], row['n_Events'], row['TotalDuration_s'],
              row['MeanDuration_s'], row['MeanISI_s'], row['Latency_1st_s'])
             for row in bite_table_data],
            dtype=[('Behavior', 'U20'), ('n_Events', 'i4'), ('TotalDuration_s', 'f8'),
                   ('MeanDuration_s', 'f8'), ('MeanISI_s', 'f8'), ('Latency_1st_s', 'f8')]
        )

        # ===== 2. Calculate intaketh (Cumulative Intake) =====
        # Based on ethogramPlot.m lines 120-147
        # Calculate video duration from matrix_data
        duration = int(np.ceil(matrix[:, 1].max())) if len(matrix) > 0 else 7200

        # Initialize intake matrix: [time, chow_cumsum, hfd_cumsum]
        intake = np.zeros((duration, 3))
        intake[:, 0] = np.arange(1, duration + 1)  # Time column

        # Calculate for Chow (code=1) and HFD (code=2)
        for i, code in enumerate([1, 2], start=1):
            events = matrix[matrix[:, 5] == code]

            # Create binary timeline (1 when behavior active, 0 otherwise)
            timeline = np.zeros(duration)
            for event in events:
                start = max(0, int(round(event[0])))
                end = min(duration, int(round(event[1])))
                if start < duration and end > start:
                    timeline[start:end] = 1

            # Cumulative sum
            intake[:, i] = np.cumsum(timeline)

        self.intake_data = intake

        # ===== 3. Calculate Crunchometer_feeding_table =====
        # Based on TheCrunchometerMasterApp.m lines 318-332
        # Convert Matrix_Data to table format with readable column names

        # Column names from MATLAB
        column_names = ['StartTime', 'EndTime', 'Duration', 'BinCount', 'Power_dB', 'LabelCode']

        # Create structured array
        self.crunchometer_table = np.array(
            list(map(tuple, matrix)),
            dtype=[(name, 'f8') for name in column_names]
        )

        # Add EventType mapping (categorical)
        # 0=Artifact, 1=Chow, 2=HFD, 3=Gnawing
        label_map = {0: 'Artifact', 1: 'Chow', 2: 'HFD', 3: 'Gnawing'}
        event_types = [label_map.get(int(row), 'Unknown') for row in matrix[:, 5]]

        # Create extended table with EventType
        extended_dtype = list(self.crunchometer_table.dtype.descr) + [('EventType', 'U20')]
        extended_table = np.zeros(len(matrix), dtype=extended_dtype)

        for name in column_names:
            extended_table[name] = self.crunchometer_table[name]
        extended_table['EventType'] = event_types

        self.crunchometer_table = extended_table

        self.log("✓ Metrics calculated: bite_tblth, intaketh, Crunchometer_feeding_table")

    def _save_mat_file(self):
        """Auto-save results to .mat file for session cache (MATLAB-compatible)."""
        # Check if we have matrix_data (from _calculate_tables)
        if not hasattr(self, 'matrix_data') or self.matrix_data is None:
            self.log("⚠️ No Matrix_Data to save (run detection first)")
            return

        if not self.video_file:
            self.log("⚠️ No video file loaded")
            return

        try:
            import scipy.io as sio

            video_name = Path(self.video_file).stem
            audio_name = Path(self.audio_file).stem if self.audio_file else video_name

            # Determine save location (same logic as snippet creation)
            video_path = Path(self.video_file)
            parent_folder = video_path.parent
            parent_folder_name = parent_folder.name.lower()

            # If video is in a folder containing "video" (e.g., Video_Data),
            # save .mat file at the same level as Video_Data (parent directory)
            if 'video' in parent_folder_name:
                save_dir = parent_folder.parent
            else:
                save_dir = parent_folder

            save_path = save_dir / f"{video_name}_short.mat"

            # Build complete Parameters structure (MATLAB-compatible)
            # Based on TheCrunchometerMasterApp.m lines 324-349
            Parameters = {
                # File information
                'name': video_name,
                'videoFile': str(self.video_file),
                'videoPath': str(Path(self.video_file).parent) + '/',
                'filename': audio_name,
                'timeUnit': 'seconds',

                # Detection method
                'Method': getattr(self, 'method_used', self.combo_method.currentText() if hasattr(self, 'combo_method') else 'Threshold'),
                'useThreshold': 1 if 'Threshold' in getattr(self, 'method_used', 'Threshold') else 0,
                'useSVM': 1 if 'SVM' in getattr(self, 'method_used', '') else 0,
                'optionRTN': 1 if 'ResNet' in getattr(self, 'method_used', '') else 0,
                'met': 1,  # 1=Threshold, 2=SVM, 3=ResNet

                # Threshold parameters
                'Threshold': getattr(self, 'calculated_threshold', -88.0),
                'DynamicThreshold': getattr(self, 'dynamic_threshold', False),
                'setDynamicTh': getattr(self, 'threshold_value', 5.0),
                'defaultdB': -88,

                # Audio parameters
                'Fs': getattr(self, 'fs', 44100),
                'audio_rate': getattr(self, 'fs', 44100),
                'win': getattr(self, 'fs', 44100),
                'nfft': 8192,
                'n_overlap': 0,
                'Min_Pause': getattr(self, 'min_pause', 0.3),

                # Video parameters
                'durationsession': getattr(self, 'video_duration', 0.0),

                # ROI positions (if defined)
                'ROI_Chow_Position': self.roi_chow_coords if self.roi_chow_coords else [],
                'ROI_HFD_Position': self.roi_hfd_coords if self.roi_hfd_coords else [],

                # Snippet folder path
                'video_pathThresholddB': str(Path.cwd() / f"Snippets_Threshold_{video_name}") + '/',

                # Behavior labels
                'behavior': ['Artifact', 'Chow', 'HFD', 'Gnawing']
            }

            # Prepare data structure for saving
            mat_data = {
                'Matrix_Data': self.matrix_data,
                'Parameters': Parameters
            }

            # Add optional tables if they exist
            if hasattr(self, 'bite_table') and self.bite_table is not None:
                mat_data['bite_tblth'] = self.bite_table
                self.log(f"  → Saving bite_tblth ({len(self.bite_table)} rows)")
            else:
                self.log("  ⚠️ bite_table not available for saving")

            if hasattr(self, 'intake_data') and self.intake_data is not None:
                mat_data['intaketh'] = self.intake_data
                self.log(f"  → Saving intaketh ({len(self.intake_data)} rows)")
            else:
                self.log("  ⚠️ intake_data not available for saving")

            if hasattr(self, 'crunchometer_table') and self.crunchometer_table is not None:
                mat_data['Crunchometer_feeding_table'] = self.crunchometer_table
                self.log(f"  → Saving Crunchometer_feeding_table ({len(self.crunchometer_table)} rows)")
            else:
                self.log("  ⚠️ crunchometer_table not available for saving")

            # Add trajectory results if they exist (complete structure)
            if hasattr(self, 'trajectory_results') and self.trajectory_results is not None:
                results = self.trajectory_results

                # Build complete resultsFoodZone structure
                resultsFoodZone = {
                    # Basic tracking data
                    'centroids': results.centroids,
                    'timestamps': results.timestamps,
                    'velocities': results.velocities,
                    'eccentricity': results.eccentricity,

                    # ROI data
                    'roi_occupancy': results.roi_occupancy,
                    'roi_pixels': results.roi_pixels,
                    'roi_interaction': results.roi_interaction,
                    'angles': results.angles,
                    'feeding_events': results.feeding_events,

                    # Motion energy (for threshold calibration)
                    'roi_motion_energy': results.roi_motion_energy,

                    # Parameters used
                    'parameters': results.parameters
                }

                mat_data['resultsFoodZone'] = resultsFoodZone

            # Save
            sio.savemat(str(save_path), mat_data)

            self.log(f"✓ Session data saved: {save_path.name}")
            self.log(f"  → {len(self.matrix_data)} events saved")
            self.log(f"  → Parameters structure: MATLAB-compatible")
            self.log(f"  → Use 'Load Audio' next time to skip detection")

        except Exception as e:
            self.log(f"❌ Auto-save failed: {str(e)}")
            import traceback
            self.log(traceback.format_exc())

    def _plot_results(self):
        """Plot results in Tab 4."""
        # This method should already exist, but if not, add basic implementation
        try:
            if hasattr(self, 'plot_results'):
                self.plot_results()
            else:
                self.log("Results plotting not yet implemented")
        except Exception as e:
            self.log(f"Warning: Plot failed: {str(e)}")

    def show_metrics_table(self):
        """Show bite_tblth metrics table (MATLAB-compatible format)."""
        # Check if bite_table exists (from Full Pipeline or loaded session)
        if not hasattr(self, 'bite_table') or self.bite_table is None:
            QMessageBox.information(
                self, "Info",
                "Metrics table not available.\n\n"
                "Run the Full Pipeline (Tab 3) first to calculate bite_tblth."
            )
            return

        try:
            # Create table dialog
            from qtpy.QtWidgets import QDialog, QVBoxLayout, QTableWidget, QTableWidgetItem
            from qtpy.QtCore import Qt

            dialog = QDialog(self)
            dialog.setWindowTitle("bite_tblth - Feeding Metrics Table")
            dialog.setMinimumSize(800, 400)

            layout = QVBoxLayout()

            # Create table with all 6 columns from bite_tblth
            table = QTableWidget()
            table.setColumnCount(6)
            table.setHorizontalHeaderLabels([
                'Behavior',
                'N Events',
                'Total Duration (s)',
                'Mean Duration (s)',
                'Mean ISI (s)',
                'Latency 1st Event (s)'
            ])

            # Populate table from bite_table structured array
            table.setRowCount(len(self.bite_table))

            for i in range(len(self.bite_table)):
                row = self.bite_table[i]

                # Behavior
                item = QTableWidgetItem(str(row['Behavior']))
                item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                table.setItem(i, 0, item)

                # N Events
                item = QTableWidgetItem(str(row['n_Events']))
                item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                table.setItem(i, 1, item)

                # Total Duration
                item = QTableWidgetItem(f"{row['TotalDuration_s']:.2f}")
                item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                table.setItem(i, 2, item)

                # Mean Duration
                item = QTableWidgetItem(f"{row['MeanDuration_s']:.2f}")
                item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                table.setItem(i, 3, item)

                # Mean ISI
                isi_val = row['MeanISI_s']
                isi_str = f"{isi_val:.2f}" if not np.isnan(isi_val) else "N/A"
                item = QTableWidgetItem(isi_str)
                item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                table.setItem(i, 4, item)

                # Latency 1st Event
                lat_val = row['Latency_1st_s']
                lat_str = f"{lat_val:.2f}" if not np.isnan(lat_val) else "N/A"
                item = QTableWidgetItem(lat_str)
                item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                table.setItem(i, 5, item)

            # Resize columns to fit content
            table.resizeColumnsToContents()

            layout.addWidget(table)
            dialog.setLayout(layout)

            self.log("✓ bite_tblth metrics table displayed")
            dialog.exec_()

        except Exception as e:
            self.log(f"❌ Error showing metrics table: {str(e)}")
            import traceback
            self.log(traceback.format_exc())
            QMessageBox.critical(self, "Error", f"Failed to show metrics table:\n{str(e)}")

    def _get_default_export_path(self, extension):
        """Get default export directory and filename.

        Args:
            extension: File extension (e.g., '.xlsx', '.png')

        Returns:
            tuple: (default_directory, default_filename)
        """
        # Get video name
        if self.video_file:
            video_name = Path(self.video_file).stem
            video_path = Path(self.video_file)
            parent_folder = video_path.parent
            parent_folder_name = parent_folder.name.lower()

            # Check if parent folder contains "video" to determine export location
            if 'video' in parent_folder_name:
                # Export at same level as Video_Data folder
                export_dir = parent_folder.parent
            else:
                # Export in same directory as video
                export_dir = parent_folder
        else:
            # Fallback to current directory
            video_name = "crunchometer_results"
            export_dir = Path.cwd()

        # Create filename with extension
        filename = f"{video_name}{extension}"

        return export_dir, filename

    def show_matrix_data(self):
        """Show Matrix_Data table with start/end times for each bout."""
        if not self.results:
            QMessageBox.information(self, "Info", "No results available. Run detection first.")
            return

        try:
            # Get bouts from detection
            detection = self.results.detection
            bouts = detection.bouts

            if not bouts:
                QMessageBox.information(self, "Info", "No feeding events detected.")
                return

            # Create table dialog
            from qtpy.QtWidgets import QDialog, QVBoxLayout, QTableWidget, QTableWidgetItem
            from qtpy.QtCore import Qt

            dialog = QDialog(self)
            dialog.setWindowTitle("Matrix Data - Bout Details")
            dialog.setMinimumSize(800, 600)

            layout = QVBoxLayout()

            # Create table
            table = QTableWidget()
            table.setColumnCount(6)
            table.setHorizontalHeaderLabels([
                'Bout #',
                'Behavior',
                'Start Time (s)',
                'End Time (s)',
                'Duration (s)',
                'Event Count'
            ])

            # Populate table
            table.setRowCount(len(bouts))

            for i, bout in enumerate(bouts):
                # Bout number
                item = QTableWidgetItem(str(i + 1))
                item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                table.setItem(i, 0, item)

                # Behavior
                item = QTableWidgetItem(bout.label.name)
                item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                table.setItem(i, 1, item)

                # Start time
                item = QTableWidgetItem(f"{bout.start_time:.3f}")
                item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                table.setItem(i, 2, item)

                # End time
                end_time = bout.start_time + bout.duration
                item = QTableWidgetItem(f"{end_time:.3f}")
                item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                table.setItem(i, 3, item)

                # Duration
                item = QTableWidgetItem(f"{bout.duration:.3f}")
                item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                table.setItem(i, 4, item)

                # Event count
                item = QTableWidgetItem(str(bout.event_count))
                item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
                table.setItem(i, 5, item)

            # Resize columns
            table.resizeColumnsToContents()

            layout.addWidget(table)
            dialog.setLayout(layout)

            self.log(f"✓ Matrix data displayed: {len(bouts)} bouts")
            dialog.exec_()

        except Exception as e:
            self.log(f"❌ Error showing matrix data: {str(e)}")
            QMessageBox.critical(self, "Error", f"Failed to show matrix data:\n{str(e)}")

    def export_excel(self):
        """Export to Excel with default filename."""
        if not self.results:
            QMessageBox.information(self, "Info", "No results to export.")
            return

        # Determine default save location and filename
        default_dir, default_name = self._get_default_export_path('.xlsx')

        filename, _ = QFileDialog.getSaveFileName(
            self, "Save Excel File",
            str(default_dir / default_name),
            "Excel Files (*.xlsx);;All Files (*.*)"
        )
        if filename:
            self.results.to_excel(filename)
            self.log(f"✓ Results exported to: {Path(filename).name}")

    def export_figure(self):
        """Export figure in multiple formats (PNG, PDF, EPS, TIFF)."""
        if not self.results:
            QMessageBox.information(self, "Info", "No results to export.")
            return

        # Determine default save location and filename
        default_dir, default_name = self._get_default_export_path('.png')

        filename, selected_filter = QFileDialog.getSaveFileName(
            self, "Save Figure",
            str(default_dir / default_name),
            "PNG Files (*.png);;PDF Files (*.pdf);;EPS Files (*.eps);;TIFF Files (*.tiff);;All Files (*.*)"
        )

        if filename:
            # Use current figure in Tab 4 if available, otherwise use detection figure
            if self.fig_results and len(self.fig_results.get_axes()) > 0:
                fig = self.fig_results
            else:
                fig = self.fig_detection

            # Export with high DPI for publication quality
            fig.savefig(filename, dpi=300, bbox_inches='tight', format=None)
            self.log(f"✓ Figure exported to: {Path(filename).name}")

    def export_feeding_bouts_video(self):
        """
        Export summary video of all feeding bouts.

        Port of Run_AllFeedingBouts_batch_Movie.m
        Generates video with clips of each feeding bout and overlays.
        """
        # Check if we have Matrix_Data
        if self.matrix_data is None:
            QMessageBox.warning(
                self, "No Data",
                "No Matrix_Data available.\n\n"
                "Please run the Full Pipeline in Tab 3 first to generate feeding bout data."
            )
            return

        # Check if video is loaded
        if not self.video_file:
            QMessageBox.warning(
                self, "No Video",
                "No video file loaded.\n\n"
                "Please load a video file in Tab 2 first."
            )
            return

        try:
            from feeding_bouts_video import (
                FeedingBoutsVideoGenerator, OutputMode, generate_feeding_bouts_video
            )
            import numpy as np

            # Ask for output mode
            from qtpy.QtWidgets import QInputDialog
            modes = ["Chronological (all bouts in order)",
                     "Separate by Condition (one file per food type)",
                     "Concatenated by Condition (grouped by food type)"]

            mode_choice, ok = QInputDialog.getItem(
                self, "Output Mode",
                "Select video output mode:",
                modes, 0, False
            )

            if not ok:
                return

            mode_map = {
                modes[0]: "chronological",
                modes[1]: "separateByCondition",
                modes[2]: "concatenatedByCondition",
            }
            output_mode = mode_map.get(mode_choice, "chronological")

            # Ask for output location
            video_stem = Path(self.video_file).stem
            default_output = str(Path(self.video_file).parent / f"{video_stem}_FeedingBouts.mp4")

            output_file, _ = QFileDialog.getSaveFileName(
                self, "Save Feeding Bouts Video",
                default_output,
                "MP4 Files (*.mp4);;All Files (*.*)"
            )

            if not output_file:
                return

            # Audio: always use the snippet's own audio track (not the
            # extracted full-length .ogg) to avoid desynchronization issues
            audio_file = None

            # Create progress dialog
            progress = QProgressDialog("Generating feeding bouts video...", "Cancel", 0, 100, self)
            progress.setWindowModality(Qt.WindowModal)
            progress.setMinimumDuration(0)
            progress.show()

            self.log("🎬 Generating feeding bouts video...")
            self.log(f"   Mode: {output_mode}")
            self.log(f"   Output: {Path(output_file).name}")

            # Progress callback
            def on_progress(current, total, message):
                percent = int((current / total) * 100) if total > 0 else 0
                progress.setValue(percent)
                progress.setLabelText(message)
                QApplication.processEvents()
                if progress.wasCanceled():
                    generator.cancel()

            # Generate video
            generator = FeedingBoutsVideoGenerator()

            # Convert matrix_data to numpy array if needed
            matrix_np = np.array(self.matrix_data) if not isinstance(self.matrix_data, np.ndarray) else self.matrix_data

            result = generator.generate_video(
                matrix_data=matrix_np,
                video_path=self.video_file,
                output_path=output_file,
                audio_path=audio_file,
                output_mode=OutputMode.CHRONOLOGICAL if output_mode == "chronological"
                           else OutputMode.SEPARATE_BY_CONDITION if output_mode == "separateByCondition"
                           else OutputMode.CONCATENATED_BY_CONDITION,
                add_labels=True,
                add_counter=True,
                add_detailed_counters=True,
                progress_callback=on_progress
            )

            progress.close()

            if result.success:
                self.log(f"✓ Video exported successfully!")
                self.log(f"   Total bouts: {result.total_bouts}")
                for f in result.output_files:
                    self.log(f"   → {Path(f).name}")

                QMessageBox.information(
                    self, "Export Complete",
                    f"Feeding bouts video created successfully!\n\n"
                    f"Total bouts: {result.total_bouts}\n"
                    f"Output: {', '.join(Path(f).name for f in result.output_files)}"
                )
            else:
                self.log(f"❌ Video export failed: {result.message}")
                QMessageBox.critical(
                    self, "Export Failed",
                    f"Failed to generate video:\n\n{result.message}"
                )

        except ImportError as e:
            QMessageBox.critical(
                self, "Module Error",
                f"Could not load feeding_bouts_video module:\n\n{str(e)}"
            )
            self.log(f"❌ Error: {str(e)}")
        except Exception as e:
            self.log(f"❌ Error: {str(e)}")
            QMessageBox.critical(
                self, "Error",
                f"Unexpected error:\n\n{str(e)}"
            )

    def plot_results(self):
        """Plot detailed results in results tab."""
        if not self.results:
            return

        self.fig_results.clear()

        spec = self.spectrogram
        band_power = spec.get_band_power(500, 950)
        times = spec.times
        detection = self.results.detection
        metrics = self.results.get_summary_metrics()

        # Create 3 subplots
        ax1 = self.fig_results.add_subplot(311)
        ax2 = self.fig_results.add_subplot(312)
        ax3 = self.fig_results.add_subplot(313)

        # Configure light theme for publication export (white background, black text)
        for ax in [ax1, ax2, ax3]:
            ax.set_facecolor('white')
            ax.tick_params(colors='black', which='both')
            ax.xaxis.label.set_color('black')
            ax.yaxis.label.set_color('black')
            ax.title.set_color('black')
            for spine in ax.spines.values():
                spine.set_color('black')

        # Plot 1: Band power with threshold (blue for light theme)
        ax1.plot(times, band_power, 'b-', linewidth=0.8, alpha=0.7)
        ax1.axhline(y=detection.threshold, color='r', linestyle='--',
                   linewidth=2, label=f'Threshold ({detection.threshold:.1f} dB)')
        ax1.set_ylabel('Power (dB)', fontsize=10)
        ax1.set_title('Bite Frequency Band Power (500-950 Hz)', fontsize=12, fontweight='bold')
        ax1.legend(fontsize=9)
        ax1.grid(True, alpha=0.3)
        ax1.set_xlim([0, times[-1]])

        # Plot 2: Ethogram with colored bars
        ax2.set_ylabel('Feeding', fontsize=10)
        ax2.set_title('Feeding Ethogram', fontsize=12, fontweight='bold')
        ax2.set_ylim([0, 1])

        # Standardized color scheme from colors module
        colors = get_all_colors('matplotlib')
        for bout in detection.bouts:
            color = colors.get(bout.label.name, 'blue')
            ax2.barh(0.5, bout.duration, left=bout.start_time, height=0.8,
                    color=color, alpha=0.7, edgecolor='black', linewidth=0.5)

        ax2.set_yticks([])
        ax2.grid(True, alpha=0.3, axis='x')
        ax2.set_xlim([0, times[-1]])

        # Plot 3: Metrics bar chart
        behaviors = []
        n_events = []
        durations = []

        for behavior, data in metrics.items():
            if behavior != 'COMBINED' and data['n_events'] > 0:
                behaviors.append(behavior)
                n_events.append(data['n_events'])
                durations.append(data['total_duration_s'])

        if behaviors:
            x_pos = range(len(behaviors))
            # Use standardized colors from color scheme
            bar_colors = [colors.get(behavior, 'gray') for behavior in behaviors]
            ax3.bar(x_pos, durations, color=bar_colors, alpha=0.9, edgecolor='black')
            ax3.set_xticks(x_pos)
            ax3.set_xticklabels(behaviors, color='black')
            ax3.set_ylabel('Total Duration (s)', fontsize=10)
            ax3.set_title('Feeding Duration by Behavior Type', fontsize=12, fontweight='bold')
            ax3.grid(True, alpha=0.3, axis='y')

            # Add value labels on bars (black text for light theme)
            for i, (dur, n) in enumerate(zip(durations, n_events)):
                ax3.text(i, dur, f'{dur:.1f}s\n({n} events)',
                        ha='center', va='bottom', fontsize=8, fontweight='bold', color='black')

        self.fig_results.tight_layout()
        self.canvas_results.draw()

    def run_trajectory(self):
        """Run trajectory analysis with interactive calibration."""
        if not self.video_file:
            QMessageBox.critical(self, "Error",
                "Please load a video file first (Tab 2)!")
            return

        # Check if detection has been run (Matrix_Data available)
        has_detection = self.matrix_data is not None
        if not has_detection:
            reply = QMessageBox.question(
                self, "No Detection Data",
                "No feeding detection data (Matrix_Data) available.\n\n"
                "It's recommended to run Full Pipeline (Tab 3) first\n"
                "to get ground truth feeding events for comparison.\n\n"
                "Continue anyway?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No
            )
            if reply == QMessageBox.No:
                self.log("Trajectory analysis cancelled - no detection data")
                return
        else:
            self.log(f"✓ Matrix_Data available: {len(self.matrix_data)} feeding events")

        # Check if ROIs are defined (optional but recommended)
        has_rois = self.roi_chow_coords is not None or self.roi_hfd_coords is not None
        if not has_rois:
            reply = QMessageBox.question(
                self, "No ROIs Defined",
                "No ROIs (CHOW/HFD zones) are defined in Tab 3.\n\n"
                "ROIs are needed for interaction analysis.\n\n"
                "Continue anyway?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No
            )
            if reply == QMessageBox.No:
                self.log("Trajectory analysis cancelled - no ROIs defined")
                return
        else:
            num_rois = sum([self.roi_chow_coords is not None, self.roi_hfd_coords is not None])
            self.log(f"✓ ROIs defined: {num_rois} zone(s)")

        try:
            # Get selected tracking method
            method = self.combo_tracking.currentText()

            self.log("=" * 50)
            self.log(f"Starting Trajectory Analysis: {method}")
            self.log("=" * 50)

            # Prepare Matrix_Data for tracking (ground truth feeding events)
            matrix_data = self.matrix_data if has_detection else None
            if matrix_data is not None:
                self.log(f"Passing Matrix_Data with {len(matrix_data)} events to tracking")

            # Prepare ROI positions for tracking
            roi_positions = []
            if self.roi_chow_coords:
                roi_positions.append(self.roi_chow_coords)  # [x, y, width, height]
                self.log(f"CHOW ROI: {self.roi_chow_coords}")
            if self.roi_hfd_coords:
                roi_positions.append(self.roi_hfd_coords)  # [x, y, width, height]
                self.log(f"HFD ROI: {self.roi_hfd_coords}")

            # Show calibration dialog based on method
            from calibration_dialog import GMMCalibrationDialog, KalmanCalibrationDialog, AdaptiveCalibrationDialog

            if "GMM" in method:
                self.log("Opening GMM calibration dialog...")
                calib_dialog = GMMCalibrationDialog(self.video_file, self)
                result = calib_dialog.exec_()

                if result != QDialog.Accepted or not calib_dialog.confirmed:
                    self.log("Calibration cancelled by user")
                    return

                params = calib_dialog.get_parameters()
                self.log(f"Calibrated parameters: Learning Rate={params['learning_rate']:.5f}, Min Size={params['min_size']} px, Motion Energy={params['motion_energy_threshold']}")

                # Run GMM tracking with calibrated parameters
                self.log("=" * 50)
                self.log("Running GMM Tracking...")
                self.log("=" * 50)

                from crunchometer.core.tracker import MouseTracker, TrackingMethod
                from qtpy.QtWidgets import QProgressDialog

                # Use motion energy threshold from calibration dialog
                motion_threshold = params['motion_energy_threshold']
                self.log(f"Using motion energy threshold from calibration: {motion_threshold}")

                # Create GMM tracker with calibrated parameters
                tracker = MouseTracker(
                    method=TrackingMethod.GMM,
                    threshold=60,  # Not used by GMM, but keep default
                    min_area=params['min_size'],
                    motion_energy_threshold=motion_threshold,
                    gmm_learning_rate=params['learning_rate'],
                    gmm_num_gaussians=3,
                    gmm_initial_variance=900.0,
                    gmm_background_ratio=0.7
                )

                # Load video
                self.log(f"Loading video: {self.video_file}")
                tracker.load_video(self.video_file)
                self.log("✓ GMM will learn background adaptively (no static background needed)")

                # Add ROIs
                added_rois = []
                if self.roi_chow_coords:
                    x, y, w, h = self.roi_chow_coords
                    tracker.add_roi_from_rect('CHOW', x, y, w, h)
                    added_rois.append(f"CHOW ({x}, {y}, {w}x{h})")
                    self.log(f"✓ Added CHOW ROI: ({x}, {y}, {w}, {h})")

                if self.roi_hfd_coords:
                    x, y, w, h = self.roi_hfd_coords
                    tracker.add_roi_from_rect('HFD', x, y, w, h)
                    added_rois.append(f"HFD ({x}, {y}, {w}x{h})")
                    self.log(f"✓ Added HFD ROI: ({x}, {y}, {w}, {h})")

                if not added_rois:
                    self.log("⚠️ WARNING: No ROIs defined! ROI analysis will be empty.")
                    self.log("   Define ROIs in Tab 3 before running trajectory analysis.")
                else:
                    self.log(f"✓ Total ROIs configured: {len(added_rois)}")

                # Progress dialog
                progress = QProgressDialog("Tracking mouse with GMM...", "Cancel", 0, 100, self)
                progress.setWindowTitle("GMM Tracking")
                progress.setWindowModality(Qt.WindowModal)
                progress.show()

                def update_progress(current, total):
                    percent = int((current / total) * 100)
                    progress.setValue(percent)
                    QApplication.processEvents()
                    if progress.wasCanceled():
                        raise RuntimeError("Tracking cancelled by user")

                # Run GMM tracking
                self.log("GMM tracking started (this may take several minutes)...")
                try:
                    self.trajectory_results = tracker.track(progress_callback=update_progress)
                    progress.close()

                    # Display summary
                    n_frames = len(self.trajectory_results.timestamps)
                    duration = self.trajectory_results.timestamps[-1]
                    mean_velocity = np.mean(self.trajectory_results.velocities)

                    self.log("=" * 50)
                    self.log("✓ GMM TRACKING COMPLETE!")
                    self.log(f"  Frames analyzed: {n_frames}")
                    self.log(f"  Duration: {duration:.2f} seconds")
                    self.log(f"  Mean velocity: {mean_velocity:.2f} pixels/frame")

                    # ROI occupancy summary
                    for roi_name, occupancy in self.trajectory_results.roi_occupancy.items():
                        time_in_roi = self.trajectory_results.get_time_in_roi(roi_name)
                        percent = (time_in_roi / duration) * 100
                        self.log(f"  Time in {roi_name}: {time_in_roi:.1f}s ({percent:.1f}%)")

                    # Feeding events summary (CRITICAL for verifying Motion Energy ROIs threshold)
                    if self.trajectory_results.feeding_events is not None and len(self.trajectory_results.feeding_events) > 0:
                        total_feeding_frames = np.sum(self.trajectory_results.feeding_events)
                        self.log(f"  Feeding events detected: {total_feeding_frames} frames")
                        self.log(f"  (Using Motion Energy ROIs threshold: {motion_threshold})")

                    self.log("=" * 50)

                    summary = f"GMM tracking complete!\n\n"
                    summary += f"Frames analyzed: {n_frames}\n"
                    summary += f"Duration: {duration:.2f} seconds\n"
                    summary += f"Mean velocity: {mean_velocity:.2f} px/frame\n\n"

                    if self.trajectory_results.roi_occupancy:
                        summary += "ROI Occupancy:\n"
                        for roi_name, occupancy in self.trajectory_results.roi_occupancy.items():
                            time_in_roi = self.trajectory_results.get_time_in_roi(roi_name)
                            percent = (time_in_roi / duration) * 100
                            summary += f"  {roi_name}: {time_in_roi:.1f}s ({percent:.1f}%)\n"

                    QMessageBox.information(self, "GMM Tracking Complete", summary)

                    # Auto-save trajectory results to .mat file
                    self.log("Auto-saving trajectory results...")
                    self._save_mat_file()

                except Exception as track_error:
                    progress.close()
                    raise track_error

                finally:
                    tracker.release()

            elif method == "Adaptive":
                self.log("Opening Adaptive calibration dialog...")
                calib_dialog = AdaptiveCalibrationDialog(self.video_file, self)
                result = calib_dialog.exec_()

                if result != QDialog.Accepted or not calib_dialog.confirmed:
                    self.log("Calibration cancelled by user")
                    return

                params = calib_dialog.get_parameters()
                self.log(f"Calibrated parameters: Motion Threshold={params['motion_threshold']}, Darkness Val={params['darkness_val']}, Min Size={params['min_size']} px, Motion Energy={params['motion_energy_threshold']}")

                # Run Adaptive tracking with calibrated parameters
                self.log("=" * 50)
                self.log("Running Adaptive Tracking...")
                self.log("=" * 50)

                from crunchometer.core.tracker import MouseTracker, TrackingMethod
                from qtpy.QtWidgets import QProgressDialog

                # Use motion energy threshold from calibration dialog
                motion_energy_threshold = params['motion_energy_threshold']
                self.log(f"Using motion energy threshold from calibration: {motion_energy_threshold}")

                # Create Adaptive tracker with calibrated parameters
                tracker = MouseTracker(
                    method=TrackingMethod.ADAPTIVE,
                    threshold=60,  # Not used by Adaptive, but keep default
                    min_area=params['min_size'],
                    motion_energy_threshold=motion_energy_threshold,
                    adaptive_motion_threshold=params['motion_threshold'],
                    adaptive_darkness_val=params['darkness_val'],
                    adaptive_min_size=params['min_size'],
                    adaptive_learning_rate=0.005  # MATLAB default
                )

                # Load video
                self.log(f"Loading video: {self.video_file}")
                tracker.load_video(self.video_file)

                # Generate background for Adaptive tracking
                self.log("Generating background model...")
                tracker.generate_background(n_samples=50)
                self.log("✓ Adaptive background generated")

                # Add ROIs
                added_rois = []
                if self.roi_chow_coords:
                    x, y, w, h = self.roi_chow_coords
                    tracker.add_roi_from_rect('CHOW', x, y, w, h)
                    added_rois.append(f"CHOW ({x}, {y}, {w}x{h})")
                    self.log(f"✓ Added CHOW ROI: ({x}, {y}, {w}, {h})")

                if self.roi_hfd_coords:
                    x, y, w, h = self.roi_hfd_coords
                    tracker.add_roi_from_rect('HFD', x, y, w, h)
                    added_rois.append(f"HFD ({x}, {y}, {w}x{h})")
                    self.log(f"✓ Added HFD ROI: ({x}, {y}, {w}, {h})")

                if not added_rois:
                    self.log("⚠️ WARNING: No ROIs defined! ROI analysis will be empty.")
                    self.log("   Define ROIs in Tab 3 before running trajectory analysis.")
                else:
                    self.log(f"✓ Total ROIs configured: {len(added_rois)}")

                # Progress dialog
                progress = QProgressDialog("Tracking mouse with Adaptive...", "Cancel", 0, 100, self)
                progress.setWindowTitle("Adaptive Tracking")
                progress.setWindowModality(Qt.WindowModal)
                progress.show()

                def update_progress(current, total):
                    percent = int((current / total) * 100)
                    progress.setValue(percent)
                    QApplication.processEvents()
                    if progress.wasCanceled():
                        raise RuntimeError("Tracking cancelled by user")

                # Run Adaptive tracking
                self.log("Adaptive tracking started (this may take several minutes)...")
                try:
                    self.trajectory_results = tracker.track(progress_callback=update_progress)
                    progress.close()

                    # Display summary
                    n_frames = len(self.trajectory_results.timestamps)
                    duration = self.trajectory_results.timestamps[-1]
                    mean_velocity = np.mean(self.trajectory_results.velocities)

                    self.log("=" * 50)
                    self.log("✓ ADAPTIVE TRACKING COMPLETE!")
                    self.log(f"  Frames analyzed: {n_frames}")
                    self.log(f"  Duration: {duration:.2f} seconds")
                    self.log(f"  Mean velocity: {mean_velocity:.2f} pixels/frame")

                    # ROI occupancy summary
                    for roi_name, occupancy in self.trajectory_results.roi_occupancy.items():
                        time_in_roi = self.trajectory_results.get_time_in_roi(roi_name)
                        percent = (time_in_roi / duration) * 100
                        self.log(f"  Time in {roi_name}: {time_in_roi:.1f}s ({percent:.1f}%)")

                    # Feeding events summary (CRITICAL for verifying Motion Energy ROIs threshold)
                    if self.trajectory_results.feeding_events is not None and len(self.trajectory_results.feeding_events) > 0:
                        total_feeding_frames = np.sum(self.trajectory_results.feeding_events)
                        self.log(f"  Feeding events detected: {total_feeding_frames} frames")
                        self.log(f"  (Using Motion Energy ROIs threshold: {motion_energy_threshold})")

                    self.log("=" * 50)

                    summary = f"Adaptive tracking complete!\n\n"
                    summary += f"Frames analyzed: {n_frames}\n"
                    summary += f"Duration: {duration:.2f} seconds\n"
                    summary += f"Mean velocity: {mean_velocity:.2f} px/frame\n\n"

                    if self.trajectory_results.roi_occupancy:
                        summary += "ROI Occupancy:\n"
                        for roi_name, occupancy in self.trajectory_results.roi_occupancy.items():
                            time_in_roi = self.trajectory_results.get_time_in_roi(roi_name)
                            percent = (time_in_roi / duration) * 100
                            summary += f"  {roi_name}: {time_in_roi:.1f}s ({percent:.1f}%)\n"

                    QMessageBox.information(self, "Adaptive Tracking Complete", summary)

                    # Auto-save trajectory results to .mat file
                    self.log("Auto-saving trajectory results...")
                    self._save_mat_file()

                except Exception as track_error:
                    progress.close()
                    raise track_error

                finally:
                    tracker.release()

            else:  # Kalman Filter
                self.log("Opening Kalman calibration dialog...")
                calib_dialog = KalmanCalibrationDialog(self.video_file, self)
                result = calib_dialog.exec_()

                if result != QDialog.Accepted or not calib_dialog.confirmed:
                    self.log("Calibration cancelled by user")
                    return

                params = calib_dialog.get_parameters()
                self.log(f"Calibrated parameters: Threshold={params['threshold']}, Noise Filter={params['noise_filter']} px, Motion Energy={params['motion_energy_threshold']}")

                # Run Kalman tracking with calibrated parameters
                self.log("=" * 50)
                self.log("Running Kalman Filter Tracking...")
                self.log("=" * 50)

                from crunchometer.core.tracker import MouseTracker, TrackingMethod
                from qtpy.QtWidgets import QProgressDialog

                # Use motion energy threshold from calibration dialog
                motion_energy_threshold = params['motion_energy_threshold']
                self.log(f"Using motion energy threshold from calibration: {motion_energy_threshold}")

                # Create tracker with calibrated parameters
                tracker = MouseTracker(
                    method=TrackingMethod.KALMAN,
                    threshold=params['threshold'],
                    min_area=params['noise_filter'],
                    motion_energy_threshold=motion_energy_threshold
                )

                # Load video
                self.log(f"Loading video: {self.video_file}")
                tracker.load_video(self.video_file)

                # Generate background
                self.log("Generating background model...")
                tracker.generate_background(n_samples=50)

                # Add ROIs
                added_rois = []
                if self.roi_chow_coords:
                    x, y, w, h = self.roi_chow_coords
                    tracker.add_roi_from_rect('CHOW', x, y, w, h)
                    added_rois.append(f"CHOW ({x}, {y}, {w}x{h})")
                    self.log(f"✓ Added CHOW ROI: ({x}, {y}, {w}, {h})")

                if self.roi_hfd_coords:
                    x, y, w, h = self.roi_hfd_coords
                    tracker.add_roi_from_rect('HFD', x, y, w, h)
                    added_rois.append(f"HFD ({x}, {y}, {w}x{h})")
                    self.log(f"✓ Added HFD ROI: ({x}, {y}, {w}, {h})")

                if not added_rois:
                    self.log("⚠️ WARNING: No ROIs defined! ROI analysis will be empty.")
                    self.log("   Define ROIs in Tab 3 before running trajectory analysis.")
                else:
                    self.log(f"✓ Total ROIs configured: {len(added_rois)}")

                # Progress dialog
                progress = QProgressDialog("Tracking mouse...", "Cancel", 0, 100, self)
                progress.setWindowTitle("Kalman Filter Tracking")
                progress.setWindowModality(Qt.WindowModal)
                progress.show()

                def update_progress(current, total):
                    percent = int((current / total) * 100)
                    progress.setValue(percent)
                    QApplication.processEvents()
                    if progress.wasCanceled():
                        raise RuntimeError("Tracking cancelled by user")

                # Run tracking
                self.log("Tracking started (this may take several minutes)...")
                try:
                    self.trajectory_results = tracker.track(progress_callback=update_progress)
                    progress.close()

                    # Display summary
                    n_frames = len(self.trajectory_results.timestamps)
                    duration = self.trajectory_results.timestamps[-1]
                    mean_velocity = np.mean(self.trajectory_results.velocities)

                    self.log("=" * 50)
                    self.log("✓ TRACKING COMPLETE!")
                    self.log(f"  Frames analyzed: {n_frames}")
                    self.log(f"  Duration: {duration:.2f} seconds")
                    self.log(f"  Mean velocity: {mean_velocity:.2f} pixels/frame")

                    # ROI occupancy summary
                    for roi_name, occupancy in self.trajectory_results.roi_occupancy.items():
                        time_in_roi = self.trajectory_results.get_time_in_roi(roi_name)
                        percent = (time_in_roi / duration) * 100
                        self.log(f"  Time in {roi_name}: {time_in_roi:.1f}s ({percent:.1f}%)")

                    # Feeding events summary (CRITICAL for verifying Motion Energy ROIs threshold)
                    if self.trajectory_results.feeding_events is not None and len(self.trajectory_results.feeding_events) > 0:
                        total_feeding_frames = np.sum(self.trajectory_results.feeding_events)
                        self.log(f"  Feeding events detected: {total_feeding_frames} frames")
                        self.log(f"  (Using Motion Energy ROIs threshold: {motion_energy_threshold})")

                    self.log("=" * 50)

                    summary = f"Kalman tracking complete!\n\n"
                    summary += f"Frames analyzed: {n_frames}\n"
                    summary += f"Duration: {duration:.2f} seconds\n"
                    summary += f"Mean velocity: {mean_velocity:.2f} px/frame\n\n"

                    if self.trajectory_results.roi_occupancy:
                        summary += "ROI Occupancy:\n"
                        for roi_name, occupancy in self.trajectory_results.roi_occupancy.items():
                            time_in_roi = self.trajectory_results.get_time_in_roi(roi_name)
                            percent = (time_in_roi / duration) * 100
                            summary += f"  {roi_name}: {time_in_roi:.1f}s ({percent:.1f}%)\n"

                    QMessageBox.information(self, "Tracking Complete", summary)

                    # Auto-save trajectory results to .mat file
                    self.log("Auto-saving trajectory results...")
                    self._save_mat_file()

                except Exception as track_error:
                    progress.close()
                    raise track_error

                finally:
                    tracker.release()

        except ImportError as e:
            self.log(f"❌ Error importing calibration dialog: {str(e)}")
            QMessageBox.critical(self, "Error",
                f"Failed to load calibration dialog:\n{str(e)}")
        except Exception as e:
            self.log(f"❌ Error: {str(e)}")
            import traceback
            traceback.print_exc()
            QMessageBox.critical(self, "Error",
                f"Trajectory analysis failed:\n{str(e)}")

    def plot_trajectory_popup(self):
        """Plot trajectory visualization in popup window (can be saved from toolbar)."""
        if not self.trajectory_results:
            QMessageBox.warning(self, "No Data",
                "No trajectory data available.\n\nRun trajectory analysis first (Tab 5).")
            return

        try:
            import matplotlib.pyplot as plt

            # CRITICAL: Close all previous figures to prevent caching issues
            plt.close('all')

            self.log("Generating trajectory plot...")

            # Get tracking method from parameters (safely handle non-dict parameters)
            if isinstance(self.trajectory_results.parameters, dict):
                tracking_method = self.trajectory_results.parameters.get('method', 'Unknown')
            else:
                tracking_method = 'Unknown'
            self.log(f"Using trajectory from {tracking_method} method")

            # Create new window for trajectory plot
            fig, ax = plt.subplots(figsize=(10, 8))

            # Get positions (centroids)
            positions = self.trajectory_results.centroids
            n_frames = len(positions)

            # Plot trajectory with time-based colormap
            ax.plot(positions[:, 0], positions[:, 1], 'b-', alpha=0.3, linewidth=0.5)
            scatter = ax.scatter(positions[:, 0], positions[:, 1], c=range(n_frames),
                      cmap='viridis', s=1, alpha=0.5)

            # Plot ROIs if available
            if self.roi_chow_coords:
                from matplotlib.patches import Rectangle
                x, y, w, h = self.roi_chow_coords
                rect = Rectangle((x, y), w, h, linewidth=2,
                               edgecolor='yellow', facecolor='none', label='CHOW')
                ax.add_patch(rect)

            if self.roi_hfd_coords:
                from matplotlib.patches import Rectangle
                x, y, w, h = self.roi_hfd_coords
                rect = Rectangle((x, y), w, h, linewidth=2,
                               edgecolor='red', facecolor='none', label='HFD')
                ax.add_patch(rect)

            ax.set_xlabel('X Position (pixels)', fontsize=12)
            ax.set_ylabel('Y Position (pixels)', fontsize=12)
            ax.set_title(f'Mouse Trajectory ({tracking_method})', fontsize=14, fontweight='bold')
            ax.legend(loc='best')
            ax.set_aspect('equal')
            ax.invert_yaxis()  # Match video coordinate system
            ax.grid(True, alpha=0.3)

            # Add colorbar to show time progression
            cbar = plt.colorbar(scatter, ax=ax, label='Time (frames)')

            plt.tight_layout()

            self.log("✓ Trajectory plot generated - displaying in popup window")
            self.log("   Use the save button in the figure toolbar to save in your preferred format")

            # Show interactive plot window
            plt.show()

            self.log("✓ Plot window closed")

        except Exception as e:
            self.log(f"✗ Error plotting trajectory: {str(e)}")
            QMessageBox.critical(self, "Error", f"Failed to plot trajectory:\n{str(e)}")

    def plot_trajectory(self):
        """Plot static trajectory visualization (legacy method, kept for compatibility)."""
        # Call the new popup version
        self.plot_trajectory_popup()

    def launch_trajectory_explorer(self):
        """Launch interactive trajectory explorer."""
        if not self.trajectory_results:
            QMessageBox.information(self, "Info",
                "No trajectory data available.\n\nRun trajectory analysis first.")
            return

        QMessageBox.information(self, "Explorer",
            "Interactive trajectory explorer will open in a new window.\n\n"
            "(This feature is in development)")

    def calibrate_motion_energy_threshold(self):
        """
        Calibrate motion energy threshold using Matrix_Data as ground truth.
        Shows optimization report and suggests optimal threshold.
        """
        # Validate prerequisites
        if not self.trajectory_results:
            QMessageBox.warning(self, "Missing Data",
                "Please run Trajectory Analysis first (Tab 5)")
            return

        if self.matrix_data is None:
            QMessageBox.warning(self, "Missing Ground Truth",
                "Please run Full Pipeline first (Tab 3) to generate Matrix_Data")
            return

        self.log("Starting motion energy threshold calibration...")

        try:
            from crunchometer.core.threshold_optimizer import (
                ThresholdOptimizer, matrix_data_to_frame_labels
            )

            # Get frame timestamps from trajectory results
            timestamps = self.trajectory_results.timestamps
            n_frames = len(timestamps)

            # Convert Matrix_Data to frame-based ground truth
            self.log("Converting Matrix_Data to frame labels...")
            ground_truth = matrix_data_to_frame_labels(
                self.matrix_data, timestamps, n_frames
            )

            self.log(f"Ground truth: {np.sum(ground_truth)} feeding frames out of {n_frames} total")

            # Get REAL motion energy from trajectory results
            # Use the actual motion energy values calculated during tracking
            if not hasattr(self.trajectory_results, 'roi_motion_energy') or not self.trajectory_results.roi_motion_energy:
                QMessageBox.critical(self, "Missing Motion Energy Data",
                    "Motion energy data not found in trajectory results.\n\n"
                    "Please re-run Trajectory Analysis to capture motion energy values.")
                return

            roi_names = list(self.trajectory_results.roi_motion_energy.keys())

            if not roi_names:
                QMessageBox.warning(self, "No ROIs", "No ROIs defined in trajectory results")
                return

            # Combine motion energy from all ROIs (max energy across ROIs per frame)
            # This captures the strongest feeding signal from either CHOW or HFD
            motion_energy_arrays = [self.trajectory_results.roi_motion_energy[name] for name in roi_names]

            # Use maximum motion energy across all ROIs (feeding in any ROI = feeding frame)
            motion_energy = np.maximum.reduce(motion_energy_arrays)

            self.log(f"Motion energy range: {motion_energy.min():.2f} - {motion_energy.max():.2f}")
            self.log(f"Using real motion energy from {len(roi_names)} ROI(s): {', '.join(roi_names)}")

            # Run optimization
            self.log("Running threshold optimization (grid search)...")
            optimizer = ThresholdOptimizer(motion_energy, ground_truth)

            # Test thresholds from 0.1 to 50
            result = optimizer.optimize(thresholds=np.linspace(0.1, 50.0, 50),
                                       metric='f1_score')

            # Generate and display report
            report = optimizer.generate_report(result)
            self.log("\n" + report)

            # Show in message box
            QMessageBox.information(
                self,
                "Threshold Optimization Complete",
                f"Optimal Threshold: {result['optimal_threshold']:.2f}\n\n"
                f"F1 Score: {result['optimal_metrics'].f1_score:.3f}\n"
                f"Precision: {result['optimal_metrics'].precision:.3f}\n"
                f"Recall: {result['optimal_metrics'].recall:.3f}\n\n"
                f"See log for full report."
            )

            # Optionally: Update tracker threshold automatically
            reply = QMessageBox.question(
                self,
                "Apply Threshold?",
                f"Apply optimal threshold ({result['optimal_threshold']:.2f}) to tracker?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.Yes
            )

            if reply == QMessageBox.Yes:
                # Store for next run (in memory)
                self.optimal_threshold = result['optimal_threshold']
                self.log(f"✓ Optimal threshold saved: {self.optimal_threshold:.2f}")
                self.log("→ This will be used in next Trajectory run")

                # Persist to roi_preferences.json for future sessions
                try:
                    import json
                    roi_prefs_file = Path(__file__).parent / "roi_preferences.json"

                    # Load existing preferences
                    if roi_prefs_file.exists():
                        with open(roi_prefs_file, 'r') as f:
                            prefs = json.load(f)
                    else:
                        prefs = {}

                    # Add optimal threshold
                    prefs['optimal_motion_energy_threshold'] = self.optimal_threshold

                    # Save back to file
                    with open(roi_prefs_file, 'w') as f:
                        json.dump(prefs, f, indent=2)

                    self.log(f"✓ Threshold saved to roi_preferences.json")
                    self.log("→ Will be loaded automatically in future sessions")

                except Exception as save_error:
                    self.log(f"⚠️ Warning: Could not save to roi_preferences.json: {save_error}")
                    # Don't fail calibration if save fails

        except Exception as e:
            self.log(f"❌ Calibration failed: {str(e)}")
            import traceback
            self.log(traceback.format_exc())
            QMessageBox.critical(self, "Calibration Error", str(e))

    def review_snippets(self):
        """Launch Visual Validator to review/correct existing snippets."""
        # Try to find the most recent snippets folder
        if self.video_file:
            video_name = Path(self.video_file).stem
            video_path = Path(self.video_file)
            parent_folder = video_path.parent
            parent_folder_name = parent_folder.name.lower()

            # Determine where snippets would be located
            if 'video' in parent_folder_name:
                search_dir = parent_folder.parent
            else:
                search_dir = parent_folder

            # Look for snippet folders (pattern: Snippets_Threshold_{video_name}, Snippets_SVM_{video_name}, etc.)
            import glob
            snippet_folders = list(search_dir.glob(f"Snippets_*{video_name}*"))

            if snippet_folders:
                # Use the most recently modified folder
                snippets_folder = max(snippet_folders, key=lambda p: p.stat().st_mtime)
                self.log(f"Opening Visual Validator for: {snippets_folder.name}")
                self.launch_visual_validator(snippets_folder)
            else:
                QMessageBox.information(
                    self, "No Snippets Found",
                    f"No snippet folders found for '{video_name}'.\n\n"
                    f"Please run the Full Pipeline first to create snippets."
                )
        else:
            # No video loaded, ask user to select snippets folder manually
            self.log("No video file loaded. Please select snippets folder manually.")
            self.launch_visual_validator(None)

    def create_snippets(self):
        """Create video snippets for each detected event."""
        if not self.results:
            QMessageBox.critical(self, "Error",
                "Please run detection first (Tab 2)!")
            return

        if not self.video_file:
            QMessageBox.critical(self, "Error",
                "Please load video file first (Tab 2)!")
            return

        if not self.audio_file:
            QMessageBox.critical(self, "Error",
                "Please load audio file first (Tab 2)!")
            return

        try:
            self.log("=" * 50)
            self.log("Creating Snippets")
            self.log("=" * 50)

            from snippet_maker import create_snippets_from_detection
            import shutil

            # Get output base name
            video_name = Path(self.video_file).stem
            method = self.combo_method.currentText().split()[0]  # "Threshold", "SVM", etc.

            # Determine snippets folder path (same logic as in snippet_maker)
            video_path = Path(self.video_file)
            parent_folder = video_path.parent
            parent_folder_name = parent_folder.name.lower()

            # Check if parent folder contains "video" to determine output location
            if 'video' in parent_folder_name:
                # Output snippets at same level as Video_Data folder
                output_folder = parent_folder.parent / f"{video_name}_{method}_Snippets"
            else:
                # Output in same directory as video
                output_folder = parent_folder / f"{video_name}_{method}_Snippets"

            # CLEAN previous snippets before creating new ones
            if output_folder.exists():
                self.log(f"🧹 Cleaning previous snippets in: {output_folder}")

                # Remove all .mp4 files from root (uncategorized snippets)
                for snippet_file in output_folder.glob('*.mp4'):
                    snippet_file.unlink()
                    self.log(f"  Removed: {snippet_file.name}")

                # Clean category folders
                categories = ['Artifact', 'Chow', 'HFD', 'Gnawing']
                for category in categories:
                    category_folder = output_folder / category
                    if category_folder.exists():
                        # Remove all video files from category folder
                        video_extensions = ['.mp4', '.avi', '.mov', '.mkv']
                        removed_count = 0
                        for ext in video_extensions:
                            for snippet_file in category_folder.glob(f'*{ext}'):
                                snippet_file.unlink()
                                removed_count += 1

                        if removed_count > 0:
                            self.log(f"  Cleaned {category}: {removed_count} files")

                self.log("✓ Previous snippets cleaned")
            else:
                self.log(f"Creating new snippets folder: {output_folder}")

            self.log(f"Creating snippets for {self.results.detection.n_bouts} bouts...")

            snippets_folder = create_snippets_from_detection(
                self.video_file,
                self.audio_file,
                self.results,
                video_name,
                method
            )

            self.log(f"✓ Snippets created in: {snippets_folder}")
            self.log("=" * 50)

            # Always launch Visual Validator after creating snippets
            self.log("Launching Visual Validator for human validation...")
            self.launch_visual_validator(snippets_folder)

        except ImportError as e:
            QMessageBox.critical(self, "Error",
                f"Could not import snippet_maker module:\n{str(e)}\n\n"
                "Make sure snippet_maker.py is in the same folder.")
        except Exception as e:
            self.log(f"❌ Error: {str(e)}")
            import traceback
            traceback.print_exc()
            QMessageBox.critical(self, "Error",
                f"Failed to create snippets:\n{str(e)}")

    def launch_visual_validator(self, snippets_folder=None):
        """Launch visual validator for human validation."""
        if snippets_folder is None:
            # Ask user to select snippets folder
            from qtpy.QtWidgets import QFileDialog
            snippets_folder = QFileDialog.getExistingDirectory(
                self, "Select Snippets Folder",
                str(Path.cwd())
            )

        # Check if user cancelled or invalid input (returns empty string, False, or None)
        if not snippets_folder or snippets_folder == "" or isinstance(snippets_folder, bool):
            self.log("Visual Validator cancelled by user")
            return

        # Convert to Path object to ensure it's a proper path
        try:
            snippets_folder = Path(snippets_folder)
        except (TypeError, ValueError) as e:
            self.log(f"Invalid snippets folder path: {e}")
            QMessageBox.warning(self, "Invalid Path", "Please select a valid snippets folder.")
            return

        try:
            self.log(f"Launching Visual Validator: {snippets_folder}")

            from visual_validator_optimized import VisualValidator

            # Launch validator as modal dialog
            validator = VisualValidator(str(snippets_folder), parent=self)
            result = validator.exec_()  # Modal execution

            self.log("✓ Visual Validator closed")

            # After validation, reload .mat and update ethogram
            self.log("Reloading session data after validation...")
            try:
                # Find and reload the .mat file
                video_name = Path(self.video_file).stem if self.video_file else None

                if video_name:
                    video_path = Path(self.video_file)
                    parent_folder = video_path.parent
                    parent_folder_name = parent_folder.name.lower()

                    # Determine where .mat file is located
                    if 'video' in parent_folder_name:
                        mat_dir = parent_folder.parent
                    else:
                        mat_dir = parent_folder

                    mat_file = mat_dir / f"{video_name}_short.mat"

                    if mat_file.exists():
                        self.log(f"Reloading: {mat_file.name}")

                        import scipy.io as sio
                        mat_data = sio.loadmat(str(mat_file))

                        if 'Matrix_Data' in mat_data:
                            # Update matrix_data
                            self.matrix_data = mat_data['Matrix_Data']
                            self.log(f"✓ Matrix_Data reloaded: {len(self.matrix_data)} events")

                            # Reconstruct DetectionResult from updated Matrix_Data
                            from crunchometer.core.detection import DetectionResult
                            from crunchometer.core.results import CrunchometerResults

                            # Extract threshold and method from Parameters (like load_session does)
                            threshold = -88.0
                            method = "threshold"

                            if 'Parameters' in mat_data:
                                params = mat_data['Parameters']
                                if isinstance(params, np.ndarray) and params.size > 0:
                                    param_dict = {name: params[name][0, 0].flatten()[0]
                                                for name in params.dtype.names}
                                    threshold = float(param_dict.get('Threshold', -88.0))
                                    method = str(param_dict.get('Method', 'threshold'))
                                    self.log(f"  → Extracted method: {method}")

                            detection_result = DetectionResult.from_matrix(
                                self.matrix_data,
                                threshold=threshold,
                                method=method
                            )

                            # Update results
                            if self.results is None:
                                self.results = CrunchometerResults(
                                    detection=detection_result,
                                    audio_path=self.audio_file if self.audio_file else "",
                                    video_path=self.video_file if self.video_file else "",
                                    parameters={'threshold': threshold, 'method': method}
                                )
                            else:
                                self.results.detection = detection_result

                            self.log(f"✓ Detection reconstructed: {detection_result.n_bouts} bouts")

                            # Update ethogram in Tab 4
                            self.log("Updating Tab 4 ethogram...")
                            self.plot_ethogram(show_dialog=False)
                            self.log("✓ Tab 4 ethogram updated with new classifications")
                        else:
                            self.log("⚠ No Matrix_Data found in .mat file")
                    else:
                        self.log(f"⚠ .mat file not found: {mat_file}")
                else:
                    self.log("⚠ No video loaded, cannot reload .mat file")

            except Exception as e:
                    self.log(f"⚠ Error syncing labels: {str(e)}")

        except ImportError as e:
            QMessageBox.critical(self, "Error",
                f"Could not import visual_validator module:\n{str(e)}\n\n"
                "Make sure visual_validator.py is in the same folder.")
        except Exception as e:
            self.log(f"❌ Error: {str(e)}")
            QMessageBox.critical(self, "Error",
                f"Failed to launch visual validator:\n{str(e)}")


    def on_ethogram_view_changed(self):
        """Handle ethogram view mode change (collapsed vs separated)."""
        # Only re-plot if we have data
        if self.results is not None:
            self.plot_ethogram(show_dialog=False)  # Silent re-plot

    def on_ethogram_duration_changed(self):
        """Handle ethogram duration mode change (session duration vs data duration)."""
        # Only re-plot if we have data
        if self.results is not None:
            self.plot_ethogram(show_dialog=False)  # Silent re-plot

    def plot_ethogram(self, show_dialog=True):
        """Plot ethogram visualization in Tab 4.

        Args:
            show_dialog: Show success dialog (default True). Set False for silent updates.
        """
        if self.results is None:
            QMessageBox.warning(
                self, "No Data",
                "Please run detection first (Tab 2) before plotting ethogram."
            )
            return

        try:
            self.log("Generating ethogram plot in Tab 4...")

            # Clear figure
            self.fig_results.clear()

            # Get detection data
            detection = self.results.detection
            bouts = detection.bouts

            if not bouts:
                QMessageBox.information(self, "No Events", "No feeding events detected.")
                return

            # Get duration based on user preference (checkbox)
            use_session_duration = self.check_use_session_duration.isChecked()

            if use_session_duration:
                # USE SESSION DURATION (from Tab 2 or default)
                # Priority order: session_duration → spectrogram → video_duration → default 7200
                duration = 7200  # Default

                # Priority 1: Check if session_duration is in analysis parameters
                if hasattr(self.results, 'parameters') and self.results.parameters is not None:
                    session_duration = self.results.parameters.get('session_duration')
                    if session_duration is not None and session_duration > 0:
                        duration = session_duration
                        self.log(f"  Using session_duration from analysis parameters: {duration:.1f}s")
                # Priority 2: From spectrogram
                elif hasattr(self, 'spectrogram') and self.spectrogram is not None:
                    duration = self.spectrogram.times[-1]
                    self.log(f"  Using duration from spectrogram: {duration:.1f}s")
                # Priority 3: From video duration
                elif hasattr(self, 'video_duration') and self.video_duration > 0:
                    duration = self.video_duration
                    self.log(f"  Using video_duration: {duration:.1f}s")
                else:
                    self.log(f"  Using default session duration: {duration:.1f}s (2 hours)")

            else:
                # USE ACTUAL DATA DURATION (ends at last event + small buffer)
                # Find max end time from bouts
                max_end_time = max(bout.end_time for bout in bouts)
                duration = max_end_time + 10.0  # Add 10 second buffer after last event
                self.log(f"  Using actual data duration: {duration:.1f}s (last event + 10s buffer)")

            self.log(f"  Ethogram duration: {duration:.1f} seconds ({duration/60:.1f} minutes)")

            # Create figure with 2 subplots: ethogram (top) and cumulative consumption (bottom)
            ax_ethogram = self.fig_results.add_subplot(211)
            ax_cumsum = self.fig_results.add_subplot(212)

            # Configure light theme for publication export (white background, black text)
            for ax in [ax_ethogram, ax_cumsum]:
                ax.set_facecolor('white')
                ax.tick_params(colors='black', which='both')
                ax.xaxis.label.set_color('black')
                ax.yaxis.label.set_color('black')
                ax.title.set_color('black')
                for spine in ax.spines.values():
                    spine.set_color('black')

            # Standardized color scheme from colors module
            # ARTIFACT is excluded (not informative)
            all_colors = get_all_colors('matplotlib')
            colors = {
                'CHOW': all_colors['CHOW'],
                'HFD': all_colors['HFD'],
                'GNAWING': all_colors['GNAWING']
            }

            # Filter out ARTIFACT bouts (not informative for analysis)
            feeding_bouts = [bout for bout in bouts if bout.label.name != 'ARTIFACT']

            # Check view mode: collapsed or separated
            collapsed_view = self.check_ethogram_collapsed.isChecked()

            if collapsed_view:
                # COLLAPSED VIEW: All behaviors on single timeline
                for bout in feeding_bouts:
                    behavior = bout.label.name
                    color = colors.get(behavior, 'blue')

                    ax_ethogram.barh(
                        0.5,  # All on same y-level
                        bout.duration,
                        left=bout.start_time,
                        height=0.8,
                        color=color,
                        alpha=0.7,
                        edgecolor='black',
                        linewidth=0.5
                    )

                # Formatting for collapsed view
                ax_ethogram.set_yticks([0.5])
                ax_ethogram.set_yticklabels(['All Behaviors'])
                ax_ethogram.set_ylabel('Behavior', fontsize=12)
                ax_ethogram.set_title('Ethogram - Feeding Behavior Over Time (Collapsed View)', fontsize=14, fontweight='bold')
                ax_ethogram.set_xlim([0, duration])
                ax_ethogram.set_ylim([0, 1])
                ax_ethogram.grid(True, axis='x', alpha=0.3)

            else:
                # SEPARATED VIEW: Each behavior on own row
                y_positions = {
                    'CHOW': 2,
                    'HFD': 1,
                    'GNAWING': 0
                }

                for bout in feeding_bouts:
                    behavior = bout.label.name
                    color = colors.get(behavior, 'blue')
                    y_pos = y_positions.get(behavior, 0)

                    ax_ethogram.barh(
                        y_pos,
                        bout.duration,
                        left=bout.start_time,
                        height=0.8,
                        color=color,
                        alpha=0.7,
                        edgecolor='black',
                        linewidth=0.5
                    )

                # Formatting for separated view
                ax_ethogram.set_yticks(list(y_positions.values()))
                ax_ethogram.set_yticklabels(list(y_positions.keys()))
                ax_ethogram.set_ylabel('Behavior', fontsize=12)
                ax_ethogram.set_title('Ethogram - Feeding Behavior Over Time (Separated View)', fontsize=14, fontweight='bold')
                ax_ethogram.set_xlim([0, duration])
                ax_ethogram.grid(True, axis='x', alpha=0.3)

            # Add legend with counts (same for both views, excluding ARTIFACT)
            from collections import Counter
            behavior_counts = Counter(bout.label.name for bout in feeding_bouts)

            # Sort behaviors for consistent legend order
            sorted_behaviors = ['CHOW', 'HFD', 'GNAWING']
            legend_labels = [
                f"{behavior} (n={behavior_counts[behavior]})"
                for behavior in sorted_behaviors
                if behavior in behavior_counts
            ]
            legend_handles = [
                plt.Rectangle((0, 0), 1, 1, fc=colors.get(behavior, 'blue'), alpha=0.7)
                for behavior in sorted_behaviors
                if behavior in behavior_counts
            ]

            ax_ethogram.legend(legend_handles, legend_labels, loc='upper right')

            # Remove box (spines) and x-axis labels from ethogram for cleaner look
            ax_ethogram.spines['top'].set_visible(False)
            ax_ethogram.spines['right'].set_visible(False)
            ax_ethogram.spines['bottom'].set_visible(False)
            ax_ethogram.tick_params(axis='x', which='both', bottom=False, labelbottom=False)

            # === CUMULATIVE CONSUMPTION PLOT (bottom subplot) ===
            # Calculate cumulative consumption for CHOW and HFD (exclude GNAWING and ARTIFACT)
            chow_bouts = sorted([b for b in bouts if b.label.name == 'CHOW'], key=lambda x: x.start_time)
            hfd_bouts = sorted([b for b in bouts if b.label.name == 'HFD'], key=lambda x: x.start_time)

            # Initialize cumulative arrays
            chow_times = [0]  # Start at time 0
            chow_cumsum = [0]  # Start at 0 seconds
            hfd_times = [0]
            hfd_cumsum = [0]

            # Calculate CHOW cumulative consumption
            cumulative_chow = 0
            for bout in chow_bouts:
                # Add point at start of bout (same cumsum as before)
                chow_times.append(bout.start_time)
                chow_cumsum.append(cumulative_chow)

                # Add duration to cumsum
                cumulative_chow += bout.duration

                # Add point at end of bout (new cumsum)
                chow_times.append(bout.start_time + bout.duration)
                chow_cumsum.append(cumulative_chow)

            # Add final point at session duration
            chow_times.append(duration)
            chow_cumsum.append(cumulative_chow)

            # Calculate HFD cumulative consumption
            cumulative_hfd = 0
            for bout in hfd_bouts:
                # Add point at start of bout (same cumsum as before)
                hfd_times.append(bout.start_time)
                hfd_cumsum.append(cumulative_hfd)

                # Add duration to cumsum
                cumulative_hfd += bout.duration

                # Add point at end of bout (new cumsum)
                hfd_times.append(bout.start_time + bout.duration)
                hfd_cumsum.append(cumulative_hfd)

            # Add final point at session duration
            hfd_times.append(duration)
            hfd_cumsum.append(cumulative_hfd)

            # Plot cumulative consumption curves
            ax_cumsum.plot(chow_times, chow_cumsum, color='gold', linewidth=2, label=f'CHOW ({cumulative_chow:.1f}s total)', marker='', linestyle='-')
            ax_cumsum.plot(hfd_times, hfd_cumsum, color='orangered', linewidth=2, label=f'HFD ({cumulative_hfd:.1f}s total)', marker='', linestyle='-')

            # Formatting for cumsum plot
            ax_cumsum.set_xlabel('Time (s)', fontsize=12)
            ax_cumsum.set_ylabel('Cumulative Consumption (s)', fontsize=12)
            ax_cumsum.set_title('Cumulative Consumption (CHOW and HFD only)', fontsize=14, fontweight='bold')
            ax_cumsum.set_xlim([0, duration])
            ax_cumsum.set_ylim([0, max(cumulative_chow, cumulative_hfd) * 1.1])  # Add 10% padding
            ax_cumsum.grid(True, alpha=0.3)
            ax_cumsum.legend(loc='upper left')

            # Remove top and right spines for cleaner look (keep bottom and left for axes)
            ax_cumsum.spines['top'].set_visible(False)
            ax_cumsum.spines['right'].set_visible(False)

            self.log(f"  Total cumulative consumption - CHOW: {cumulative_chow:.1f}s, HFD: {cumulative_hfd:.1f}s")

            self.fig_results.tight_layout()
            self.canvas_results.draw()

            # Count artifacts separately
            artifact_count = len([b for b in bouts if b.label.name == 'ARTIFACT'])

            view_mode = "collapsed" if collapsed_view else "separated"
            self.log(f"✓ Ethogram plotted ({view_mode} view): {len(feeding_bouts)} feeding events "
                    f"({artifact_count} artifacts excluded) over {duration:.1f}s")

            if show_dialog:
                QMessageBox.information(
                    self, "Success",
                    f"Ethogram plotted successfully!\n\n"
                    f"Feeding events: {len(feeding_bouts)}\n"
                    f"Artifacts (excluded): {artifact_count}\n"
                    f"Duration: {duration:.1f} seconds\n"
                    f"View mode: {view_mode.capitalize()}"
                )

        except Exception as e:
            self.log(f"✗ Error generating ethogram: {str(e)}")
            QMessageBox.critical(
                self, "Error",
                f"Failed to generate ethogram:\n{str(e)}"
            )

    def plot_interaction_results(self):
        """Plot interaction analysis results."""
        if self.trajectory_results is None:
            QMessageBox.warning(
                self, "No Data",
                "Please run trajectory analysis first before plotting interaction results."
            )
            return

        try:
            from plot_interaction_results import plot_interaction_results
            import matplotlib.pyplot as plt

            # CRITICAL: Close all previous figures to prevent caching issues
            # When user runs tracking multiple times with different Motion Energy ROIs,
            # we need to ensure the new plot reflects the updated feeding_events
            plt.close('all')

            self.log("Generating interaction results plot...")
            # Safely get motion energy threshold from parameters
            if isinstance(self.trajectory_results.parameters, dict):
                me_threshold = self.trajectory_results.parameters.get('motion_energy_threshold', 'unknown')
            else:
                me_threshold = 'unknown'
            self.log(f"Using trajectory results with Motion Energy ROIs threshold: {me_threshold}")

            # Convert TrackingResult object to dictionary format expected by plotter
            results_dict = {
                'time_min': self.trajectory_results.timestamps / 60.0,  # Convert to minutes
                'velocity': self.trajectory_results.velocities if len(self.trajectory_results.velocities) > 0
                            else np.zeros(len(self.trajectory_results.timestamps)),
                'roi_pixels': self.trajectory_results.roi_pixels,
                'roi_interaction': self.trajectory_results.roi_interaction,
                'angles': self.trajectory_results.angles,
                'feeding_events': self.trajectory_results.feeding_events,
                'eccentricity': self.trajectory_results.eccentricity
            }

            # Get detection matrix if available
            detection_matrix = None
            if self.results is not None:
                try:
                    detection_matrix = self.results.detection.to_matrix()
                except:
                    detection_matrix = None

            # Generate plot
            video_name = Path(self.video_file).stem if self.video_file else "Analysis"

            # Generate figure WITHOUT saving (save_path=None)
            fig = plot_interaction_results(
                results_dict,  # Pass converted dictionary instead of TrackingResult object
                matrix_data=detection_matrix,
                video_name=video_name,
                save_path=None  # Don't save yet, just display
            )

            self.log("✓ Interaction plot generated - displaying in popup window")
            self.log("   Use the save button in the figure toolbar to save in your preferred format")

            # Show interactive plot window
            # User can save from the matplotlib toolbar (supports PNG, PDF, SVG, EPS, etc.)
            plt.show()

            self.log("✓ Plot window closed")

        except Exception as e:
            self.log(f"✗ Error plotting interaction results: {str(e)}")
            QMessageBox.critical(
                self, "Error",
                f"Failed to plot interaction results:\n{str(e)}"
            )

    def explore_mouse_trajectory(self):
        """Launch interactive trajectory explorer."""
        if not self.video_file:
            QMessageBox.warning(
                self, "No Video",
                "Please load a video file first (Tab 2)."
            )
            return

        if self.trajectory_results is None:
            QMessageBox.warning(
                self, "No Trajectory Data",
                "Please run trajectory analysis first before exploring."
            )
            return

        try:
            from explore_trajectory import explore_trajectory
            import matplotlib.pyplot as plt

            # CRITICAL: Close all previous figures to prevent caching issues
            plt.close('all')

            self.log("Launching trajectory explorer...")
            # Safely get motion energy threshold from parameters
            if isinstance(self.trajectory_results.parameters, dict):
                me_threshold = self.trajectory_results.parameters.get('motion_energy_threshold', 'unknown')
            else:
                me_threshold = 'unknown'
            self.log(f"Using trajectory results with Motion Energy ROIs threshold: {me_threshold}")

            # Get centroids from trajectory results
            centroids = None
            if hasattr(self.trajectory_results, 'centroids'):
                centroids = self.trajectory_results.centroids
            elif hasattr(self.trajectory_results, 'get'):
                # If it's a dict-like object (legacy support)
                centroids = self.trajectory_results.get('centroids')

            if centroids is None or len(centroids) == 0:
                QMessageBox.warning(
                    self, "No Coordinates",
                    "Mouse coordinates not found in trajectory results.\n"
                    "Please run trajectory analysis first."
                )
                return

            # Get detection matrix if available
            crunch_matrix = None
            if self.results is not None:
                try:
                    crunch_matrix = self.results.detection.to_matrix()
                except:
                    crunch_matrix = None

            # Convert TrackingResult to dict for explore_trajectory
            results_dict = {
                'velocity': self.trajectory_results.velocities,
                'angles': self.trajectory_results.angles,
                'feeding_events': self.trajectory_results.feeding_events,
                'eccentricity': self.trajectory_results.eccentricity,
                'roi_interaction': self.trajectory_results.roi_interaction,
                'roi_pixels': self.trajectory_results.roi_pixels,
            }

            # Prepare ROI coordinates for visualization
            roi_coords = {}
            if self.roi_chow_coords:
                roi_coords['CHOW'] = self.roi_chow_coords
            if self.roi_hfd_coords:
                roi_coords['HFD'] = self.roi_hfd_coords

            # Launch explorer
            self.log("🔍 Opening interactive trajectory explorer...")
            self.log("Close the explorer window when done to return to main app.")

            explore_trajectory(
                video_paths=[self.video_file],
                coordinates=centroids,  # Use centroids from TrackingResult
                crunch_matrix=crunch_matrix,
                results=results_dict,  # Pass dict instead of TrackingResult object
                roi_coords=roi_coords  # Pass ROI coordinates for visualization
            )

            self.log("✓ Trajectory explorer closed")

        except Exception as e:
            self.log(f"✗ Error launching trajectory explorer: {str(e)}")
            QMessageBox.critical(
                self, "Error",
                f"Failed to launch trajectory explorer:\n{str(e)}"
            )


def main():
    """Launch the application."""
    app = QApplication(sys.argv)
    app.setStyle('Fusion')  # Modern look
    window = CrunchometerMasterApp()
    window.show()
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()
