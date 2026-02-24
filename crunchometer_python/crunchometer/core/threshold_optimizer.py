"""
Automatic threshold optimization for motion energy detection.

This module provides tools to find the optimal motion energy threshold by
comparing detection results against ground truth data from Matrix_Data.
"""

import numpy as np
from typing import Optional, Dict
from dataclasses import dataclass


@dataclass
class ThresholdMetrics:
    """Performance metrics for a single threshold value."""

    threshold: float
    true_positives: int
    false_positives: int
    true_negatives: int
    false_negatives: int

    @property
    def precision(self) -> float:
        """TP / (TP + FP) - Of detected events, how many are real?"""
        denom = self.true_positives + self.false_positives
        return self.true_positives / denom if denom > 0 else 0.0

    @property
    def recall(self) -> float:
        """TP / (TP + FN) - Of all real events, how many did we detect?"""
        denom = self.true_positives + self.false_negatives
        return self.true_positives / denom if denom > 0 else 0.0

    @property
    def f1_score(self) -> float:
        """Harmonic mean of precision and recall."""
        p, r = self.precision, self.recall
        denom = p + r
        return 2 * p * r / denom if denom > 0 else 0.0

    @property
    def accuracy(self) -> float:
        """(TP + TN) / Total - Overall correctness."""
        total = (
            self.true_positives
            + self.false_positives
            + self.true_negatives
            + self.false_negatives
        )
        return (self.true_positives + self.true_negatives) / total if total > 0 else 0.0


def matrix_data_to_frame_labels(
    matrix_data: np.ndarray, timestamps: np.ndarray, n_frames: int
) -> np.ndarray:
    """
    Convert Matrix_Data (events) to frame-based ground truth.

    Matrix_Data from audio detection is event-based (bouts with start/end times).
    This function converts it to frame-based boolean array for comparison with
    motion energy detection.

    Args:
        matrix_data: (n_events, 6) array from audio detection
            Columns: [start_time, end_time, duration, event_count, power_db, label]
            Labels: 0=ARTIFACT, 1=CHOW, 2=HFD, 3=GNAWING, 4=GROOMING
        timestamps: (n_frames,) array of video frame times in seconds
        n_frames: Total number of video frames

    Returns:
        ground_truth: (n_frames,) boolean array
            True where feeding detected (labels 1-4), False elsewhere
    """
    ground_truth = np.zeros(n_frames, dtype=bool)

    for event_idx in range(len(matrix_data)):
        start_time = matrix_data[event_idx, 0]  # Column 0: start_time
        end_time = matrix_data[event_idx, 1]  # Column 1: end_time
        label = int(matrix_data[event_idx, 5])  # Column 5: label

        # Skip artifacts (label 0) - only count real feeding events
        if label == 0:
            continue

        # Find frames within this event's time window
        frames_in_event = (timestamps >= start_time) & (timestamps < end_time)
        ground_truth[frames_in_event] = True

    return ground_truth


class ThresholdOptimizer:
    """Find optimal motion energy threshold by comparison to ground truth."""

    def __init__(self, motion_energy: np.ndarray, ground_truth: np.ndarray):
        """
        Initialize optimizer.

        Args:
            motion_energy: (n_frames,) array of motion energy values [0, 255]
                Higher values indicate more movement in the ROI
            ground_truth: (n_frames,) binary array [0=no event, 1=event]
                Ground truth labels from Matrix_Data

        Raises:
            ValueError: If motion_energy and ground_truth have different lengths
        """
        self.motion_energy = motion_energy.flatten()
        self.ground_truth = (ground_truth.flatten() > 0).astype(int)

        if len(self.motion_energy) != len(self.ground_truth):
            raise ValueError(
                f"Length mismatch: motion_energy={len(self.motion_energy)}, "
                f"ground_truth={len(self.ground_truth)}"
            )

    def compute_metrics_at_threshold(self, threshold: float) -> ThresholdMetrics:
        """
        Calculate classification metrics for a given threshold.

        Args:
            threshold: Motion energy threshold to test

        Returns:
            ThresholdMetrics with TP, FP, TN, FN counts and derived metrics
        """
        # Binarize predictions based on threshold
        predicted = (self.motion_energy > threshold).astype(int)

        # Calculate confusion matrix elements
        tp = np.sum((predicted == 1) & (self.ground_truth == 1))
        fp = np.sum((predicted == 1) & (self.ground_truth == 0))
        tn = np.sum((predicted == 0) & (self.ground_truth == 0))
        fn = np.sum((predicted == 0) & (self.ground_truth == 1))

        return ThresholdMetrics(threshold, tp, fp, tn, fn)

    def optimize(
        self, thresholds: Optional[np.ndarray] = None, metric: str = "f1_score"
    ) -> Dict:
        """
        Grid search for optimal threshold.

        Tests multiple threshold values and finds the one that maximizes
        the specified metric.

        Args:
            thresholds: Values to test (default: 50 points from 0.1 to 50.0)
                For binary frames (0-255), this range covers ~0.04% to ~20% of max
            metric: Optimization criterion
                Options: 'f1_score', 'precision', 'recall', 'accuracy'

        Returns:
            dict with:
                'optimal_threshold': Best threshold value
                'optimal_metrics': ThresholdMetrics at optimal point
                'all_metrics': List of ThresholdMetrics for all tested values
                'thresholds': Array of tested threshold values
                'metric_used': Name of optimization metric
        """
        if thresholds is None:
            # For binary frames (0-255), test range 0.1 to 50
            # This covers very sensitive (0.1) to moderately strict (50)
            thresholds = np.linspace(0.1, 50.0, 50)

        # Compute metrics for all thresholds
        results = []
        for t in thresholds:
            metrics = self.compute_metrics_at_threshold(t)
            results.append(metrics)

        # Find optimal by specified metric
        metric_values = [getattr(m, metric) for m in results]
        optimal_idx = np.argmax(metric_values)
        optimal_metrics = results[optimal_idx]

        return {
            "optimal_threshold": optimal_metrics.threshold,
            "optimal_metrics": optimal_metrics,
            "all_metrics": results,
            "thresholds": thresholds,
            "metric_used": metric,
        }

    def generate_report(self, optimization_result: Dict) -> str:
        """
        Generate text report of optimization results.

        Args:
            optimization_result: Dict from optimize() method

        Returns:
            Formatted string report with metrics and confusion matrix
        """
        opt = optimization_result["optimal_metrics"]

        # Calculate denominators for fractions in report
        tp_total = opt.true_positives + opt.false_positives
        recall_total = opt.true_positives + opt.false_negatives

        report = f"""
Motion Energy Threshold Optimization Report
{'='*60}

Optimal Threshold: {opt.threshold:.2f}
Optimization Metric: {optimization_result['metric_used']}

Performance Metrics at Optimal Threshold:
  Precision:    {opt.precision:.3f} ({opt.true_positives}/{tp_total})
  Recall:       {opt.recall:.3f} ({opt.true_positives}/{recall_total})
  F1 Score:     {opt.f1_score:.3f}
  Accuracy:     {opt.accuracy:.3f}

Confusion Matrix:
                  Predicted Negative  Predicted Positive
  Actual Negative       {opt.true_negatives:6d}              {opt.false_positives:6d}
  Actual Positive       {opt.false_negatives:6d}              {opt.true_positives:6d}

Interpretation:
  - True Positives:  Correctly detected feeding events
  - False Positives: "Flickering" - motion detected where none exists
  - False Negatives: Missed feeding events
  - True Negatives:  Correctly identified no-event frames

Recommendation:
  {'This threshold significantly reduces flickering while maintaining good recall.' if opt.precision > 0.85 else 'Consider adjusting threshold if too many false positives remain.'}
"""
        return report
