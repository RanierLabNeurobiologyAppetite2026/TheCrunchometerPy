"""
Runtime hook to ensure Qt6 can find multimedia plugins in frozen bundles.

PyInstaller's default Qt hooks set up the general plugin path, but on some
conda-based builds the multimedia plugin directory is not included.  This
hook explicitly adds the expected multimedia plugin location so that
QMediaPlayer can discover the AVFoundation/Darwin backend on macOS.
"""
import sys
import os

if getattr(sys, 'frozen', False):
    _base = sys._MEIPASS

    # Build a list of candidate plugin directories inside the bundle
    _plugin_dirs = [
        os.path.join(_base, 'PyQt6', 'Qt6', 'plugins'),
        os.path.join(_base, 'PyQt6', 'Qt', 'plugins'),
        os.path.join(_base, 'qt6', 'plugins'),
        os.path.join(_base, 'plugins'),
    ]

    # Append every existing directory to QT_PLUGIN_PATH
    _existing = os.environ.get('QT_PLUGIN_PATH', '')
    _paths = [_existing] if _existing else []

    for _d in _plugin_dirs:
        if os.path.isdir(_d) and _d not in _paths:
            _paths.append(_d)

    if _paths:
        os.environ['QT_PLUGIN_PATH'] = os.pathsep.join(_paths)
