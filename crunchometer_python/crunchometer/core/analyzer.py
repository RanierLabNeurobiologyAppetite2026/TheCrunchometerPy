"""
Main Crunchometer analyzer class.

This module provides the high-level Crunchometer class that orchestrates
all analysis components, equivalent to MATLAB's CrunchometerV2_main.m script.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, Optional, Tuple, Union

import numpy as np

from crunchometer.core.audio import AudioProcessor, SpectrogramResult
from crunchometer.core.classifier import FeedingClassifier
from crunchometer.core.detection import DetectionResult, FeedingDetector
from crunchometer.core.results import CrunchometerResults
from crunchometer.core.tracker import MouseTracker, TrackingMethod, TrackingResult

# Try to import resource_path from app_paths (works in development and frozen)
# If import fails, define fallback for submodule
try:
    from app_paths import resource_path
except ImportError:
    import os
    import sys
    def resource_path(p):
        return os.path.join(
            os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
            p
        )

logger = logging.getLogger(__name__)


class Crunchometer:
    """
    Main Crunchometer analysis pipeline.
    
    Provides a unified interface for feeding behavior analysis,
    combining audio-based detection, video tracking, and classification.
    
    Equivalent to running MATLAB's CrunchometerV2_main.m
    
    Parameters
    ----------
    method : str
        Detection method: "threshold", "svm", or "resnet"
    threshold_db : float
        Fixed threshold in dB (default: -88)
    dynamic_threshold : bool
        Use dynamic (Z-score) threshold (default: True)
    dynamic_std : float
        Standard deviations for dynamic threshold (default: 1.5)
    min_pause : float
        Minimum pause between bouts in seconds (default: 5.0)
    freq_band : tuple
        Frequency band for detection (default: (500, 950) Hz)
    session_duration : float
        Expected session duration in seconds (default: 7200 = 2 hours)
        
    Examples
    --------
    >>> # Basic analysis
    >>> crunch = Crunchometer()
    >>> results = crunch.analyze("audio.ogg", "video.mp4")
    >>> results.to_excel("output.xlsx")
    
    >>> # With custom parameters
    >>> crunch = Crunchometer(
    ...     threshold_db=-85,
    ...     dynamic_threshold=False,
    ...     min_pause=3.0
    ... )
    >>> results = crunch.analyze("audio.ogg")
    
    >>> # Step-by-step analysis
    >>> crunch = Crunchometer()
    >>> crunch.load_audio("audio.ogg")
    >>> crunch.detect_events()
    >>> crunch.load_video("video.mp4")
    >>> crunch.track_mouse()
    >>> crunch.classify_events()
    >>> results = crunch.get_results()
    """
    
    def __init__(
        self,
        detector=None,
        audio_processor=None,
        classifier=None,
        tracker=None,
        method: str = "threshold",
        threshold_db: float = -88.0,
        dynamic_threshold: bool = True,
        dynamic_std: float = 1.5,
        min_pause: float = 5.0,
        freq_band: Tuple[float, float] = (500, 950),
        session_duration: float = 7200.0,
    ):
        # Store parameters
        self.method = method
        self.threshold_db = threshold_db
        self.dynamic_threshold = dynamic_threshold
        self.dynamic_std = dynamic_std
        self.min_pause = min_pause
        self.freq_band = freq_band
        self.session_duration = session_duration

        # Initialize components with external or default
        # Audio processor
        if audio_processor is not None:
            self.audio_processor = audio_processor
        else:
            self.audio_processor = AudioProcessor()

        # Detector (FeedingDetector, SVMDetector, ResNetDetector, etc.)
        if detector is not None:
            self.detector = detector
        elif method == "resnet":
            # ResNet detector: uses ONNX model with Bark spectrograms
            from crunchometer.core.resnet_detector import ResNetDetector
            import os
            model_path = resource_path(os.path.join("models", "trained_model.onnx"))
            self.detector = ResNetDetector(model_path=model_path)
        else:
            self.detector = FeedingDetector(
                threshold_db=threshold_db,
                dynamic_threshold=dynamic_threshold,
                dynamic_std=dynamic_std,
                min_pause=min_pause,
                freq_band=freq_band,
            )

        # Tracker
        if tracker is not None:
            self.tracker = tracker
        else:
            self.tracker = None

        # Classifier
        if classifier is not None:
            self.classifier = classifier
        else:
            self.classifier = FeedingClassifier()
        
        # State
        self._audio_path: Optional[Path] = None
        self._video_path: Optional[Path] = None
        self._audio: Optional[np.ndarray] = None
        self._sample_rate: Optional[int] = None
        self._spectrogram: Optional[SpectrogramResult] = None
        self._detection: Optional[DetectionResult] = None
        self._tracking: Optional[TrackingResult] = None
        self._rois: Dict[str, np.ndarray] = {}
    
    def load_audio(self, path: Union[str, Path]) -> SpectrogramResult:
        """
        Load audio file and compute spectrogram.
        
        Parameters
        ----------
        path : str or Path
            Path to audio file (.ogg, .wav, .mp3, etc.)
            
        Returns
        -------
        SpectrogramResult
            Computed spectrogram
        """
        self._audio_path = Path(path)
        
        logger.info(f"Loading audio: {self._audio_path.name}")
        
        self._audio, self._sample_rate, self._spectrogram = \
            self.audio_processor.process(path)
        
        logger.info(
            f"Audio loaded: {len(self._audio)/self._sample_rate:.1f}s, "
            f"{self._sample_rate} Hz"
        )
        
        return self._spectrogram
    
    def detect_events(
        self,
        threshold_override: Optional[float] = None,
    ) -> DetectionResult:
        """
        Detect feeding events from loaded audio.
        
        Parameters
        ----------
        threshold_override : float, optional
            Override threshold value
            
        Returns
        -------
        DetectionResult
            Detection results
        """
        if self._spectrogram is None:
            raise RuntimeError("No audio loaded. Call load_audio() first.")
        
        logger.info("Detecting feeding events...")
        
        self._detection = self.detector.detect(
            self._spectrogram,
            threshold_override=threshold_override,
        )
        
        logger.info(
            f"Detected {self._detection.n_bouts} feeding bouts "
            f"({self._detection.total_duration:.1f}s total)"
        )
        
        return self._detection
    
    def load_video(
        self,
        path: Union[str, Path],
        tracking_method: TrackingMethod = TrackingMethod.KALMAN,
    ) -> None:
        """
        Load video file for tracking.
        
        Parameters
        ----------
        path : str or Path
            Path to video file (.mp4, .mkv, .avi)
        tracking_method : TrackingMethod
            Tracking algorithm to use
        """
        self._video_path = Path(path)
        
        logger.info(f"Loading video: {self._video_path.name}")
        
        self.tracker = MouseTracker(method=tracking_method)
        self.tracker.load_video(path)
        self.tracker.generate_background()
    
    def add_roi(
        self,
        name: str,
        polygon: np.ndarray,
    ) -> None:
        """
        Add region of interest for classification.
        
        Parameters
        ----------
        name : str
            ROI name ("chow" or "hfd")
        polygon : np.ndarray
            Polygon vertices as (N, 2) array
        """
        if self.tracker is None:
            raise RuntimeError("No video loaded. Call load_video() first.")
        
        self._rois[name] = polygon
        self.tracker.add_roi(name, polygon)
    
    def add_roi_rect(
        self,
        name: str,
        x: int,
        y: int,
        width: int,
        height: int,
    ) -> None:
        """
        Add rectangular region of interest.
        
        Parameters
        ----------
        name : str
            ROI name ("chow" or "hfd")
        x, y : int
            Top-left corner coordinates
        width, height : int
            Rectangle dimensions
        """
        if self.tracker is None:
            raise RuntimeError("No video loaded. Call load_video() first.")
        
        polygon = np.array([
            [x, y],
            [x + width, y],
            [x + width, y + height],
            [x, y + height]
        ])
        self._rois[name] = polygon
        self.tracker.add_roi(name, polygon)
    
    def track_mouse(
        self,
        progress_callback: Optional[callable] = None,
    ) -> TrackingResult:
        """
        Track mouse position through video.
        
        Parameters
        ----------
        progress_callback : callable, optional
            Function(current, total) for progress updates
            
        Returns
        -------
        TrackingResult
            Tracking results with centroids and ROI occupancy
        """
        if self.tracker is None:
            raise RuntimeError("No video loaded. Call load_video() first.")
        
        logger.info("Tracking mouse...")
        
        self._tracking = self.tracker.track(progress_callback=progress_callback)
        
        logger.info(
            f"Tracking complete: {self._tracking.n_frames} frames, "
            f"{self._tracking.duration:.1f}s"
        )
        
        return self._tracking
    
    def classify_events(
        self,
        method: str = "motion",
    ) -> DetectionResult:
        """
        Classify detected events by type (Chow, HFD, etc.)
        
        Parameters
        ----------
        method : str
            Classification method:
            - "motion": Use mouse position in ROIs
            - "spectrogram": Use spectrogram features with SVM
            - "manual": Requires calling classify_manual() after
            
        Returns
        -------
        DetectionResult
            Detection results with updated labels
        """
        if self._detection is None:
            raise RuntimeError("No events detected. Call detect_events() first.")
        
        logger.info(f"Classifying events using {method} method...")
        
        if method == "motion":
            if self._tracking is None:
                logger.warning(
                    "No tracking data available. "
                    "Events will be labeled as CHOW by default."
                )
                return self._detection
            
            self._detection = self.classifier.classify_by_motion(
                self._detection,
                self._tracking,
            )
        
        elif method == "spectrogram":
            if self.classifier.model is None:
                raise RuntimeError(
                    "No classifier model loaded. "
                    "Call classifier.load_model() first."
                )
            
            self._detection = self.classifier.classify_by_spectrogram(
                self._detection,
                self._spectrogram,
            )
        
        elif method == "manual":
            logger.info("Manual classification mode. Call classify_manual() with labels.")
        
        else:
            raise ValueError(f"Unknown classification method: {method}")
        
        return self._detection
    
    def get_results(self) -> CrunchometerResults:
        """
        Get complete analysis results.
        
        Returns
        -------
        CrunchometerResults
            Complete results container with export methods
        """
        if self._detection is None:
            raise RuntimeError("No analysis performed yet.")
        
        return CrunchometerResults(
            detection=self._detection,
            tracking=self._tracking,
            audio_path=str(self._audio_path) if self._audio_path else "",
            video_path=str(self._video_path) if self._video_path else "",
            parameters=self._get_parameters(),
        )
    
    def analyze(
        self,
        audio_path: Union[str, Path],
        video_path: Optional[Union[str, Path]] = None,
        rois: Optional[Dict[str, np.ndarray]] = None,
        classify: bool = True,
        track: bool = True,
    ) -> CrunchometerResults:
        """
        Run complete analysis pipeline.
        
        This is the main entry point for most analyses,
        equivalent to running the full CrunchometerV2_main.m script.
        
        Parameters
        ----------
        audio_path : str or Path
            Path to audio file
        video_path : str or Path, optional
            Path to video file (for tracking)
        rois : dict, optional
            ROIs as {"chow": polygon, "hfd": polygon}
        classify : bool
            Run event classification (default: True)
        track : bool
            Run mouse tracking if video provided (default: True)
            
        Returns
        -------
        CrunchometerResults
            Complete analysis results
            
        Example
        -------
        >>> crunch = Crunchometer()
        >>> results = crunch.analyze(
        ...     "recording.ogg",
        ...     "recording.mp4",
        ...     rois={
        ...         "chow": np.array([[100,100], [200,100], [200,200], [100,200]]),
        ...         "hfd": np.array([[300,100], [400,100], [400,200], [300,200]]),
        ...     }
        ... )
        >>> print(f"Detected {results.detection.n_bouts} bouts")
        >>> results.to_excel("results.xlsx")
        """
        print("=" * 50)
        print("  THE CRUNCHOMETER v2.0 (Python Edition)")
        print("  Laboratory Neurobiology of Appetite, CINVESTAV")
        print("=" * 50)
        print()
        
        # Step 1: Load and process audio
        print("[1/5] Loading audio...")
        self.load_audio(audio_path)
        
        # Step 2: Detect events
        print("[2/5] Detecting feeding events...")
        self.detect_events()
        print(f"      Found {self._detection.n_bouts} feeding bouts")
        
        # Step 3: Load video (optional)
        if video_path is not None and track:
            print("[3/5] Loading video and generating background...")
            self.load_video(video_path)
            
            # Add ROIs if provided
            if rois:
                for name, polygon in rois.items():
                    self.add_roi(name, polygon)
            
            # Step 4: Track mouse
            print("[4/5] Tracking mouse position...")
            self.track_mouse()
            print(f"      Tracked {self._tracking.n_frames} frames")
        else:
            print("[3/5] Skipping video loading (no video provided)")
            print("[4/5] Skipping tracking")
        
        # Step 5: Classify events
        if classify:
            print("[5/5] Classifying events...")
            if self._tracking is not None:
                self.classify_events(method="motion")
            else:
                print("      No tracking data, using default labels")
        else:
            print("[5/5] Skipping classification")
        
        print()
        print("=" * 50)
        print("  ANALYSIS COMPLETE")
        print("=" * 50)
        
        # Print summary
        results = self.get_results()
        metrics = results.get_summary_metrics()
        
        print(f"\nSummary:")
        print(f"  Total bouts: {results.detection.n_bouts}")
        print(f"  Total feeding time: {results.detection.total_duration:.1f}s")
        print(f"  Chow events: {metrics['CHOW']['n_events']}")
        print(f"  HFD events: {metrics['HFD']['n_events']}")
        print(f"  Artifacts: {metrics['ARTIFACT']['n_events']}")
        
        return results
    
    def _get_parameters(self) -> Dict[str, Any]:
        """Get all analysis parameters as dictionary."""
        return {
            'method': self.method,
            'threshold_db': self.threshold_db,
            'dynamic_threshold': self.dynamic_threshold,
            'dynamic_std': self.dynamic_std,
            'min_pause': self.min_pause,
            'freq_band': self.freq_band,
            'session_duration': self.session_duration,
            'calculated_threshold': self._detection.threshold if self._detection else None,
        }


# Convenience function for quick analysis
def analyze_feeding(
    audio_path: Union[str, Path],
    video_path: Optional[Union[str, Path]] = None,
    output_path: Optional[Union[str, Path]] = None,
    **kwargs,
) -> CrunchometerResults:
    """
    Quick analysis function.
    
    Parameters
    ----------
    audio_path : str or Path
        Path to audio file
    video_path : str or Path, optional
        Path to video file
    output_path : str or Path, optional
        Base path for output files (will create .xlsx, .csv, .mat)
    **kwargs
        Additional arguments for Crunchometer
        
    Returns
    -------
    CrunchometerResults
        Analysis results
        
    Example
    -------
    >>> results = analyze_feeding("audio.ogg", output_path="results")
    """
    crunch = Crunchometer(**kwargs)
    results = crunch.analyze(audio_path, video_path)
    
    if output_path is not None:
        results.save(output_path)
    
    return results
