"""
Centralized resource path resolution for The Crunchometer.

Works both in development (source) and in frozen PyInstaller bundles,
on macOS, Windows, and Linux.

When running from source, paths are relative to this file's directory.
When running as a frozen app, paths are relative to PyInstaller's _MEIPASS.
"""

import sys
import os
import platform
import shutil

# Detect the current operating system once at import time
_IS_WINDOWS = platform.system() == 'Windows'
_IS_MAC = platform.system() == 'Darwin'


def resource_path(relative_path: str) -> str:
    """Get absolute path to a bundled resource file.

    In development:  returns path relative to this file's directory.
    In frozen app:   returns path relative to PyInstaller's _MEIPASS.

    Parameters
    ----------
    relative_path : str
        Path relative to the application root (e.g., 'models/svm_model_data.json').

    Returns
    -------
    str
        Absolute path to the resource.
    """
    if getattr(sys, 'frozen', False):
        # Running inside a PyInstaller bundle
        base_path = sys._MEIPASS
    else:
        # Running in normal Python (development)
        base_path = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base_path, relative_path)


def _find_binary(name: str) -> str:
    """Locate an external binary (ffmpeg, ffprobe, or ffplay).

    Priority order:
    1. Bundled binary inside PyInstaller bundle (_MEIPASS/)
    2. System PATH lookup via shutil.which()
    3. Platform-specific common install locations
    4. Bare command name as last resort (subprocess will search PATH)

    Parameters
    ----------
    name : str
        Binary name without extension (e.g., 'ffmpeg').

    Returns
    -------
    str
        Full path to the binary, or the bare name as fallback.
    """
    # On Windows, executables need the .exe suffix
    exe_name = f'{name}.exe' if _IS_WINDOWS else name

    # 1. Check PyInstaller bundle
    if getattr(sys, 'frozen', False):
        bundled = os.path.join(sys._MEIPASS, exe_name)
        if os.path.isfile(bundled):
            if _IS_WINDOWS or os.access(bundled, os.X_OK):
                return bundled

    # 2. Check system PATH
    found = shutil.which(name)
    if found:
        return found

    # 3. Check platform-specific common paths
    candidates = []
    if _IS_MAC:
        # macOS Homebrew paths (Apple Silicon + Intel)
        candidates = [
            f'/opt/homebrew/bin/{name}',
            f'/usr/local/bin/{name}',
        ]
    elif _IS_WINDOWS:
        # Common Windows FFmpeg install locations
        candidates = [
            os.path.join(os.environ.get('ProgramFiles', r'C:\Program Files'),
                         'ffmpeg', 'bin', exe_name),
            os.path.join(os.environ.get('LOCALAPPDATA', ''),
                         'ffmpeg', 'bin', exe_name),
            rf'C:\ffmpeg\bin\{exe_name}',
        ]

    for candidate in candidates:
        if os.path.isfile(candidate):
            if _IS_WINDOWS or os.access(candidate, os.X_OK):
                return candidate

    # 4. Fallback: bare command name (let subprocess handle it)
    return name


def ffmpeg_path() -> str:
    """Get path to the ffmpeg binary.

    Returns
    -------
    str
        Path to the ffmpeg executable.
    """
    return _find_binary('ffmpeg')


def ffprobe_path() -> str:
    """Get path to the ffprobe binary.

    Returns
    -------
    str
        Path to the ffprobe executable.
    """
    return _find_binary('ffprobe')


def ffplay_path() -> str:
    """Get path to the ffplay binary.

    Returns
    -------
    str
        Path to the ffplay executable.
    """
    return _find_binary('ffplay')


def subprocess_args() -> dict:
    """Return extra kwargs for subprocess.Popen/run to suppress console windows.

    On Windows, spawning a console application (ffmpeg, ffplay, ffprobe) via
    subprocess creates a visible black console window that steals focus.
    This helper returns {'creationflags': CREATE_NO_WINDOW} on Windows
    so callers can simply unpack it: subprocess.run(cmd, **subprocess_args()).

    On macOS and Linux this returns an empty dict (no-op).

    Returns
    -------
    dict
        Keyword arguments to pass to subprocess.Popen or subprocess.run.
    """
    if _IS_WINDOWS:
        import subprocess as _sp
        return {'creationflags': _sp.CREATE_NO_WINDOW}
    return {}


def is_frozen() -> bool:
    """Check whether the application is running as a frozen PyInstaller bundle.

    Returns
    -------
    bool
        True if running inside a PyInstaller bundle, False otherwise.
    """
    return getattr(sys, 'frozen', False)
