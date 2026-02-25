"""
Lightweight audio playback helper for The Crunchometer.

Provides audio playback functionality without requiring Qt6 multimedia
platform plugins.

Two usage modes:

1. Simple play/stop (hover audio, fire-and-forget):
       player = AudioPlayer()
       player.play('/path/to/audio.wav')   # afplay, non-blocking
       player.stop()

2. Synchronized playback with seeking & position tracking:
       player = AudioPlayer()
       player.play_from('/path/to/video.mp4', start_seconds=5.0)  # ffplay -ss
       pos = player.position        # wall-clock position in seconds
       player.pause()               # remember position, stop process
       player.play_from(path, pos)  # resume from paused position
"""

import os
import sys
import time
import platform
import subprocess
import shutil

from app_paths import subprocess_args as _sp_args


class AudioPlayer:
    """
    Audio player that works without Qt6 multimedia plugins.

    Backends:
      - play()      -> macOS afplay (simple, no seeking)
      - play_from() -> ffplay with -ss (seeking + position tracking)

    Position tracking uses a wall-clock calculation:
      position = start_offset + (time.time() - start_wall_time)
    This gives ~10-20ms precision, well within one video frame (33ms @ 30fps).
    """

    def __init__(self):
        self._process = None
        self._filepath = None
        self._is_mac = platform.system() == 'Darwin'

        # Wall-clock position tracking state
        self._start_wall_time = None   # time.time() when playback began
        self._start_offset = 0.0       # ffplay -ss value (seconds)
        self._paused_position = 0.0    # position when pause() was called

    # ------------------------------------------------------------------
    # Simple play/stop (for hover audio — uses afplay, no seeking)
    # ------------------------------------------------------------------

    def play(self, filepath):
        """Play an audio file from the beginning.  No seeking support.

        Uses macOS afplay as primary backend (fast startup, always available).
        Returns True if playback started successfully.
        """
        self.stop()
        filepath = str(filepath)
        if not os.path.isfile(filepath):
            return False
        self._filepath = filepath

        # macOS afplay (always available, supports WAV/MP3/AAC/AIFF/MP4)
        if self._is_mac:
            try:
                self._process = subprocess.Popen(
                    ['/usr/bin/afplay', filepath],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    **_sp_args(),
                )
                self._start_wall_time = time.time()
                self._start_offset = 0.0
                return True
            except (FileNotFoundError, OSError):
                pass

        # Fallback: ffplay
        ffplay = self._find_ffplay()
        if ffplay:
            try:
                self._process = subprocess.Popen(
                    [ffplay, '-nodisp', '-autoexit', '-loglevel', 'quiet',
                     filepath],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    **_sp_args(),
                )
                self._start_wall_time = time.time()
                self._start_offset = 0.0
                return True
            except (FileNotFoundError, OSError):
                pass

        return False

    # ------------------------------------------------------------------
    # Synchronized playback (for Trajectory Explorer / Video Clipper)
    # ------------------------------------------------------------------

    def play_from(self, filepath, start_seconds=0.0):
        """Play audio starting from a specific time position.

        Uses ffplay with -ss flag for accurate seeking.
        Position can be tracked via the ``position`` property.

        Parameters
        ----------
        filepath : str or Path
            Path to the audio/video file.
        start_seconds : float
            Start position in seconds (default 0).

        Returns True if playback started successfully.
        """
        self.stop()
        filepath = str(filepath)
        if not os.path.isfile(filepath):
            return False
        self._filepath = filepath

        ffplay = self._find_ffplay()
        if ffplay:
            try:
                cmd = [
                    ffplay,
                    '-ss', f'{start_seconds:.3f}',
                    '-nodisp',
                    '-autoexit',
                    '-loglevel', 'quiet',
                    filepath,
                ]
                self._process = subprocess.Popen(
                    cmd,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    **_sp_args(),
                )
                self._start_wall_time = time.time()
                self._start_offset = start_seconds
                self._paused_position = start_seconds
                return True
            except (FileNotFoundError, OSError) as e:
                print(f"[AudioPlayer] ffplay failed: {e}")

        # Fallback: afplay from beginning (no seeking, but at least plays)
        if self._is_mac:
            try:
                self._process = subprocess.Popen(
                    ['/usr/bin/afplay', filepath],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    **_sp_args(),
                )
                self._start_wall_time = time.time()
                self._start_offset = 0.0  # afplay can't seek
                self._paused_position = 0.0
                return True
            except (FileNotFoundError, OSError):
                pass

        return False

    @property
    def position(self):
        """Current playback position in seconds (wall-clock estimate).

        Returns the estimated position based on:
          start_offset + elapsed_wall_clock_time

        When paused or stopped, returns the last known position.
        """
        if self._process is not None and self._process.poll() is None:
            # Process is running — calculate from wall clock
            if self._start_wall_time is not None:
                elapsed = time.time() - self._start_wall_time
                return self._start_offset + elapsed
        # Stopped or paused — return saved position
        return self._paused_position

    def pause(self):
        """Pause playback and remember current position.

        Call play_from(filepath, player.position) to resume.
        """
        # Save position before stopping
        self._paused_position = self.position
        # Terminate the subprocess
        if self._process is not None:
            try:
                self._process.terminate()
                self._process.wait(timeout=1.0)
            except subprocess.TimeoutExpired:
                try:
                    self._process.kill()
                except Exception:
                    pass
            except Exception:
                pass
            self._process = None
        self._start_wall_time = None

    def stop(self):
        """Stop playback and reset position to zero."""
        if self._process is not None:
            try:
                self._process.terminate()
                self._process.wait(timeout=1.0)
            except subprocess.TimeoutExpired:
                try:
                    self._process.kill()
                except Exception:
                    pass
            except Exception:
                pass
            self._process = None
        # Reset all tracking state
        self._start_wall_time = None
        self._start_offset = 0.0
        self._paused_position = 0.0

    @property
    def is_playing(self):
        """Return True if audio is currently playing."""
        return self._process is not None and self._process.poll() is None

    # ------------------------------------------------------------------
    # Utility class methods
    # ------------------------------------------------------------------

    @staticmethod
    def has_qt_multimedia_backend():
        """Check if Qt6 multimedia platform plugins are actually installed.

        Returns True only if the multimedia plugin directory contains at
        least one plugin file.  This lets callers decide whether to use
        QMediaPlayer (which needs the backend) or fall back to AudioPlayer.
        """
        # Check inside the PyQt6 Python package
        try:
            import PyQt6
            qt6_dir = os.path.dirname(PyQt6.__file__)
            mm_dir = os.path.join(qt6_dir, 'Qt6', 'plugins', 'multimedia')
            if os.path.isdir(mm_dir) and os.listdir(mm_dir):
                return True
        except Exception:
            pass

        # Check QT_PLUGIN_PATH environment variable
        for path_dir in os.environ.get('QT_PLUGIN_PATH', '').split(os.pathsep):
            if path_dir:
                mm_dir = os.path.join(path_dir, 'multimedia')
                if os.path.isdir(mm_dir) and os.listdir(mm_dir):
                    return True

        # Check frozen app bundle
        if getattr(sys, 'frozen', False):
            base = sys._MEIPASS
            for candidate in [
                os.path.join(base, 'PyQt6', 'Qt6', 'plugins', 'multimedia'),
                os.path.join(base, 'plugins', 'multimedia'),
            ]:
                if os.path.isdir(candidate) and os.listdir(candidate):
                    return True

        return False

    @staticmethod
    def _find_ffplay():
        """Locate ffplay binary (bundled or system-installed)."""
        # 1. Check PyInstaller bundle
        if getattr(sys, 'frozen', False):
            base = sys._MEIPASS
            for candidate in [os.path.join(base, 'ffplay'),
                              os.path.join(base, 'bin', 'ffplay')]:
                if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
                    return candidate

        # 2. Try app_paths helper (handles dev + frozen modes)
        try:
            from app_paths import ffplay_path as _get_ffplay
            path = _get_ffplay()
            if path and os.path.isfile(path) and os.access(path, os.X_OK):
                return path
        except ImportError:
            pass

        # 3. System PATH
        return shutil.which('ffplay')
