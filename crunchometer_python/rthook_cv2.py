"""
Runtime hook to fix OpenCV cv2 recursive import in PyInstaller bundles.

The cv2 package's __init__.py calls importlib.import_module("cv2") to find
the native binary extension, but PyInstaller's import system finds the cv2
package directory instead, causing infinite recursion.

This hook directly loads the cv2 binary extension and places it in
sys.modules before any other code tries to import cv2.
"""
import sys
import os

if getattr(sys, 'frozen', False):
    _meipass = sys._MEIPASS
    _cv2_dir = os.path.join(_meipass, 'cv2')

    # Find the native cv2 binary (.so on macOS/Linux, .pyd on Windows)
    _cv2_binary = None
    if os.path.isdir(_cv2_dir):
        for _f in sorted(os.listdir(_cv2_dir)):
            if _f.startswith('cv2') and (_f.endswith('.so') or _f.endswith('.dylib') or _f.endswith('.pyd')):
                _cv2_binary = os.path.join(_cv2_dir, _f)
                break

    if _cv2_binary:
        import importlib.util
        _spec = importlib.util.spec_from_file_location('cv2', _cv2_binary,
                                                         submodule_search_locations=[_cv2_dir])
        _cv2_mod = importlib.util.module_from_spec(_spec)
        sys.modules['cv2'] = _cv2_mod
        try:
            _spec.loader.exec_module(_cv2_mod)
        except Exception:
            # If direct load fails, remove from modules and let normal import try
            del sys.modules['cv2']
