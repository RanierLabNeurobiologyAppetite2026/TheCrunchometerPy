"""
Centralized resource path resolution for The Crunchometer.

Works both in development (source) and in frozen PyInstaller bundles.
When running from source, paths are relative to this file's directory.
When running as a frozen .app, paths are relative to PyInstaller's _MEIPASS.
"""

import sys
import os
import shutil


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


def ffmpeg_path() -> str:
    """Get path to the ffmpeg binary.

    Priority order:
    1. Bundled binary inside PyInstaller bundle (_MEIPASS/ffmpeg)
    2. System PATH lookup via shutil.which()
    3. Common macOS Homebrew paths (/opt/homebrew/bin, /usr/local/bin)
    4. Bare 'ffmpeg' string as last resort (subprocess will search PATH)

    Returns
    -------
    str
        Path to the ffmpeg executable.
    """
    # 1. Check PyInstaller bundle
    if getattr(sys, 'frozen', False):
        bundled = os.path.join(sys._MEIPASS, 'ffmpeg')
        if os.path.isfile(bundled) and os.access(bundled, os.X_OK):
            return bundled

    # 2. Check system PATH
    found = shutil.which('ffmpeg')
    if found:
        return found

    # 3. Check common macOS paths (Apple Silicon + Intel)
    for candidate in ['/opt/homebrew/bin/ffmpeg', '/usr/local/bin/ffmpeg']:
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate

    # 4. Fallback: bare command name (let subprocess handle it)
    return 'ffmpeg'


def ffprobe_path() -> str:
    """Get path to the ffprobe binary.

    Same priority order as ffmpeg_path().

    Returns
    -------
    str
        Path to the ffprobe executable.
    """
    # 1. Check PyInstaller bundle
    if getattr(sys, 'frozen', False):
        bundled = os.path.join(sys._MEIPASS, 'ffprobe')
        if os.path.isfile(bundled) and os.access(bundled, os.X_OK):
            return bundled

    # 2. Check system PATH
    found = shutil.which('ffprobe')
    if found:
        return found

    # 3. Check common macOS paths
    for candidate in ['/opt/homebrew/bin/ffprobe', '/usr/local/bin/ffprobe']:
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate

    # 4. Fallback
    return 'ffprobe'


def ffplay_path() -> str:
    """Get path to the ffplay binary.

    Same priority order as ffmpeg_path().

    Returns
    -------
    str
        Path to the ffplay executable.
    """
    # 1. Check PyInstaller bundle
    if getattr(sys, 'frozen', False):
        bundled = os.path.join(sys._MEIPASS, 'ffplay')
        if os.path.isfile(bundled) and os.access(bundled, os.X_OK):
            return bundled

    # 2. Check system PATH
    found = shutil.which('ffplay')
    if found:
        return found

    # 3. Check common macOS paths
    for candidate in ['/opt/homebrew/bin/ffplay', '/usr/local/bin/ffplay']:
        if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
            return candidate

    # 4. Fallback
    return 'ffplay'


def is_frozen() -> bool:
    """Check whether the application is running as a frozen PyInstaller bundle.

    Returns
    -------
    bool
        True if running inside a PyInstaller bundle, False otherwise.
    """
    return getattr(sys, 'frozen', False)
