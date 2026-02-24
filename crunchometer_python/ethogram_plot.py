"""
Ethogram Plotter - Python port of ethogramPlot.m
Visualizes feeding behavior and calculates metrics.

Author: Benjamin Arroyo (MATLAB Original)
Optimized by: Ranier Gutiérrez (Python Port)
"""

import numpy as np
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
import pandas as pd
from typing import List, Optional, Tuple, Dict
from crunchometer.core.colors import get_colors_numpy_array, get_color


class EthogramPlotter:
    """Visualize feeding behavior ethograms with metrics."""

    # Default colors: Chow, HFD, Gnawing (standardized), Grooming(Green), Licks(Blue)
    # First 3 colors from standardized color scheme
    DEFAULT_COLORS = np.array([
        get_color('CHOW', 'rgb01'),     # Chow - Mustard Yellow/Gold
        get_color('HFD', 'rgb01'),      # HFD - Dark Red
        get_color('GNAWING', 'rgb01'),  # Gnawing - Very Dark Gray
        [0.47, 0.67, 0.2],              # Grooming - Green (non-standard)
        [0.0, 0.0, 1.0]                 # Licks - Blue (non-standard)
    ])

    DEFAULT_LABELS = ['Chow', 'HFD', 'Gnawing', 'Grooming']

    def __init__(self,
                 matrix_data: np.ndarray,
                 duration: float = 7200,
                 labels: Optional[List[str]] = None,
                 colors: Optional[np.ndarray] = None,
                 licks: Optional[np.ndarray] = None):
        """
        Initialize ethogram plotter.

        Args:
            matrix_data: Nx6 array [start, end, ..., behavior_code]
                        behavior_code: 1=Chow, 2=HFD, 3=Gnawing, etc.
            duration: Total recording duration in seconds
            labels: List of behavior labels
            colors: Nx3 array of RGB colors
            licks: Optional lick events matrix
        """
        self.matrix_data = matrix_data
        self.duration = duration
        self.labels = labels if labels else self.DEFAULT_LABELS.copy()
        self.colors = colors if colors is not None else self.DEFAULT_COLORS.copy()
        self.licks = licks

        # Add licks to labels if provided
        if licks is not None and 'Licks' not in self.labels:
            self.labels.append('Licks')

    def plot_ethogram(self,
                     vector_mode: bool = True,
                     show_metrics: bool = False,
                     show_cumsum: bool = False,
                     ax: Optional[plt.Axes] = None,
                     figsize: Tuple[int, int] = (12, 6)) -> Tuple[plt.Figure, plt.Axes]:
        """
        Plot ethogram visualization.

        Args:
            vector_mode: If True, show each behavior on separate row
            show_metrics: Calculate and print metrics
            show_cumsum: Show cumulative duration subplot
            ax: Optional existing axes
            figsize: Figure size if creating new figure

        Returns:
            Figure and axes objects
        """
        if show_cumsum:
            if ax is None:
                fig, (ax_etho, ax_cumsum) = plt.subplots(2, 1, figsize=figsize)
            else:
                # If ax provided with cumsum, need to handle separately
                fig = ax.figure
                ax_etho = ax
                ax_cumsum = None
        else:
            if ax is None:
                fig, ax_etho = plt.subplots(1, 1, figsize=figsize)
            else:
                fig = ax.figure
                ax_etho = ax
            ax_cumsum = None

        # Plot ethogram
        self._plot_behavior_bars(ax_etho, vector_mode)

        # Plot cumulative if requested
        if show_cumsum and ax_cumsum is not None:
            intake_data = self._plot_cumulative(ax_cumsum)
        else:
            intake_data = None

        # Calculate metrics if requested
        if show_metrics:
            metrics_table = self.calculate_metrics()
            print("\n=== BEHAVIOR METRICS ===")
            print(metrics_table.to_string(index=False))
            print("=" * 80)

        plt.tight_layout()
        return fig, (ax_etho, ax_cumsum) if show_cumsum else ax_etho

    def _plot_behavior_bars(self, ax: plt.Axes, vector_mode: bool):
        """Plot colored bars for each behavior."""
        num_behaviors = len(self.labels)

        # Plot each behavior type
        for bhv_idx, behavior in enumerate(self.labels):
            # Get intervals for this behavior
            if behavior == 'Licks' and self.licks is not None:
                intervals = self.licks[:, :2]
            else:
                # Behavior codes are 1-indexed
                data_val = bhv_idx + 1
                mask = self.matrix_data[:, -1] == data_val
                if not np.any(mask):
                    continue
                intervals = self.matrix_data[mask, :2]

            if len(intervals) == 0:
                continue

            # Determine Y position
            if vector_mode:
                y_center = -(bhv_idx + 1)
            else:
                y_center = -0.5

            # Get color
            if bhv_idx < len(self.colors):
                color = self.colors[bhv_idx]
            else:
                color = [0, 0, 0]  # Black default

            # Plot rectangles
            self._plot_rectangles(ax, intervals, y_center, 0.4, color)

        # Format axes
        ax.set_xlim([0, self.duration])
        ax.set_xlabel('Time (seconds)', fontsize=12)

        if vector_mode:
            ax.set_ylim([-num_behaviors - 0.5, -0.5])
            ax.set_yticks(range(-num_behaviors, 0))
            ax.set_yticklabels(self.labels[::-1])
        else:
            ax.set_ylim([-1.5, 0.5])
            ax.set_yticks([])

        # Add legend
        from matplotlib.patches import Patch
        legend_elements = []
        for i, label in enumerate(self.labels):
            if i < len(self.colors):
                legend_elements.append(Patch(facecolor=self.colors[i], label=label))

        ax.legend(handles=legend_elements, loc='upper center',
                 bbox_to_anchor=(0.5, 1.15), ncol=len(self.labels),
                 frameon=False, fontsize=10)

        ax.spines['top'].set_visible(False)
        ax.spines['right'].set_visible(False)
        ax.spines['left'].set_linewidth(2)
        ax.spines['bottom'].set_linewidth(2)

    def _plot_rectangles(self, ax: plt.Axes, intervals: np.ndarray,
                        y_center: float, height: float, color: np.ndarray):
        """Plot rectangle patches for time intervals."""
        for start, end in intervals:
            width = end - start
            rect = Rectangle((start, y_center - height/2), width, height,
                           facecolor=color, edgecolor='none', alpha=1.0)
            ax.add_patch(rect)

    def _plot_cumulative(self, ax: plt.Axes) -> np.ndarray:
        """Plot cumulative duration for Chow and HFD."""
        # Target indices: 1=Chow, 2=HFD
        target_indices = [1, 2]
        time_points = np.arange(0, int(np.ceil(self.duration)))
        intake = np.zeros((len(time_points), len(target_indices) + 1))
        intake[:, 0] = time_points

        for i, bhv_code in enumerate(target_indices):
            mask = self.matrix_data[:, -1] == bhv_code
            if not np.any(mask):
                continue

            intervals = self.matrix_data[mask, :2]

            # Create timeline
            timeline = np.zeros(len(time_points))
            for start, end in intervals:
                start_idx = max(0, int(np.round(start)))
                end_idx = min(len(time_points), int(np.round(end)))
                if start_idx < end_idx:
                    timeline[start_idx:end_idx] = 1

            # Cumulative sum
            cum_duration = np.cumsum(timeline)
            intake[:, i + 1] = cum_duration

            # Plot
            color = self.colors[bhv_code - 1]
            ax.plot(time_points, cum_duration, color=color, linewidth=2,
                   label=self.labels[bhv_code - 1])

        ax.set_xlim([0, self.duration])
        ax.set_xlabel('Time (seconds)', fontsize=12)
        ax.set_ylabel('Cumulative Duration (s)', fontsize=12)
        ax.legend(loc='upper left')
        ax.spines['top'].set_visible(False)
        ax.spines['right'].set_visible(False)
        ax.spines['left'].set_linewidth(2)
        ax.spines['bottom'].set_linewidth(2)

        return intake

    def calculate_metrics(self) -> pd.DataFrame:
        """
        Calculate behavior metrics.

        Returns:
            DataFrame with metrics for each behavior
        """
        # Target codes: 1=Chow, 2=HFD, 99=Combined, 3=Gnawing, 0=Artifact
        target_codes = [1, 2, 99, 3, 0]
        target_names = ['Chow', 'HFD', 'Chow+HFD', 'Gnawing', 'Artifact']

        metrics_list = []

        for code, name in zip(target_codes, target_names):
            if code == 99:  # Combined Chow+HFD
                mask = np.isin(self.matrix_data[:, -1], [1, 2])
            else:
                mask = self.matrix_data[:, -1] == code

            if not np.any(mask):
                # No events
                metrics_list.append({
                    'Behavior': name,
                    'n_Events': 0,
                    'TotalDuration_s': 0.0,
                    'MeanDuration_s': 0.0,
                    'MeanISI_s': np.nan,
                    'Latency_1st_s': np.nan
                })
                continue

            data_subset = self.matrix_data[mask]

            # Calculate metrics
            n_events = len(data_subset)
            durations = data_subset[:, 1] - data_subset[:, 0]
            total_dur = np.sum(durations)
            mean_dur = np.mean(durations)
            latency = data_subset[0, 0]

            # Inter-event interval
            if n_events > 1:
                sorted_idx = np.argsort(data_subset[:, 0])
                sorted_data = data_subset[sorted_idx]
                isi = sorted_data[1:, 0] - sorted_data[:-1, 1]
                mean_isi = np.mean(isi)
            else:
                mean_isi = np.nan

            metrics_list.append({
                'Behavior': name,
                'n_Events': n_events,
                'TotalDuration_s': total_dur,
                'MeanDuration_s': mean_dur,
                'MeanISI_s': mean_isi,
                'Latency_1st_s': latency
            })

        return pd.DataFrame(metrics_list)


def plot_ethogram_from_matrix(matrix_data: np.ndarray,
                              duration: float = 7200,
                              vector_mode: bool = True,
                              show_metrics: bool = True,
                              show_cumsum: bool = True,
                              save_path: Optional[str] = None) -> pd.DataFrame:
    """
    Convenience function to plot ethogram from matrix data.

    Args:
        matrix_data: Nx6 array [start, end, ..., behavior_code]
        duration: Recording duration in seconds
        vector_mode: Show behaviors on separate rows
        show_metrics: Calculate and display metrics
        show_cumsum: Show cumulative duration plot
        save_path: Optional path to save figure

    Returns:
        Metrics DataFrame
    """
    plotter = EthogramPlotter(matrix_data, duration=duration)
    fig, axes = plotter.plot_ethogram(
        vector_mode=vector_mode,
        show_metrics=show_metrics,
        show_cumsum=show_cumsum
    )

    if save_path:
        fig.savefig(save_path, dpi=300, bbox_inches='tight')
        print(f"Ethogram saved to: {save_path}")

    metrics = plotter.calculate_metrics()
    return metrics


if __name__ == "__main__":
    # Test with synthetic data
    # Create some sample events: [start, end, ..., behavior_code]
    np.random.seed(42)

    events = []
    for _ in range(20):
        start = np.random.uniform(0, 7000)
        duration = np.random.uniform(5, 30)
        behavior = np.random.choice([1, 2, 3])  # Chow, HFD, or Gnawing
        events.append([start, start + duration, 0, 0, 0, behavior])

    matrix_data = np.array(events)

    # Plot
    metrics = plot_ethogram_from_matrix(
        matrix_data,
        duration=7200,
        vector_mode=True,
        show_metrics=True,
        show_cumsum=True
    )

    plt.show()
