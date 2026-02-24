# -*- mode: python ; coding: utf-8 -*-
"""
PyInstaller spec file for The Crunchometer — Windows x64.

Builds a standalone folder-mode executable for 64-bit Windows.
Designed to run in a GitHub Actions workflow on windows-latest.

Usage:
    pyinstaller --clean --noconfirm TheCrunchometer_windows.spec

Prerequisites:
    - Python 3.10+ with all dependencies from requirements.txt
    - FFmpeg/FFprobe/FFplay Windows binaries in bin/ directory
    - TheCrunchometer.ico icon file (generated from PNG by the workflow)
"""

import os
from PyInstaller.utils.hooks import collect_all, collect_submodules

block_cipher = None
base_dir = os.path.dirname(os.path.abspath(SPECPATH))

# Collect ALL PyQt6 and qtpy components (app uses qtpy -> PyQt6)
pyqt6_datas, pyqt6_binaries, pyqt6_hiddenimports = collect_all('PyQt6')
qtpy_datas, qtpy_binaries, qtpy_hiddenimports = collect_all('qtpy')

# Collect PyQt6 QtMultimedia module (audio/video playback in validators)
try:
    mm_datas, mm_binaries, mm_hiddenimports = collect_all('PyQt6.QtMultimedia')
except Exception:
    mm_datas, mm_binaries, mm_hiddenimports = [], [], []

a = Analysis(
    ['crunchometer_gui_pyqt.py'],                  # Main entry point
    pathex=[base_dir],
    binaries=[
        # Bundle FFmpeg Windows x64 binaries (downloaded by GitHub Actions)
        ('bin/ffmpeg.exe', '.'),
        ('bin/ffprobe.exe', '.'),
        ('bin/ffplay.exe', '.'),
    ] + pyqt6_binaries + mm_binaries,
    datas=[
        # Machine learning models
        ('models/trained_model.onnx', 'models'),
        ('models/svm_model_data.json', 'models'),
        ('models/resnet_metadata.json', 'models'),
        # Application logo
        ('logo_crunchometer.png', '.'),
    ] + pyqt6_datas + qtpy_datas + mm_datas,
    hiddenimports=[
        # --- Core scientific packages ---
        'numpy',
        'scipy', 'scipy.io', 'scipy.io.matlab', 'scipy.signal',
        'pandas',
        'sklearn', 'sklearn.svm', 'sklearn.preprocessing',

        # --- Audio processing ---
        'librosa', 'librosa.core', 'librosa.feature',
        'soundfile',

        # --- Video processing ---
        'cv2',

        # --- Machine learning ---
        'onnxruntime',
        'filterpy', 'filterpy.kalman',
        'joblib',

        # --- GUI framework (qtpy -> PyQt6) ---
        'qtpy',
        'qtpy.QtWidgets', 'qtpy.QtCore', 'qtpy.QtGui',
        'PyQt6',
        'PyQt6.QtWidgets', 'PyQt6.QtCore', 'PyQt6.QtGui',
        'PyQt6.sip',

        # --- Multimedia (audio playback in validators) ---
        'PyQt6.QtMultimedia',
        'qtpy.QtMultimedia',

        # --- Visualization ---
        'matplotlib', 'matplotlib.backends.backend_qtagg',

        # --- Data export ---
        'openpyxl',

        # --- Internal dialog modules (dynamically imported in GUI) ---
        'audio_player',
        'app_paths',
        'audio_extractor_dialog', 'audio_extractor',
        'video_clipper_app', 'video_clipper',
        'converter_dialog',
        'snippet_maker',
        'visual_validator_optimized',
        'ethogram_plot',
        'explore_trajectory',
        'plot_interaction_results',
        'group_analysis',
        'calibration_dialog',
        'feeding_bouts_video',

        # --- Crunchometer core package ---
        'crunchometer', 'crunchometer.core',
        'crunchometer.core.audio',
        'crunchometer.core.detection',
        'crunchometer.core.svm_detector',
        'crunchometer.core.resnet_detector',
        'crunchometer.core.classifier',
        'crunchometer.core.tracker',
        'crunchometer.core.results',
        'crunchometer.core.analyzer',
        'crunchometer.core.colors',
        'crunchometer.core.threshold_optimizer',
    ] + pyqt6_hiddenimports + qtpy_hiddenimports + mm_hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        # Exclude conflicting Qt bindings (app uses qtpy -> PyQt6)
        'PyQt5', 'PyQt5.QtCore', 'PyQt5.QtGui', 'PyQt5.QtWidgets',
        'PySide6', 'PySide2',
        'shiboken2',
        # Exclude unused packages to reduce bundle size
        'tkinter', '_tkinter',
        'streamlit', 'plotly',
        'IPython', 'jupyter',
        'sphinx', 'docutils',
    ],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='TheCrunchometer',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,                                     # No compression (faster startup)
    console=False,                                 # No terminal window (GUI mode)
    icon='TheCrunchometer.ico',                    # Windows icon (.ico format)
)

# Folder-mode: collect all binaries and data alongside the .exe
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name='TheCrunchometer',
)

# NOTE: No BUNDLE() section — that is macOS-only (.app bundles).
# On Windows the output is a folder: dist/TheCrunchometer/TheCrunchometer.exe
