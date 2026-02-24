"""
Feeding event classifier module for The Crunchometer.

This module provides ML-based classification of feeding events
into categories (Chow, HFD, Gnawing, Artifact), equivalent to
the MATLAB SVM classification in CrunchometerV2_main.m.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import List, Optional, Tuple, Union

import joblib
import numpy as np

from crunchometer.core.detection import DetectionResult, EventLabel, FeedingBout

logger = logging.getLogger(__name__)


class FeedingClassifier:
    """
    ML-based classifier for feeding events.
    
    Classifies detected feeding bouts into categories:
    - CHOW (1): Standard chow food bites
    - HFD (2): High-fat diet bites  
    - GNAWING (3): Non-feeding gnawing behavior
    - ARTIFACT (0): False positive / noise
    
    Supports multiple classification strategies:
    - Spectrogram-based SVM (like MATLAB multiSVM_R4Saline.mat)
    - Motion energy from video ROIs
    - Manual/interactive classification
    
    Parameters
    ----------
    model_path : str or Path, optional
        Path to pre-trained model (.joblib)
    motion_threshold : float
        Threshold for motion energy classification (default: 0.1)
        
    Examples
    --------
    >>> classifier = FeedingClassifier()
    >>> # From motion energy
    >>> classifier.classify_by_motion(detection_result, tracking_result, rois)
    >>> # From pre-trained model
    >>> classifier = FeedingClassifier("models/svm_classifier.joblib")
    >>> classifier.classify_by_spectrogram(detection_result, spectrogram)
    """
    
    def __init__(
        self,
        model_path: Optional[Union[str, Path]] = None,
        motion_threshold: float = 0.1,
    ):
        self.motion_threshold = motion_threshold
        self.model = None
        self.scaler = None
        
        if model_path is not None:
            self.load_model(model_path)
    
    def load_model(self, path: Union[str, Path]) -> None:
        """
        Load pre-trained classifier model.
        
        Parameters
        ----------
        path : str or Path
            Path to .joblib model file
        """
        path = Path(path)
        if not path.exists():
            raise FileNotFoundError(f"Model file not found: {path}")
        
        logger.info(f"Loading classifier model: {path}")
        
        data = joblib.load(path)
        
        if isinstance(data, dict):
            self.model = data.get('model')
            self.scaler = data.get('scaler')
        else:
            # Assume it's just the model
            self.model = data
        
        logger.info("Classifier model loaded")
    
    def save_model(self, path: Union[str, Path]) -> None:
        """Save classifier model to file."""
        if self.model is None:
            raise RuntimeError("No model to save")
        
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        
        joblib.dump({
            'model': self.model,
            'scaler': self.scaler,
        }, path)
        
        logger.info(f"Model saved to: {path}")
    
    def classify_by_motion(
        self,
        detection: DetectionResult,
        tracking_result,  # TrackingResult from tracker.py
        roi_chow: Optional[str] = "chow",
        roi_hfd: Optional[str] = "hfd",
    ) -> DetectionResult:
        """
        Classify bouts based on mouse position during feeding.
        
        If mouse is in Chow ROI during bout → CHOW
        If mouse is in HFD ROI during bout → HFD
        Otherwise → ARTIFACT (needs manual review)
        
        Equivalent to MATLAB motion energy sorting in
        SnippetMakerAudio_Optimized.m
        
        Parameters
        ----------
        detection : DetectionResult
            Detection results with bouts to classify
        tracking_result : TrackingResult
            Mouse tracking results with ROI occupancy
        roi_chow : str
            Name of Chow ROI in tracking results
        roi_hfd : str
            Name of HFD ROI in tracking results
            
        Returns
        -------
        DetectionResult
            Detection results with updated labels
        """
        if not detection.bouts:
            return detection
        
        # Get ROI occupancy arrays
        chow_occupancy = tracking_result.roi_occupancy.get(roi_chow, np.array([]))
        hfd_occupancy = tracking_result.roi_occupancy.get(roi_hfd, np.array([]))
        timestamps = tracking_result.timestamps
        
        for bout in detection.bouts:
            # Find frames during this bout
            bout_mask = (timestamps >= bout.start_time) & (timestamps <= bout.end_time)
            
            if not np.any(bout_mask):
                # No tracking data for this bout
                bout.label = EventLabel.ARTIFACT
                continue
            
            # Calculate occupancy fraction during bout
            if len(chow_occupancy) > 0:
                chow_fraction = np.mean(chow_occupancy[bout_mask])
            else:
                chow_fraction = 0.0
            
            if len(hfd_occupancy) > 0:
                hfd_fraction = np.mean(hfd_occupancy[bout_mask])
            else:
                hfd_fraction = 0.0
            
            # Classify based on occupancy
            if chow_fraction > self.motion_threshold and chow_fraction > hfd_fraction:
                bout.label = EventLabel.CHOW
            elif hfd_fraction > self.motion_threshold and hfd_fraction > chow_fraction:
                bout.label = EventLabel.HFD
            elif chow_fraction > 0 or hfd_fraction > 0:
                # Mouse was in a food zone but not dominant
                if chow_fraction > hfd_fraction:
                    bout.label = EventLabel.CHOW
                else:
                    bout.label = EventLabel.HFD
            else:
                # Not in any food zone
                bout.label = EventLabel.ARTIFACT
        
        logger.info(
            f"Classified {len(detection.bouts)} bouts: "
            f"Chow={sum(1 for b in detection.bouts if b.label == EventLabel.CHOW)}, "
            f"HFD={sum(1 for b in detection.bouts if b.label == EventLabel.HFD)}, "
            f"Artifact={sum(1 for b in detection.bouts if b.label == EventLabel.ARTIFACT)}"
        )
        
        return detection
    
    def classify_by_spectrogram(
        self,
        detection: DetectionResult,
        spectrogram,  # SpectrogramResult from audio.py
    ) -> DetectionResult:
        """
        Classify bouts using spectrogram features and SVM.
        
        Equivalent to MATLAB SVM prediction:
            labels = predict(multiSVM_R4Saline, STPS');
        
        Parameters
        ----------
        detection : DetectionResult
            Detection results with bouts to classify
        spectrogram : SpectrogramResult
            Spectrogram data for feature extraction
            
        Returns
        -------
        DetectionResult
            Detection results with updated labels
        """
        if self.model is None:
            raise RuntimeError("No model loaded. Call load_model() first.")
        
        if not detection.bouts:
            return detection
        
        for bout in detection.bouts:
            # Find spectrogram columns for this bout
            bout_mask = (
                (spectrogram.times >= bout.start_time) & 
                (spectrogram.times <= bout.end_time)
            )
            
            if not np.any(bout_mask):
                bout.label = EventLabel.ARTIFACT
                continue
            
            # Extract features (mean spectrogram for bout)
            bout_spec = spectrogram.power[:, bout_mask]
            features = np.mean(bout_spec, axis=1).reshape(1, -1)
            
            # Scale if scaler available
            if self.scaler is not None:
                features = self.scaler.transform(features)
            
            # Predict
            prediction = self.model.predict(features)[0]
            
            # Map prediction to EventLabel
            # Assumes model outputs: 0=artifact, 1=chow, 2=hfd, 3=gnawing
            try:
                bout.label = EventLabel(int(prediction))
            except ValueError:
                bout.label = EventLabel.ARTIFACT
        
        return detection
    
    def classify_manual(
        self,
        detection: DetectionResult,
        labels: List[Union[int, str, EventLabel]],
    ) -> DetectionResult:
        """
        Apply manual labels to bouts.
        
        Used after human validation (e.g., from CrunchMontage).
        
        Parameters
        ----------
        detection : DetectionResult
            Detection results with bouts to label
        labels : list
            Labels for each bout (int, str, or EventLabel)
            
        Returns
        -------
        DetectionResult
            Detection results with updated labels
        """
        if len(labels) != len(detection.bouts):
            raise ValueError(
                f"Number of labels ({len(labels)}) doesn't match "
                f"number of bouts ({len(detection.bouts)})"
            )
        
        for bout, label in zip(detection.bouts, labels):
            if isinstance(label, str):
                bout.label = EventLabel.from_string(label)
            elif isinstance(label, int):
                bout.label = EventLabel(label)
            else:
                bout.label = label
        
        return detection
    
    def train(
        self,
        features: np.ndarray,
        labels: np.ndarray,
        model_type: str = "svm",
    ) -> None:
        """
        Train classifier on labeled data.
        
        Parameters
        ----------
        features : np.ndarray
            Feature matrix (n_samples, n_features)
        labels : np.ndarray
            Label array (n_samples,)
        model_type : str
            Model type: "svm", "rf" (random forest), or "mlp"
        """
        from sklearn.preprocessing import StandardScaler
        
        logger.info(f"Training {model_type} classifier on {len(labels)} samples...")
        
        # Scale features
        self.scaler = StandardScaler()
        features_scaled = self.scaler.fit_transform(features)
        
        # Create model
        if model_type == "svm":
            from sklearn.svm import SVC
            self.model = SVC(kernel='rbf', C=1.0, gamma='scale')
        elif model_type == "rf":
            from sklearn.ensemble import RandomForestClassifier
            self.model = RandomForestClassifier(n_estimators=100, random_state=42)
        elif model_type == "mlp":
            from sklearn.neural_network import MLPClassifier
            self.model = MLPClassifier(hidden_layer_sizes=(100, 50), random_state=42)
        else:
            raise ValueError(f"Unknown model type: {model_type}")
        
        # Train
        self.model.fit(features_scaled, labels)
        
        # Report accuracy
        train_acc = self.model.score(features_scaled, labels)
        logger.info(f"Training complete. Training accuracy: {train_acc:.3f}")


def extract_spectrogram_features(
    spectrogram,  # SpectrogramResult
    bouts: List[FeedingBout],
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Extract spectrogram features for each bout.
    
    Useful for training a classifier or for batch prediction.
    
    Parameters
    ----------
    spectrogram : SpectrogramResult
        Full spectrogram data
    bouts : list of FeedingBout
        Bouts to extract features for
        
    Returns
    -------
    features : np.ndarray
        Feature matrix (n_bouts, n_freq_bins)
    labels : np.ndarray
        Current labels for each bout
    """
    features = []
    labels = []
    
    for bout in bouts:
        # Find spectrogram columns for this bout
        bout_mask = (
            (spectrogram.times >= bout.start_time) & 
            (spectrogram.times <= bout.end_time)
        )
        
        if not np.any(bout_mask):
            continue
        
        # Mean spectrum for bout
        bout_spec = spectrogram.power[:, bout_mask]
        feat = np.mean(bout_spec, axis=1)
        
        features.append(feat)
        labels.append(int(bout.label))
    
    return np.array(features), np.array(labels)
