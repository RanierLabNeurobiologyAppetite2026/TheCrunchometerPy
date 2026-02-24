"""
The Crunchometer - Python Edition
=================================

Acoustic analysis of feeding microstructure in rodents.

This package provides tools for:
- Audio-based detection of feeding events (bites, gnawing)
- Video-based mouse tracking and trajectory analysis
- Feeding bout classification (Chow, HFD, artifacts)
- Ethogram generation and metrics calculation

Citation
--------
If you use this software, please cite:

    Gil-Lievana Elvi, Arroyo Benjamin, Pérez-Ortega Jesús, Lopez Axl,
    Rodriguez Blanco Luis Alfredo, Diaz Xarenny, Hernandez Gustavo, Coss Alam,
    Alway Emily, Reicher Naama, Lemus Enrique Hernández, Kaelberer Maya,
    Bohórquez Diego V, Gutierrez Ranier (2025) The Crunchometer: A Low-Cost,
    Open-Source Acoustic Analysis of Feeding Microstructure. eLife 14:RP108663
    https://doi.org/10.7554/eLife.108663.1

Example
-------
>>> from crunchometer import Crunchometer
>>> analyzer = Crunchometer()
>>> results = analyzer.analyze("audio.ogg", "video.mp4")
>>> results.plot_ethogram()
>>> results.to_excel("results.xlsx")

"""

__version__ = "2.0.0"
__author__ = "Laboratory Neurobiology of Appetite, CINVESTAV"

# Public API
from crunchometer.core.analyzer import Crunchometer
from crunchometer.core.detection import FeedingDetector
from crunchometer.core.tracker import MouseTracker
from crunchometer.core.classifier import FeedingClassifier
from crunchometer.core.results import CrunchometerResults

__all__ = [
    "Crunchometer",
    "FeedingDetector", 
    "MouseTracker",
    "FeedingClassifier",
    "CrunchometerResults",
    "__version__",
]
