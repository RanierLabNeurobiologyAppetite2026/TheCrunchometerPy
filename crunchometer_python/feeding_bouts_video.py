"""
Feeding Bouts Video Generator - Creates summary videos of feeding behavior.

Python port of AllFeedingBouts_Optimized.m
Generates video compilations of feeding bouts with overlays and audio.

Author: Ranier Gutiérrez (Python Port)
"""

import os
import subprocess
import tempfile
import platform
from pathlib import Path
from typing import List, Tuple, Optional, Dict, Callable
from dataclasses import dataclass
from enum import Enum
import numpy as np

from app_paths import ffmpeg_path as _get_ffmpeg, subprocess_args as _sp_args


class OutputMode(Enum):
    """Output mode for video generation."""
    CHRONOLOGICAL = "chronological"                # All bouts in time order
    SEPARATE_BY_CONDITION = "separateByCondition"  # Separate files per condition
    CONCATENATED_BY_CONDITION = "concatenatedByCondition"  # Grouped by condition


@dataclass
class FeedingBout:
    """Represents a single feeding bout."""
    start_time: float
    end_time: float
    label_code: int  # 1=Chow, 2=HFD, 3=Gnawing

    @property
    def duration(self) -> float:
        return self.end_time - self.start_time

    @property
    def label_name(self) -> str:
        labels = {1: "Chow", 2: "HFD", 3: "Gnawing"}
        return labels.get(self.label_code, "Unknown")


@dataclass
class VideoGenerationResult:
    """Result of video generation."""
    success: bool
    output_files: List[str]
    message: str
    total_bouts: int = 0
    processed_bouts: int = 0


class FeedingBoutsVideoGenerator:
    """
    Generates summary videos of feeding bouts with overlays.

    Features:
    - Extracts clips for each feeding bout
    - Adds text overlays (bout type, counter)
    - Includes audio track
    - Multiple output modes (chronological, by condition)

    Parameters
    ----------
    ffmpeg_path : str, optional
        Path to ffmpeg executable. Auto-detected if None.
    """

    # Colors matching crunchometer/core/colors.py (RGB format for FFmpeg drawtext)
    # Using standard #RRGGBB format
    LABEL_COLORS = {
        1: "#EDAF21",   # Chow - Mustard yellow/gold
        2: "#B23333",   # HFD - Dark red
        3: "#333333",   # Gnawing - Very dark gray
    }

    def __init__(self, ffmpeg_path: Optional[str] = None):
        self.ffmpeg_path = ffmpeg_path or self._detect_ffmpeg()
        self.cancelled = False

    def _detect_ffmpeg(self) -> str:
        """Detect FFmpeg using centralized app_paths detection.
        Checks bundled binary first, then system PATH, then platform paths."""
        return _get_ffmpeg()

    def parse_matrix_data(self, matrix_data: np.ndarray) -> List[FeedingBout]:
        """
        Parse Matrix_Data into list of FeedingBout objects.

        Parameters
        ----------
        matrix_data : np.ndarray
            Matrix with columns: [start, end, ..., ..., ..., label_code]
            Label code > 0 indicates valid feeding bout

        Returns
        -------
        list
            List of FeedingBout objects
        """
        bouts = []

        # Ensure correct shape (N x 6)
        if matrix_data.shape[0] == 6 and matrix_data.shape[1] != 6:
            matrix_data = matrix_data.T

        for row in matrix_data:
            label_code = int(row[5]) if len(row) > 5 else 0
            if label_code > 0:
                bouts.append(FeedingBout(
                    start_time=float(row[0]),
                    end_time=float(row[1]),
                    label_code=label_code
                ))

        # Sort by start time
        bouts.sort(key=lambda b: b.start_time)
        return bouts

    def _get_system_font(self) -> str:
        """Get a system font path for ffmpeg drawtext."""
        system = platform.system()

        if system == 'Darwin':
            # Prefer .ttf over .ttc (TrueType Collection) for better FFmpeg compatibility
            fonts = [
                '/Library/Fonts/Arial.ttf',
                '/Library/Fonts/Verdana.ttf',
                '/Library/Fonts/Tahoma.ttf',
                '/System/Library/Fonts/Supplemental/Arial.ttf',
                '/System/Library/Fonts/Supplemental/Verdana.ttf',
                '/System/Library/Fonts/Helvetica.ttc',  # TTC as fallback
            ]
        elif system == 'Windows':
            fonts = [
                'C:/Windows/Fonts/arial.ttf',
                'C:/Windows/Fonts/calibri.ttf',
                'C:/Windows/Fonts/verdana.ttf',
            ]
        else:
            fonts = [
                '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
                '/usr/share/fonts/TTF/DejaVuSans.ttf',
            ]

        for font in fonts:
            if Path(font).exists():
                return font

        return ""  # Let ffmpeg use default

    def _build_overlay_filter(
        self,
        bout: FeedingBout,
        bout_index: int,
        total_bouts: int,
        counters: Dict[str, int],
        add_labels: bool = True,
        add_counter: bool = True,
        add_detailed_counters: bool = False
    ) -> str:
        """
        Build ffmpeg video filter for text overlays.

        Parameters
        ----------
        bout : FeedingBout
            Current feeding bout
        bout_index : int
            Index of current bout (1-based)
        total_bouts : int
            Total number of bouts
        counters : dict
            Current counts per condition
        add_labels : bool
            Add bout type label
        add_counter : bool
            Add feeding bout counter
        add_detailed_counters : bool
            Add per-condition counters

        Returns
        -------
        str
            FFmpeg filter string
        """
        filters = []
        font_path = self._get_system_font()

        # Font command - escape path for FFmpeg
        if font_path:
            # Escape special chars in font path for FFmpeg filter
            escaped_font = font_path.replace("\\", "\\\\").replace(":", "\\:")
            font_cmd = f"fontfile='{escaped_font}':"
        else:
            font_cmd = ""

        color = self.LABEL_COLORS.get(bout.label_code, "white")

        # Helper to escape text for FFmpeg drawtext filter
        def escape_text(text):
            # Escape special characters: \ ' :
            return text.replace("\\", "\\\\").replace("'", "\\'").replace(":", "\\:")

        # Top-left: Bout type label
        if add_labels:
            label_text = escape_text(bout.label_name)
            filters.append(
                f"drawtext={font_cmd}text='{label_text}':"
                f"fontcolor={color}:fontsize=36:x=20:y=20:"
                f"borderw=3:bordercolor=black"
            )

        # Top-right: Counters (no background box, using text border for visibility)
        if add_counter or add_detailed_counters:
            # Feeding bout counter with border for visibility
            if add_counter:
                counter_text = escape_text(f"Feeding Bout {bout_index}/{total_bouts}")
                filters.append(
                    f"drawtext={font_cmd}text='{counter_text}':"
                    f"fontcolor=white:fontsize=24:x=w-270:y=20:"
                    f"borderw=2:bordercolor=black"
                )

            # Detailed counters with border
            if add_detailed_counters:
                y_pos = 55
                for label_name, count in counters.items():
                    detail_text = escape_text(f"{label_name} {count}")
                    filters.append(
                        f"drawtext={font_cmd}text='{detail_text}':"
                        f"fontcolor=white:fontsize=20:x=w-270:y={y_pos}:"
                        f"borderw=2:bordercolor=black"
                    )
                    y_pos += 30

        return ",".join(filters) if filters else "null"

    def generate_video(
        self,
        matrix_data: np.ndarray,
        video_path: str,
        output_path: Optional[str] = None,
        audio_path: Optional[str] = None,
        output_mode: OutputMode = OutputMode.CHRONOLOGICAL,
        add_labels: bool = True,
        add_counter: bool = True,
        add_detailed_counters: bool = False,
        padding_before: float = 0.5,
        padding_after: float = 0.5,
        progress_callback: Optional[Callable[[int, int, str], None]] = None
    ) -> VideoGenerationResult:
        """
        Generate feeding bouts summary video.

        Parameters
        ----------
        matrix_data : np.ndarray
            Matrix_Data with feeding bout information
        video_path : str
            Path to source video file
        output_path : str, optional
            Output video path. Auto-generated if None.
        audio_path : str, optional
            Path to audio file (.ogg, .wav) to include
        output_mode : OutputMode
            How to organize output videos
        add_labels : bool
            Add bout type labels
        add_counter : bool
            Add feeding bout counter
        add_detailed_counters : bool
            Add per-condition counters
        padding_before : float
            Seconds to include before each bout
        padding_after : float
            Seconds to include after each bout
        progress_callback : callable, optional
            Function(current, total, message) for progress updates

        Returns
        -------
        VideoGenerationResult
            Result with output file paths and status
        """
        self.cancelled = False

        # Validate inputs
        video_path = Path(video_path)
        if not video_path.exists():
            return VideoGenerationResult(
                False, [], f"Video file not found: {video_path}", 0, 0
            )

        # Parse bouts
        bouts = self.parse_matrix_data(matrix_data)
        if not bouts:
            return VideoGenerationResult(
                False, [], "No valid feeding bouts found in Matrix_Data", 0, 0
            )

        total_bouts = len(bouts)

        # Set default output path
        if output_path is None:
            output_path = video_path.parent / f"{video_path.stem}_FeedingBouts.mp4"
        output_path = Path(output_path)

        # Create temp directory for clips
        temp_dir = tempfile.mkdtemp(prefix="feeding_bouts_")
        temp_clips = []

        try:
            # Initialize counters
            counters = {"Chow": 0, "HFD": 0, "Gnawing": 0}
            extraction_errors = []

            # Process each bout
            for i, bout in enumerate(bouts):
                if self.cancelled:
                    return VideoGenerationResult(
                        False, [], "Cancelled by user", total_bouts, i
                    )

                if progress_callback:
                    progress_callback(i + 1, total_bouts, f"Processing bout {i+1}: {bout.label_name}")

                # Update counters
                counters[bout.label_name] = counters.get(bout.label_name, 0) + 1

                # Calculate clip times with padding
                clip_start = max(0, bout.start_time - padding_before)
                clip_duration = bout.duration + padding_before + padding_after

                # Build filter
                overlay_filter = self._build_overlay_filter(
                    bout, i + 1, total_bouts, counters.copy(),
                    add_labels, add_counter, add_detailed_counters
                )

                # Output temp clip
                temp_clip = os.path.join(temp_dir, f"clip_{i:04d}.mp4")

                # FFmpeg command to extract and overlay
                cmd = [
                    self.ffmpeg_path, '-y',
                    '-ss', f'{clip_start:.4f}',
                    '-i', str(video_path),
                    '-t', f'{clip_duration:.4f}',
                ]

                # Add overlay filter if not null
                if overlay_filter != "null":
                    cmd.extend(['-vf', overlay_filter])

                # Encoding options
                cmd.extend([
                    '-c:v', 'libx264',
                    '-crf', '18',
                    '-preset', 'fast',
                    '-c:a', 'aac', '-b:a', '192k',
                    temp_clip
                ])

                result = subprocess.run(cmd, capture_output=True, **_sp_args())
                if result.returncode != 0:
                    # Log error with details
                    error_msg = result.stderr.decode('utf-8', errors='replace') if result.stderr else 'Unknown error'
                    print(f"[DEBUG] FFmpeg filter failed for bout {i+1}")
                    print(f"[DEBUG] Filter: {overlay_filter[:200] if overlay_filter else 'None'}")
                    print(f"[DEBUG] Error: {error_msg[:300]}")
                    extraction_errors.append(f"Bout {i+1}: {error_msg[:100]}")

                    # Retry without overlay filter
                    if overlay_filter != "null":
                        print(f"[DEBUG] Retrying bout {i+1} without overlay...")
                        cmd_simple = [
                            self.ffmpeg_path, '-y',
                            '-ss', f'{clip_start:.4f}',
                            '-i', str(video_path),
                            '-t', f'{clip_duration:.4f}',
                            '-c:v', 'libx264', '-crf', '18', '-preset', 'fast',
                            '-c:a', 'aac', '-b:a', '192k',
                            temp_clip
                        ]
                        result_simple = subprocess.run(cmd_simple, capture_output=True, **_sp_args())
                        if result_simple.returncode == 0 and os.path.exists(temp_clip):
                            temp_clips.append(temp_clip)
                            print(f"[DEBUG] Bout {i+1} succeeded without overlay")
                        else:
                            err2 = result_simple.stderr.decode('utf-8', errors='replace') if result_simple.stderr else 'Unknown'
                            print(f"[DEBUG] Simple extraction also failed: {err2[:200]}")
                elif os.path.exists(temp_clip):
                    # Only add if file was successfully created
                    temp_clips.append(temp_clip)

            if not temp_clips:
                error_detail = "; ".join(extraction_errors[:3]) if extraction_errors else "Unknown error"
                return VideoGenerationResult(
                    False, [], f"No clips were created. Errors: {error_detail}", total_bouts, 0
                )

            # Concatenate clips
            if progress_callback:
                progress_callback(total_bouts, total_bouts, "Concatenating clips...")

            output_files = []

            if output_mode == OutputMode.CHRONOLOGICAL:
                # Concatenate all clips
                final_output = str(output_path)
                self._concatenate_clips(temp_clips, final_output, audio_path)
                output_files.append(final_output)

            elif output_mode == OutputMode.SEPARATE_BY_CONDITION:
                # Group clips by condition and create separate files
                for condition in ["Chow", "HFD", "Gnawing"]:
                    condition_clips = [
                        temp_clips[i] for i, b in enumerate(bouts)
                        if b.label_name == condition
                    ]
                    if condition_clips:
                        cond_output = str(output_path.parent / f"{output_path.stem}_{condition}.mp4")
                        self._concatenate_clips(condition_clips, cond_output, audio_path)
                        output_files.append(cond_output)

            elif output_mode == OutputMode.CONCATENATED_BY_CONDITION:
                # Group by condition but in single file
                ordered_clips = []
                for condition in ["Chow", "HFD", "Gnawing"]:
                    for i, b in enumerate(bouts):
                        if b.label_name == condition:
                            ordered_clips.append(temp_clips[i])

                final_output = str(output_path)
                self._concatenate_clips(ordered_clips, final_output, audio_path)
                output_files.append(final_output)

            return VideoGenerationResult(
                True, output_files,
                f"Successfully created {len(output_files)} video(s)",
                total_bouts, total_bouts
            )

        except Exception as e:
            return VideoGenerationResult(
                False, [], f"Error: {str(e)}", total_bouts, 0
            )
        finally:
            # Cleanup temp files
            for clip in temp_clips:
                try:
                    if os.path.exists(clip):
                        os.remove(clip)
                except:
                    pass
            try:
                os.rmdir(temp_dir)
            except:
                pass

    def _concatenate_clips(
        self,
        clips: List[str],
        output_path: str,
        audio_path: Optional[str] = None
    ):
        """
        Concatenate video clips into single file.

        Parameters
        ----------
        clips : list
            List of clip file paths
        output_path : str
            Output file path
        audio_path : str, optional
            Audio file to mix in
        """
        # Filter to only existing clips
        existing_clips = [c for c in clips if os.path.exists(c)]

        if not existing_clips:
            raise ValueError("No valid clip files exist for concatenation")

        # Create concat list file
        list_file = output_path + ".txt"
        with open(list_file, 'w') as f:
            for clip in existing_clips:
                # Escape single quotes in path for FFmpeg concat format
                escaped_path = clip.replace("'", "'\\''")
                f.write(f"file '{escaped_path}'\n")

        try:
            # Base concat command
            cmd = [
                self.ffmpeg_path, '-y',
                '-f', 'concat', '-safe', '0',
                '-i', list_file,
            ]

            # Add audio if provided
            if audio_path and Path(audio_path).exists():
                cmd.extend(['-i', audio_path])
                # Map video from concat, audio from file
                cmd.extend([
                    '-map', '0:v', '-map', '1:a',
                    '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k',
                    '-shortest'
                ])
            else:
                cmd.extend(['-c', 'copy'])

            cmd.append(output_path)

            result = subprocess.run(cmd, capture_output=True, **_sp_args())
            if result.returncode != 0:
                error_msg = result.stderr.decode('utf-8', errors='replace') if result.stderr else 'Unknown error'
                raise RuntimeError(f"FFmpeg concat failed: {error_msg}")

        finally:
            # Cleanup list file
            if os.path.exists(list_file):
                os.remove(list_file)

    def cancel(self):
        """Cancel ongoing generation."""
        self.cancelled = True


def generate_feeding_bouts_video(
    matrix_data: np.ndarray,
    video_path: str,
    output_path: Optional[str] = None,
    audio_path: Optional[str] = None,
    output_mode: str = "chronological",
    add_labels: bool = True,
    add_counter: bool = True,
    progress_callback: Optional[Callable] = None
) -> VideoGenerationResult:
    """
    Convenience function to generate feeding bouts video.

    Parameters
    ----------
    matrix_data : np.ndarray
        Matrix_Data array
    video_path : str
        Source video path
    output_path : str, optional
        Output video path
    audio_path : str, optional
        Audio file path
    output_mode : str
        "chronological", "separateByCondition", or "concatenatedByCondition"
    add_labels : bool
        Add bout type labels
    add_counter : bool
        Add bout counter
    progress_callback : callable, optional
        Progress callback function

    Returns
    -------
    VideoGenerationResult
        Result object
    """
    generator = FeedingBoutsVideoGenerator()

    mode_map = {
        "chronological": OutputMode.CHRONOLOGICAL,
        "separateByCondition": OutputMode.SEPARATE_BY_CONDITION,
        "concatenatedByCondition": OutputMode.CONCATENATED_BY_CONDITION,
    }
    mode = mode_map.get(output_mode, OutputMode.CHRONOLOGICAL)

    return generator.generate_video(
        matrix_data=matrix_data,
        video_path=video_path,
        output_path=output_path,
        audio_path=audio_path,
        output_mode=mode,
        add_labels=add_labels,
        add_counter=add_counter,
        progress_callback=progress_callback
    )


if __name__ == "__main__":
    # Test with dummy data
    import sys

    if len(sys.argv) < 3:
        print("Usage: python feeding_bouts_video.py <mat_file> <video_file> [audio_file]")
        sys.exit(1)

    import scipy.io as sio

    mat_file = sys.argv[1]
    video_file = sys.argv[2]
    audio_file = sys.argv[3] if len(sys.argv) > 3 else None

    # Load Matrix_Data
    data = sio.loadmat(mat_file)
    matrix_data = data['Matrix_Data']

    def on_progress(current, total, msg):
        print(f"[{current}/{total}] {msg}")

    result = generate_feeding_bouts_video(
        matrix_data=matrix_data,
        video_path=video_file,
        audio_path=audio_file,
        output_mode="chronological",
        add_labels=True,
        add_counter=True,
        progress_callback=on_progress
    )

    print(f"\nResult: {result.success}")
    print(f"Message: {result.message}")
    if result.output_files:
        print(f"Output files: {result.output_files}")
