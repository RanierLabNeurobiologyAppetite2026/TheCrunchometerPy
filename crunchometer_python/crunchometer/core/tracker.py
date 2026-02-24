"""
Video-based mouse tracking module for The Crunchometer.

This module provides mouse position tracking from video recordings,
equivalent to the MATLAB Analyze_Interaction_Visual*.m functions.

Supports multiple tracking algorithms:
- Background subtraction + Kalman filter (fast, high contrast)
- Adaptive background + Kalman (handles lighting changes)
- GMM-based detection (works with bedding, black/white mice)
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Dict, List, Optional, Tuple, Union

import cv2
import numpy as np

logger = logging.getLogger(__name__)


class TrackingMethod(Enum):
    """Available tracking algorithms."""
    KALMAN = "kalman"           # Background subtraction + Kalman
    ADAPTIVE = "adaptive"       # Adaptive background + Kalman
    GMM = "gmm"                 # Gaussian Mixture Model


@dataclass
class TrackingResult:
    """
    Container for tracking results.

    Attributes
    ----------
    centroids : np.ndarray
        Mouse centroid positions (n_frames, 2) as [x, y]
    timestamps : np.ndarray
        Time in seconds for each frame
    velocities : np.ndarray
        Instantaneous velocity at each frame
    roi_occupancy : Dict[str, np.ndarray]
        Boolean arrays indicating ROI occupancy per frame
    parameters : dict
        Tracking parameters used
    roi_pixels : np.ndarray
        White pixel count per ROI per frame (n_frames, n_rois)
    roi_interaction : np.ndarray
        Binary interaction matrix (n_frames, n_rois) - 1 if occupying ROI
    angles : np.ndarray
        Body angle toward each ROI in radians (n_frames, n_rois)
    feeding_events : np.ndarray
        Detected feeding events (n_frames, n_rois) - 1 if feeding detected
    eccentricity : np.ndarray
        Body elongation metric (n_frames,) - 0=circle, 1=line
    roi_motion_energy : Dict[str, np.ndarray]
        Motion energy values per ROI per frame (for threshold calibration)
    """
    centroids: np.ndarray
    timestamps: np.ndarray
    velocities: np.ndarray = field(default_factory=lambda: np.array([]))
    roi_occupancy: Dict[str, np.ndarray] = field(default_factory=dict)
    parameters: dict = field(default_factory=dict)
    roi_pixels: np.ndarray = field(default_factory=lambda: np.array([]))
    roi_interaction: np.ndarray = field(default_factory=lambda: np.array([]))
    angles: np.ndarray = field(default_factory=lambda: np.array([]))
    feeding_events: np.ndarray = field(default_factory=lambda: np.array([]))
    eccentricity: np.ndarray = field(default_factory=lambda: np.array([]))
    roi_motion_energy: Dict[str, np.ndarray] = field(default_factory=dict)
    
    @property
    def n_frames(self) -> int:
        """Number of tracked frames."""
        return len(self.centroids)
    
    @property
    def duration(self) -> float:
        """Total tracking duration in seconds."""
        return self.timestamps[-1] if len(self.timestamps) > 0 else 0.0
    
    def get_position_at_time(self, time_sec: float) -> Tuple[float, float]:
        """Get interpolated position at a specific time."""
        if len(self.timestamps) == 0:
            return (np.nan, np.nan)
        
        idx = np.searchsorted(self.timestamps, time_sec)
        idx = min(idx, len(self.centroids) - 1)
        return tuple(self.centroids[idx])
    
    def compute_velocities(self) -> np.ndarray:
        """Compute instantaneous velocities from centroids."""
        if len(self.centroids) < 2:
            self.velocities = np.zeros(len(self.centroids))
            return self.velocities
        
        # Displacement between consecutive frames
        displacements = np.diff(self.centroids, axis=0)
        distances = np.linalg.norm(displacements, axis=1)
        
        # Time differences
        dt = np.diff(self.timestamps)
        dt[dt == 0] = 1e-6  # Avoid division by zero
        
        velocities = distances / dt
        
        # Pad to match centroid length (first frame has no velocity)
        self.velocities = np.concatenate([[0], velocities])
        
        return self.velocities
    
    def get_time_in_roi(self, roi_name: str) -> float:
        """Get total time spent in a specific ROI in seconds."""
        if roi_name not in self.roi_occupancy:
            return 0.0
        
        occupancy = self.roi_occupancy[roi_name]
        if len(self.timestamps) < 2:
            return 0.0
        
        # Approximate frame duration
        frame_duration = np.mean(np.diff(self.timestamps))
        return np.sum(occupancy) * frame_duration


class KalmanTracker:
    """
    Kalman filter for smooth position tracking.
    
    State vector: [x, y, vx, vy]
    Measurement: [x, y]
    """
    
    def __init__(self, process_noise: float = 0.1, measurement_noise: float = 10.0):
        """
        Initialize Kalman filter.
        
        Parameters
        ----------
        process_noise : float
            Process noise covariance (higher = more responsive)
        measurement_noise : float
            Measurement noise covariance (higher = smoother)
        """
        # State: [x, y, vx, vy]
        self.kf = cv2.KalmanFilter(4, 2)
        
        # State transition matrix (constant velocity model)
        self.kf.transitionMatrix = np.array([
            [1, 0, 1, 0],
            [0, 1, 0, 1],
            [0, 0, 1, 0],
            [0, 0, 0, 1]
        ], dtype=np.float32)
        
        # Measurement matrix (we only observe position)
        self.kf.measurementMatrix = np.array([
            [1, 0, 0, 0],
            [0, 1, 0, 0]
        ], dtype=np.float32)
        
        # Process noise covariance
        self.kf.processNoiseCov = np.eye(4, dtype=np.float32) * process_noise
        
        # Measurement noise covariance
        self.kf.measurementNoiseCov = np.eye(2, dtype=np.float32) * measurement_noise
        
        # Initial state covariance
        self.kf.errorCovPost = np.eye(4, dtype=np.float32)
        
        self._initialized = False
    
    def initialize(self, x: float, y: float):
        """Initialize filter with first detection."""
        self.kf.statePost = np.array([[x], [y], [0], [0]], dtype=np.float32)
        self._initialized = True
    
    def predict(self) -> Tuple[float, float]:
        """Predict next position."""
        prediction = self.kf.predict()
        return float(prediction[0]), float(prediction[1])
    
    def update(self, x: float, y: float) -> Tuple[float, float]:
        """Update with measurement and return corrected position."""
        if not self._initialized:
            self.initialize(x, y)
            return x, y
        
        measurement = np.array([[x], [y]], dtype=np.float32)
        corrected = self.kf.correct(measurement)
        return float(corrected[0]), float(corrected[1])
    
    def predict_and_update(
        self, 
        detection: Optional[Tuple[float, float]]
    ) -> Tuple[float, float]:
        """
        Predict, then update if detection available.
        
        Parameters
        ----------
        detection : tuple or None
            (x, y) detection, or None if no detection
            
        Returns
        -------
        tuple
            Estimated (x, y) position
        """
        if detection is not None and not self._initialized:
            self.initialize(detection[0], detection[1])
            return detection
        
        predicted = self.predict()
        
        if detection is not None:
            return self.update(detection[0], detection[1])
        else:
            return predicted


class MouseTracker:
    """
    Mouse tracking from video using background subtraction.

    Equivalent to MATLAB's Analyze_Interaction_Visualv3_Kalman.m

    Parameters
    ----------
    method : TrackingMethod
        Tracking algorithm to use
    threshold : int
        Binary threshold for foreground detection (0-255)
    min_area : int
        Minimum contour area in pixels to consider as mouse
    process_noise : float
        Kalman filter process noise
    measurement_noise : float
        Kalman filter measurement noise
    motion_energy_threshold : float
        Threshold for motion energy detection in ROIs (default: 1.12)
        Higher values = more strict detection, fewer false positives

    Examples
    --------
    >>> tracker = MouseTracker(method=TrackingMethod.KALMAN)
    >>> tracker.load_video("recording.mp4")
    >>> tracker.generate_background()
    >>> result = tracker.track()
    >>> print(f"Tracked {result.n_frames} frames")
    """
    
    def __init__(
        self,
        method: TrackingMethod = TrackingMethod.KALMAN,
        threshold: int = 60,
        min_area: int = 120,
        process_noise: float = 0.1,
        measurement_noise: float = 10.0,
        motion_energy_threshold: float = 1.12,
        # GMM-specific parameters
        gmm_learning_rate: float = 0.0001,  # Optimized: balance adaptation vs stability
        gmm_num_gaussians: int = 3,
        gmm_initial_variance: float = 900.0,  # 30*30 in MATLAB
        gmm_background_ratio: float = 0.7,
        # ADAPTIVE-specific parameters (green channel + motion fusion)
        adaptive_motion_threshold: int = 25,      # Motion detection threshold (0-100)
        adaptive_darkness_val: int = 80,          # Green channel threshold (0-255, LOWER = stricter black)
        adaptive_min_size: int = 100,             # Min blob size in pixels (10-5000)
        adaptive_learning_rate: float = 0.005,    # Background learning rate when mouse not found
    ):
        self.method = method
        self.threshold = threshold
        self.min_area = min_area
        self.process_noise = process_noise
        self.measurement_noise = measurement_noise
        self.motion_energy_threshold = motion_energy_threshold  # Configurable threshold for ROI detection

        # GMM parameters (only used when method=GMM)
        self.gmm_learning_rate = gmm_learning_rate
        self.gmm_num_gaussians = gmm_num_gaussians
        self.gmm_initial_variance = gmm_initial_variance
        self.gmm_background_ratio = gmm_background_ratio

        # ADAPTIVE parameters (only used when method=ADAPTIVE)
        self.adaptive_motion_threshold = adaptive_motion_threshold
        self.adaptive_darkness_val = adaptive_darkness_val
        self.adaptive_min_size = adaptive_min_size
        self.adaptive_learning_rate = adaptive_learning_rate

        self.cap: Optional[cv2.VideoCapture] = None
        self.background: Optional[np.ndarray] = None
        self.rois: Dict[str, np.ndarray] = {}  # ROI masks

        # GMM detector (initialized in track() if method=GMM)
        self.gmm_detector: Optional[Any] = None

        # ADAPTIVE adaptive background (initialized in track() if method=ADAPTIVE)
        self.adaptive_background: Optional[np.ndarray] = None

        self._video_path: Optional[Path] = None
        self._fps: float = 30.0
        self._frame_count: int = 0
        self._width: int = 0
        self._height: int = 0
    
    def load_video(self, path: Union[str, Path]) -> None:
        """
        Load video file.
        
        Parameters
        ----------
        path : str or Path
            Path to video file (.mp4, .mkv, .avi)
        """
        path = Path(path)
        if not path.exists():
            raise FileNotFoundError(f"Video file not found: {path}")
        
        self._video_path = path
        self.cap = cv2.VideoCapture(str(path))
        
        if not self.cap.isOpened():
            raise RuntimeError(f"Could not open video: {path}")
        
        self._fps = self.cap.get(cv2.CAP_PROP_FPS)
        self._frame_count = int(self.cap.get(cv2.CAP_PROP_FRAME_COUNT))
        self._width = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        self._height = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        
        logger.info(
            f"Loaded video: {path.name}, "
            f"{self._frame_count} frames, "
            f"{self._fps:.1f} fps, "
            f"{self._width}x{self._height}"
        )
    
    def generate_background(self, n_samples: int = 50) -> np.ndarray:
        """
        Generate background model from median of sampled frames.
        
        Equivalent to MATLAB background generation in 
        Analyze_Interaction_Visualv3_Kalman.m
        
        Parameters
        ----------
        n_samples : int
            Number of frames to sample for median
            
        Returns
        -------
        np.ndarray
            Background image (grayscale)
        """
        if self.cap is None:
            raise RuntimeError("No video loaded. Call load_video() first.")
        
        logger.info(f"Generating background from {n_samples} samples...")
        
        # Sample frame indices evenly across video
        indices = np.linspace(0, self._frame_count - 1, n_samples, dtype=int)
        indices = np.unique(indices)
        
        frames = []
        for idx in indices:
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
            ret, frame = self.cap.read()
            if ret:
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                frames.append(gray)
        
        if len(frames) == 0:
            raise RuntimeError("Could not read any frames from video")
        
        # Median background
        self.background = np.median(frames, axis=0).astype(np.uint8)
        
        # Reset video position
        self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
        
        logger.info("Background generated")
        return self.background
    
    def add_roi(self, name: str, polygon: np.ndarray) -> None:
        """
        Add a region of interest for occupancy tracking.
        
        Parameters
        ----------
        name : str
            ROI identifier (e.g., "chow", "hfd")
        polygon : np.ndarray
            Polygon vertices as (N, 2) array of [x, y] points
        """
        # Create binary mask from polygon
        mask = np.zeros((self._height, self._width), dtype=np.uint8)
        polygon_int = polygon.astype(np.int32)
        cv2.fillPoly(mask, [polygon_int], 255)
        self.rois[name] = mask
        logger.info(f"Added ROI '{name}' with {len(polygon)} vertices")
    
    def add_roi_from_rect(self, name: str, x: int, y: int, w: int, h: int) -> None:
        """Add rectangular ROI."""
        polygon = np.array([
            [x, y], [x + w, y], [x + w, y + h], [x, y + h]
        ])
        self.add_roi(name, polygon)
    
    def _detect_mouse_bg_subtraction(self, frame: np.ndarray) -> Optional[Tuple[int, int]]:
        """
        Detect mouse using background subtraction.
        
        Parameters
        ----------
        frame : np.ndarray
            Current frame (BGR or grayscale)
            
        Returns
        -------
        tuple or None
            (x, y) centroid if detected, None otherwise
        """
        if self.background is None:
            raise RuntimeError("No background model. Call generate_background() first.")
        
        # Convert to grayscale if needed
        if len(frame.shape) == 3:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        else:
            gray = frame
        
        # Background subtraction
        diff = cv2.absdiff(gray, self.background)
        
        # Threshold
        _, binary = cv2.threshold(diff, self.threshold, 255, cv2.THRESH_BINARY)
        
        # Morphological cleanup
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        binary = cv2.morphologyEx(binary, cv2.MORPH_OPEN, kernel)
        binary = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel)
        
        # Find contours
        contours, _ = cv2.findContours(
            binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
        )
        
        if not contours:
            return None
        
        # Find largest contour above minimum area
        valid_contours = [c for c in contours if cv2.contourArea(c) >= self.min_area]
        
        if not valid_contours:
            return None
        
        largest = max(valid_contours, key=cv2.contourArea)
        
        # Calculate centroid
        M = cv2.moments(largest)
        if M['m00'] > 0:
            cx = int(M['m10'] / M['m00'])
            cy = int(M['m01'] / M['m00'])
            return (cx, cy)
        
        return None

    def _detect_mouse_gmm(
        self,
        frame: np.ndarray,
        gmm_detector: Any,
        learning_rate: float
    ) -> Optional[Dict]:
        """
        Detect mouse using GMM background subtraction.

        MATLAB equivalent: vision.ForegroundDetector (GMM method)

        Args:
            frame: Input frame (color or grayscale)
            gmm_detector: cv2.BackgroundSubtractorMOG2 instance
            learning_rate: Adaptation rate (MATLAB LearningRate parameter)

        Returns:
            dict with detection properties or None if no mouse detected
        """
        # Convert to grayscale if needed
        if len(frame.shape) == 3:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        else:
            gray = frame

        # Apply GMM background subtraction
        # learning_rate controls how fast the background adapts
        fg_mask = gmm_detector.apply(gray, learningRate=learning_rate)

        # Morphological opening to remove noise
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (4, 4))
        fg_mask_clean = cv2.morphologyEx(fg_mask, cv2.MORPH_OPEN, kernel)

        # Remove small blobs (noise)
        fg_mask_clean = cv2.morphologyEx(fg_mask_clean, cv2.MORPH_CLOSE, kernel)

        # Find largest connected component (the mouse)
        binary_cleaned = cv2.morphologyEx(fg_mask_clean, cv2.MORPH_OPEN, kernel)

        # Remove small blobs
        if self.min_area > 0:
            contours, _ = cv2.findContours(binary_cleaned, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            if not contours:
                return None

            # Keep only blobs larger than min_area
            large_contours = [c for c in contours if cv2.contourArea(c) >= self.min_area]
            if not large_contours:
                return None

            # Find largest blob (the mouse)
            largest_contour = max(large_contours, key=cv2.contourArea)
        else:
            contours, _ = cv2.findContours(binary_cleaned, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            if not contours:
                return None
            largest_contour = max(contours, key=cv2.contourArea)

        # Get region properties
        props = cv2.moments(largest_contour)

        if props['m00'] == 0:
            return None

        # Centroid
        cx = props['m10'] / props['m00']
        cy = props['m01'] / props['m00']

        # Body angle (orientation of major axis)
        if props['mu20'] - props['mu02'] != 0 or props['mu11'] != 0:
            body_angle = 0.5 * np.arctan2(2 * props['mu11'], props['mu20'] - props['mu02'])
        else:
            body_angle = 0.0

        # Eccentricity (from ellipse fit)
        eccentricity = 0.0
        if len(largest_contour) >= 5:
            try:
                ellipse = cv2.fitEllipse(largest_contour)
                (_, _), (minor_axis, major_axis), _ = ellipse
                if major_axis > 0:
                    eccentricity = np.sqrt(1 - (minor_axis / major_axis) ** 2)
            except cv2.error:
                pass

        # Create binary frame with ONLY the detected mouse (not full foreground)
        # This prevents false motion energy detection from pellets/food in ROIs
        binary_frame = np.zeros_like(fg_mask_clean, dtype=np.uint8)
        cv2.drawContours(binary_frame, [largest_contour], 0, 255, thickness=cv2.FILLED)

        return {
            'centroid': (cx, cy),
            'contour': largest_contour,
            'area': cv2.contourArea(largest_contour),
            'eccentricity': eccentricity,
            'body_angle': body_angle,
            'moments': props,
            'binary_frame': binary_frame,
        }

    def _detect_mouse_adaptive(self, frame: np.ndarray) -> Optional[Dict]:
        """
        Detect mouse using ADAPTIVE method: green channel subtraction + motion fusion.

        MATLAB Equivalent: Analyze_Interaction_Visualv4_Adaptive.m lines 207-213

        Algorithm:
        1. Motion detection: background_subtraction > motion_threshold
        2. Darkness detection: green_channel < darkness_threshold
        3. Fusion: mask_motion AND mask_dark (both conditions required)
        4. Morphological cleanup: opening + area filter

        Adaptive background update:
        - When no mouse detected: blend adaptive_background with current frame
        - Learning rate controls speed (MATLAB default: 0.005)

        Args:
            frame: Input frame (BGR color or grayscale)

        Returns:
            dict with detection properties or None if no mouse detected
        """
        if self.adaptive_background is None:
            raise RuntimeError("No adaptive background. Call generate_background() first.")

        # Convert to grayscale and extract color channels
        if len(frame.shape) == 3:
            # BGR frame - extract channels
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY).astype(np.float32)
            g = frame[:, :, 1].astype(np.float32)  # Green channel
        else:
            # Grayscale frame - no color info available
            # This is suboptimal for Adaptive (needs green channel)
            # Fall back to basic background subtraction
            gray = frame.astype(np.float32)
            g = gray  # Use gray as proxy for green channel

        # STEP 1: Motion detection via background subtraction
        # MATLAB: diff_img = imabsdiff(frame_gray, bg_gray_double)
        diff_img = cv2.absdiff(gray, self.adaptive_background.astype(np.float32))

        # MATLAB: mask_motion = diff_img > th_val
        mask_motion = diff_img > self.adaptive_motion_threshold

        # STEP 2: Darkness detection (green channel only - for black mice)
        # MATLAB: mask_dark = frame_green < dark_val
        # Lower green value = darker pixel = likely black mouse
        mask_dark = g < self.adaptive_darkness_val

        # STEP 3: Dual-mask fusion (AND operator)
        # MATLAB: bin_img = mask_motion & mask_dark
        # Only pixels that are BOTH moving AND dark are foreground
        bin_img = (mask_motion & mask_dark).astype(np.uint8) * 255

        # STEP 4: Morphological cleanup
        # MATLAB: bin_img = imopen(bin_img, se)  [5x5 ellipse SE]
        se = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        bin_img = cv2.morphologyEx(bin_img, cv2.MORPH_OPEN, se)
        bin_img = cv2.morphologyEx(bin_img, cv2.MORPH_CLOSE, se)

        # Find contours and filter by area
        contours, _ = cv2.findContours(bin_img, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

        if not contours:
            # No mouse detected - update adaptive background
            # MATLAB lines 283-285: if ~mouse_found, adapt background with learning_rate
            self.adaptive_background = (
                (1 - self.adaptive_learning_rate) * self.adaptive_background +
                self.adaptive_learning_rate * gray
            )
            return None

        # Filter by minimum area
        valid_contours = [c for c in contours if cv2.contourArea(c) >= self.adaptive_min_size]

        if not valid_contours:
            # No valid contours - update adaptive background
            self.adaptive_background = (
                (1 - self.adaptive_learning_rate) * self.adaptive_background +
                self.adaptive_learning_rate * gray
            )
            return None

        # Get largest contour (the mouse)
        largest = max(valid_contours, key=cv2.contourArea)

        # Calculate moments for centroid and other properties
        M = cv2.moments(largest)
        if M['m00'] == 0:
            return None

        # Centroid
        cx = int(M['m10'] / M['m00'])
        cy = int(M['m01'] / M['m00'])

        # Area
        area = cv2.contourArea(largest)

        # Eccentricity from ellipse fit
        eccentricity = 0.0
        if len(largest) >= 5:
            try:
                ellipse = cv2.fitEllipse(largest)
                (_, _), (minor_axis, major_axis), _ = ellipse
                if major_axis > 0:
                    eccentricity = np.sqrt(1 - (minor_axis / major_axis) ** 2)
            except:
                eccentricity = 0.0

        # Body angle from central moments
        if M['mu20'] - M['mu02'] != 0 or M['mu11'] != 0:
            body_angle = 0.5 * np.arctan2(2 * M['mu11'], M['mu20'] - M['mu02'])
        else:
            body_angle = 0.0

        # Create binary frame with only the detected mouse
        binary_frame = np.zeros_like(bin_img, dtype=np.uint8)
        cv2.drawContours(binary_frame, [largest], 0, 255, thickness=cv2.FILLED)

        # NO background update when mouse is found (maintain static reference)
        # This differs from GMM but is consistent with Kalman approach

        return {
            'centroid': (cx, cy),
            'contour': largest,
            'area': area,
            'eccentricity': eccentricity,
            'body_angle': body_angle,
            'moments': M,
            'binary_frame': binary_frame
        }

    def _detect_mouse_with_properties(self, frame: np.ndarray) -> Optional[Dict]:
        """
        Detect mouse and return full blob properties.

        Parameters
        ----------
        frame : np.ndarray
            Current frame (BGR or grayscale)

        Returns
        -------
        dict or None
            Dictionary with keys: centroid, contour, area, eccentricity,
            body_angle, moments, binary_frame. Returns None if no detection.
        """
        if self.background is None:
            raise RuntimeError("No background model. Call generate_background() first.")

        # Convert to grayscale if needed
        if len(frame.shape) == 3:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        else:
            gray = frame

        # Background subtraction
        diff = cv2.absdiff(gray, self.background)

        # Threshold
        _, binary = cv2.threshold(diff, self.threshold, 255, cv2.THRESH_BINARY)

        # Morphological cleanup
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
        binary = cv2.morphologyEx(binary, cv2.MORPH_OPEN, kernel)
        binary = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, kernel)

        # Find contours
        contours, _ = cv2.findContours(
            binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
        )

        if not contours:
            return None

        # Find largest contour above minimum area
        valid_contours = [c for c in contours if cv2.contourArea(c) >= self.min_area]

        if not valid_contours:
            return None

        largest = max(valid_contours, key=cv2.contourArea)

        # Calculate moments
        M = cv2.moments(largest)
        if M['m00'] == 0:
            return None

        # Calculate centroid
        cx = int(M['m10'] / M['m00'])
        cy = int(M['m01'] / M['m00'])

        # Calculate area
        area = cv2.contourArea(largest)

        # Calculate eccentricity using ellipse fitting
        eccentricity = 0.0
        if len(largest) >= 5:  # fitEllipse requires at least 5 points
            try:
                ellipse = cv2.fitEllipse(largest)
                (_, _), (minor_axis, major_axis), _ = ellipse
                if major_axis > 0:
                    eccentricity = np.sqrt(1 - (minor_axis / major_axis) ** 2)
            except:
                eccentricity = 0.0

        # Calculate body angle from central moments
        # This gives orientation of the principal axis
        if M['mu20'] - M['mu02'] != 0 or M['mu11'] != 0:
            body_angle = 0.5 * np.arctan2(2 * M['mu11'], M['mu20'] - M['mu02'])
        else:
            body_angle = 0.0

        return {
            'centroid': (cx, cy),
            'contour': largest,
            'area': area,
            'eccentricity': eccentricity,
            'body_angle': body_angle,
            'moments': M,
            'binary_frame': binary
        }

    def _check_roi_occupancy(self, x: int, y: int) -> Dict[str, bool]:
        """Check if position is inside each ROI."""
        occupancy = {}
        for name, mask in self.rois.items():
            if 0 <= y < mask.shape[0] and 0 <= x < mask.shape[1]:
                occupancy[name] = mask[y, x] > 0
            else:
                occupancy[name] = False
        return occupancy

    def _compute_feeding_events(
        self, angles: np.ndarray, roi_interaction: np.ndarray
    ) -> np.ndarray:
        """
        Detect feeding events based on stable angles during ROI interaction.

        Feeding is detected when:
        1. Mouse is inside ROI (roi_interaction = True)
        2. Body angle toward ROI is stable (rolling std < 1.2 rad)

        Parameters
        ----------
        angles : np.ndarray
            Body angles toward each ROI (n_frames, n_rois)
        roi_interaction : np.ndarray
            Binary ROI occupancy matrix (n_frames, n_rois)

        Returns
        -------
        np.ndarray
            Binary feeding events matrix (n_frames, n_rois)
        """
        n_frames, n_rois = angles.shape
        feeding_events = np.zeros_like(roi_interaction, dtype=bool)

        # Use pandas for efficient rolling window calculation
        try:
            import pandas as pd

            for r in range(n_rois):
                angles_col = angles[:, r]

                # Calculate rolling standard deviation (10-frame window, centered)
                angle_series = pd.Series(angles_col)
                angle_std = angle_series.rolling(
                    window=10, center=True, min_periods=5
                ).std()

                # Feeding = ROI interaction AND stable angle
                stable_angle = angle_std < 1.2
                feeding_events[:, r] = roi_interaction[:, r] & stable_angle.fillna(False).values

        except ImportError:
            # Fallback if pandas not available: use numpy rolling window
            logger.warning("Pandas not available, using numpy fallback for feeding detection")
            window = 10
            half_window = window // 2

            for r in range(n_rois):
                angles_col = angles[:, r]
                angle_std = np.zeros(n_frames)

                for i in range(n_frames):
                    start_idx = max(0, i - half_window)
                    end_idx = min(n_frames, i + half_window + 1)
                    if end_idx - start_idx >= 5:
                        angle_std[i] = np.std(angles_col[start_idx:end_idx])

                stable_angle = angle_std < 1.2
                feeding_events[:, r] = roi_interaction[:, r] & stable_angle

        return feeding_events

    def _calculate_motion_energy(
        self,
        current_frame: np.ndarray,
        previous_frame: Optional[np.ndarray],
        roi_mask: np.ndarray
    ) -> float:
        """
        Calculate motion energy within ROI by comparing consecutive frames.

        Motion energy is the average absolute pixel difference between consecutive
        frames within the ROI. This approach (from MATLAB Motion_Energy.m) detects
        actual mouse movement while ignoring static changes like pellets disappearing.

        Args:
            current_frame: Current binary frame (2D array, values 0-255 or 0-1)
            previous_frame: Previous binary frame (2D array) or None for first frame
            roi_mask: Boolean mask for ROI region

        Returns:
            float: Motion energy (average absolute difference per pixel, range 0-255)
                   Returns 0.0 if previous_frame is None (first frame)
        """
        if previous_frame is None:
            # First frame: no motion energy yet
            return 0.0

        # Extract ROI regions from both frames
        # Convert to float32 for accurate difference calculation
        current_roi = current_frame[roi_mask > 0].astype(np.float32)
        previous_roi = previous_frame[roi_mask > 0].astype(np.float32)

        # Calculate absolute difference (motion)
        # This is the frame-to-frame change within the ROI
        diff = np.abs(current_roi - previous_roi)

        # Average across all pixels in ROI (motion energy)
        # MATLAB: motion_energy(:,1) = mean(abs_diff,1)
        motion_energy = np.mean(diff)

        # DEBUG logging for threshold calibration
        # Log first 50 motion energy calculations to understand value distribution
        if not hasattr(self, '_me_log_count'):
            self._me_log_count = 0
        if self._me_log_count < 50:
            pixels_changed = np.count_nonzero(diff)
            total_pixels = diff.size
            pct_changed = (pixels_changed / total_pixels * 100) if total_pixels > 0 else 0
            logger.info(
                f"[ME-DEBUG] Motion Energy: {motion_energy:.2f}, "
                f"Changed pixels: {pixels_changed}/{total_pixels} ({pct_changed:.1f}%), "
                f"Diff range: [{diff.min():.0f}, {diff.max():.0f}], "
                f"Current threshold: 0.1"
            )
            self._me_log_count += 1

        return motion_energy

    def track(
        self,
        start_frame: int = 0,
        end_frame: Optional[int] = None,
        progress_callback: Optional[callable] = None,
    ) -> TrackingResult:
        """
        Track mouse through video.

        Parameters
        ----------
        start_frame : int
            First frame to process
        end_frame : int, optional
            Last frame to process (None = all frames)
        progress_callback : callable, optional
            Function(current_frame, total_frames) for progress updates

        Returns
        -------
        TrackingResult
            Tracking results with centroids, timestamps, and all computed metrics
        """
        if self.cap is None:
            raise RuntimeError("No video loaded. Call load_video() first.")

        # Both Kalman and Adaptive need pre-computed background
        # Only GMM learns adaptively without a static background
        if self.method != TrackingMethod.GMM:
            if self.background is None:
                self.generate_background()

            # For Adaptive, initialize the adaptive background from static background
            if self.method == TrackingMethod.ADAPTIVE:
                if self.adaptive_background is None:
                    self.adaptive_background = self.background.astype(np.float32).copy()
                    logger.info(f"✓ Adaptive background initialized from static background")

        # Validate ROI configuration
        if not self.rois:
            logger.warning(
                "⚠️ No ROIs defined! Tracking will proceed without ROI analysis. "
                "Call add_roi() or add_roi_from_rect() to enable ROI tracking."
            )
        else:
            logger.info(f"✓ Tracking with {len(self.rois)} ROIs: {list(self.rois.keys())}")

        if end_frame is None:
            end_frame = self._frame_count

        n_frames = end_frame - start_frame

        # Initialize tracking method
        kalman = None
        gmm_bg_subtractor = None

        if self.method == TrackingMethod.GMM:
            # Initialize GMM background subtractor (MATLAB vision.ForegroundDetector equivalent)
            logger.info(f"Initializing GMM with learning_rate={self.gmm_learning_rate}")

            # OPTIMIZED PARAMETERS for better mouse detection:
            # - varThreshold: Higher = less sensitive, fewer false positives (16→25)
            # - history: More frames = better background model (50→200)
            # - detectShadows: False for cleaner foreground masks
            gmm_bg_subtractor = cv2.createBackgroundSubtractorMOG2(
                history=200,  # Learn background over more frames for stability
                varThreshold=25,  # MATLAB default, better noise rejection
                detectShadows=False  # Disable shadow detection for cleaner masks
            )

            # Set GMM model parameters
            gmm_bg_subtractor.setVarInit(self.gmm_initial_variance)
            gmm_bg_subtractor.setBackgroundRatio(self.gmm_background_ratio)

            # Initialize background model with first N frames (like Kalman's generate_background)
            # This prevents mouse from being learned as background
            logger.info("Initializing GMM background model (first 30 frames)...")
            current_pos = self.cap.get(cv2.CAP_PROP_POS_FRAMES)

            # Sample first 30 frames for background initialization
            init_frames = min(30, self._frame_count)
            for i in range(init_frames):
                ret, init_frame = self.cap.read()
                if not ret:
                    break

                if len(init_frame.shape) == 3:
                    init_gray = cv2.cvtColor(init_frame, cv2.COLOR_BGR2GRAY)
                else:
                    init_gray = init_frame

                # High learning rate for initial background learning
                gmm_bg_subtractor.apply(init_gray, learningRate=0.1)

            # Reset to start position for actual tracking
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, current_pos)
            logger.info(f"✓ GMM background initialized with {init_frames} frames")
        else:
            # Initialize Kalman filter for KALMAN/ADAPTIVE methods
            kalman = KalmanTracker(self.process_noise, self.measurement_noise)

        # Pre-compute ROI centroids for angle calculations
        roi_centroids = {}
        roi_names = list(self.rois.keys())
        for name, mask in self.rois.items():
            M = cv2.moments(mask.astype(np.uint8))
            if M['m00'] > 0:
                roi_cx = M['m10'] / M['m00']
                roi_cy = M['m01'] / M['m00']
                roi_centroids[name] = (roi_cx, roi_cy)
            else:
                roi_centroids[name] = (0, 0)

        # Storage arrays
        centroids = []
        timestamps = []
        roi_occupancy = {name: [] for name in self.rois}
        roi_motion_energy = {name: [] for name in self.rois}  # Store motion energy for calibration
        eccentricity_values = []
        roi_pixels = []
        angles = []

        # Storage for motion energy calculation (frame-to-frame comparison)
        # Store previous binary frame for each ROI to calculate motion energy
        previous_binary_frames = {name: None for name in roi_names}

        # Set starting position
        self.cap.set(cv2.CAP_PROP_POS_FRAMES, start_frame)

        logger.info(f"Tracking frames {start_frame} to {end_frame}...")

        # Flag for one-time logging of binary frame characteristics
        binary_frame_logged = False

        frame_idx = start_frame
        while frame_idx < end_frame:
            ret, frame = self.cap.read()
            if not ret:
                break

            # Detect mouse with full properties (method-specific)
            if self.method == TrackingMethod.GMM:
                # Use GMM detection (adaptive background learning)
                detection_props = self._detect_mouse_gmm(frame, gmm_bg_subtractor, self.gmm_learning_rate)
            elif self.method == TrackingMethod.ADAPTIVE:
                # Use Adaptive detection (green channel + motion fusion)
                detection_props = self._detect_mouse_adaptive(frame)
            else:
                # Kalman: Use standard background subtraction
                detection_props = self._detect_mouse_with_properties(frame)

            if detection_props is not None:
                detection = detection_props['centroid']
                eccentricity = detection_props['eccentricity']
                body_angle = detection_props['body_angle']
                binary_frame = detection_props['binary_frame']
            else:
                detection = None
                eccentricity = 0.0
                body_angle = 0.0
                binary_frame = None

            # Log binary frame characteristics once for debugging motion energy thresholds
            if binary_frame is not None and not binary_frame_logged:
                logger.debug(
                    f"Binary frame characteristics: dtype={binary_frame.dtype}, "
                    f"value range=[{binary_frame.min()}, {binary_frame.max()}], "
                    f"shape={binary_frame.shape}"
                )
                logger.debug(
                    f"Motion energy threshold: 25.5 (MATLAB equivalent: 0.1 for normalized values)"
                )
                binary_frame_logged = True

            # Update position (method-specific)
            if self.method == TrackingMethod.GMM:
                # GMM: Use detection directly (no Kalman smoothing needed)
                # GMM already adapts background, additional filtering would over-smooth
                if detection is not None:
                    position = np.array(detection)
                else:
                    # If no detection, use last known position or (0, 0)
                    if len(centroids) > 0:
                        position = centroids[-1]
                    else:
                        position = np.array([0.0, 0.0])
            else:
                # Kalman/Adaptive: Use Kalman filter for smoothing
                position = kalman.predict_and_update(detection)

            centroids.append(position)
            timestamps.append(frame_idx / self._fps)
            eccentricity_values.append(eccentricity)

            # Extract centroid position (needed for angle calculations later)
            x, y = int(position[0]), int(position[1])

            # Check ROI interaction using MOTION ENERGY (MATLAB approach)
            # This solves the pellet disappearance false positive problem:
            # - Detects actual movement (frame-to-frame differences) within ROI
            # - Pellet disappearing = static change (low motion energy)
            # - Mouse moving = continuous change (high motion energy)
            for name in roi_names:
                if binary_frame is not None:
                    roi_mask = self.rois[name]

                    # Calculate motion energy (frame-to-frame difference within ROI)
                    # Replicates MATLAB Motion_Energy.m function
                    motion_energy = self._calculate_motion_energy(
                        binary_frame,
                        previous_binary_frames[name],
                        roi_mask
                    )

                    # Save motion energy for threshold calibration
                    roi_motion_energy[name].append(motion_energy)

                    # Motion energy detection (pure MATLAB approach)
                    # Use configurable threshold (can be optimized via calibrate_motion_energy_threshold)
                    is_interacting = motion_energy > self.motion_energy_threshold

                    roi_occupancy[name].append(is_interacting)

                    # Store current frame for next iteration's motion energy calculation
                    previous_binary_frames[name] = binary_frame.copy()
                else:
                    # Fallback: use centroid-based check if no binary frame
                    occupancy_dict = self._check_roi_occupancy(x, y)
                    roi_occupancy[name].append(occupancy_dict[name])
                    roi_motion_energy[name].append(0.0)  # No motion energy when no binary frame
                    # Reset previous frame when binary frame is not available
                    previous_binary_frames[name] = None

            # Calculate ROI pixel counts
            roi_pixels_frame = []
            for name in roi_names:
                if binary_frame is not None:
                    roi_mask = self.rois[name]
                    white_pixels = np.sum(binary_frame[roi_mask > 0])
                    roi_pixels_frame.append(white_pixels)
                else:
                    roi_pixels_frame.append(0)
            roi_pixels.append(roi_pixels_frame)

            # Calculate body orientation toward each ROI
            # MATLAB equivalent: body_angles(cnt, r) = atan2d(head(2)-tail_base(2), head(1)-tail_base(1))
            angles_frame = []

            if detection_props is not None and len(detection_props['contour']) >= 5:
                # Get major axis endpoints (tips of the mouse body)
                # Calculate from ellipse fit
                try:
                    ellipse = cv2.fitEllipse(detection_props['contour'])
                    (cx_ell, cy_ell), (minor_axis, major_axis), angle_deg = ellipse

                    # Convert angle to radians
                    theta = np.deg2rad(angle_deg)

                    # Calculate the two tips of the major axis
                    half_major = major_axis / 2
                    dx = half_major * np.cos(theta)
                    dy = half_major * np.sin(theta)

                    tip1 = np.array([cx_ell + dx, cy_ell + dy])
                    tip2 = np.array([cx_ell - dx, cy_ell - dy])

                    # For each ROI, determine which tip is head vs tail
                    for name in roi_names:
                        roi_center = np.array(roi_centroids[name])

                        # Determine head/tail based on which tip is closer to ROI
                        dist1 = np.linalg.norm(tip1 - roi_center)
                        dist2 = np.linalg.norm(tip2 - roi_center)

                        if dist1 < dist2:
                            head = tip1
                            tail = tip2
                        else:
                            head = tip2
                            tail = tip1

                        # Calculate body angle (from tail to head)
                        body_angle_roi = np.rad2deg(np.arctan2(head[1] - tail[1], head[0] - tail[0]))
                        angles_frame.append(body_angle_roi)

                except cv2.error:
                    # If ellipse fit fails, use NaN for all ROIs
                    angles_frame = [np.nan] * len(roi_names)
            else:
                # No detection or contour too small, use NaN
                angles_frame = [np.nan] * len(roi_names)

            angles.append(angles_frame)

            # Progress callback
            if progress_callback is not None:
                progress_callback(frame_idx - start_frame, n_frames)

            frame_idx += 1

        # Convert to arrays
        centroids_arr = np.array(centroids)
        timestamps_arr = np.array(timestamps)
        eccentricity_arr = np.array(eccentricity_values)
        roi_pixels_arr = np.array(roi_pixels)
        angles_arr = np.array(angles)

        # Apply stability filter to angles (MATLAB equivalent: body_angles_stable)
        # Filter angles by stability: set to NaN where rolling std >= 1.2 degrees
        angles_stable_arr = angles_arr.copy()

        try:
            import pandas as pd
            use_pandas = True
        except ImportError:
            use_pandas = False
            logger.warning("Pandas not available, using numpy for angle stability filtering")

        for r in range(angles_arr.shape[1]):  # For each ROI
            angle_col = angles_arr[:, r]

            if use_pandas:
                # Use pandas rolling window (same as MATLAB movstd)
                angle_series = pd.Series(angle_col)
                rolling_std = angle_series.rolling(
                    window=10, center=True, min_periods=5
                ).std()
                is_stable = rolling_std < 1.2
            else:
                # Numpy fallback
                window = 10
                half_window = window // 2
                rolling_std = np.zeros(len(angle_col))
                is_stable = np.ones(len(angle_col), dtype=bool)

                for i in range(len(angle_col)):
                    start_idx = max(0, i - half_window)
                    end_idx = min(len(angle_col), i + half_window + 1)
                    window_data = angle_col[start_idx:end_idx]
                    # Only calculate std if we have enough non-nan values
                    valid_data = window_data[~np.isnan(window_data)]
                    if len(valid_data) >= 5:
                        rolling_std[i] = np.std(valid_data)
                        is_stable[i] = rolling_std[i] < 1.2
                    else:
                        is_stable[i] = False

            # Set unstable angles to NaN
            if use_pandas:
                angles_stable_arr[:, r] = np.where(is_stable.fillna(False).values, angle_col, np.nan)
            else:
                angles_stable_arr[:, r] = np.where(is_stable, angle_col, np.nan)

        logger.info("Applied stability filter to angles (rolling std < 1.2 deg)")

        # Build roi_interaction matrix from roi_occupancy dict
        roi_interaction_arr = np.zeros((len(centroids), len(roi_names)), dtype=bool)
        for i, name in enumerate(roi_names):
            roi_interaction_arr[:, i] = np.array(roi_occupancy[name], dtype=bool)

        # Convert roi_occupancy dict to boolean arrays
        roi_occupancy_arr = {
            name: np.array(occ, dtype=bool)
            for name, occ in roi_occupancy.items()
        }

        # Convert motion energy to arrays for threshold calibration
        roi_motion_energy_arr = {
            name: np.array(me, dtype=np.float32)
            for name, me in roi_motion_energy.items()
        }

        # Post-process feeding events (use stable angles)
        feeding_events_arr = self._compute_feeding_events(angles_stable_arr, roi_interaction_arr)

        logger.info(f"Tracking complete: {len(centroids)} frames processed")

        # Build parameters dict (method-specific)
        params = {
            'method': self.method.value,
            'min_area': self.min_area,
            'video_path': str(self._video_path),
            'fps': self._fps,
        }

        if self.method == TrackingMethod.GMM:
            # GMM-specific parameters
            params.update({
                'gmm_learning_rate': self.gmm_learning_rate,
                'gmm_num_gaussians': self.gmm_num_gaussians,
                'gmm_initial_variance': self.gmm_initial_variance,
                'gmm_background_ratio': self.gmm_background_ratio,
            })
        elif self.method == TrackingMethod.ADAPTIVE:
            # Adaptive-specific parameters
            params.update({
                'adaptive_motion_threshold': self.adaptive_motion_threshold,
                'adaptive_darkness_val': self.adaptive_darkness_val,
                'adaptive_min_size': self.adaptive_min_size,
                'adaptive_learning_rate': self.adaptive_learning_rate,
                'process_noise': self.process_noise,
                'measurement_noise': self.measurement_noise,
            })
        else:
            # Kalman parameters
            params.update({
                'threshold': self.threshold,
                'process_noise': self.process_noise,
                'measurement_noise': self.measurement_noise,
            })

        result = TrackingResult(
            centroids=centroids_arr,
            timestamps=timestamps_arr,
            roi_occupancy=roi_occupancy_arr,
            roi_pixels=roi_pixels_arr,
            roi_interaction=roi_interaction_arr,
            angles=angles_stable_arr,  # Use filtered angles (NaN where unstable)
            feeding_events=feeding_events_arr,
            eccentricity=eccentricity_arr,
            roi_motion_energy=roi_motion_energy_arr,
            parameters=params,
        )

        # Compute velocities
        result.compute_velocities()

        return result
    
    def get_frame(self, frame_idx: int) -> Optional[np.ndarray]:
        """Get a specific frame from the video."""
        if self.cap is None:
            return None
        
        self.cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
        ret, frame = self.cap.read()
        return frame if ret else None
    
    def release(self) -> None:
        """Release video capture resources."""
        if self.cap is not None:
            self.cap.release()
            self.cap = None
    
    def __del__(self):
        self.release()
