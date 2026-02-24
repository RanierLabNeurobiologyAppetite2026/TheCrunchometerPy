"""
Plot Interaction Results - Python port of Plot_Interaction_Results.m
Multi-panel visualization for trajectory interaction analysis.

Author: Ranier Gutiérrez (Python Port)
"""

import numpy as np
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from typing import Optional, Dict, Any
from pathlib import Path
from crunchometer.core.colors import get_color_by_code
import matplotlib.colors as mcolors


class InteractionPlotter:
    """Multi-panel plotter for interaction analysis results."""

    def __init__(self, results: Dict[str, Any],
                 matrix_data: Optional[np.ndarray] = None,
                 video_name: str = "Analysis"):
        """
        Initialize interaction plotter.

        Args:
            results: Dictionary with analysis results containing:
                - time_min: Time vector in minutes
                - roi_pixels: Pixel intensity per ROI
                - roi_interaction: Binary interaction flags
                - angles: Body angles per ROI
                - feeding_events: Feeding detection per ROI
                - velocity: Global velocity
                - eccentricity: Body eccentricity
            matrix_data: Optional ground truth matrix
            video_name: Name for plot title
        """
        self.results = results
        self.matrix_data = matrix_data
        self.video_name = Path(video_name).stem

        # Extract data
        self.time_min = results.get('time_min', np.array([]))
        self.pixels = results.get('roi_pixels', np.array([]))
        self.interaction = results.get('roi_interaction', np.array([]))
        self.angles = results.get('angles', np.array([]))
        self.feeding = results.get('feeding_events', np.array([]))
        self.velocity = results.get('velocity', np.array([]))
        self.eccentricity = results.get('eccentricity', np.array([]))

        # Validate
        if len(self.time_min) == 0:
            raise ValueError("Results must contain 'time_min' field")

        # Synchronize array lengths to avoid indexing errors
        # Find MINIMUM length across ALL arrays (1D and 2D)
        lengths = [len(self.time_min)]

        if len(self.velocity) > 0:
            lengths.append(len(self.velocity))
        if len(self.eccentricity) > 0:
            lengths.append(len(self.eccentricity))
        if self.pixels.ndim == 2:
            lengths.append(self.pixels.shape[0])
        if self.interaction.ndim == 2:
            lengths.append(self.interaction.shape[0])
        if self.angles.ndim == 2:
            lengths.append(self.angles.shape[0])
        if self.feeding.ndim == 2:
            lengths.append(self.feeding.shape[0])

        # Use minimum length to avoid indexing errors
        n_frames = min(lengths)

        # Truncate ALL arrays to n_frames
        self.time_min = self.time_min[:n_frames]

        if len(self.velocity) > 0:
            self.velocity = self.velocity[:n_frames]

        if len(self.eccentricity) > 0:
            self.eccentricity = self.eccentricity[:n_frames]

        if self.pixels.ndim == 2:
            self.pixels = self.pixels[:n_frames, :]

        if self.interaction.ndim == 2:
            self.interaction = self.interaction[:n_frames, :]

        if self.angles.ndim == 2:
            self.angles = self.angles[:n_frames, :]

        if self.feeding.ndim == 2:
            self.feeding = self.feeding[:n_frames, :]

        # Determine number of ROIs
        if self.pixels.ndim == 2:
            self.n_rois = self.pixels.shape[1]
        elif self.interaction.ndim == 2:
            self.n_rois = self.interaction.shape[1]
        else:
            self.n_rois = 2  # Default

        # ROI colors - Using standardized colors from crunchometer/core/colors.py
        # ROI 0 = CHOW (#EDAF21 mustard yellow), ROI 1 = HFD (#B23333 dark red)
        from crunchometer.core.colors import get_color
        self.roi_colors = []
        # Code 1 = CHOW, Code 2 = HFD, Code 3 = GNAWING
        roi_to_code = {0: 1, 1: 2}  # ROI index to behavior code
        for i in range(self.n_rois):
            if i in roi_to_code:
                hex_color = get_color_by_code(roi_to_code[i], 'hex')
                self.roi_colors.append(mcolors.to_rgba(hex_color))
            else:
                # Fallback for additional ROIs
                self.roi_colors.append(plt.cm.tab10(i / 10))
        self.roi_colors = np.array(self.roi_colors)

        # Calculate dominant ROI (AFTER truncation and synchronization)
        if self.pixels.ndim == 2 and self.pixels.shape[0] > 0:
            self.max_roi_idx = np.argmax(self.pixels, axis=1)
        else:
            self.max_roi_idx = np.zeros(n_frames, dtype=int)

        # Final validation: ensure max_roi_idx matches n_frames
        if len(self.max_roi_idx) != n_frames:
            self.max_roi_idx = np.zeros(n_frames, dtype=int)

    def plot_all(self, figsize=(10, 12), save_path: Optional[str] = None) -> plt.Figure:
        """
        Create complete multi-panel plot.

        Args:
            figsize: Figure size
            save_path: Optional path to save figure

        Returns:
            Figure object
        """
        has_gt = self.matrix_data is not None
        n_plots = 7 if has_gt else 6

        fig, axes = plt.subplots(n_plots, 1, figsize=figsize)
        fig.suptitle(f'Plot: {self.video_name}', fontsize=14, fontweight='bold')

        plot_idx = 0

        # Plot 1: General Interaction (Ethogram)
        self._plot_interaction_ethogram(axes[plot_idx])
        plot_idx += 1

        # Plot 2: Intensity (Dominant Only)
        self._plot_intensity_dominant(axes[plot_idx])
        plot_idx += 1

        # Plot 3: Velocity
        self._plot_velocity(axes[plot_idx])
        plot_idx += 1

        # Plot 4: Angle (Dominant Only)
        self._plot_angles_dominant(axes[plot_idx])
        plot_idx += 1

        # Plot 5: Eccentricity (Full/No Filter)
        self._plot_eccentricity(axes[plot_idx])
        plot_idx += 1

        # Plot 6: Feeding Algorithm
        self._plot_feeding_algorithm(axes[plot_idx], show_xlabel=not has_gt)
        plot_idx += 1

        # Plot 7: Ground Truth (if available)
        if has_gt:
            self._plot_ground_truth(axes[plot_idx])

        # Link axes for synchronized zoom
        for ax in axes:
            ax.set_xlim([0, np.max(self.time_min)])

        plt.tight_layout()

        if save_path:
            fig.savefig(save_path, dpi=300, bbox_inches='tight')
            print(f"Interaction plot saved to: {save_path}")

        return fig

    def _plot_interaction_ethogram(self, ax: plt.Axes):
        """Plot 1: General interaction ethogram."""
        # Validate data format
        if self.interaction.ndim != 2:
            ax.text(0.5, 0.5, 'No ROI interaction data available',
                   ha='center', va='center', transform=ax.transAxes)
            ax.set_title('General Interaction', fontsize=9)
            ax.set_ylabel('ROI', fontsize=8)
            return

        bar_h = 0.8

        for r in range(self.n_rois):
            signal = self.interaction[:, r]
            self._plot_ethogram_bar(ax, self.time_min, signal, r + 1,
                                   bar_h, self.roi_colors[r], alpha=1.0)

        ax.set_ylim([0.5, self.n_rois + 0.5])
        ax.set_yticks(range(1, self.n_rois + 1))
        ax.set_ylabel('ROI', fontsize=10)
        ax.set_title(f'General Interaction - {self.video_name}',
                    fontweight='bold', fontsize=10)
        ax.invert_yaxis()
        ax.grid(True, alpha=0.3)
        ax.set_xticklabels([])

    def _plot_intensity_dominant(self, ax: plt.Axes):
        """Plot 2: Interaction intensity (dominant ROI only)."""
        if self.pixels.ndim != 2:
            ax.text(0.5, 0.5, 'No pixel data available',
                   ha='center', va='center', transform=ax.transAxes)
            ax.set_title('Interaction Intensity (Dominant ROI Only)', fontsize=9)
            return

        for r in range(self.n_rois):
            data_raw = self.pixels[:, r]
            data_plot = np.full_like(data_raw, np.nan)

            # Show only when this ROI is dominant
            is_dominant = (self.max_roi_idx == r) & (data_raw > 0)
            data_plot[is_dominant] = data_raw[is_dominant]

            ax.plot(self.time_min, data_plot, color=self.roi_colors[r], linewidth=1)

        ax.set_ylabel('Pixels', fontsize=10)
        ax.set_title('Interaction Intensity (Dominant ROI Only)', fontsize=9)
        ax.grid(True, alpha=0.3)
        ax.set_xticklabels([])

    def _plot_velocity(self, ax: plt.Axes):
        """Plot 3: Global mouse velocity."""
        if len(self.velocity) == 0:
            ax.text(0.5, 0.5, 'No velocity data available',
                   ha='center', va='center', transform=ax.transAxes)
            ax.set_title('Global Mouse Velocity', fontsize=9)
            return

        ax.plot(self.time_min, self.velocity, color=[0.2, 0.2, 0.2], linewidth=1)
        ax.set_ylabel('Px/Frame', fontsize=10)
        ax.set_title('Global Mouse Velocity', fontsize=9)
        ax.grid(True, alpha=0.3)
        ax.set_xticklabels([])

        # Set y-limit to 99th percentile
        max_vel = np.nanpercentile(self.velocity, 99)
        if not np.isnan(max_vel) and max_vel > 0:
            ax.set_ylim([0, max_vel * 1.1])

    def _plot_angles_dominant(self, ax: plt.Axes):
        """Plot 4: Body angle (dominant ROI only)."""
        if self.angles.size == 0:
            ax.text(0.5, 0.5, 'No angle data available',
                   ha='center', va='center', transform=ax.transAxes)
            ax.set_title('Body Angle (Dominant ROI Only)', fontsize=9)
            return

        if self.angles.ndim == 1:
            angles_matrix = self.angles.reshape(-1, 1)
        else:
            angles_matrix = self.angles

        # Extract angle of dominant ROI for each frame
        # This creates a single series that shows only the angle of whichever ROI is dominant
        n_frames = len(self.time_min)
        dominant_angles = np.full(n_frames, np.nan)
        dominant_colors = []

        for i in range(n_frames):
            dominant_roi = self.max_roi_idx[i]

            # Get angle from the dominant ROI
            if dominant_roi < angles_matrix.shape[1]:
                angle_value = angles_matrix[i, dominant_roi]

                # Only plot if angle is valid (not NaN)
                if not np.isnan(angle_value):
                    dominant_angles[i] = angle_value
                    dominant_colors.append(self.roi_colors[dominant_roi])
                else:
                    dominant_colors.append([0, 0, 0, 0])  # Transparent for NaN
            else:
                dominant_colors.append([0, 0, 0, 0])  # Transparent

        # Plot only valid points with their corresponding dominant ROI color
        valid_mask = ~np.isnan(dominant_angles)
        if np.any(valid_mask):
            times_valid = self.time_min[valid_mask]
            angles_valid = dominant_angles[valid_mask]
            colors_valid = [dominant_colors[i] for i in range(n_frames) if valid_mask[i]]

            # Scatter plot with color per point
            ax.scatter(times_valid, angles_valid, c=colors_valid, s=20, alpha=0.8)

        ax.set_ylabel('Deg', fontsize=10)
        ax.set_title('Body Angle (Dominant ROI Only)', fontsize=9)
        ax.set_ylim([-180, 180])
        ax.grid(True, alpha=0.3)
        ax.set_xticklabels([])

    def _plot_eccentricity(self, ax: plt.Axes):
        """Plot 5: Global eccentricity (raw)."""
        if len(self.eccentricity) == 0:
            ax.text(0.5, 0.5, 'No eccentricity data available',
                   ha='center', va='center', transform=ax.transAxes)
            ax.set_title('Global Eccentricity (Raw)', fontsize=9)
            return

        # Plot full vector without filtering
        ax.plot(self.time_min, self.eccentricity, color=[0.3, 0.3, 0.3], linewidth=1)
        ax.set_ylabel('Ecc (0-1)', fontsize=10)
        ax.set_title('Global Eccentricity (Raw)', fontsize=9)
        ax.set_ylim([0, 1])
        ax.grid(True, alpha=0.3)
        ax.set_xticklabels([])

    def _plot_feeding_algorithm(self, ax: plt.Axes, show_xlabel: bool = False):
        """Plot 6: Feeding algorithm detection."""
        if self.feeding.size == 0:
            ax.text(0.5, 0.5, 'No feeding data available',
                   ha='center', va='center', transform=ax.transAxes)
            ax.set_title('ALGORITHM FEEDING', fontsize=9)
            return

        bar_h = 0.8

        if self.feeding.ndim == 1:
            feeding_matrix = self.feeding.reshape(-1, 1)
        else:
            feeding_matrix = self.feeding

        for r in range(min(self.n_rois, feeding_matrix.shape[1])):
            # Show feeding only when dominant
            feeding_dominant = feeding_matrix[:, r] & (self.max_roi_idx == r)
            self._plot_ethogram_bar(ax, self.time_min, feeding_dominant, r + 1,
                                   bar_h, self.roi_colors[r], alpha=1.0)

        ax.set_ylim([0.5, self.n_rois + 0.5])
        ax.set_yticks(range(1, self.n_rois + 1))
        ax.set_ylabel('ROI', fontsize=10)
        ax.set_title('ALGORITHM FEEDING (Stable + Dominant)',
                    color='b', fontweight='bold', fontsize=9)
        ax.invert_yaxis()
        ax.grid(True, alpha=0.3)

        if show_xlabel:
            ax.set_xlabel('Time (Minutes)', fontsize=10)
        else:
            ax.set_xticklabels([])

    def _plot_ground_truth(self, ax: plt.Axes):
        """Plot 7: Ground truth from Crunchometer."""
        if self.matrix_data is None:
            return

        # Standardized color scheme for behaviors
        # Matrix_Data column 5: 0=Artifact, 1=Chow, 2=HFD, 3=Gnawing
        behavior_colors = {
            0: mcolors.to_rgba(get_color_by_code(0, 'matplotlib')),  # Artifact
            1: mcolors.to_rgba(get_color_by_code(1, 'matplotlib')),  # Chow
            2: mcolors.to_rgba(get_color_by_code(2, 'matplotlib')),  # HFD
            3: mcolors.to_rgba(get_color_by_code(3, 'matplotlib'))   # Gnawing
        }

        behavior_names = {
            0: 'Artifact',
            1: 'CHOW',
            2: 'HFD',
            3: 'Gnawing'
        }

        bar_h = 0.8

        # Plot events grouped by behavior type
        behaviors_present = sorted(set(self.matrix_data[:, 5].astype(int)))

        for idx, behavior_code in enumerate(behaviors_present):
            behavior_mask = self.matrix_data[:, 5] == behavior_code
            behavior_events = self.matrix_data[behavior_mask]

            if len(behavior_events) == 0:
                continue

            y_pos = idx + 1
            color = behavior_colors.get(behavior_code, mcolors.to_rgba('gray'))

            for event in behavior_events:
                start_sec = event[0]
                end_sec = event[1]
                t_start = start_sec / 60  # Convert to minutes
                t_end = end_sec / 60

                # Draw rectangle
                width = t_end - t_start
                rect = Rectangle((t_start, y_pos - bar_h/2), width, bar_h,
                               facecolor=color,
                               edgecolor='k', linewidth=0.5, alpha=1.0)
                ax.add_patch(rect)

        ax.set_ylim([0.5, len(behaviors_present) + 0.5])
        ax.set_yticks(range(1, len(behaviors_present) + 1))
        ax.set_yticklabels([behavior_names.get(b, f'Behavior {b}')
                           for b in behaviors_present])
        ax.set_ylabel('Behavior', fontsize=10)
        ax.set_title('GROUND TRUTH (Crunchometer)',
                    color='m', fontweight='bold', fontsize=9)
        ax.invert_yaxis()
        ax.grid(True, alpha=0.3)
        ax.set_xlabel('Time (Minutes)', fontsize=10)

    def _plot_ethogram_bar(self, ax: plt.Axes, t: np.ndarray, signal: np.ndarray,
                          y_pos: float, height: float, color: np.ndarray,
                          alpha: float = 1.0):
        """Helper function to plot ethogram-style bars."""
        # Find start and stop indices
        signal_padded = np.concatenate([[0], signal, [0]])
        edges = np.diff(signal_padded.astype(int))
        starts = np.where(edges == 1)[0]
        stops = np.where(edges == -1)[0]  # Fixed: removed -1 for 0-based indexing

        if len(starts) == 0:
            return

        # Plot rectangles
        for start_idx, stop_idx in zip(starts, stops):
            if stop_idx >= len(t):
                stop_idx = len(t) - 1

            t_start = t[start_idx]
            t_end = t[stop_idx]
            width = t_end - t_start

            rect = Rectangle((t_start, y_pos - height/2), width, height,
                           facecolor=color, edgecolor='none', alpha=alpha)
            ax.add_patch(rect)


def plot_interaction_results(results: Dict[str, Any],
                             matrix_data: Optional[np.ndarray] = None,
                             video_name: str = "Analysis",
                             save_path: Optional[str] = None) -> plt.Figure:
    """
    Convenience function to create interaction plot.

    Args:
        results: Analysis results dictionary
        matrix_data: Optional ground truth matrix
        video_name: Video name for title
        save_path: Optional save path

    Returns:
        Figure object
    """
    plotter = InteractionPlotter(results, matrix_data, video_name)
    return plotter.plot_all(save_path=save_path)


if __name__ == "__main__":
    # Test with synthetic data
    np.random.seed(42)
    n_frames = 10000

    # Create synthetic results
    time_min = np.arange(n_frames) / 600  # 10 fps, convert to minutes

    results = {
        'time_min': time_min,
        'roi_pixels': np.random.rand(n_frames, 2) * 100,
        'roi_interaction': (np.random.rand(n_frames, 2) > 0.8).astype(int),
        'angles': np.random.randn(n_frames, 2) * 30,
        'feeding_events': (np.random.rand(n_frames, 2) > 0.9).astype(int),
        'velocity': np.abs(np.random.randn(n_frames)) * 10,
        'eccentricity': np.random.rand(n_frames) * 0.8
    }

    # Plot
    fig = plot_interaction_results(results, video_name="Test_Video")
    plt.show()
