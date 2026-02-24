"""
Core analysis modules for The Crunchometer.

Modules
-------
audio : Audio loading and spectrogram computation
detection : Feeding event detection (threshold, bout generation)
classifier : ML-based classification (SVM, future: deep learning)
tracker : Video-based mouse tracking (Kalman filter, GMM)
analyzer : Main orchestrator class
results : Results container and export
colors : Standardized color definitions for behavior categories
"""

from crunchometer.core.audio import AudioProcessor
from crunchometer.core.detection import FeedingDetector
from crunchometer.core.classifier import FeedingClassifier
from crunchometer.core.tracker import MouseTracker
from crunchometer.core.analyzer import Crunchometer
from crunchometer.core.results import CrunchometerResults

# ResNetDetector is optional - requires onnxruntime
try:
    from crunchometer.core.resnet_detector import ResNetDetector
except ImportError:
    ResNetDetector = None  # onnxruntime not installed
from crunchometer.core.colors import (
    CATEGORY_COLORS_RGB_01,
    CATEGORY_COLORS_HEX,
    CATEGORY_COLORS_RGB_255,
    CATEGORY_COLORS_MATPLOTLIB,
    get_color,
    get_all_colors,
    get_colors_numpy_array,
    get_color_by_code,
    get_matplotlib_color_dict,
    get_qt_stylesheet_color,
    get_opencv_bgr_color,
)

__all__ = [
    "AudioProcessor",
    "FeedingDetector",
    "FeedingClassifier",
    "MouseTracker",
    "Crunchometer",
    "CrunchometerResults",
    "ResNetDetector",
    # Color definitions and utilities
    "CATEGORY_COLORS_RGB_01",
    "CATEGORY_COLORS_HEX",
    "CATEGORY_COLORS_RGB_255",
    "CATEGORY_COLORS_MATPLOTLIB",
    "get_color",
    "get_all_colors",
    "get_colors_numpy_array",
    "get_color_by_code",
    "get_matplotlib_color_dict",
    "get_qt_stylesheet_color",
    "get_opencv_bgr_color",
]
