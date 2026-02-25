"""
Explore Mouse Trajectory - Python port of explore_mouse_trajectory_FFmpeg_improved.m
Interactive trajectory exploration with synchronized video, audio, and multi-panel plots.

Author: Ranier Gutiérrez (Python Port)
Version: 28.10 - Added eccentricity plot
"""

import numpy as np
import cv2
import os
from pathlib import Path
from typing import List, Optional, Dict, Any, Tuple
import subprocess
import tempfile
import json
import shutil

from qtpy.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
                             QPushButton, QSlider, QLabel, QFileDialog, QApplication,
                             QMessageBox)
from qtpy.QtCore import Qt, QTimer, Signal
from qtpy.QtGui import QImage, QPixmap

# Audio-only QMediaPlayer (no video output) to avoid 'Internal data stream error'
# on macOS. Used only for live playback audio — recording uses moviepy/soundfile.
try:
    from qtpy.QtMultimedia import QMediaPlayer, QAudioOutput
    from qtpy.QtCore import QUrl
    HAS_AUDIO_PLAYER = True
except ImportError:
    HAS_AUDIO_PLAYER = False

from audio_player import AudioPlayer

import matplotlib
matplotlib.use('QtAgg')
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas
from matplotlib.figure import Figure
from matplotlib.patches import Ellipse
import matplotlib.pyplot as plt

from crunchometer.core.colors import get_color, get_opencv_bgr_color
from app_paths import ffmpeg_path as _get_ffmpeg, subprocess_args as _sp_args


class TrajectoryExplorer(QMainWindow):
    """Interactive mouse trajectory explorer with video playback."""

    def __init__(self,
                 video_paths: List[str],
                 coordinates: np.ndarray,
                 crunch_matrix: Optional[np.ndarray] = None,
                 results: Optional[Dict[str, Any]] = None,
                 roi_coords: Optional[Dict[str, List[int]]] = None):
        """
        Initialize trajectory explorer.

        Args:
            video_paths: List of video file paths
            coordinates: Nx2 array of [x, y] coordinates
            crunch_matrix: Optional Nx6 crunch detection matrix
            results: Optional results dictionary with velocity, angles, feeding, eccentricity
            roi_coords: Optional dict with ROI coordinates {'CHOW': [x,y,w,h], 'HFD': [x,y,w,h]}
        """
        super().__init__()

        self.video_paths = [Path(p) for p in video_paths]
        self.roi_coords = roi_coords if roi_coords else {}
        self.coordinates = coordinates

        # Validate coordinates
        if coordinates.shape[1] != 2:
            raise ValueError("Coordinates must be Nx2 array [X, Y]")

        # Load videos
        self.video_readers = []
        self.fps_list = []
        self.frame_counts = []
        self.video_names = []

        for vpath in self.video_paths:
            cap = cv2.VideoCapture(str(vpath))
            if not cap.isOpened():
                raise ValueError(f"Cannot open video: {vpath}")

            self.video_readers.append(cap)
            self.fps_list.append(cap.get(cv2.CAP_PROP_FPS))
            self.frame_counts.append(int(cap.get(cv2.CAP_PROP_FRAME_COUNT)))
            self.video_names.append(vpath.name)

        self.total_frames = sum(self.frame_counts)
        self.avg_fps = np.mean(self.fps_list)

        # Build frame indices
        self.video_start_indices = np.concatenate([[0], np.cumsum(self.frame_counts)])

        # Time vectors
        self.time_vector_sec = np.arange(self.total_frames) / self.avg_fps
        self.time_vector_min = self.time_vector_sec / 60

        # Process crunch data
        self.has_crunch = crunch_matrix is not None
        self.is_classified = False
        self.crunch_vector = None

        if self.has_crunch:
            self.crunch_vector, self.is_classified = self._process_crunch(crunch_matrix)

        # Process results
        self.has_velocity = False
        self.has_angles = False
        self.has_feeding = False
        self.has_eccentricity = False
        self.has_roi_pixels = False

        self.velocity_vector = None
        self.angles_matrix = None
        self.feeding_matrix = None
        self.eccentricity_vector = None
        self.roi_pixels_matrix = None
        self.max_roi_idx = None

        if results is not None:
            self._process_results(results)

        # Playback state
        self.is_playing = False
        self.current_frame = 0
        self.play_timer = QTimer()
        self.play_timer.timeout.connect(self._play_step)

        # Recording state
        self.is_recording = False
        self.video_writer = None
        self.rec_start_frame = 0
        self.temp_video_path = None
        self.final_output_path = None
        self.frames_written_counter = 0
        self.temp_audio_path = None

        # Load audio for synchronization
        self._load_audio()

        # Initialize audio playback for live playback.
        # Primary: QMediaPlayer (if Qt6 multimedia backend is present)
        # Fallback: AudioPlayer (macOS afplay subprocess, always works)
        self.audio_player = None
        self.audio_output = None
        self._qmedia_functional = False
        # Always create audio fallback - it plays the video file directly via
        # macOS afplay, so it works even if spectrogram audio loading failed.
        self._audio_fallback = AudioPlayer()

        if HAS_AUDIO_PLAYER and self.has_real_audio and AudioPlayer.has_qt_multimedia_backend():
            try:
                self.audio_player = QMediaPlayer()
                self.audio_output = QAudioOutput()
                self.audio_player.setAudioOutput(self.audio_output)
                media_url = QUrl.fromLocalFile(str(self.video_paths[0]))
                self.audio_player.setSource(media_url)
                self._qmedia_functional = True
            except Exception as e:
                print(f"  ⚠ QMediaPlayer init failed: {e}")
                self.audio_player = None
                self.audio_output = None

        # Print audio status summary
        print("\n" + "="*60)
        if self.has_real_audio:
            print("✓ TRAJECTORY EXPLORER READY - AUDIO ENABLED")
            print(f"  Audio samples: {len(self.full_audio_vector)}")
            print(f"  Audio duration: {len(self.full_audio_vector)/self.fs_audio:.1f}s")
            print(f"  Sampling rate: {self.fs_audio} Hz")
            if self.audio_player:
                print("  → Live playback WITH audio")
            print("  → REC button will record WITH audio sync")
        else:
            print("⚠ TRAJECTORY EXPLORER READY - NO AUDIO")
            print("  → Source video(s) have no audio track")
            print("  → REC button will record WITHOUT audio")
        print("="*60 + "\n")

        # Setup UI
        self._setup_ui()
        self._update_frame(0)

    def _load_audio(self):
        """Load audio from video files for synchronization."""
        self.audio_chunks = []
        self.fs_audio = 0
        self.has_real_audio = False  # Track if we have actual audio vs silence

        print("\n=== LOADING AUDIO FOR SYNC ===")
        for i, vpath in enumerate(self.video_paths):
            audio_loaded = False

            # Method 1: Try with moviepy (best for MP4)
            try:
                from moviepy import VideoFileClip
                print(f"  Video {i+1}: Trying moviepy...")
                with VideoFileClip(str(vpath)) as video:
                    if video.audio is not None:
                        audio_array = video.audio.to_soundarray()
                        fs = video.audio.fps

                        if self.fs_audio == 0:
                            self.fs_audio = fs
                            print(f"  ✓ Audio sampling rate: {fs} Hz")
                        elif fs != self.fs_audio:
                            print(f"  ⚠ Sample rate mismatch: {fs} Hz (expected {self.fs_audio} Hz)")

                        # Convert stereo to mono
                        if audio_array.ndim > 1:
                            audio_data = audio_array.mean(axis=1)
                        else:
                            audio_data = audio_array

                        self.audio_chunks.append(audio_data)
                        audio_loaded = True
                        self.has_real_audio = True  # Mark that we have real audio
                        print(f"  ✓ Audio loaded: {len(audio_data)} samples")
                    else:
                        print(f"  ⚠ No audio track in video")
            except ImportError:
                print(f"  ⚠ moviepy not installed, trying alternative method...")
            except Exception as e:
                print(f"  ⚠ moviepy failed: {e}")

            # Method 2: Try with soundfile (for WAV/OGG)
            if not audio_loaded:
                try:
                    import soundfile as sf
                    print(f"  Video {i+1}: Trying soundfile...")
                    audio_data, fs = sf.read(str(vpath))

                    if self.fs_audio == 0:
                        self.fs_audio = fs
                        print(f"  ✓ Audio sampling rate: {fs} Hz")

                    # Convert stereo to mono
                    if audio_data.ndim > 1:
                        audio_data = audio_data.mean(axis=1)

                    self.audio_chunks.append(audio_data)
                    audio_loaded = True
                    self.has_real_audio = True  # Mark that we have real audio
                    print(f"  ✓ Audio loaded: {len(audio_data)} samples")
                except Exception as e:
                    print(f"  ⚠ soundfile failed: {e}")

            # Fallback: Insert silence
            if not audio_loaded:
                print(f"  → Inserting silence for video {i+1}")
                duration_sec = self.frame_counts[i] / self.fps_list[i]
                fs_use = self.fs_audio if self.fs_audio > 0 else 44100
                num_samples = int(duration_sec * fs_use)
                self.audio_chunks.append(np.zeros(num_samples))
                print(f"  ✓ Silence inserted: {num_samples} samples")

        # Default sampling rate if no audio found
        if self.fs_audio == 0:
            self.fs_audio = 44100
            print("  ⚠ No audio found in any video, defaulting to 44100 Hz")

        # Concatenate all audio chunks
        self.full_audio_vector = np.concatenate(self.audio_chunks) if self.audio_chunks else np.array([])

        if self.has_real_audio:
            print(f"  ✓ REAL AUDIO LOADED: {len(self.full_audio_vector)} samples ({len(self.full_audio_vector)/self.fs_audio:.1f} seconds)")
        else:
            print(f"  ⚠ NO REAL AUDIO - Using silence: {len(self.full_audio_vector)} samples")
        print("="*40 + "\n")

    def _process_crunch(self, crunch_matrix: np.ndarray) -> Tuple[np.ndarray, bool]:
        """Process crunch detection matrix."""
        is_classified = crunch_matrix.shape[1] >= 6

        if is_classified:
            # Convert matrix to frame-by-frame vector with labels
            crunch_vector = np.zeros(self.total_frames, dtype=int)
            for event in crunch_matrix:
                start_sec, end_sec = event[0], event[1]
                label = int(event[5])  # Behavior code

                start_frame = int(np.round(start_sec * self.avg_fps))
                end_frame = int(np.round(end_sec * self.avg_fps))

                start_frame = max(0, start_frame)
                end_frame = min(self.total_frames, end_frame)

                if start_frame < end_frame:
                    crunch_vector[start_frame:end_frame] = label

        elif crunch_matrix.shape[1] == 2:
            # Binary timestamps
            crunch_vector = np.zeros(self.total_frames, dtype=int)
            for event in crunch_matrix:
                start_sec, end_sec = event[0], event[1]
                start_frame = int(np.round(start_sec * self.avg_fps))
                end_frame = int(np.round(end_sec * self.avg_fps))

                start_frame = max(0, start_frame)
                end_frame = min(self.total_frames, end_frame)

                if start_frame < end_frame:
                    crunch_vector[start_frame:end_frame] = 1
            is_classified = False

        else:
            # Already a vector
            crunch_vector = crunch_matrix.flatten()
            is_classified = False

        # Sync length
        if len(crunch_vector) < self.total_frames:
            crunch_vector = np.pad(crunch_vector,
                                  (0, self.total_frames - len(crunch_vector)))
        elif len(crunch_vector) > self.total_frames:
            crunch_vector = crunch_vector[:self.total_frames]

        return crunch_vector, is_classified

    def _process_results(self, results: Dict[str, Any]):
        """Extract and process results data."""
        # Convert object to dict if necessary (defensive handling)
        if results is None:
            return

        if hasattr(results, '__dict__') and not isinstance(results, dict):
            # Convert TrackingResult object to dict
            results = {
                'velocity': getattr(results, 'velocities', np.array([])),
                'angles': getattr(results, 'angles', np.array([])),
                'feeding_events': getattr(results, 'feeding_events', np.array([])),
                'eccentricity': getattr(results, 'eccentricity', np.array([])),
                'roi_interaction': getattr(results, 'roi_interaction', np.array([])),
                'roi_pixels': getattr(results, 'roi_pixels', np.array([]))
            }
        elif not isinstance(results, dict):
            # Unknown type, skip
            return

        # Try to get velocity
        if 'velocity' in results:
            self.velocity_vector = self._resize_vector(results['velocity'])
            self.has_velocity = True

        # Try to get angles
        if 'angles' in results:
            self.angles_matrix = self._resize_matrix(results['angles'])
            self.has_angles = True

        # Try to get feeding
        if 'feeding_events' in results:
            self.feeding_matrix = self._resize_matrix(results['feeding_events'])
            self.has_feeding = True

        # Try to get eccentricity
        if 'eccentricity' in results:
            self.eccentricity_vector = self._resize_vector(results['eccentricity'])
            self.has_eccentricity = True

        # Try to get roi_pixels for dominant ROI calculation
        if 'roi_pixels' in results:
            self.roi_pixels_matrix = self._resize_matrix(results['roi_pixels'])
            self.has_roi_pixels = True

            # Calculate dominant ROI per frame (ROI with most pixels)
            # Same logic as plot_interaction_results.py line 119
            if self.roi_pixels_matrix.ndim == 2 and self.roi_pixels_matrix.shape[0] > 0:
                # argmax returns the index of ROI with MOST pixels per frame
                self.max_roi_idx = np.argmax(self.roi_pixels_matrix, axis=1)
                print(f"✓ Calculated dominant ROI per frame: {len(self.max_roi_idx)} frames")
            else:
                # Fallback: all frames have ROI 0 as dominant
                self.max_roi_idx = np.zeros(self.total_frames, dtype=int)
                print("⚠ Using fallback: ROI 0 as dominant for all frames")

    def _resize_vector(self, vec: np.ndarray) -> np.ndarray:
        """Resize vector to match total frames."""
        if vec.ndim > 1:
            vec = vec.flatten()

        if len(vec) < self.total_frames:
            vec = np.pad(vec, (0, self.total_frames - len(vec)))
        elif len(vec) > self.total_frames:
            vec = vec[:self.total_frames]

        return vec

    def _resize_matrix(self, mat: np.ndarray) -> np.ndarray:
        """Resize matrix to match total frames."""
        if mat.ndim == 1:
            mat = mat.reshape(-1, 1)

        if mat.shape[0] < self.total_frames:
            pad_rows = self.total_frames - mat.shape[0]
            mat = np.vstack([mat, np.zeros((pad_rows, mat.shape[1]))])
        elif mat.shape[0] > self.total_frames:
            mat = mat[:self.total_frames]

        return mat

    def _setup_ui(self):
        """Setup user interface."""
        self.setWindowTitle(f'The Crunchometer - Trajectory Explorer v28.10')
        self.setGeometry(100, 100, 1200, 900)

        # Central widget
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)

        # Create matplotlib figure for video and trajectory
        self.fig_video = Figure(figsize=(10, 6))
        self.canvas_video = FigureCanvas(self.fig_video)
        self.ax_video = self.fig_video.add_subplot(111)
        self.ax_video.axis('off')

        # Initialize video display
        first_frame = self._read_frame(0)
        self.img_display = self.ax_video.imshow(first_frame)

        # Trajectory plots
        self.trail_history = self.ax_video.plot([], [], 'r-', alpha=0.3, linewidth=1)[0]
        self.trail_recent = self.ax_video.plot([], [], 'c-', alpha=0.8, linewidth=2.5)[0]
        self.marker = self.ax_video.plot([], [], 'yo', markersize=10,
                                        markeredgecolor='k', markeredgewidth=1.5)[0]

        # Ellipse overlay (for eccentricity)
        self.ellipse_patch = None
        if self.has_eccentricity:
            self.ellipse_patch = Ellipse((0, 0), 0, 0, fill=False,
                                        edgecolor='g', linewidth=2.5)
            self.ax_video.add_patch(self.ellipse_patch)

        self.title_text = self.ax_video.set_title('')

        main_layout.addWidget(self.canvas_video)

        # Create plots panel
        self._create_plots_panel(main_layout)

        # Controls
        controls_layout = QHBoxLayout()

        # Slider
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setMinimum(0)
        self.slider.setMaximum(self.total_frames - 1)
        self.slider.setValue(0)
        self.slider.valueChanged.connect(self._on_slider_change)

        # Buttons
        self.btn_backward_fast = QPushButton('<<')
        self.btn_backward_fast.clicked.connect(lambda: self._step_frame(-100))

        self.btn_backward = QPushButton('<')
        self.btn_backward.clicked.connect(lambda: self._step_frame(-1))

        self.btn_play = QPushButton('▶ Play')
        self.btn_play.clicked.connect(self._toggle_play)
        self.btn_play.setStyleSheet("background-color: #99ff99; color: black; font-weight: bold;")

        self.btn_forward = QPushButton('>')
        self.btn_forward.clicked.connect(lambda: self._step_frame(1))

        self.btn_forward_fast = QPushButton('>>')
        self.btn_forward_fast.clicked.connect(lambda: self._step_frame(100))

        self.btn_record = QPushButton('● Rec')
        self.btn_record.clicked.connect(self._toggle_record)

        controls_layout.addWidget(self.btn_backward_fast)
        controls_layout.addWidget(self.btn_backward)
        controls_layout.addWidget(self.btn_play)
        controls_layout.addWidget(self.btn_forward)
        controls_layout.addWidget(self.btn_forward_fast)
        controls_layout.addWidget(self.btn_record)

        main_layout.addWidget(self.slider)
        main_layout.addLayout(controls_layout)

    def _create_plots_panel(self, parent_layout: QVBoxLayout):
        """Create synchronized data plots."""
        # Create figure for plots
        self.fig_plots = Figure(figsize=(12, 4))
        self.canvas_plots = FigureCanvas(self.fig_plots)

        # Determine number of plots
        plot_list = []

        if self.has_crunch:
            plot_list.append('crunch')
        if self.has_feeding:
            plot_list.append('feeding')
        if self.has_angles:
            plot_list.append('angles')
        if self.has_eccentricity:
            plot_list.append('eccentricity')
        if self.has_velocity:
            plot_list.append('velocity')

        n_plots = len(plot_list)
        if n_plots == 0:
            return  # No plots to show

        # Create subplots
        self.plot_axes = {}
        self.cursor_lines = {}

        for i, plot_type in enumerate(plot_list):
            ax = self.fig_plots.add_subplot(n_plots, 1, i + 1)
            self.plot_axes[plot_type] = ax

            # Plot data
            if plot_type == 'crunch':
                self._plot_crunch(ax)
                self.cursor_lines[plot_type] = ax.axvline(0, color='r', linewidth=2)

            elif plot_type == 'feeding':
                self._plot_feeding(ax)
                self.cursor_lines[plot_type] = ax.axvline(0, color='r', linewidth=1.5)

            elif plot_type == 'angles':
                self._plot_angles(ax)
                self.cursor_lines[plot_type] = ax.axvline(0, color='r', linewidth=1.5)

            elif plot_type == 'eccentricity':
                self._plot_eccentricity(ax)
                self.cursor_lines[plot_type] = ax.axvline(0, color='r', linewidth=1.5)

            elif plot_type == 'velocity':
                self._plot_velocity(ax)
                self.cursor_lines[plot_type] = ax.axvline(0, color='r', linewidth=1.5)

            # Format
            ax.set_xlim([0, self.time_vector_min[-1]])
            ax.grid(True, alpha=0.3)

            # Only show xlabel on bottom plot
            if i < n_plots - 1:
                ax.set_xticklabels([])
            else:
                ax.set_xlabel('Time (min)', fontsize=10)

        self.fig_plots.tight_layout()
        parent_layout.addWidget(self.canvas_plots)

    def _plot_crunch(self, ax: plt.Axes):
        """Plot crunch ethogram."""
        c_chow = [0.85, 0.65, 0.13]
        c_hfd = [0.9, 0.1, 0.1]
        c_gnaw = [0, 0, 0]

        if self.is_classified:
            for code, color in [(1, c_chow), (2, c_hfd), (3, c_gnaw)]:
                mask = self.crunch_vector == code
                self._plot_ethogram_layer(ax, self.time_vector_min, mask, 1, 0.8, color)
        else:
            self._plot_ethogram_layer(ax, self.time_vector_min, self.crunch_vector > 0,
                                     1, 0.8, [0, 0.447, 0.741], alpha=0.6)

        ax.set_ylim([0, 2])
        ax.set_yticks([])
        ax.set_ylabel('Crunch', fontsize=10)

    def _plot_feeding(self, ax: plt.Axes):
        """Plot feeding events with standardized colors."""
        c_chow = get_color('CHOW', 'rgb01')
        c_hfd = get_color('HFD', 'rgb01')
        c_other = [0, 0, 1]  # Blue for other (non-standard)

        colors = [c_chow, c_hfd, c_other]

        for col_idx in range(self.feeding_matrix.shape[1]):
            mask = self.feeding_matrix[:, col_idx].astype(bool)
            color = colors[col_idx] if col_idx < len(colors) else [0.5, 0.5, 0.5]
            self._plot_ethogram_layer(ax, self.time_vector_min, mask, 1, 0.8, color, alpha=0.6)

        ax.set_ylim([0, 2])
        ax.set_yticks([])
        ax.set_ylabel('ROI', fontsize=10)

    def _plot_angles(self, ax: plt.Axes):
        """
        Plot body angles - DOMINANT ROI ONLY.

        Shows only the angle of the dominant ROI at each frame.
        Dominant ROI = ROI with most pixels (interaction intensity).
        Color indicates which ROI is dominant (gold=CHOW, red=HFD).
        """
        # Define ROI colors (same as plot_interaction_results.py)
        c_chow = [0.85, 0.65, 0.13]  # Gold for CHOW (ROI 0)
        c_hfd = [0.9, 0.1, 0.1]      # Red for HFD (ROI 1)

        # Check if we have dominant ROI calculation
        if self.max_roi_idx is None:
            # Fallback: plot all angles (old behavior)
            if self.angles_matrix.shape[1] >= 1:
                angles_chow = self.angles_matrix[:, 0]
                valid_mask = ~np.isnan(angles_chow)
                ax.plot(self.time_vector_min[valid_mask], angles_chow[valid_mask],
                       '.', color=c_chow, markersize=3, label='CHOW', alpha=0.7)

            if self.angles_matrix.shape[1] >= 2:
                angles_hfd = self.angles_matrix[:, 1]
                valid_mask = ~np.isnan(angles_hfd)
                ax.plot(self.time_vector_min[valid_mask], angles_hfd[valid_mask],
                       '.', color=c_hfd, markersize=3, label='HFD', alpha=0.7)

            ax.legend(loc='upper right', fontsize=8)
        else:
            # NEW: Show only dominant ROI angles
            # Extract dominant angles and their colors
            n_frames = len(self.time_vector_min)
            dominant_angles = np.full(n_frames, np.nan)
            dominant_colors = []

            # For each frame, get angle from dominant ROI only
            for i in range(n_frames):
                dominant_roi = self.max_roi_idx[i]  # Which ROI has most pixels

                # Get angle from the dominant ROI column
                if dominant_roi < self.angles_matrix.shape[1]:
                    angle_value = self.angles_matrix[i, dominant_roi]

                    if not np.isnan(angle_value):
                        dominant_angles[i] = angle_value

                        # Color by which ROI is dominant
                        if dominant_roi == 0:  # CHOW dominant
                            dominant_colors.append(c_chow)
                        else:  # HFD dominant (or other ROI)
                            dominant_colors.append(c_hfd)

            # Plot as scatter (colored by dominance)
            valid_mask = ~np.isnan(dominant_angles)

            if np.any(valid_mask):
                valid_times = self.time_vector_min[valid_mask]
                valid_angles = dominant_angles[valid_mask]

                # Use scatter to allow per-point coloring
                ax.scatter(valid_times, valid_angles,
                          c=dominant_colors,
                          s=10,  # Point size
                          alpha=0.7,
                          edgecolors='none')

            # Legend (manual since scatter with list of colors doesn't auto-legend)
            from matplotlib.patches import Patch
            legend_elements = [
                Patch(facecolor=c_chow, label='CHOW dominant'),
                Patch(facecolor=c_hfd, label='HFD dominant')
            ]
            ax.legend(handles=legend_elements, loc='upper right', fontsize=8)

        # Labels and formatting
        ax.set_ylabel('Angle (deg)', fontsize=10)
        ax.set_ylim([-180, 180])
        ax.axhline(0, color='gray', linestyle='--', linewidth=0.5, alpha=0.5)
        ax.grid(True, alpha=0.3)

    def _plot_eccentricity(self, ax: plt.Axes):
        """Plot eccentricity."""
        ax.plot(self.time_vector_min, self.eccentricity_vector,
               color=[0.6, 0.2, 0.8], linewidth=1)
        ax.set_ylabel('Ecc', fontsize=10)
        ax.set_ylim([0, 1])

    def _plot_velocity(self, ax: plt.Axes):
        """Plot velocity."""
        ax.plot(self.time_vector_min, self.velocity_vector,
               color=[0.2, 0.2, 0.2], linewidth=1)
        ax.set_ylabel('Vel (px/fr)', fontsize=10)

        # Auto-adjust Y axis to 99th percentile (avoid outliers)
        max_vel = np.nanpercentile(self.velocity_vector, 99)
        if not np.isnan(max_vel) and max_vel > 0:
            ax.set_ylim([0, max_vel * 1.1])
        else:
            ax.set_ylim([0, 50])  # Fallback if no data

    def _plot_ethogram_layer(self, ax: plt.Axes, t: np.ndarray, signal: np.ndarray,
                            y_pos: float, height: float, color: list, alpha: float = 1.0):
        """Plot ethogram-style bars."""
        from matplotlib.patches import Rectangle

        signal_padded = np.concatenate([[0], signal.astype(int), [0]])
        edges = np.diff(signal_padded)
        starts = np.where(edges == 1)[0]
        stops = np.where(edges == -1)[0] - 1

        for start_idx, stop_idx in zip(starts, stops):
            if stop_idx >= len(t):
                stop_idx = len(t) - 1

            t_start = t[start_idx]
            t_end = t[stop_idx]
            width = t_end - t_start

            rect = Rectangle((t_start, y_pos - height/2), width, height,
                           facecolor=color, edgecolor='none', alpha=alpha)
            ax.add_patch(rect)

    def _read_frame(self, global_frame: int) -> np.ndarray:
        """Read frame from appropriate video."""
        # Find which video this frame belongs to
        video_idx = np.searchsorted(self.video_start_indices[1:], global_frame, side='right')
        local_frame = global_frame - self.video_start_indices[video_idx]

        # Read frame
        cap = self.video_readers[video_idx]
        cap.set(cv2.CAP_PROP_POS_FRAMES, local_frame)
        ret, frame = cap.read()

        if not ret:
            # Return blank frame on error
            return np.zeros((480, 640, 3), dtype=np.uint8)

        # Convert BGR to RGB
        frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        return frame_rgb

    def _draw_rois_on_frame(self, frame: np.ndarray, frame_idx: int) -> np.ndarray:
        """Draw ROI rectangles on frame with interaction highlighting."""
        if not self.roi_coords:
            return frame

        # Make a copy to avoid modifying original
        frame_with_rois = frame.copy()

        # ROI colors (RGB format - frame is already converted to RGB at line 686)
        # Using same colors as angle plots for consistency
        # CHOW: RGB(217, 166, 33) = Gold/mustard
        # HFD: RGB(230, 26, 26) = Red
        roi_colors = {
            'CHOW': (217, 166, 33),  # Gold/mustard (RGB format)
            'HFD': (230, 26, 26)      # Red (RGB format)
        }

        # Check if we have interaction data
        has_interaction = hasattr(self, 'feeding_matrix') and self.feeding_matrix is not None

        for roi_name, coords in self.roi_coords.items():
            if len(coords) != 4:
                continue

            x, y, w, h = coords
            color = roi_colors.get(roi_name, (255, 255, 255))

            # Check if mouse is interacting with this ROI at current frame
            is_interacting = False
            if has_interaction and frame_idx < len(self.feeding_matrix):
                # Get ROI index (0 for CHOW, 1 for HFD typically)
                roi_idx = 0 if roi_name == 'CHOW' else 1
                if roi_idx < self.feeding_matrix.shape[1]:
                    is_interacting = self.feeding_matrix[frame_idx, roi_idx]

            # Change color and thickness if interacting
            if is_interacting:
                color = (0, 255, 0)  # Green when interacting
                thickness = 4
            else:
                thickness = 2

            # Draw rectangle
            cv2.rectangle(frame_with_rois, (x, y), (x + w, y + h), color, thickness)

            # Draw label
            label = roi_name
            if is_interacting:
                label += " [ACTIVE]"

            font = cv2.FONT_HERSHEY_SIMPLEX
            font_scale = 0.6
            font_thickness = 2
            text_size = cv2.getTextSize(label, font, font_scale, font_thickness)[0]

            # Background for text
            text_x, text_y = x, y - 10
            cv2.rectangle(frame_with_rois,
                         (text_x, text_y - text_size[1] - 5),
                         (text_x + text_size[0] + 5, text_y + 5),
                         (0, 0, 0), -1)

            # Text
            cv2.putText(frame_with_rois, label, (text_x, text_y),
                       font, font_scale, color, font_thickness)

        return frame_with_rois

    def _update_frame(self, frame_idx: int):
        """Update all displays for given frame."""
        frame_idx = int(np.clip(frame_idx, 0, self.total_frames - 1))
        self.current_frame = frame_idx

        # Update video
        frame = self._read_frame(frame_idx)

        # Draw ROIs on frame if available
        frame = self._draw_rois_on_frame(frame, frame_idx)

        self.img_display.set_data(frame)

        # Update trajectory
        if frame_idx < len(self.coordinates):
            # Trail history (red, faded)
            frames_10s = int(10 * self.avg_fps)
            start_recent = max(0, frame_idx - frames_10s)

            self.trail_history.set_data(
                self.coordinates[:start_recent, 0],
                self.coordinates[:start_recent, 1]
            )

            # Recent trail (cyan, bright)
            self.trail_recent.set_data(
                self.coordinates[start_recent:frame_idx, 0],
                self.coordinates[start_recent:frame_idx, 1]
            )

            # Current marker
            self.marker.set_data([self.coordinates[frame_idx, 0]],
                                [self.coordinates[frame_idx, 1]])

            # Update ellipse overlay
            if self.ellipse_patch and self.has_eccentricity:
                self._update_ellipse(frame_idx)

        # Update title
        video_idx = np.searchsorted(self.video_start_indices[1:], frame_idx, side='right')
        local_frame = frame_idx - self.video_start_indices[video_idx]
        current_time = local_frame / self.fps_list[video_idx]

        self.title_text.set_text(
            f'File: {self.video_names[video_idx]} | '
            f'Time: {int(current_time//60):02d}:{current_time%60:05.2f} | '
            f'Frame: {local_frame}'
        )

        # Update plot cursors
        current_t_min = self.time_vector_min[frame_idx]
        for cursor in self.cursor_lines.values():
            cursor.set_xdata([current_t_min, current_t_min])

        # Refresh canvases
        self.canvas_video.draw()  # Use draw() instead of draw_idle() for immediate render
        if hasattr(self, 'canvas_plots'):
            self.canvas_plots.draw()

        # Capture frame if recording (AFTER all visual elements are rendered)
        if self.is_recording and self.video_writer is not None:
            self._capture_recording_frame()

    def _capture_recording_frame(self):
        """Capture the complete visualization (video+trajectory+plots) for recording."""
        try:
            # Capture the video canvas with trajectories
            self.canvas_video.draw()
            video_width = int(self.fig_video.get_figwidth() * self.fig_video.dpi)
            video_height = int(self.fig_video.get_figheight() * self.fig_video.dpi)

            # Get the rendered image from video canvas
            video_buf = self.canvas_video.buffer_rgba()
            video_img = np.asarray(video_buf).reshape(video_height, video_width, 4)[:, :, :3]  # RGB

            # Check if we have plots to include
            if hasattr(self, 'canvas_plots') and self.canvas_plots is not None:
                self.canvas_plots.draw()
                plot_width = int(self.fig_plots.get_figwidth() * self.fig_plots.dpi)
                plot_height = int(self.fig_plots.get_figheight() * self.fig_plots.dpi)

                # Get the rendered image from plots canvas
                plot_buf = self.canvas_plots.buffer_rgba()
                plot_img = np.asarray(plot_buf).reshape(plot_height, plot_width, 4)[:, :, :3]  # RGB

                # Resize plot to match video width
                if plot_width != video_width:
                    new_plot_height = int(plot_height * video_width / plot_width)
                    plot_img = cv2.resize(plot_img, (video_width, new_plot_height))

                # Stack vertically: video on top, plots on bottom
                combined_img = np.vstack([video_img, plot_img])
            else:
                combined_img = video_img

            # Convert RGB to BGR for OpenCV VideoWriter
            combined_bgr = cv2.cvtColor(combined_img, cv2.COLOR_RGB2BGR)

            # Resize to match video writer dimensions if needed
            if hasattr(self, 'rec_frame_size'):
                if combined_bgr.shape[:2] != self.rec_frame_size[::-1]:
                    combined_bgr = cv2.resize(combined_bgr, self.rec_frame_size)

            self.video_writer.write(combined_bgr)
            self.frames_written_counter += 1

        except Exception as e:
            print(f"[REC] Warning: Frame capture failed: {e}")

    def _update_ellipse(self, frame_idx: int):
        """Update ellipse overlay based on eccentricity."""
        if frame_idx >= len(self.coordinates):
            self.ellipse_patch.set_visible(False)
            return

        cx, cy = self.coordinates[frame_idx]

        if np.isnan(cx) or np.isnan(cy):
            self.ellipse_patch.set_visible(False)
            return

        # Get eccentricity
        ecc = self.eccentricity_vector[frame_idx]

        # Estimate major axis from velocity
        if self.has_velocity:
            vel = self.velocity_vector[frame_idx]
            major_len = max(20, min(60, 30 + vel * 0.5))
        else:
            major_len = 40

        # Calculate minor axis from eccentricity: b = a * sqrt(1 - e^2)
        if not np.isnan(ecc) and 0 < ecc < 1:
            minor_len = major_len * np.sqrt(1 - ecc**2)
        else:
            minor_len = major_len * 0.6

        # Get orientation from angles
        theta_deg = 0
        if self.has_angles and self.angles_matrix.shape[1] >= 1:
            theta_deg = self.angles_matrix[frame_idx, 0]
            if np.isnan(theta_deg):
                theta_deg = 0

        # Update ellipse
        self.ellipse_patch.set_center((cx, cy))
        self.ellipse_patch.width = major_len
        self.ellipse_patch.height = minor_len
        self.ellipse_patch.angle = theta_deg
        self.ellipse_patch.set_visible(True)

    def _toggle_play(self):
        """Toggle playback (video frames + audio)."""
        if self.is_playing:
            # Pause playback
            self.is_playing = False
            self.play_timer.stop()
            self.btn_play.setText('▶ Play')
            self.btn_play.setStyleSheet("background-color: #99ff99; color: black; font-weight: bold;")
            # Pause audio (preserves position for resume)
            if self._qmedia_functional and self.audio_player:
                self.audio_player.pause()
            elif self._audio_fallback:
                self._audio_fallback.pause()
        else:
            # Start playback
            self.is_playing = True
            interval_ms = int(1000 / self.avg_fps)
            self.play_timer.start(interval_ms)
            self.btn_play.setText('⏸ Pause')
            self.btn_play.setStyleSheet("background-color: #ffcc99; color: black; font-weight: bold;")
            # Start audio from current frame position (synced via ffplay -ss)
            start_sec = self.current_frame / self.avg_fps
            if self._qmedia_functional and self.audio_player:
                pos_ms = int(start_sec * 1000)
                self.audio_player.setPosition(pos_ms)
                self.audio_player.play()
            elif self._audio_fallback and len(self.video_paths) > 0:
                self._audio_fallback.play_from(str(self.video_paths[0]), start_sec)

    def _play_step(self):
        """Step forward during playback.

        When audio is active, the audio player clock is used as the master
        reference so that video frames stay perfectly synchronised with the
        audio track.  Without audio the old frame-increment approach is used.
        """
        # Determine next frame: audio-master or simple increment.
        # When audio is active, use its position as the master clock
        # so video frames stay perfectly synchronised with the audio.
        if self._qmedia_functional and self.audio_player and self.audio_player.state() == QMediaPlayer.PlayingState:
            # QMediaPlayer backend (if Qt6 multimedia plugins present)
            audio_ms = self.audio_player.position()
            next_frame = int(audio_ms / 1000.0 * self.avg_fps)
            next_frame = max(0, min(next_frame, self.total_frames - 1))
        elif self._audio_fallback and self._audio_fallback.is_playing:
            # AudioPlayer/ffplay backend — wall-clock position as master
            audio_sec = self._audio_fallback.position
            next_frame = int(audio_sec * self.avg_fps)
            next_frame = max(0, min(next_frame, self.total_frames - 1))
        else:
            next_frame = self.current_frame + 1

        # Auto-stop at end of video
        if next_frame >= self.total_frames - 1:
            if self._qmedia_functional and self.audio_player:
                self.audio_player.stop()
            if self._audio_fallback:
                self._audio_fallback.stop()
            self._toggle_play()
            return

        # Block signals to avoid triggering _on_slider_change during playback
        self.slider.blockSignals(True)
        self.slider.setValue(next_frame)
        self.slider.blockSignals(False)

        # Manually update frame since signal is blocked
        self._update_frame(next_frame)

    def _step_frame(self, delta: int):
        """Step frame by delta."""
        new_frame = self.current_frame + delta
        new_frame = int(np.clip(new_frame, 0, self.total_frames - 1))
        self.slider.setValue(new_frame)

    def _on_slider_change(self, value: int):
        """Handle slider change and sync audio position."""
        if self.is_playing:
            self._toggle_play()  # Pause if user moves slider

        # Sync audio position when user drags slider
        if self._qmedia_functional and self.audio_player and self.audio_player.state() != QMediaPlayer.StoppedState:
            pos_ms = int(value / self.avg_fps * 1000)
            self.audio_player.setPosition(pos_ms)

        # Stop AudioPlayer — it will restart from the right position on play
        if self._audio_fallback:
            self._audio_fallback.stop()

        self._update_frame(value)

    def _toggle_record(self):
        """Toggle recording."""
        if self.is_recording:
            # Stop recording
            self._stop_recording()
        else:
            # Start recording
            self._start_recording()

    def _start_recording(self):
        """Start recording session."""
        # Suggest saving to parent directory of Video_Data if video is in Video_Data folder
        if self.video_paths:
            video_dir = self.video_paths[0].parent
            video_name = self.video_paths[0].stem
            if video_dir.name == "Video_Data":
                default_dir = str(video_dir.parent)
            else:
                default_dir = str(video_dir)
            default_output = os.path.join(default_dir, f"{video_name}_trajectory_rec.mp4")
        else:
            default_output = "trajectory_recording.mp4"

        # Get output filename
        file_path, _ = QFileDialog.getSaveFileName(
            self, "Save Recording As", default_output, "MP4 Video (*.mp4)"
        )

        if not file_path:
            return

        self.final_output_path = file_path
        self.rec_start_frame = self.current_frame

        # Create temporary paths
        import tempfile
        self.temp_video_path = tempfile.mktemp(suffix='_mute.mp4')
        self.temp_audio_path = tempfile.mktemp(suffix='_cut.wav')

        # Initialize VideoWriter to TEMPORARY file (no audio yet)
        # Calculate combined frame dimensions (video canvas + plots canvas)
        self.canvas_video.draw()
        video_width = int(self.fig_video.get_figwidth() * self.fig_video.dpi)
        video_height = int(self.fig_video.get_figheight() * self.fig_video.dpi)

        total_height = video_height
        if hasattr(self, 'canvas_plots') and self.canvas_plots is not None:
            self.canvas_plots.draw()
            plot_width = int(self.fig_plots.get_figwidth() * self.fig_plots.dpi)
            plot_height = int(self.fig_plots.get_figheight() * self.fig_plots.dpi)
            # Plots will be resized to match video width
            scaled_plot_height = int(plot_height * video_width / plot_width)
            total_height += scaled_plot_height

        w, h = video_width, total_height
        self.rec_frame_size = (w, h)  # Store for resizing if needed

        print(f"[REC] Recording dimensions: {w}x{h} (video: {video_width}x{video_height})")

        # Create VideoWriter with mp4v codec
        fourcc = cv2.VideoWriter_fourcc(*'mp4v')
        self.video_writer = cv2.VideoWriter(
            self.temp_video_path,
            fourcc,
            self.avg_fps,  # Use average FPS initially
            (w, h)
        )

        if not self.video_writer.isOpened():
            QMessageBox.critical(
                self, "Error",
                "Failed to initialize video writer.\nCheck that the file path is valid."
            )
            self.video_writer = None
            return

        # Reset frame counter (critical for sync)
        self.frames_written_counter = 0

        # Start recording
        self.is_recording = True
        self.btn_record.setText('■ Stop')
        self.btn_record.setStyleSheet("background-color: #ff6666")

        # Auto-start playback
        if not self.is_playing:
            self._toggle_play()

        print(f"Recording started. Temp video: {self.temp_video_path}")

    def _stop_recording(self):
        """Stop recording and merge with audio using FFmpeg (MATLAB-style sync)."""
        print("\n" + "="*60)
        print("STOPPING RECORDING...")
        print("="*60)

        self.is_recording = False

        # Auto-stop playback
        if self.is_playing:
            self._toggle_play()

        self.btn_record.setText('Processing...')
        self.btn_record.setEnabled(False)
        QApplication.processEvents()

        # CRITICAL: Release video writer IMMEDIATELY before anything else
        # This must happen outside try-except to prevent crashes
        print("Step 1: Releasing video writer...")
        if self.video_writer is not None:
            try:
                self.video_writer.release()
                self.video_writer = None
                print("✓ Video writer released successfully")
            except Exception as e:
                print(f"✗ Error releasing video writer: {e}")
                self.video_writer = None

        # Force OpenCV cleanup and give it time
        print("Step 2: Forcing cleanup...")
        import gc
        gc.collect()
        import time
        time.sleep(0.1)  # Give OpenCV time to release resources
        print("✓ Cleanup done")

        # Variables for final message (shown outside try-except)
        success = False
        message_title = ""
        message_text = ""
        message_type = "info"  # "info", "error"

        temp_files_to_cleanup = []

        try:
            print("\nStep 3: Processing recording...")

            # Check if temp video was created
            if not os.path.exists(self.temp_video_path):
                raise RuntimeError(f"Temp video file not created: {self.temp_video_path}")

            temp_files_to_cleanup.append(self.temp_video_path)

            rec_end_frame = self.current_frame

            # Calculate frame range
            start_f = min(self.rec_start_frame, rec_end_frame)
            end_f = max(self.rec_start_frame, rec_end_frame)

            print(f"  Frames recorded: {self.frames_written_counter}")
            print(f"  Frame range: {start_f} to {end_f}")
            print(f"  Has real audio: {self.has_real_audio}")

            # Check if we have real audio
            if not self.has_real_audio:
                print(f"\n⚠ WARNING: No real audio - copying video without audio...")
                # Just copy video without audio processing
                import shutil
                shutil.copy(self.temp_video_path, self.final_output_path)
                print(f"✓ Video saved (without audio): {self.final_output_path}")

                # Prepare success message
                success = True
                message_type = "info"
                message_title = "Recording Complete (No Audio)"
                message_text = (
                    f"Video saved successfully!\n\n"
                    f"File: {Path(self.final_output_path).name}\n"
                    f"Frames: {self.frames_written_counter}\n\n"
                    f"⚠ Note: No audio track in source video"
                )
            else:
                # Has audio - proceed with FFmpeg merge
                print(f"\nStep 4: Processing audio...")

                # Convert frame range to audio sample range
                t_start = start_f / self.avg_fps
                t_end = end_f / self.avg_fps

                s_start = int(t_start * self.fs_audio)
                s_end = int(t_end * self.fs_audio)

                # Limit checks
                s_start = max(0, s_start)
                s_end = min(len(self.full_audio_vector), s_end)

                # Extract audio segment
                print(f"  Time range: {t_start:.2f}s to {t_end:.2f}s")
                print(f"  Sample range: {s_start} to {s_end}")
                print(f"  Total audio: {len(self.full_audio_vector)} samples")

                if s_start < s_end and len(self.full_audio_vector) > 0:
                    audio_cut = self.full_audio_vector[s_start:s_end]
                    print(f"  ✓ Extracted {len(audio_cut)} audio samples")
                else:
                    raise RuntimeError("Failed to extract audio segment")

                # Save temporary audio
                print(f"\nStep 5: Saving temp audio...")
                import soundfile as sf
                sf.write(self.temp_audio_path, audio_cut, self.fs_audio)
                print(f"  ✓ Temp audio: {self.temp_audio_path}")
                temp_files_to_cleanup.append(self.temp_audio_path)

                # Verify temp audio file exists
                if not os.path.exists(self.temp_audio_path):
                    raise RuntimeError(f"Failed to create temp audio file")

                # Calculate PERFECT FPS for sync (elastic sync)
                audio_duration = len(audio_cut) / self.fs_audio
                print(f"  Audio duration: {audio_duration:.2f}s")

                if audio_duration > 0 and self.frames_written_counter > 0:
                    perfect_fps = self.frames_written_counter / audio_duration
                    print(f"  Perfect FPS: {perfect_fps:.4f}")
                else:
                    perfect_fps = self.avg_fps
                    print(f"  Using default FPS: {perfect_fps:.2f}")

                # Merge with FFmpeg
                print(f"\nStep 6: FFmpeg merge...")
                ffmpeg_cmd = self._get_ffmpeg_path()

                if not ffmpeg_cmd:
                    raise RuntimeError("FFmpeg not found in system PATH")

                print(f"  ✓ FFmpeg: {ffmpeg_cmd}")

                # Build FFmpeg command
                cmd = [
                    ffmpeg_cmd,
                    '-y',  # Overwrite output
                    '-r', f'{perfect_fps:.4f}',  # Input FPS
                    '-i', self.temp_video_path,  # Input video
                    '-i', self.temp_audio_path,  # Input audio
                    '-c:v', 'libx264',  # Video codec
                    '-preset', 'ultrafast',
                    '-crf', '23',
                    '-c:a', 'aac',  # Audio codec
                    '-b:a', '192k',  # Audio bitrate
                    '-shortest',  # Match shortest stream
                    self.final_output_path
                ]

                print(f"  Running FFmpeg...")
                import subprocess
                result = subprocess.run(cmd, capture_output=True, text=True, **_sp_args())

                if result.returncode == 0:
                    print(f"  ✓ FFmpeg SUCCESS!")
                    # Verify output file was created
                    if os.path.exists(self.final_output_path):
                        file_size = os.path.getsize(self.final_output_path)
                        print(f"  ✓ Output file: {file_size} bytes")

                        # Prepare success message
                        success = True
                        message_type = "info"
                        message_title = "Recording Complete"
                        message_text = (
                            f"Video saved with perfect audio sync!\n\n"
                            f"File: {Path(self.final_output_path).name}\n"
                            f"Frames: {self.frames_written_counter}\n"
                            f"FPS adjusted to: {perfect_fps:.2f}\n"
                            f"Location: {self.final_output_path}"
                        )
                    else:
                        raise RuntimeError("FFmpeg completed but output file not found")
                else:
                    print(f"  ✗ FFmpeg FAILED!")
                    print(f"  Return code: {result.returncode}")
                    print(f"  STDERR: {result.stderr}")
                    raise RuntimeError(f"FFmpeg error (code {result.returncode}):\n{result.stderr[:500]}")

        except Exception as e:
            error_msg = str(e)
            print(f"\n✗ ERROR: {error_msg}")
            import traceback
            traceback.print_exc()

            # Prepare error message
            success = False
            message_type = "error"
            message_title = "Recording Error"
            message_text = (
                f"Failed to process recording:\n\n{error_msg}\n\n"
                f"Check terminal output for details."
            )

        finally:
            # Cleanup temp files (defensive)
            print("\nStep 7: Cleanup temp files...")
            for temp_file in temp_files_to_cleanup:
                try:
                    if os.path.exists(temp_file):
                        os.remove(temp_file)
                        print(f"  ✓ Removed: {Path(temp_file).name}")
                except Exception as e:
                    print(f"  ⚠ Could not remove {Path(temp_file).name}: {e}")

            # Reset button state
            self.btn_record.setText('● Rec')
            self.btn_record.setStyleSheet("")
            self.btn_record.setEnabled(True)
            print("  ✓ Button reset")
            print("="*60 + "\n")

        # Show message dialog OUTSIDE try-except (prevents Qt issues)
        if message_text:
            print(f"Showing dialog: {message_title}")
            if message_type == "info":
                QMessageBox.information(self, message_title, message_text)
            else:
                QMessageBox.critical(self, message_title, message_text)
            print("Dialog closed")


    def _get_ffmpeg_path(self):
        """Find FFmpeg executable using centralized app_paths detection.
        Checks bundled binary first, then system PATH, then platform paths."""
        ff = _get_ffmpeg()
        # Verify it exists (returns bare 'ffmpeg' as fallback)
        if ff != 'ffmpeg' or shutil.which('ffmpeg'):
            return ff
        return None

    def closeEvent(self, event):
        """Clean up on close."""
        # Stop playback
        if self.is_playing:
            self._toggle_play()

        # Stop and release audio players to avoid orphaned audio
        if self._qmedia_functional and self.audio_player and HAS_AUDIO_PLAYER:
            try:
                self.audio_player.stop()
                self.audio_player.setSource(QUrl())  # Release media resource (PyQt6 style)
            except Exception as e:
                print(f"⚠ Error stopping audio player: {e}")
        if self._audio_fallback:
            self._audio_fallback.stop()

        # Stop recording if active (CRITICAL - prevents crash)
        if self.is_recording:
            print("⚠ Recording active during close - stopping...")
            self.is_recording = False
            if self.video_writer is not None:
                try:
                    self.video_writer.release()
                    self.video_writer = None
                    print("✓ Video writer released on close")
                except Exception as e:
                    print(f"⚠ Error releasing video writer: {e}")

        # Close video readers
        for cap in self.video_readers:
            try:
                cap.release()
            except Exception as e:
                print(f"⚠ Error releasing video reader: {e}")

        event.accept()


def explore_trajectory(video_paths: List[str],
                      coordinates: np.ndarray,
                      crunch_matrix: Optional[np.ndarray] = None,
                      results: Optional[Dict[str, Any]] = None,
                      roi_coords: Optional[Dict[str, List[int]]] = None):
    """
    Launch trajectory explorer.

    Args:
        video_paths: List of video file paths
        coordinates: Nx2 array of [x, y] coordinates
        crunch_matrix: Optional crunch detection matrix
        results: Optional results dictionary
        roi_coords: Optional dict with ROI coordinates {'CHOW': [x,y,w,h], 'HFD': [x,y,w,h]}
    """
    app = QApplication.instance()
    if app is None:
        app = QApplication([])

    explorer = TrajectoryExplorer(video_paths, coordinates, crunch_matrix, results, roi_coords)
    explorer.show()

    return app.exec_()


if __name__ == "__main__":
    import sys

    # Test with synthetic data
    if len(sys.argv) > 1:
        video_path = sys.argv[1]

        # Generate synthetic trajectory
        n_frames = 1000
        t = np.linspace(0, 4*np.pi, n_frames)
        x = 320 + 100 * np.cos(t) + np.random.randn(n_frames) * 5
        y = 240 + 100 * np.sin(t) + np.random.randn(n_frames) * 5
        coordinates = np.column_stack([x, y])

        explore_trajectory([video_path], coordinates)
    else:
        print("Usage: python explore_trajectory.py <video_file>")
