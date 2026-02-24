"""
Feeding event detection module for The Crunchometer.

This module provides threshold-based detection and bout generation,
equivalent to the MATLAB Function_BoutgeneratorBites.m and detection
logic in CrunchometerV2_main.m.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from enum import IntEnum
from typing import List, Optional, Tuple, Union

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


class EventLabel(IntEnum):
    """
    Event classification labels.
    
    Matches MATLAB Matrix_Data column 6 encoding:
        0 = Artifact
        1 = Chow bite
        2 = HFD bite
        3 = Gnawing
        4 = Grooming (optional)
    """
    ARTIFACT = 0
    CHOW = 1
    HFD = 2
    GNAWING = 3
    GROOMING = 4
    
    @classmethod
    def from_string(cls, name: str) -> "EventLabel":
        """Convert string name to EventLabel."""
        mapping = {
            'artifact': cls.ARTIFACT,
            'chow': cls.CHOW,
            'hfd': cls.HFD,
            'gnawing': cls.GNAWING,
            'grooming': cls.GROOMING,
        }
        return mapping.get(name.lower(), cls.ARTIFACT)


@dataclass
class FeedingBout:
    """
    Single feeding bout container.
    
    Attributes
    ----------
    start_time : float
        Bout start time in seconds
    end_time : float
        Bout end time in seconds
    event_count : int
        Number of events (bins) in the bout
    power_db : float
        Mean power (dB) during the bout
    label : EventLabel
        Classification label
    """
    start_time: float
    end_time: float
    event_count: int = 1
    power_db: float = 0.0
    label: EventLabel = EventLabel.CHOW
    
    @property
    def duration(self) -> float:
        """Bout duration in seconds."""
        return self.end_time - self.start_time
    
    def to_dict(self) -> dict:
        """Convert to dictionary for DataFrame creation."""
        return {
            'start_time': self.start_time,
            'end_time': self.end_time,
            'duration': self.duration,
            'event_count': self.event_count,
            'power_db': self.power_db,
            'label': int(self.label),
            'label_name': self.label.name,
        }


@dataclass
class DetectionResult:
    """
    Container for feeding detection results.
    
    Equivalent to MATLAB's Matrix_Data structure:
        Column 1: Start time (seconds)
        Column 2: End time (seconds)
        Column 3: Duration (seconds)
        Column 4: Event count (bins above threshold)
        Column 5: Power (dB)
        Column 6: Label code
    
    Attributes
    ----------
    bouts : List[FeedingBout]
        Detected feeding bouts
    threshold : float
        Threshold used for detection (dB)
    method : str
        Detection method used
    parameters : dict
        All parameters used for detection
    """
    bouts: List[FeedingBout] = field(default_factory=list)
    threshold: float = -88.0
    method: str = "threshold"
    parameters: dict = field(default_factory=dict)
    
    @property
    def n_bouts(self) -> int:
        """Number of detected bouts."""
        return len(self.bouts)
    
    @property
    def total_duration(self) -> float:
        """Total feeding duration in seconds."""
        return sum(b.duration for b in self.bouts)
    
    def to_matrix(self) -> np.ndarray:
        """
        Convert to MATLAB-compatible Matrix_Data format.
        
        Returns
        -------
        np.ndarray
            Shape (n_bouts, 6) with columns:
            [start_time, end_time, duration, event_count, power_db, label]
        """
        if not self.bouts:
            return np.zeros((0, 6))
        
        matrix = np.zeros((len(self.bouts), 6))
        for i, bout in enumerate(self.bouts):
            matrix[i, 0] = bout.start_time
            matrix[i, 1] = bout.end_time
            matrix[i, 2] = bout.duration
            matrix[i, 3] = bout.event_count
            matrix[i, 4] = bout.power_db
            matrix[i, 5] = int(bout.label)
        
        return matrix

    @staticmethod
    def from_matrix(matrix: np.ndarray, threshold: float = -88.0, method: str = "threshold") -> "DetectionResult":
        """
        Reconstruct DetectionResult from MATLAB-compatible Matrix_Data format.

        Parameters
        ----------
        matrix : np.ndarray
            Shape (n_bouts, 6) with columns:
            [start_time, end_time, duration, event_count, power_db, label]
        threshold : float
            Threshold used for detection (default: -88.0)
        method : str
            Detection method used (default: "threshold")

        Returns
        -------
        DetectionResult
            Reconstructed detection result object
        """
        if matrix.size == 0 or len(matrix) == 0:
            return DetectionResult(bouts=[], threshold=threshold, method=method)

        bouts = []
        for row in matrix:
            bout = FeedingBout(
                start_time=float(row[0]),
                end_time=float(row[1]),
                event_count=int(row[3]),
                power_db=float(row[4]),
                label=EventLabel(int(row[5]))
            )
            bouts.append(bout)

        return DetectionResult(bouts=bouts, threshold=threshold, method=method)

    def to_dataframe(self) -> pd.DataFrame:
        """
        Convert to pandas DataFrame.
        
        Equivalent to MATLAB's Crunchometer_feeding_table.
        """
        if not self.bouts:
            return pd.DataFrame(columns=[
                'start_time', 'end_time', 'duration', 
                'event_count', 'power_db', 'label', 'label_name'
            ])
        
        return pd.DataFrame([b.to_dict() for b in self.bouts])
    
    def filter_by_label(self, label: Union[EventLabel, int, str]) -> "DetectionResult":
        """Return new result with only bouts matching the label."""
        if isinstance(label, str):
            label = EventLabel.from_string(label)
        elif isinstance(label, int):
            label = EventLabel(label)
        
        filtered_bouts = [b for b in self.bouts if b.label == label]
        
        return DetectionResult(
            bouts=filtered_bouts,
            threshold=self.threshold,
            method=self.method,
            parameters=self.parameters,
        )
    
    def get_metrics(self) -> dict:
        """
        Calculate summary metrics.
        
        Equivalent to MATLAB ethogramPlot metrics calculation.
        """
        if not self.bouts:
            return {
                'n_events': 0,
                'total_duration_s': 0.0,
                'mean_duration_s': 0.0,
                'mean_isi_s': np.nan,
                'latency_first_s': np.nan,
            }
        
        durations = [b.duration for b in self.bouts]
        start_times = sorted([b.start_time for b in self.bouts])
        
        # Inter-bout intervals
        if len(start_times) > 1:
            end_times = sorted([b.end_time for b in self.bouts])
            ibis = [start_times[i+1] - end_times[i] for i in range(len(start_times)-1)]
            mean_ibi = np.mean(ibis)
        else:
            mean_ibi = np.nan
        
        return {
            'n_events': len(self.bouts),
            'total_duration_s': sum(durations),
            'mean_duration_s': np.mean(durations),
            'mean_isi_s': mean_ibi,
            'latency_first_s': start_times[0],
        }


class FeedingDetector:
    """
    Feeding event detector using threshold-based analysis.
    
    This class implements the detection logic from MATLAB's 
    CrunchometerV2_main.m, including:
    - Fixed or dynamic (Z-score) thresholding
    - Bout generation with minimum pause criterion
    - Single-bite handling
    
    Parameters
    ----------
    threshold_db : float
        Fixed threshold in dB (default: -88)
    dynamic_threshold : bool
        Use Z-score based threshold (default: True)
    dynamic_std : float
        Number of standard deviations for dynamic threshold (default: 1.5)
    min_pause : float
        Minimum pause in seconds to define separate bouts (default: 5.0)
    min_events_per_bout : int
        Minimum events required for a valid bout (default: 1)
    min_bout_duration : float
        Minimum bout duration in seconds, -1 to disable (default: -1)
    freq_band : tuple
        Frequency band for detection in Hz (default: (500, 950))
        
    Examples
    --------
    >>> detector = FeedingDetector(dynamic_threshold=True, dynamic_std=1.5)
    >>> result = detector.detect(spectrogram)
    >>> print(f"Detected {result.n_bouts} feeding bouts")
    >>> df = result.to_dataframe()
    """
    
    def __init__(
        self,
        threshold_db: float = -88.0,
        dynamic_threshold: bool = True,
        dynamic_std: float = 1.5,
        min_pause: float = 5.0,
        min_events_per_bout: int = 1,
        min_bout_duration: float = -1.0,
        freq_band: Tuple[float, float] = (500, 950),
    ):
        self.threshold_db = threshold_db
        self.dynamic_threshold = dynamic_threshold
        self.dynamic_std = dynamic_std
        self.min_pause = min_pause
        self.min_events_per_bout = min_events_per_bout
        self.min_bout_duration = min_bout_duration
        self.freq_band = freq_band
        
    def _calculate_threshold(self, band_power: np.ndarray) -> float:
        """
        Calculate detection threshold.
        
        Equivalent to MATLAB:
            if DynamicThreshold
                thresholdBite = mBite + stdBite * setDynamicTh;
            else
                thresholdBite = defaultdB;
            end
        """
        if self.dynamic_threshold:
            mean_power = np.mean(band_power)
            std_power = np.std(band_power)
            threshold = mean_power + (std_power * self.dynamic_std)
            logger.info(
                f"Dynamic threshold: {threshold:.2f} dB "
                f"(mean={mean_power:.2f}, std={std_power:.2f}, k={self.dynamic_std})"
            )
        else:
            threshold = self.threshold_db
            logger.info(f"Fixed threshold: {threshold:.2f} dB")
        
        return threshold
    
    def _generate_bouts(
        self,
        event_times: np.ndarray,
        event_powers: np.ndarray,
        bin_size: float,
    ) -> List[FeedingBout]:
        """
        Generate feeding bouts from event times.
        
        Equivalent to MATLAB Function_BoutgeneratorBites.m
        
        Parameters
        ----------
        event_times : np.ndarray
            Times of detected events in seconds
        event_powers : np.ndarray
            Power values at event times
        bin_size : float
            Time bin size in seconds (for single-event handling)
            
        Returns
        -------
        List[FeedingBout]
            List of detected feeding bouts
        """
        if len(event_times) == 0:
            logger.warning("No events detected above threshold")
            return []
        
        # Sort by time
        sort_idx = np.argsort(event_times)
        event_times = event_times[sort_idx]
        event_powers = event_powers[sort_idx]
        
        # Special case: single event
        if len(event_times) == 1:
            logger.info("Single event detected")
            return [FeedingBout(
                start_time=max(0, event_times[0]),
                end_time=event_times[0] + bin_size,
                event_count=1,
                power_db=float(event_powers[0]),
                label=EventLabel.CHOW,
            )]
        
        # Find bout boundaries based on inter-event gaps
        gaps = np.diff(event_times)
        bout_end_indices = np.where(gaps >= self.min_pause)[0]
        
        # Build bout list
        bout_start_indices = np.concatenate([[0], bout_end_indices + 1])
        bout_end_indices = np.concatenate([bout_end_indices, [len(event_times) - 1]])
        
        bouts = []
        for start_idx, end_idx in zip(bout_start_indices, bout_end_indices):
            event_count = end_idx - start_idx + 1
            
            # Check minimum events criterion
            if event_count < self.min_events_per_bout:
                continue
            
            start_time = event_times[start_idx]
            end_time = event_times[end_idx]
            duration = end_time - start_time
            
            # Check minimum duration criterion
            if self.min_bout_duration > 0 and duration < self.min_bout_duration:
                continue
            
            # Calculate mean power for the bout
            bout_powers = event_powers[start_idx:end_idx + 1]
            mean_power = float(np.mean(bout_powers))
            
            bouts.append(FeedingBout(
                start_time=start_time,
                end_time=end_time + bin_size,  # Extend to include last bin
                event_count=event_count,
                power_db=mean_power,
                label=EventLabel.CHOW,  # Default, updated by classifier
            ))
        
        logger.info(f"Generated {len(bouts)} feeding bouts from {len(event_times)} events")
        return bouts
    
    def detect(
        self,
        spectrogram,  # SpectrogramResult from audio.py
        threshold_override: Optional[float] = None,
    ) -> DetectionResult:
        """
        Detect feeding events from spectrogram.
        
        Parameters
        ----------
        spectrogram : SpectrogramResult
            Spectrogram from AudioProcessor.compute_spectrogram()
        threshold_override : float, optional
            Override threshold value (ignores dynamic calculation)
            
        Returns
        -------
        DetectionResult
            Detection results with bouts and metadata
        """
        # Extract band power
        band_power = spectrogram.get_band_power(*self.freq_band)
        times = spectrogram.times
        bin_size = times[1] - times[0] if len(times) > 1 else 1.0
        
        # Calculate threshold
        if threshold_override is not None:
            threshold = threshold_override
            logger.info(f"Using override threshold: {threshold:.2f} dB")
        else:
            threshold = self._calculate_threshold(band_power)
        
        # Apply threshold
        above_threshold = band_power >= threshold
        event_indices = np.where(above_threshold)[0]
        
        if len(event_indices) == 0:
            logger.warning("No events detected above threshold")
            return DetectionResult(
                bouts=[],
                threshold=threshold,
                method="threshold",
                parameters=self._get_parameters(),
            )
        
        event_times = times[event_indices]
        event_powers = band_power[event_indices]
        
        logger.info(
            f"Detected {len(event_indices)} time bins above threshold "
            f"({len(event_indices)/len(times)*100:.1f}% of recording)"
        )
        
        # Generate bouts
        bouts = self._generate_bouts(event_times, event_powers, bin_size)
        
        return DetectionResult(
            bouts=bouts,
            threshold=threshold,
            method="threshold",
            parameters=self._get_parameters(),
        )
    
    def detect_from_power(
        self,
        band_power: np.ndarray,
        times: np.ndarray,
        threshold_override: Optional[float] = None,
    ) -> DetectionResult:
        """
        Detect feeding events from pre-computed band power.
        
        Useful when band power is already extracted or for testing.
        
        Parameters
        ----------
        band_power : np.ndarray
            Power values in dB for each time bin
        times : np.ndarray
            Time values in seconds for each bin
        threshold_override : float, optional
            Override threshold value
            
        Returns
        -------
        DetectionResult
            Detection results with bouts and metadata
        """
        bin_size = times[1] - times[0] if len(times) > 1 else 1.0
        
        # Calculate threshold
        if threshold_override is not None:
            threshold = threshold_override
        else:
            threshold = self._calculate_threshold(band_power)
        
        # Apply threshold
        above_threshold = band_power >= threshold
        event_indices = np.where(above_threshold)[0]
        
        if len(event_indices) == 0:
            return DetectionResult(
                bouts=[],
                threshold=threshold,
                method="threshold",
                parameters=self._get_parameters(),
            )
        
        event_times = times[event_indices]
        event_powers = band_power[event_indices]
        
        # Generate bouts
        bouts = self._generate_bouts(event_times, event_powers, bin_size)
        
        return DetectionResult(
            bouts=bouts,
            threshold=threshold,
            method="threshold",
            parameters=self._get_parameters(),
        )
    
    def _get_parameters(self) -> dict:
        """Get all detector parameters as dictionary."""
        return {
            'threshold_db': self.threshold_db,
            'dynamic_threshold': self.dynamic_threshold,
            'dynamic_std': self.dynamic_std,
            'min_pause': self.min_pause,
            'min_events_per_bout': self.min_events_per_bout,
            'min_bout_duration': self.min_bout_duration,
            'freq_band': self.freq_band,
        }


def fill_gaps(binary_signal: np.ndarray, max_gap: int) -> np.ndarray:
    """
    Fill small gaps in binary detection signal.
    
    Equivalent to MATLAB Fill_Gaps.m
    
    Parameters
    ----------
    binary_signal : np.ndarray
        Binary array (0/1 or False/True)
    max_gap : int
        Maximum gap size (in samples) to fill
        
    Returns
    -------
    np.ndarray
        Binary array with gaps filled
    """
    result = binary_signal.copy().astype(bool)
    
    # Find transitions
    diff_signal = np.diff(result.astype(int))
    fall_indices = np.where(diff_signal == -1)[0]  # 1 -> 0 transitions
    rise_indices = np.where(diff_signal == 1)[0]   # 0 -> 1 transitions
    
    # Fill gaps smaller than max_gap
    for fall_idx in fall_indices:
        # Find next rise after this fall
        next_rises = rise_indices[rise_indices > fall_idx]
        if len(next_rises) > 0:
            next_rise = next_rises[0]
            gap_size = next_rise - fall_idx
            if gap_size <= max_gap:
                result[fall_idx:next_rise + 1] = True
    
    return result
