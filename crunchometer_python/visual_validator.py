#!/usr/bin/env python3
"""
Visual Validator (Montage) - Human validation of detected bites
Equivalent to TheCrunchometerMontage.m
"""

import sys
from pathlib import Path
import json
import cv2
import shutil
from qtpy.QtWidgets import (QApplication, QDialog, QWidget, QVBoxLayout,
                             QHBoxLayout, QGridLayout, QLabel, QPushButton,
                             QComboBox, QScrollArea, QFrame, QMessageBox,
                             QCheckBox, QSlider, QShortcut)
from qtpy.QtCore import Qt, QSize, Signal, QUrl
from qtpy.QtGui import QPixmap, QImage, QFont, QColor, QPalette, QKeySequence
try:
    from qtpy.QtMultimedia import QMediaPlayer, QAudioOutput
    from qtpy.QtMultimediaWidgets import QVideoWidget
    HAS_MULTIMEDIA = True
except ImportError:
    try:
        from qtpy.QtMultimedia import QMediaPlayer, QAudioOutput
        HAS_MULTIMEDIA = True
        QVideoWidget = None
    except ImportError:
        HAS_MULTIMEDIA = False
        QMediaPlayer = None
        QAudioOutput = None
        QVideoWidget = None
from crunchometer.core.colors import get_qt_stylesheet_color
from app_paths import subprocess_args as _sp_args


class VideoPlayerDialog(QDialog):
    """
    Simple video player dialog with autoplay.

    Features:
    - Autoplay on open (no extra clicks needed)
    - Press SPACE to pause/resume
    - Press ESCAPE or Q to close
    - Auto-advances to end then stays open for review
    """

    def __init__(self, video_path, snippet_number=0, parent=None):
        super().__init__(parent)
        self.video_path = video_path
        self.snippet_number = snippet_number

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

        # Video widget
        self.video_widget = QVideoWidget()
        self.video_widget.setStyleSheet("background-color: black;")
        layout.addWidget(self.video_widget, stretch=1)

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
        self.slider.sliderMoved.connect(self.seek_position)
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

        # Media player
        self.player = QMediaPlayer()
        self.audio_output = QAudioOutput()
        self.player.setAudioOutput(self.audio_output)
        self.player.setVideoOutput(self.video_widget)
        self.player.positionChanged.connect(self.update_position)
        self.player.durationChanged.connect(self.update_duration)
        self.player.stateChanged.connect(self.on_state_changed)

    def setup_shortcuts(self):
        """Setup keyboard shortcuts."""
        QShortcut(QKeySequence(Qt.Key_Space), self, self.toggle_play)
        QShortcut(QKeySequence(Qt.Key_Q), self, self.close)

    def load_video(self):
        """Load and autoplay the video."""
        url = QUrl.fromLocalFile(self.video_path)
        self.player.setSource(url)
        self.player.play()

    def toggle_play(self):
        """Toggle between play and pause."""
        if self.player.state() == QMediaPlayer.PlayingState:
            self.player.pause()
        else:
            self.player.play()

    def on_state_changed(self, state):
        """Update play button icon based on state."""
        if state == QMediaPlayer.PlayingState:
            self.btn_play.setText("⏸")
        else:
            self.btn_play.setText("▶")

    def seek_position(self, position):
        """Seek to position in video."""
        self.player.setPosition(position)

    def update_position(self, position):
        """Update slider and time label."""
        self.slider.setValue(position)
        self.time_label.setText(f"{self.format_time(position)} / {self.format_time(self.player.duration())}")

    def update_duration(self, duration):
        """Update slider range when duration is known."""
        self.slider.setRange(0, duration)

    def format_time(self, ms):
        """Format milliseconds to M:SS."""
        seconds = ms // 1000
        minutes = seconds // 60
        seconds = seconds % 60
        return f"{minutes}:{seconds:02d}"

    def keyPressEvent(self, event):
        """Handle key presses."""
        if event.key() == Qt.Key_Escape:
            self.close()
        else:
            super().keyPressEvent(event)

    def closeEvent(self, event):
        """Clean up player on close."""
        self.player.stop()
        super().closeEvent(event)


class SnippetCard(QFrame):
    """
    Snippet card with hover-to-play video preview.

    Features:
    - Hover over card to auto-play video (no clicks needed!)
    - Mouse leave pauses and shows thumbnail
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
        self.thumbnail_pixmap = None
        self.player = None
        self.is_playing = False

        self.setup_ui()
        self.load_thumbnail()

    def setup_ui(self):
        """Setup card UI with video widget for hover playback."""
        from qtpy.QtWidgets import QStackedWidget

        self.setFrameStyle(QFrame.Box | QFrame.Plain)
        self.setLineWidth(2)
        self.setFixedSize(200, 200)
        self.setCursor(Qt.PointingHandCursor)
        self.setMouseTracking(True)

        layout = QVBoxLayout()
        layout.setContentsMargins(5, 5, 5, 5)
        layout.setSpacing(2)

        # Stacked widget: thumbnail (page 0) / video (page 1)
        self.media_stack = QStackedWidget()
        self.media_stack.setFixedSize(185, 155)

        # Page 0: Thumbnail
        self.thumb_label = QLabel()
        self.thumb_label.setFixedSize(185, 155)
        self.thumb_label.setAlignment(Qt.AlignCenter)
        self.thumb_label.setStyleSheet("background-color: black;")
        self.media_stack.addWidget(self.thumb_label)

        # Page 1: Video widget
        self.video_widget = QVideoWidget()
        self.video_widget.setFixedSize(185, 155)
        self.video_widget.setStyleSheet("background-color: black;")
        self.media_stack.addWidget(self.video_widget)

        self.media_stack.setCurrentIndex(0)
        layout.addWidget(self.media_stack, alignment=Qt.AlignCenter)

        # Index label
        self.index_label = QLabel(f"#{self.index:03d}")
        self.index_label.setAlignment(Qt.AlignCenter)
        self.index_label.setStyleSheet("color: white; font-size: 12px; font-weight: bold;")
        layout.addWidget(self.index_label)

        self.setLayout(layout)
        self.update_style()

    def load_thumbnail(self):
        """Extract first frame as thumbnail."""
        try:
            cap = cv2.VideoCapture(str(self.snippet_file))
            ret, frame = cap.read()
            cap.release()

            if ret:
                frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                h, w, ch = frame_rgb.shape
                bytes_per_line = ch * w
                qt_image = QImage(frame_rgb.data, w, h, bytes_per_line,
                                 QImage.Format_RGB888)
                pixmap = QPixmap.fromImage(qt_image)
                scaled = pixmap.scaled(180, 150, Qt.KeepAspectRatio,
                                      Qt.SmoothTransformation)
                self.thumbnail_pixmap = scaled
                self.thumb_label.setPixmap(scaled)
        except Exception as e:
            self.thumb_label.setText("No preview")

    def init_player(self):
        """Initialize video player (lazy - only on first hover)."""
        if self.player is None:
            self.player = QMediaPlayer()
            self.audio_output = QAudioOutput()
            self.audio_output.setMuted(True)  # Silent preview
            self.player.setAudioOutput(self.audio_output)
            self.player.setVideoOutput(self.video_widget)
            self.player.mediaStatusChanged.connect(self.on_media_status)

    def on_media_status(self, status):
        """Loop video when it ends."""
        if status == QMediaPlayer.EndOfMedia and self.is_playing:
            self.player.setPosition(0)
            self.player.play()

    def start_video(self):
        """Start video on hover."""
        if self.is_playing:
            return

        self.init_player()
        self.is_playing = True
        self.media_stack.setCurrentIndex(1)

        url = QUrl.fromLocalFile(str(self.snippet_file))
        self.player.setSource(url)
        self.player.play()

    def stop_video(self):
        """Stop video, show thumbnail."""
        if not self.is_playing:
            return

        self.is_playing = False
        if self.player:
            self.player.stop()
        self.media_stack.setCurrentIndex(0)

    def update_style(self):
        """Update card style based on selection."""
        if self.selected:
            self.setStyleSheet("""
                QFrame {
                    background-color: #3a3a3a;
                    border: 3px solid #00BFFF;
                }
            """)
        else:
            self.setStyleSheet("""
                QFrame {
                    background-color: #2a2a2a;
                    border: 2px solid #555;
                }
                QFrame:hover {
                    border: 2px solid #888;
                }
            """)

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
        self.selected = not self.selected
        self.update_style()
        self.clicked.emit(str(self.snippet_file))

    def mouseDoubleClickEvent(self, event):
        """Double-click opens full player."""
        self.double_clicked.emit(str(self.snippet_file))


class VisualValidator(QDialog):
    """
    Visual validation interface for snippet classification.

    Equivalent to MATLAB's TheCrunchometerMontage.

    Uses QDialog for modal behavior (blocks parent until closed).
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
        self.current_category = 'Chow'

        self.setup_ui()
        self.load_category('Chow')

    def setup_ui(self):
        """Setup main UI."""
        self.setWindowTitle("The Crunchometer | Visual Validator")
        self.setGeometry(100, 100, 1400, 900)

        # Set dark theme
        palette = QPalette()
        palette.setColor(QPalette.Window, QColor(25, 25, 25))
        palette.setColor(QPalette.WindowText, Qt.white)
        self.setPalette(palette)

        # Main layout (QDialog uses setLayout directly, not setCentralWidget)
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

        # Footer (reclassification buttons)
        footer = self.create_footer()
        main_layout.addWidget(footer)

    def create_header(self):
        """Create header with controls (MATLAB design)."""
        header = QFrame()
        header.setStyleSheet("background-color: #1a1a1a; padding: 10px;")
        header.setFixedHeight(90)

        layout = QHBoxLayout()
        layout.setSpacing(20)

        # Logo (MATLAB style)
        logo_widget = QWidget()
        logo_layout = QVBoxLayout()
        logo_layout.setContentsMargins(0, 0, 0, 0)
        logo_layout.setSpacing(0)

        logo_icon = QLabel("🐭")
        logo_icon.setFont(QFont('Arial', 24))
        logo_icon.setStyleSheet("color: #ff6600;")
        logo_layout.addWidget(logo_icon, alignment=Qt.AlignCenter)

        logo_text = QLabel("THE\nCRUNCHOMETER")
        logo_text.setFont(QFont('Arial', 8, QFont.Bold))
        logo_text.setStyleSheet("color: #ff6600;")
        logo_text.setAlignment(Qt.AlignCenter)
        logo_layout.addWidget(logo_text)

        logo_widget.setLayout(logo_layout)
        logo_widget.setFixedWidth(100)
        layout.addWidget(logo_widget)

        # Category selector
        cat_layout = QHBoxLayout()
        cat_label = QLabel("Source Category:")
        cat_label.setStyleSheet("color: white; font-size: 12px;")
        cat_layout.addWidget(cat_label)

        self.category_combo = QComboBox()
        self.category_combo.addItems(self.categories)
        self.category_combo.setCurrentText('Chow')
        self.category_combo.currentTextChanged.connect(self.load_category)
        self.category_combo.setStyleSheet("""
            QComboBox {
                background-color: #3a3a3a;
                color: white;
                padding: 8px 15px;
                min-width: 150px;
                font-size: 14px;
                border: 1px solid #555;
            }
            QComboBox:hover {
                border: 1px solid #888;
            }
            QComboBox::drop-down {
                border: none;
            }
        """)
        cat_layout.addWidget(self.category_combo)
        layout.addLayout(cat_layout)

        # Refresh button (circular arrow like MATLAB)
        btn_refresh = QPushButton("⟳")
        btn_refresh.setFixedSize(40, 40)
        btn_refresh.clicked.connect(lambda: self.load_category(self.current_category))
        btn_refresh.setStyleSheet("""
            QPushButton {
                background-color: #3a3a3a;
                color: white;
                font-size: 18px;
                border: 1px solid #555;
                border-radius: 5px;
            }
            QPushButton:hover {
                background-color: #555;
            }
        """)
        layout.addWidget(btn_refresh)

        # Count label
        self.count_label = QLabel("0 Snippets")
        self.count_label.setStyleSheet("color: #ff6600; font-weight: bold; font-size: 14px;")
        layout.addWidget(self.count_label)

        layout.addStretch()

        # Save & Exit button (green like MATLAB)
        btn_save = QPushButton("SAVE && EXIT")
        btn_save.clicked.connect(self.close)
        btn_save.setStyleSheet("""
            QPushButton {
                background-color: #228B22;
                color: white;
                padding: 15px 30px;
                font-weight: bold;
                font-size: 14px;
                border: none;
                border-radius: 5px;
            }
            QPushButton:hover {
                background-color: #32CD32;
            }
        """)
        layout.addWidget(btn_save)

        header.setLayout(layout)
        return header

    def create_footer(self):
        """Create footer with reclassification buttons (MATLAB design)."""
        footer = QFrame()
        footer.setStyleSheet("background-color: #1a1a1a; padding: 15px;")
        footer.setFixedHeight(80)

        layout = QHBoxLayout()
        layout.setSpacing(15)

        # Title
        label = QLabel("RECLASSIFY SELECTED AS:")
        label.setFont(QFont('Arial', 11, QFont.Bold))
        label.setStyleSheet("color: #ff6600;")
        layout.addWidget(label)

        # Category buttons with standardized colors (MATLAB style - wider buttons)
        btn_artifact = QPushButton("ARTIFACT")
        btn_artifact.clicked.connect(lambda: self.reclassify_selected('Artifact'))
        btn_artifact.setStyleSheet(f"""
            QPushButton {{
                background-color: {get_qt_stylesheet_color('ARTIFACT')};
                color: white;
                padding: 12px 25px;
                font-weight: bold;
                font-size: 12px;
                border: none;
                border-radius: 3px;
                min-width: 100px;
            }}
            QPushButton:hover {{
                background-color: #666;
            }}
        """)
        layout.addWidget(btn_artifact)

        btn_chow = QPushButton("CHOW")
        btn_chow.clicked.connect(lambda: self.reclassify_selected('Chow'))
        btn_chow.setStyleSheet(f"""
            QPushButton {{
                background-color: {get_qt_stylesheet_color('CHOW')};
                color: white;
                padding: 12px 25px;
                font-weight: bold;
                font-size: 12px;
                border: none;
                border-radius: 3px;
                min-width: 100px;
            }}
            QPushButton:hover {{
                background-color: #F5C542;
            }}
        """)
        layout.addWidget(btn_chow)

        btn_hfd = QPushButton("HFD")
        btn_hfd.clicked.connect(lambda: self.reclassify_selected('HFD'))
        btn_hfd.setStyleSheet(f"""
            QPushButton {{
                background-color: {get_qt_stylesheet_color('HFD')};
                color: white;
                padding: 12px 25px;
                font-weight: bold;
                font-size: 12px;
                border: none;
                border-radius: 3px;
                min-width: 100px;
            }}
            QPushButton:hover {{
                background-color: #CC4444;
            }}
        """)
        layout.addWidget(btn_hfd)

        btn_gnawing = QPushButton("GNAWING")
        btn_gnawing.clicked.connect(lambda: self.reclassify_selected('Gnawing'))
        btn_gnawing.setStyleSheet(f"""
            QPushButton {{
                background-color: {get_qt_stylesheet_color('GNAWING')};
                color: white;
                padding: 12px 25px;
                font-weight: bold;
                font-size: 12px;
                border: none;
                border-radius: 3px;
                min-width: 100px;
            }}
            QPushButton:hover {{
                background-color: #555;
            }}
        """)
        layout.addWidget(btn_gnawing)

        # Help button (MATLAB style - "?" button)
        btn_help = QPushButton("?")
        btn_help.setFixedSize(40, 40)
        btn_help.clicked.connect(self.show_help)
        btn_help.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                color: #ff6600;
                font-size: 20px;
                font-weight: bold;
                border: none;
            }
            QPushButton:hover {
                color: #ffaa00;
            }
        """)
        layout.addWidget(btn_help)

        layout.addStretch()

        footer.setLayout(layout)
        return footer

    def show_help(self):
        """Show help dialog."""
        QMessageBox.information(self, "Help - Visual Validator",
            "🖱️ <b>Click</b> on a snippet to select/deselect it\n\n"
            "🖱️ <b>Double-click</b> to play the video\n\n"
            "✅ Selected snippets are highlighted with blue border\n\n"
            "📁 Use buttons below to reclassify selected snippets"
        )

    def load_category(self, category):
        """Load snippets from selected category."""
        self.current_category = category

        # Clear existing cards
        for i in reversed(range(self.grid_layout.count())):
            self.grid_layout.itemAt(i).widget().deleteLater()
        self.cards.clear()

        # Find snippets
        category_folder = self.snippets_folder / category
        snippets = []

        if category_folder.exists():
            for ext in ['.mp4', '.avi', '.mov', '.mkv']:
                snippets.extend(list(category_folder.glob(f'*{ext}')))

        # Sort snippets by name for consistent ordering
        snippets.sort(key=lambda x: x.name)

        self.count_label.setText(f"{len(snippets)} Snippets")

        # Create cards in grid (5 columns)
        cols = 5

        # Helper function to extract snippet number from filename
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

        for i, snippet in enumerate(snippets):
            row = i // cols
            col = i % cols

            # Extract actual snippet number from filename
            snippet_index = extract_snippet_number(snippet)

            card = SnippetCard(snippet, category, index=snippet_index)
            card.double_clicked.connect(self.play_snippet)
            self.grid_layout.addWidget(card, row, col)
            self.cards.append(card)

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
            player.exec_()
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
        """Move selected snippets to new category (stays in current folder view)."""
        selected_cards = [c for c in self.cards if c.selected]

        if not selected_cards:
            QMessageBox.information(self, "Info",
                "No snippets selected.\n\nClick on snippets to select them.")
            return

        # Skip if trying to move to same category
        if new_category == self.current_category:
            QMessageBox.information(self, "Info",
                f"Snippets are already in {new_category} category.")
            return

        # Create target folder
        target_folder = self.snippets_folder / new_category
        target_folder.mkdir(exist_ok=True)

        # Move files
        moved = 0
        for card in selected_cards:
            try:
                target_file = target_folder / card.snippet_file.name
                shutil.move(str(card.snippet_file), str(target_file))
                moved += 1
            except Exception as e:
                print(f"Error moving {card.snippet_file.name}: {e}")

        # Refresh the CURRENT category view (stay in same folder)
        # This will show remaining snippets after moving selected ones
        self.load_category(self.current_category)

        # Show brief confirmation
        if moved > 0:
            self.count_label.setText(f"{len(self.cards)} Snippets (moved {moved} to {new_category})")


def launch_visual_validator(snippets_folder, parent=None):
    """
    Launch the visual validator application.

    Args:
        snippets_folder: Path to snippets folder
        parent: Parent widget (for modal behavior)

    Returns:
        Result code from dialog (Accepted/Rejected)
    """
    # Check if running from existing QApplication
    app = QApplication.instance()
    needs_app = app is None

    if needs_app:
        app = QApplication(sys.argv)

    validator = VisualValidator(snippets_folder, parent=parent)

    # Use exec_() for modal behavior (blocks until closed)
    result = validator.exec_()

    return result


if __name__ == "__main__":
    if len(sys.argv) > 1:
        folder = sys.argv[1]
    else:
        folder = input("Enter snippets folder path: ")

    launch_visual_validator(folder)
