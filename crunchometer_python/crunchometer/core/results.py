"""
Results container and export module for The Crunchometer.

This module provides the CrunchometerResults class that combines
detection results, tracking data, and metrics, with export
functionality to various formats.

Equivalent to MATLAB's Parameters structure and export functions.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import numpy as np
import pandas as pd

from crunchometer.core.detection import DetectionResult, EventLabel

logger = logging.getLogger(__name__)


@dataclass
class CrunchometerResults:
    """
    Complete results container for Crunchometer analysis.
    
    Combines all analysis outputs into a single exportable structure,
    equivalent to MATLAB's Parameters structure plus Matrix_Data.
    
    Attributes
    ----------
    detection : DetectionResult
        Feeding event detection results
    tracking : Optional[TrackingResult]
        Mouse tracking results (if video was analyzed)
    audio_path : str
        Path to analyzed audio file
    video_path : str
        Path to analyzed video file
    parameters : dict
        All analysis parameters used
    timestamp : datetime
        When analysis was performed
    """
    detection: DetectionResult
    tracking: Any = None  # TrackingResult, but avoiding circular import
    audio_path: str = ""
    video_path: str = ""
    parameters: Dict[str, Any] = field(default_factory=dict)
    timestamp: datetime = field(default_factory=datetime.now)
    
    @property
    def name(self) -> str:
        """Generate base name from audio file."""
        if self.audio_path:
            return Path(self.audio_path).stem
        return "crunchometer_results"
    
    def get_summary_metrics(self) -> Dict[str, Dict[str, float]]:
        """
        Calculate summary metrics for all event types.
        
        Equivalent to MATLAB bite_tbl output from ethogramPlot.
        
        Returns
        -------
        dict
            Nested dict with metrics for each event type
        """
        metrics = {}
        
        # Get metrics for each label type
        for label in [EventLabel.CHOW, EventLabel.HFD, EventLabel.GNAWING, EventLabel.ARTIFACT]:
            filtered = self.detection.filter_by_label(label)
            label_metrics = filtered.get_metrics()
            metrics[label.name] = label_metrics
        
        # Combined Chow + HFD
        combined_bouts = [
            b for b in self.detection.bouts 
            if b.label in (EventLabel.CHOW, EventLabel.HFD)
        ]
        if combined_bouts:
            durations = [b.duration for b in combined_bouts]
            start_times = sorted([b.start_time for b in combined_bouts])
            end_times = sorted([b.end_time for b in combined_bouts])
            
            if len(start_times) > 1:
                ibis = [start_times[i+1] - end_times[i] for i in range(len(start_times)-1)]
                mean_ibi = np.mean(ibis)
            else:
                mean_ibi = np.nan
            
            metrics['COMBINED'] = {
                'n_events': len(combined_bouts),
                'total_duration_s': sum(durations),
                'mean_duration_s': np.mean(durations),
                'mean_isi_s': mean_ibi,
                'latency_first_s': start_times[0],
            }
        else:
            metrics['COMBINED'] = {
                'n_events': 0,
                'total_duration_s': 0.0,
                'mean_duration_s': 0.0,
                'mean_isi_s': np.nan,
                'latency_first_s': np.nan,
            }
        
        return metrics
    
    def to_matrix(self) -> np.ndarray:
        """
        Get results as MATLAB-compatible Matrix_Data.
        
        Columns: [start_time, end_time, duration, event_count, power_db, label]
        """
        return self.detection.to_matrix()
    
    def to_dataframe(self) -> pd.DataFrame:
        """
        Get results as pandas DataFrame.
        
        Equivalent to MATLAB Crunchometer_feeding_table.
        """
        return self.detection.to_dataframe()
    
    def to_metrics_dataframe(self) -> pd.DataFrame:
        """Get summary metrics as DataFrame."""
        metrics = self.get_summary_metrics()
        
        rows = []
        for label_name, label_metrics in metrics.items():
            row = {'Behavior': label_name}
            row.update(label_metrics)
            rows.append(row)
        
        return pd.DataFrame(rows)
    
    def to_excel(
        self,
        path: Union[str, Path],
        include_tracking: bool = True,
    ) -> Path:
        """
        Export results to Excel file.
        
        Creates workbook with sheets:
        - Events: Individual feeding events
        - Summary: Summary metrics table
        - Parameters: Analysis parameters
        - Tracking: Mouse tracking data (if available)
        
        Parameters
        ----------
        path : str or Path
            Output file path (.xlsx)
        include_tracking : bool
            Include tracking data sheet if available
            
        Returns
        -------
        Path
            Path to created file
        """
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        
        logger.info(f"Exporting results to: {path}")
        
        with pd.ExcelWriter(path, engine='openpyxl') as writer:
            # Events sheet
            events_df = self.to_dataframe()
            events_df.to_excel(writer, sheet_name='Events', index=False)
            
            # Summary metrics sheet
            metrics_df = self.to_metrics_dataframe()
            metrics_df.to_excel(writer, sheet_name='Summary', index=False)
            
            # Parameters sheet
            params_data = []
            for key, value in self.parameters.items():
                params_data.append({'Parameter': key, 'Value': str(value)})
            params_data.append({'Parameter': 'analysis_timestamp', 'Value': str(self.timestamp)})
            params_data.append({'Parameter': 'audio_file', 'Value': self.audio_path})
            params_data.append({'Parameter': 'video_file', 'Value': self.video_path})
            
            params_df = pd.DataFrame(params_data)
            params_df.to_excel(writer, sheet_name='Parameters', index=False)
            
            # Tracking sheet (if available)
            if include_tracking and self.tracking is not None:
                tracking_df = pd.DataFrame({
                    'time_s': self.tracking.timestamps,
                    'x': self.tracking.centroids[:, 0],
                    'y': self.tracking.centroids[:, 1],
                    'velocity': self.tracking.velocities if len(self.tracking.velocities) > 0 else np.nan,
                })
                
                # Add ROI occupancy columns
                for roi_name, occupancy in self.tracking.roi_occupancy.items():
                    tracking_df[f'in_{roi_name}'] = occupancy
                
                tracking_df.to_excel(writer, sheet_name='Tracking', index=False)
        
        logger.info(f"Excel export complete: {path}")
        return path
    
    def to_csv(
        self,
        path: Union[str, Path],
        events_only: bool = False,
    ) -> Path:
        """
        Export events to CSV file.
        
        Parameters
        ----------
        path : str or Path
            Output file path (.csv)
        events_only : bool
            If True, only export events table
            
        Returns
        -------
        Path
            Path to created file
        """
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        
        if events_only:
            self.to_dataframe().to_csv(path, index=False)
        else:
            # Include metrics in header comment
            metrics = self.get_summary_metrics()
            
            with open(path, 'w') as f:
                f.write(f"# Crunchometer Results - {self.timestamp}\n")
                f.write(f"# Audio: {self.audio_path}\n")
                f.write(f"# Total events: {self.detection.n_bouts}\n")
                f.write(f"# Total duration: {self.detection.total_duration:.1f}s\n")
                f.write("#\n")
            
            self.to_dataframe().to_csv(path, mode='a', index=False)
        
        logger.info(f"CSV export complete: {path}")
        return path
    
    def to_json(self, path: Union[str, Path]) -> Path:
        """
        Export results to JSON file.
        
        Useful for web applications or data interchange.
        
        Parameters
        ----------
        path : str or Path
            Output file path (.json)
            
        Returns
        -------
        Path
            Path to created file
        """
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        
        data = {
            'metadata': {
                'timestamp': self.timestamp.isoformat(),
                'audio_path': self.audio_path,
                'video_path': self.video_path,
                'crunchometer_version': '2.0.0',
            },
            'parameters': self.parameters,
            'events': self.to_dataframe().to_dict(orient='records'),
            'summary': self.get_summary_metrics(),
        }
        
        with open(path, 'w') as f:
            json.dump(data, f, indent=2, default=str)
        
        logger.info(f"JSON export complete: {path}")
        return path
    
    def to_mat(self, path: Union[str, Path]) -> Path:
        """
        Export results to MATLAB .mat file.
        
        Creates file compatible with MATLAB Crunchometer loading.
        
        Parameters
        ----------
        path : str or Path
            Output file path (.mat)
            
        Returns
        -------
        Path
            Path to created file
        """
        from scipy.io import savemat
        
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        
        # Prepare MATLAB-compatible data
        mat_data = {
            'Matrix_Data': self.to_matrix(),
            'Parameters': {
                'threshold': self.detection.threshold,
                'method': self.detection.method,
                **self.parameters,
            },
        }
        
        # Add tracking if available
        if self.tracking is not None:
            mat_data['centroids'] = self.tracking.centroids
            mat_data['timestamps'] = self.tracking.timestamps
            mat_data['velocities'] = self.tracking.velocities
        
        savemat(path, mat_data)
        
        logger.info(f"MATLAB export complete: {path}")
        return path
    
    def save(self, base_path: Union[str, Path]) -> Dict[str, Path]:
        """
        Save results in multiple formats.
        
        Creates:
        - {base_path}.xlsx - Full Excel workbook
        - {base_path}.csv - Events CSV
        - {base_path}.mat - MATLAB compatible
        
        Parameters
        ----------
        base_path : str or Path
            Base path without extension
            
        Returns
        -------
        dict
            Paths to created files
        """
        base_path = Path(base_path)
        
        paths = {
            'excel': self.to_excel(base_path.with_suffix('.xlsx')),
            'csv': self.to_csv(base_path.with_suffix('.csv')),
            'mat': self.to_mat(base_path.with_suffix('.mat')),
        }
        
        return paths


def load_matlab_results(path: Union[str, Path]) -> CrunchometerResults:
    """
    Load results from MATLAB .mat file.
    
    Compatible with files created by CrunchometerV2_main.m
    
    Parameters
    ----------
    path : str or Path
        Path to .mat file
        
    Returns
    -------
    CrunchometerResults
        Loaded results
    """
    from scipy.io import loadmat
    from crunchometer.core.detection import FeedingBout
    
    path = Path(path)
    logger.info(f"Loading MATLAB results: {path}")
    
    mat_data = loadmat(path, squeeze_me=True, struct_as_record=False)
    
    # Extract Matrix_Data
    matrix_data = mat_data.get('Matrix_Data', np.array([]))
    
    # Convert to bouts
    bouts = []
    if len(matrix_data.shape) == 2 and matrix_data.shape[0] > 0:
        for row in matrix_data:
            bout = FeedingBout(
                start_time=float(row[0]),
                end_time=float(row[1]),
                event_count=int(row[3]) if len(row) > 3 else 1,
                power_db=float(row[4]) if len(row) > 4 else 0.0,
                label=EventLabel(int(row[5])) if len(row) > 5 else EventLabel.CHOW,
            )
            bouts.append(bout)
    
    # Extract parameters
    params = {}
    if 'Parameters' in mat_data:
        mat_params = mat_data['Parameters']
        if hasattr(mat_params, '_fieldnames'):
            for field in mat_params._fieldnames:
                params[field] = getattr(mat_params, field)
    
    detection = DetectionResult(
        bouts=bouts,
        threshold=params.get('threshold', -88),
        method=params.get('method', 'threshold'),
        parameters=params,
    )
    
    return CrunchometerResults(
        detection=detection,
        parameters=params,
    )
