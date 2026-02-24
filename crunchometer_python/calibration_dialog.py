"""
Calibration dialogs for trajectory tracking algorithms.

Provides interactive parameter tuning for:
- GMM (Gaussian Mixture Model) tracking
- Kalman Filter + Background Subtraction tracking

Author: Dr. Ranier Gutierrez & Claude (Anthropic)
"""

import cv2
import numpy as np
from pathlib import Path
from qtpy.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout,
    QLabel, QSlider, QPushButton, QTextEdit, QSizePolicy, QMessageBox
)
from qtpy.QtCore import Qt
from qtpy.QtGui import QPixmap, QImage, QFont
import random


class GMMCalibrationDialog(QDialog):
    """Interactive calibration dialog for GMM tracking parameters."""

    def __init__(self, video_path, parent=None):
        super().__init__(parent)
        self.video_path = video_path
        self.confirmed = False

        # Final calibrated parameters (OPTIMIZED)
        self.learning_rate = 0.0001  # Optimized: balance adaptation vs stability
        self.min_size = 200  # Default min mouse size in pixels
        self.motion_energy_threshold = 1.2  # Default motion energy threshold for feeding detection

        # Video capture and frames
        self.cap = None
        self.current_frame_idx = 0
        self.current_frame_gray = None
        self.bg_preview = None
        self.total_frames = 0

        # GMM detector for preview
        self.gmm_preview = None

        self.init_ui()
        self.load_video()
        self.load_initial_frame()

    def init_ui(self):
        """Initialize user interface."""
        self.setWindowTitle("GMM Tracking Calibration - The Crunchometer")
        self.setModal(True)
        self.resize(1200, 850)

        # Dark theme
        self.setStyleSheet("""
            QDialog {
                background-color: #000000;
                color: #33ff33;
            }
            QLabel {
                color: #33ff33;
                font-family: 'Courier';
            }
            QPushButton {
                background-color: #1a1a1a;
                color: #33ff33;
                border: 1px solid #33ff33;
                padding: 5px;
                font-family: 'Courier';
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #2a2a2a;
            }
            QSlider::groove:horizontal {
                background: #1a1a1a;
                height: 8px;
            }
            QSlider::handle:horizontal {
                background: #33ff33;
                width: 18px;
                margin: -5px 0;
            }
            QTextEdit {
                background-color: #000000;
                color: #33ff33;
                border: 1px solid #33ff33;
                font-family: 'Courier';
            }
        """)

        layout = QVBoxLayout()

        # Header/Title
        header = QLabel("THE CRUNCHOMETER - GMM CALIBRATION")
        header.setFont(QFont('Courier', 18, QFont.Bold))
        header.setAlignment(Qt.AlignCenter)
        header.setStyleSheet("color: #ff9933; background-color: #000000; padding: 10px;")
        layout.addWidget(header)

        # Image panels (Original + Processed)
        panels_layout = QHBoxLayout()

        # Original frame panel
        orig_widget = QVBoxLayout()
        orig_title = QLabel("ORIGINAL FRAME")
        orig_title.setFont(QFont('Courier', 12, QFont.Bold))
        orig_title.setAlignment(Qt.AlignCenter)
        self.label_original = QLabel()
        self.label_original.setMinimumSize(550, 400)
        self.label_original.setScaledContents(True)
        self.label_original.setStyleSheet("border: 2px solid #33ff33;")
        orig_widget.addWidget(orig_title)
        orig_widget.addWidget(self.label_original)
        panels_layout.addLayout(orig_widget)

        # Processed frame panel
        proc_widget = QVBoxLayout()
        proc_title = QLabel("ALGORITHM VISION (GMM)")
        proc_title.setFont(QFont('Courier', 12, QFont.Bold))
        proc_title.setAlignment(Qt.AlignCenter)
        self.label_processed = QLabel()
        self.label_processed.setMinimumSize(550, 400)
        self.label_processed.setScaledContents(True)
        self.label_processed.setStyleSheet("border: 2px solid #33ff33;")
        proc_widget.addWidget(proc_title)
        proc_widget.addWidget(self.label_processed)
        panels_layout.addLayout(proc_widget)

        layout.addLayout(panels_layout)

        # Control panel
        controls_layout = QHBoxLayout()

        # Left: Help text
        help_text = """ALGORITHM: Gaussian Mixture Models (GMM)
========================================
This AI "learns" the background texture.

PARAMETERS GUIDE:
> LEARNING RATE (CRITICAL):
  * LEFT (Low): For freezing/eating.
    Keeps mouse visible when still.
  * RIGHT (High): Adapts fast to light,
    but erases still objects.

> MIN MOUSE SIZE:
  * Filters out small debris/noise.
  * Increase until noise disappears.

> MOTION ENERGY ROIs:
  * Detects feeding/interaction in ROIs.
  * LOWER: Detects subtle movements.
  * HIGHER: Only strong movements count.
  * Default: 1.2 (recommended)."""

        self.help_box = QTextEdit()
        self.help_box.setPlainText(help_text)
        self.help_box.setReadOnly(True)
        self.help_box.setMaximumWidth(400)
        self.help_box.setMaximumHeight(200)
        controls_layout.addWidget(self.help_box)

        # Right: Sliders and buttons
        slider_layout = QGridLayout()

        # Learning Rate slider
        slider_layout.addWidget(QLabel("LEARNING RATE:"), 0, 0)
        self.slider_lr = QSlider(Qt.Horizontal)
        self.slider_lr.setMinimum(1)      # 0.00001
        self.slider_lr.setMaximum(500)    # 0.005
        self.slider_lr.setValue(10)       # 0.0001 OPTIMIZED default
        self.slider_lr.valueChanged.connect(self.on_lr_changed)
        slider_layout.addWidget(self.slider_lr, 0, 1)
        self.label_lr_value = QLabel("0.0001")
        slider_layout.addWidget(self.label_lr_value, 0, 2)

        # Min Size slider
        slider_layout.addWidget(QLabel("MIN MOUSE SIZE (Px):"), 1, 0)
        self.slider_size = QSlider(Qt.Horizontal)
        self.slider_size.setMinimum(10)
        self.slider_size.setMaximum(5000)
        self.slider_size.setValue(200)
        self.slider_size.valueChanged.connect(self.on_size_changed)
        slider_layout.addWidget(self.slider_size, 1, 1)
        self.label_size_value = QLabel("200 px")
        slider_layout.addWidget(self.label_size_value, 1, 2)

        # Motion Energy Threshold slider (for feeding detection)
        slider_layout.addWidget(QLabel("MOTION ENERGY ROIs:"), 2, 0)
        self.slider_motion_energy = QSlider(Qt.Horizontal)
        self.slider_motion_energy.setMinimum(0)  # 0.0
        self.slider_motion_energy.setMaximum(100)  # 10.0
        self.slider_motion_energy.setValue(12)  # 1.2
        self.slider_motion_energy.valueChanged.connect(self.on_motion_energy_changed)
        slider_layout.addWidget(self.slider_motion_energy, 2, 1)
        self.label_motion_energy_value = QLabel("1.2")
        slider_layout.addWidget(self.label_motion_energy_value, 2, 2)

        # Navigation buttons
        nav_layout = QHBoxLayout()
        btn_prev = QPushButton("< PREV")
        btn_prev.clicked.connect(lambda: self.change_frame(-1))
        nav_layout.addWidget(btn_prev)

        btn_next = QPushButton("NEXT >")
        btn_next.clicked.connect(lambda: self.change_frame(1))
        nav_layout.addWidget(btn_next)

        btn_random = QPushButton("RANDOM")
        btn_random.clicked.connect(lambda: self.change_frame(0))
        nav_layout.addWidget(btn_random)

        slider_layout.addLayout(nav_layout, 3, 0, 1, 3)

        # START button
        self.btn_start = QPushButton(">>> START ANALYSIS <<<")
        self.btn_start.setStyleSheet("""
            QPushButton {
                background-color: #003300;
                color: #99ff99;
                font-size: 14px;
                font-weight: bold;
                padding: 15px;
            }
            QPushButton:hover {
                background-color: #004400;
            }
        """)
        self.btn_start.clicked.connect(self.on_start_clicked)
        slider_layout.addWidget(self.btn_start, 4, 0, 1, 3)

        controls_layout.addLayout(slider_layout)
        layout.addLayout(controls_layout)

        self.setLayout(layout)

    def load_video(self):
        """Load video and extract background."""
        self.cap = cv2.VideoCapture(str(self.video_path))
        if not self.cap.isOpened():
            QMessageBox.critical(self, "Error", "Failed to open video file!")
            return

        self.total_frames = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT))
        self.current_frame_idx = self.total_frames // 2  # Start at middle

        # Generate background preview (median of 50 samples)
        num_samples = min(50, self.total_frames)
        sample_indices = np.linspace(0, self.total_frames - 1, num_samples, dtype=int)

        # Get first frame shape
        self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
        ret, frame = self.cap.read()
        if not ret:
            return

        if len(frame.shape) == 3:
            frame_gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        else:
            frame_gray = frame

        height, width = frame_gray.shape
        stack = np.zeros((height, width, num_samples), dtype=np.uint8)

        for i, idx in enumerate(sample_indices):
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
            ret, frame = self.cap.read()
            if ret:
                if len(frame.shape) == 3:
                    frame_gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                else:
                    frame_gray = frame
                stack[:, :, i] = frame_gray

        self.bg_preview = np.median(stack, axis=2).astype(np.uint8)

    def load_initial_frame(self):
        """Load and display the initial frame."""
        self.change_frame(0)  # Load current frame

    def change_frame(self, direction):
        """Change displayed frame.

        Args:
            direction: -1 (prev), 1 (next), 0 (random)
        """
        if direction == 0:
            # Random frame
            self.current_frame_idx = random.randint(0, self.total_frames - 1)
        elif direction == -1:
            # Previous frame
            self.current_frame_idx = max(0, self.current_frame_idx - 1)
        else:
            # Next frame
            self.current_frame_idx = min(self.total_frames - 1, self.current_frame_idx + 1)

        # Load frame
        self.cap.set(cv2.CAP_PROP_POS_FRAMES, self.current_frame_idx)
        ret, frame = self.cap.read()

        if not ret:
            return

        # Convert to grayscale
        if len(frame.shape) == 3:
            self.current_frame_gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        else:
            self.current_frame_gray = frame

        # Display original
        self.display_frame(self.current_frame_gray, self.label_original)

        # Update processed view
        self.update_processed_view()

    def update_processed_view(self):
        """Update the processed (GMM) view with current parameters."""
        if self.current_frame_gray is None:
            return

        # Reinitialize GMM with current learning rate
        self.gmm_preview = cv2.createBackgroundSubtractorMOG2(
            history=50,
            varThreshold=30,
            detectShadows=False
        )
        self.gmm_preview.setBackgroundRatio(0.7)
        self.gmm_preview.setNMixtures(3)

        # Set learning rate
        learning_rate = self.learning_rate

        # Apply GMM to background first (train it)
        if self.bg_preview is not None:
            _ = self.gmm_preview.apply(self.bg_preview, learningRate=learning_rate)

        # Apply to current frame
        mask = self.gmm_preview.apply(self.current_frame_gray, learningRate=learning_rate)

        # Morphological opening
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)

        # Filter by size
        min_size = self.min_size
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        filtered_mask = np.zeros_like(mask)
        for contour in contours:
            if cv2.contourArea(contour) >= min_size:
                cv2.drawContours(filtered_mask, [contour], -1, 255, -1)

        # Display processed
        self.display_frame(filtered_mask, self.label_processed)

    def display_frame(self, frame, label):
        """Display frame in QLabel.

        Args:
            frame: Grayscale frame (numpy array)
            label: QLabel widget to display in
        """
        if frame is None:
            return

        height, width = frame.shape
        bytes_per_line = width

        # Convert to QImage
        q_img = QImage(frame.data, width, height, bytes_per_line, QImage.Format_Grayscale8)

        # Convert to QPixmap and display
        pixmap = QPixmap.fromImage(q_img)
        label.setPixmap(pixmap)

    def on_lr_changed(self, value):
        """Handle learning rate slider change."""
        # Map slider value to learning rate
        # slider: 1-500 -> lr: 0.00001-0.005
        self.learning_rate = value / 100000.0
        self.label_lr_value.setText(f"{self.learning_rate:.5f}")
        self.update_processed_view()

    def on_size_changed(self, value):
        """Handle min size slider change."""
        self.min_size = value
        self.label_size_value.setText(f"{value} px")
        self.update_processed_view()

    def on_motion_energy_changed(self, value):
        """Handle motion energy threshold slider change."""
        # Convert slider value (0-100) to actual threshold (0.0-10.0)
        self.motion_energy_threshold = value / 10.0
        self.label_motion_energy_value.setText(f"{self.motion_energy_threshold:.1f}")

    def on_start_clicked(self):
        """User clicked START - confirm and close."""
        self.confirmed = True
        self.accept()

    def closeEvent(self, event):
        """Clean up on close."""
        if self.cap is not None:
            self.cap.release()
        super().closeEvent(event)

    def get_parameters(self):
        """Get calibrated parameters.

        Returns:
            dict: {'learning_rate': float, 'min_size': int, 'motion_energy_threshold': float}
        """
        return {
            'learning_rate': self.learning_rate,
            'min_size': self.min_size,
            'motion_energy_threshold': self.motion_energy_threshold
        }


class KalmanCalibrationDialog(QDialog):
    """Interactive calibration dialog for Kalman filter tracking parameters."""

    def __init__(self, video_path, parent=None):
        super().__init__(parent)
        self.video_path = video_path
        self.confirmed = False

        # Final calibrated parameters
        self.threshold = 60  # Default background subtraction threshold
        self.noise_filter = 120  # Default min object size in pixels
        self.motion_energy_threshold = 1.2  # Default motion energy threshold for feeding detection

        # Video capture and frames
        self.cap = None
        self.current_frame_idx = 0
        self.current_frame_gray = None
        self.bg = None
        self.total_frames = 0

        self.init_ui()
        self.load_video()
        self.load_initial_frame()

    def init_ui(self):
        """Initialize user interface."""
        self.setWindowTitle("Kalman Filter Calibration - The Crunchometer")
        self.setModal(True)
        self.resize(1200, 850)

        # Dark theme (same as GMM)
        self.setStyleSheet("""
            QDialog {
                background-color: #000000;
                color: #33ff33;
            }
            QLabel {
                color: #33ff33;
                font-family: 'Courier';
            }
            QPushButton {
                background-color: #1a1a1a;
                color: #33ff33;
                border: 1px solid #33ff33;
                padding: 5px;
                font-family: 'Courier';
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #2a2a2a;
            }
            QSlider::groove:horizontal {
                background: #1a1a1a;
                height: 8px;
            }
            QSlider::handle:horizontal {
                background: #33ff33;
                width: 18px;
                margin: -5px 0;
            }
            QTextEdit {
                background-color: #000000;
                color: #33ff33;
                border: 1px solid #33ff33;
                font-family: 'Courier';
            }
        """)

        layout = QVBoxLayout()

        # Header/Title
        header = QLabel("THE CRUNCHOMETER - KALMAN CALIBRATION")
        header.setFont(QFont('Courier', 18, QFont.Bold))
        header.setAlignment(Qt.AlignCenter)
        header.setStyleSheet("color: #ff9933; background-color: #000000; padding: 10px;")
        layout.addWidget(header)

        # Image panels
        panels_layout = QHBoxLayout()

        # Original frame panel
        orig_widget = QVBoxLayout()
        orig_title = QLabel("ORIGINAL FRAME")
        orig_title.setFont(QFont('Courier', 12, QFont.Bold))
        orig_title.setAlignment(Qt.AlignCenter)
        self.label_original = QLabel()
        self.label_original.setMinimumSize(550, 400)
        self.label_original.setScaledContents(True)
        self.label_original.setStyleSheet("border: 2px solid #33ff33;")
        orig_widget.addWidget(orig_title)
        orig_widget.addWidget(self.label_original)
        panels_layout.addLayout(orig_widget)

        # Processed frame panel
        proc_widget = QVBoxLayout()
        proc_title = QLabel("ALGORITHM VISION (BG SUB)")
        proc_title.setFont(QFont('Courier', 12, QFont.Bold))
        proc_title.setAlignment(Qt.AlignCenter)
        self.label_processed = QLabel()
        self.label_processed.setMinimumSize(550, 400)
        self.label_processed.setScaledContents(True)
        self.label_processed.setStyleSheet("border: 2px solid #33ff33;")
        proc_widget.addWidget(proc_title)
        proc_widget.addWidget(self.label_processed)
        panels_layout.addLayout(proc_widget)

        layout.addLayout(panels_layout)

        # Control panel
        controls_layout = QHBoxLayout()

        # Left: Help text
        help_text = """ALGORITHM: Background Subtraction + Kalman
==========================================
Detects motion by subtracting a static background.

PARAMETERS GUIDE:
> THRESHOLD (Sensitivity):
  * LOWER: Detects tiny movements.
  * HIGHER: Ignores shadows/light.
  * Goal: White mouse, Black background.

> NOISE FILTER (Min Size):
  * Removes small white dots (dust).
  * Increase until only the mouse remains.

> MOTION ENERGY ROIs:
  * Detects feeding/interaction in ROIs.
  * LOWER: Detects subtle movements.
  * HIGHER: Only strong movements count.
  * Default: 1.2 (recommended)."""

        self.help_box = QTextEdit()
        self.help_box.setPlainText(help_text)
        self.help_box.setReadOnly(True)
        self.help_box.setMaximumWidth(400)
        self.help_box.setMaximumHeight(200)
        controls_layout.addWidget(self.help_box)

        # Right: Sliders and buttons
        slider_layout = QGridLayout()

        # Threshold slider
        slider_layout.addWidget(QLabel("THRESHOLD:"), 0, 0)
        self.slider_threshold = QSlider(Qt.Horizontal)
        self.slider_threshold.setMinimum(0)
        self.slider_threshold.setMaximum(255)
        self.slider_threshold.setValue(60)
        self.slider_threshold.valueChanged.connect(self.on_threshold_changed)
        slider_layout.addWidget(self.slider_threshold, 0, 1)
        self.label_threshold_value = QLabel("60")
        slider_layout.addWidget(self.label_threshold_value, 0, 2)

        # Noise filter slider
        slider_layout.addWidget(QLabel("NOISE FILTER (Px):"), 1, 0)
        self.slider_noise = QSlider(Qt.Horizontal)
        self.slider_noise.setMinimum(1)
        self.slider_noise.setMaximum(5000)
        self.slider_noise.setValue(120)
        self.slider_noise.valueChanged.connect(self.on_noise_changed)
        slider_layout.addWidget(self.slider_noise, 1, 1)
        self.label_noise_value = QLabel("120 px")
        slider_layout.addWidget(self.label_noise_value, 1, 2)

        # Motion Energy Threshold slider (for feeding detection)
        slider_layout.addWidget(QLabel("MOTION ENERGY ROIs:"), 2, 0)
        self.slider_motion_energy = QSlider(Qt.Horizontal)
        self.slider_motion_energy.setMinimum(0)  # 0.0
        self.slider_motion_energy.setMaximum(100)  # 10.0
        self.slider_motion_energy.setValue(12)  # 1.2
        self.slider_motion_energy.valueChanged.connect(self.on_motion_energy_changed)
        slider_layout.addWidget(self.slider_motion_energy, 2, 1)
        self.label_motion_energy_value = QLabel("1.2")
        slider_layout.addWidget(self.label_motion_energy_value, 2, 2)

        # Navigation buttons
        nav_layout = QHBoxLayout()
        btn_prev = QPushButton("< PREV")
        btn_prev.clicked.connect(lambda: self.change_frame(-50))
        nav_layout.addWidget(btn_prev)

        btn_next = QPushButton("NEXT >")
        btn_next.clicked.connect(lambda: self.change_frame(50))
        nav_layout.addWidget(btn_next)

        btn_random = QPushButton("RANDOM")
        btn_random.clicked.connect(lambda: self.change_frame(0))
        nav_layout.addWidget(btn_random)

        slider_layout.addLayout(nav_layout, 3, 0, 1, 3)

        # START button
        self.btn_start = QPushButton(">>> START ANALYSIS <<<")
        self.btn_start.setStyleSheet("""
            QPushButton {
                background-color: #003300;
                color: #99ff99;
                font-size: 14px;
                font-weight: bold;
                padding: 15px;
            }
            QPushButton:hover {
                background-color: #004400;
            }
        """)
        self.btn_start.clicked.connect(self.on_start_clicked)
        slider_layout.addWidget(self.btn_start, 4, 0, 1, 3)

        controls_layout.addLayout(slider_layout)
        layout.addLayout(controls_layout)

        self.setLayout(layout)

    def load_video(self):
        """Load video and compute static background."""
        self.cap = cv2.VideoCapture(str(self.video_path))
        if not self.cap.isOpened():
            QMessageBox.critical(self, "Error", "Failed to open video file!")
            return

        self.total_frames = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT))
        self.current_frame_idx = self.total_frames // 2  # Start at middle

        # Generate background (median of 50 samples)
        num_samples = min(50, self.total_frames)
        sample_indices = np.linspace(0, self.total_frames - 1, num_samples, dtype=int)

        # Get first frame shape
        self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
        ret, frame = self.cap.read()
        if not ret:
            return

        if len(frame.shape) == 3:
            frame_gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        else:
            frame_gray = frame

        height, width = frame_gray.shape
        stack = np.zeros((height, width, num_samples), dtype=np.uint8)

        for i, idx in enumerate(sample_indices):
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
            ret, frame = self.cap.read()
            if ret:
                if len(frame.shape) == 3:
                    frame_gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                else:
                    frame_gray = frame
                stack[:, :, i] = frame_gray

        self.bg = np.median(stack, axis=2).astype(np.uint8)

    def load_initial_frame(self):
        """Load and display the initial frame."""
        self.change_frame(0)

    def change_frame(self, direction):
        """Change displayed frame.

        Args:
            direction: -50 (prev), 50 (next), 0 (random)
        """
        if direction == 0:
            # Random frame
            self.current_frame_idx = random.randint(0, self.total_frames - 1)
        else:
            # Move by offset
            self.current_frame_idx += direction
            self.current_frame_idx = max(0, min(self.total_frames - 1, self.current_frame_idx))

        # Load frame
        self.cap.set(cv2.CAP_PROP_POS_FRAMES, self.current_frame_idx)
        ret, frame = self.cap.read()

        if not ret:
            return

        # Convert to grayscale
        if len(frame.shape) == 3:
            self.current_frame_gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        else:
            self.current_frame_gray = frame

        # Display original
        self.display_frame(self.current_frame_gray, self.label_original)

        # Update processed view
        self.update_processed_view()

    def update_processed_view(self):
        """Update the processed (background subtraction) view."""
        if self.current_frame_gray is None or self.bg is None:
            return

        # Background subtraction
        diff = cv2.absdiff(self.bg, self.current_frame_gray)

        # Threshold
        _, mask = cv2.threshold(diff, self.threshold, 255, cv2.THRESH_BINARY)

        # Morphological opening
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)

        # Filter by size
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        filtered_mask = np.zeros_like(mask)
        for contour in contours:
            if cv2.contourArea(contour) >= self.noise_filter:
                cv2.drawContours(filtered_mask, [contour], -1, 255, -1)

        # Display processed
        self.display_frame(filtered_mask, self.label_processed)

    def display_frame(self, frame, label):
        """Display frame in QLabel."""
        if frame is None:
            return

        height, width = frame.shape
        bytes_per_line = width

        # Convert to QImage
        q_img = QImage(frame.data, width, height, bytes_per_line, QImage.Format_Grayscale8)

        # Convert to QPixmap and display
        pixmap = QPixmap.fromImage(q_img)
        label.setPixmap(pixmap)

    def on_threshold_changed(self, value):
        """Handle threshold slider change."""
        self.threshold = value
        self.label_threshold_value.setText(str(value))
        self.update_processed_view()

    def on_noise_changed(self, value):
        """Handle noise filter slider change."""
        self.noise_filter = value
        self.label_noise_value.setText(f"{value} px")
        self.update_processed_view()

    def on_motion_energy_changed(self, value):
        """Handle motion energy threshold slider change."""
        # Convert slider value (0-100) to actual threshold (0.0-10.0)
        self.motion_energy_threshold = value / 10.0
        self.label_motion_energy_value.setText(f"{self.motion_energy_threshold:.1f}")

    def on_start_clicked(self):
        """User clicked START - confirm and close."""
        self.confirmed = True
        self.accept()

    def closeEvent(self, event):
        """Clean up on close."""
        if self.cap is not None:
            self.cap.release()
        super().closeEvent(event)

    def get_parameters(self):
        """Get calibrated parameters.

        Returns:
            dict: {'threshold': int, 'noise_filter': int, 'motion_energy_threshold': float}
        """
        return {
            'threshold': self.threshold,
            'noise_filter': self.noise_filter,
            'motion_energy_threshold': self.motion_energy_threshold
        }


class AdaptiveCalibrationDialog(QDialog):
    """Interactive calibration dialog for Adaptive dual-mask tracking parameters."""

    def __init__(self, video_path, parent=None):
        super().__init__(parent)
        self.video_path = video_path
        self.confirmed = False

        # Final calibrated parameters
        self.motion_threshold = 25  # Default motion threshold (0-100)
        self.darkness_val = 80  # Default darkness/green channel threshold (0-255)
        self.min_size = 100  # Default min object size in pixels
        self.motion_energy_threshold = 1.2  # Default motion energy threshold for feeding detection

        # Video capture and frames
        self.cap = None
        self.current_frame_idx = 0
        self.current_frame_bgr = None
        self.bg = None
        self.total_frames = 0

        self.init_ui()
        self.load_video()
        self.load_initial_frame()

    def init_ui(self):
        """Initialize user interface."""
        self.setWindowTitle("Adaptive Calibration - The Crunchometer")
        self.setModal(True)
        self.resize(1200, 850)

        # Dark theme (Matrix-style: black background, green text)
        self.setStyleSheet("""
            QDialog {
                background-color: #000000;
                color: #33ff33;
            }
            QLabel {
                color: #33ff33;
                font-family: 'Courier';
            }
            QPushButton {
                background-color: #1a1a1a;
                color: #33ff33;
                border: 1px solid #33ff33;
                padding: 5px;
                font-family: 'Courier';
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #2a2a2a;
            }
            QSlider::groove:horizontal {
                background: #1a1a1a;
                height: 8px;
            }
            QSlider::handle:horizontal {
                background: #33ff33;
                width: 18px;
                margin: -5px 0;
            }
            QTextEdit {
                background-color: #000000;
                color: #33ff33;
                border: 1px solid #33ff33;
                font-family: 'Courier';
            }
        """)

        layout = QVBoxLayout()

        # Header/Title
        header = QLabel("THE CRUNCHOMETER - ADAPTIVE CALIBRATION")
        header.setFont(QFont('Courier', 18, QFont.Bold))
        header.setAlignment(Qt.AlignCenter)
        header.setStyleSheet("color: #ff9933; background-color: #000000; padding: 10px;")
        layout.addWidget(header)

        # Image panels (Original + Adaptive Fusion)
        panels_layout = QHBoxLayout()

        # Original frame panel
        orig_widget = QVBoxLayout()
        orig_title = QLabel("ORIGINAL FRAME")
        orig_title.setFont(QFont('Courier', 12, QFont.Bold))
        orig_title.setAlignment(Qt.AlignCenter)
        self.label_original = QLabel()
        self.label_original.setMinimumSize(550, 400)
        self.label_original.setScaledContents(True)
        self.label_original.setStyleSheet("border: 2px solid #33ff33;")
        orig_widget.addWidget(orig_title)
        orig_widget.addWidget(self.label_original)
        panels_layout.addLayout(orig_widget)

        # Processed frame panel (Adaptive Fusion)
        proc_widget = QVBoxLayout()
        proc_title = QLabel("ALGORITHM VISION (ADAPTIVE FUSION)")
        proc_title.setFont(QFont('Courier', 12, QFont.Bold))
        proc_title.setAlignment(Qt.AlignCenter)
        self.label_processed = QLabel()
        self.label_processed.setMinimumSize(550, 400)
        self.label_processed.setScaledContents(True)
        self.label_processed.setStyleSheet("border: 2px solid #33ff33;")
        proc_widget.addWidget(proc_title)
        proc_widget.addWidget(self.label_processed)
        panels_layout.addLayout(proc_widget)

        layout.addLayout(panels_layout)

        # Control panel
        controls_layout = QHBoxLayout()

        # Left: Help text
        help_text = """ALGORITHM: Adaptive Dual-Mask Fusion
========================================
Combines motion detection + darkness filtering.

PARAMETERS GUIDE:
> MOTION THRESHOLD (0-100):
  * LOW: Detects subtle movements.
  * HIGH: Only strong motion detected.
  * Controls background subtraction.

> DARKNESS/GREEN (0-255):
  * LOW: Detects darker pixels (shadows).
  * HIGH: Detects only bright pixels.
  * Targets green channel intensity.

> MIN SIZE:
  * Removes small noise/debris.
  * Increase until only mouse remains.

> MOTION ENERGY ROIs:
  * Detects feeding/interaction in ROIs.
  * LOWER: Detects subtle movements.
  * HIGHER: Only strong movements count.
  * Default: 1.2 (recommended)."""

        self.help_box = QTextEdit()
        self.help_box.setPlainText(help_text)
        self.help_box.setReadOnly(True)
        self.help_box.setMaximumWidth(400)
        self.help_box.setMaximumHeight(200)
        controls_layout.addWidget(self.help_box)

        # Right: Sliders and buttons
        slider_layout = QGridLayout()

        # Motion Threshold slider
        slider_layout.addWidget(QLabel("MOTION THRESHOLD:"), 0, 0)
        self.slider_motion = QSlider(Qt.Horizontal)
        self.slider_motion.setMinimum(0)
        self.slider_motion.setMaximum(100)
        self.slider_motion.setValue(25)
        self.slider_motion.valueChanged.connect(self.on_motion_changed)
        slider_layout.addWidget(self.slider_motion, 0, 1)
        self.label_motion_value = QLabel("25")
        slider_layout.addWidget(self.label_motion_value, 0, 2)

        # Darkness/Green slider
        slider_layout.addWidget(QLabel("DARKNESS/GREEN:"), 1, 0)
        self.slider_darkness = QSlider(Qt.Horizontal)
        self.slider_darkness.setMinimum(0)
        self.slider_darkness.setMaximum(255)
        self.slider_darkness.setValue(80)
        self.slider_darkness.valueChanged.connect(self.on_darkness_changed)
        slider_layout.addWidget(self.slider_darkness, 1, 1)
        self.label_darkness_value = QLabel("80")
        slider_layout.addWidget(self.label_darkness_value, 1, 2)

        # Min Size slider
        slider_layout.addWidget(QLabel("MIN SIZE (Px):"), 2, 0)
        self.slider_size = QSlider(Qt.Horizontal)
        self.slider_size.setMinimum(10)
        self.slider_size.setMaximum(5000)
        self.slider_size.setValue(100)
        self.slider_size.valueChanged.connect(self.on_size_changed)
        slider_layout.addWidget(self.slider_size, 2, 1)
        self.label_size_value = QLabel("100 px")
        slider_layout.addWidget(self.label_size_value, 2, 2)

        # Motion Energy Threshold slider (for feeding detection)
        slider_layout.addWidget(QLabel("MOTION ENERGY ROIs:"), 3, 0)
        self.slider_motion_energy = QSlider(Qt.Horizontal)
        self.slider_motion_energy.setMinimum(0)  # 0.0
        self.slider_motion_energy.setMaximum(100)  # 10.0
        self.slider_motion_energy.setValue(12)  # 1.2
        self.slider_motion_energy.valueChanged.connect(self.on_motion_energy_changed)
        slider_layout.addWidget(self.slider_motion_energy, 3, 1)
        self.label_motion_energy_value = QLabel("1.2")
        slider_layout.addWidget(self.label_motion_energy_value, 3, 2)

        # Navigation buttons
        nav_layout = QHBoxLayout()
        btn_prev = QPushButton("< PREV")
        btn_prev.clicked.connect(lambda: self.change_frame(-1))
        nav_layout.addWidget(btn_prev)

        btn_next = QPushButton("NEXT >")
        btn_next.clicked.connect(lambda: self.change_frame(1))
        nav_layout.addWidget(btn_next)

        btn_random = QPushButton("RANDOM")
        btn_random.clicked.connect(lambda: self.change_frame(0))
        nav_layout.addWidget(btn_random)

        slider_layout.addLayout(nav_layout, 4, 0, 1, 3)

        # START button
        self.btn_start = QPushButton(">>> START ANALYSIS <<<")
        self.btn_start.setStyleSheet("""
            QPushButton {
                background-color: #003300;
                color: #99ff99;
                font-size: 14px;
                font-weight: bold;
                padding: 15px;
            }
            QPushButton:hover {
                background-color: #004400;
            }
        """)
        self.btn_start.clicked.connect(self.on_start_clicked)
        slider_layout.addWidget(self.btn_start, 5, 0, 1, 3)

        controls_layout.addLayout(slider_layout)
        layout.addLayout(controls_layout)

        self.setLayout(layout)

    def load_video(self):
        """Load video and compute background using median of 50 frames."""
        self.cap = cv2.VideoCapture(str(self.video_path))
        if not self.cap.isOpened():
            QMessageBox.critical(self, "Error", "Failed to open video file!")
            return

        self.total_frames = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT))
        self.current_frame_idx = self.total_frames // 2  # Start at middle

        # Generate background (median of 50 samples)
        num_samples = min(50, self.total_frames)
        sample_indices = np.linspace(0, self.total_frames - 1, num_samples, dtype=int)

        # Get first frame shape
        self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
        ret, frame = self.cap.read()
        if not ret:
            return

        if len(frame.shape) == 3:
            frame_gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        else:
            frame_gray = frame

        height, width = frame_gray.shape
        stack = np.zeros((height, width, num_samples), dtype=np.uint8)

        for i, idx in enumerate(sample_indices):
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
            ret, frame = self.cap.read()
            if ret:
                if len(frame.shape) == 3:
                    frame_gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                else:
                    frame_gray = frame
                stack[:, :, i] = frame_gray

        self.bg = np.median(stack, axis=2).astype(np.uint8)

    def load_initial_frame(self):
        """Load and display the initial frame."""
        self.change_frame(0)

    def change_frame(self, direction):
        """Change displayed frame.

        Args:
            direction: -1 (prev), 1 (next), 0 (random)
        """
        if direction == 0:
            # Random frame
            self.current_frame_idx = random.randint(0, self.total_frames - 1)
        elif direction == -1:
            # Previous frame
            self.current_frame_idx = max(0, self.current_frame_idx - 1)
        else:
            # Next frame
            self.current_frame_idx = min(self.total_frames - 1, self.current_frame_idx + 1)

        # Load frame
        self.cap.set(cv2.CAP_PROP_POS_FRAMES, self.current_frame_idx)
        ret, frame = self.cap.read()

        if not ret:
            return

        # Store BGR and convert to grayscale
        self.current_frame_bgr = frame
        if len(frame.shape) == 3:
            frame_gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        else:
            frame_gray = frame

        # Display original
        self.display_frame(frame_gray, self.label_original)

        # Update processed view
        self.update_processed_view()

    def update_processed_view(self):
        """Update the processed (Adaptive Fusion) view with current parameters.

        Implements dual-mask fusion:
        - mask_motion = diff > motion_threshold
        - mask_dark = green_channel < darkness_val
        - bin_img = mask_motion AND mask_dark (both required)
        """
        if self.current_frame_bgr is None or self.bg is None:
            return

        # Convert current frame to grayscale
        if len(self.current_frame_bgr.shape) == 3:
            frame_gray = cv2.cvtColor(self.current_frame_bgr, cv2.COLOR_BGR2GRAY)
        else:
            frame_gray = self.current_frame_bgr

        # Motion detection: background subtraction
        diff = cv2.absdiff(self.bg, frame_gray)

        # Convert motion threshold from 0-100 to 0-255 scale
        motion_threshold_scaled = int((self.motion_threshold / 100.0) * 255)
        mask_motion = (diff > motion_threshold_scaled).astype(np.uint8) * 255

        # Darkness detection: green channel threshold
        # Extract green channel from BGR
        if len(self.current_frame_bgr.shape) == 3:
            green_channel = self.current_frame_bgr[:, :, 1]
        else:
            green_channel = frame_gray

        mask_dark = (green_channel < self.darkness_val).astype(np.uint8) * 255

        # Dual-mask fusion: BOTH motion AND darkness required
        bin_img = cv2.bitwise_and(mask_motion, mask_dark)

        # Morphological opening
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        bin_img = cv2.morphologyEx(bin_img, cv2.MORPH_OPEN, kernel)

        # Filter by size
        contours, _ = cv2.findContours(bin_img, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        filtered_mask = np.zeros_like(bin_img)
        for contour in contours:
            if cv2.contourArea(contour) >= self.min_size:
                cv2.drawContours(filtered_mask, [contour], -1, 255, -1)

        # Display processed
        self.display_frame(filtered_mask, self.label_processed)

    def display_frame(self, frame, label):
        """Display frame in QLabel.

        Args:
            frame: Grayscale frame (numpy array)
            label: QLabel widget to display in
        """
        if frame is None:
            return

        height, width = frame.shape
        bytes_per_line = width

        # Convert to QImage
        q_img = QImage(frame.data, width, height, bytes_per_line, QImage.Format_Grayscale8)

        # Convert to QPixmap and display
        pixmap = QPixmap.fromImage(q_img)
        label.setPixmap(pixmap)

    def on_motion_changed(self, value):
        """Handle motion threshold slider change."""
        self.motion_threshold = value
        self.label_motion_value.setText(str(value))
        self.update_processed_view()

    def on_darkness_changed(self, value):
        """Handle darkness/green slider change."""
        self.darkness_val = value
        self.label_darkness_value.setText(str(value))
        self.update_processed_view()

    def on_size_changed(self, value):
        """Handle min size slider change."""
        self.min_size = value
        self.label_size_value.setText(f"{value} px")
        self.update_processed_view()

    def on_motion_energy_changed(self, value):
        """Handle motion energy threshold slider change."""
        # Convert slider value (0-100) to actual threshold (0.0-10.0)
        self.motion_energy_threshold = value / 10.0
        self.label_motion_energy_value.setText(f"{self.motion_energy_threshold:.1f}")

    def on_start_clicked(self):
        """User clicked START - confirm and close."""
        self.confirmed = True
        self.accept()

    def closeEvent(self, event):
        """Clean up on close."""
        if self.cap is not None:
            self.cap.release()
        super().closeEvent(event)

    def get_parameters(self):
        """Get calibrated parameters.

        Returns:
            dict: {'motion_threshold': int, 'darkness_val': int, 'min_size': int, 'motion_energy_threshold': float}
        """
        return {
            'motion_threshold': self.motion_threshold,
            'darkness_val': self.darkness_val,
            'min_size': self.min_size,
            'motion_energy_threshold': self.motion_energy_threshold
        }
