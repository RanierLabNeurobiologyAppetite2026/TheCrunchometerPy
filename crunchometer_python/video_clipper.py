"""
Video Clipper Module - Python port of clipAndJoinVideo.m
Clips and joins video segments with high fidelity using ffmpeg.

Author: Ranier Gutiérrez (Python Port)
"""

import subprocess
import os
from pathlib import Path
from typing import List, Tuple, Optional
import numpy as np

from app_paths import ffmpeg_path as _get_ffmpeg, ffprobe_path as _get_ffprobe, subprocess_args as _sp_args


class VideoClipper:
    """High-fidelity video segment extractor and joiner."""

    def __init__(self, video_file: str, ffmpeg_path: Optional[str] = None):
        """
        Initialize video clipper.

        Args:
            video_file: Path to input video file
            ffmpeg_path: Optional manual path to ffmpeg executable
        """
        self.video_file = Path(video_file)
        if not self.video_file.exists():
            raise FileNotFoundError(f"Video file not found: {video_file}")

        # Detect ffmpeg
        if ffmpeg_path:
            self.ffmpeg_cmd = ffmpeg_path
            self.ffprobe_cmd = str(Path(ffmpeg_path).parent / 'ffprobe')
        else:
            self.ffmpeg_cmd, self.ffprobe_cmd = self._detect_ffmpeg()

        # Get video duration
        self.duration = self._get_duration()
        print(f"Video Duration: {self.duration:.2f} seconds")

    def _detect_ffmpeg(self) -> Tuple[str, str]:
        """Detect FFmpeg using centralized app_paths module.
        Checks bundled binary first, then system PATH, then platform paths."""
        ff = _get_ffmpeg()
        fp = _get_ffprobe()
        # Verify ffmpeg is accessible
        try:
            subprocess.run([ff, '-version'],
                         capture_output=True, check=True, **_sp_args())
            return ff, fp
        except (subprocess.CalledProcessError, FileNotFoundError):
            raise RuntimeError("FFmpeg not found! Please install ffmpeg.")

    def _get_duration(self) -> float:
        """Get video duration using ffprobe."""
        cmd = [
            self.ffprobe_cmd,
            '-v', 'error',
            '-show_entries', 'format=duration',
            '-of', 'default=noprint_wrappers=1:nokey=1',
            str(self.video_file)
        ]

        result = subprocess.run(cmd, capture_output=True, text=True, check=True, **_sp_args())
        return float(result.stdout.strip())

    def clip_and_join(self,
                     segments: np.ndarray,
                     output_name: str = 'final_video_joined.mp4') -> str:
        """
        Clip and join video segments with high fidelity.

        Args:
            segments: Nx2 array of [start_time, end_time] in seconds
            output_name: Name of output file

        Returns:
            Path to output file
        """
        if segments.ndim != 2 or segments.shape[1] != 2:
            raise ValueError("Segments must be Nx2 array [start, end]")

        temp_clips = []
        temp_prefix = self.video_file.stem + '_temp_clip_'

        # Extract segments
        for i, (start_time, end_time) in enumerate(segments):
            # Validate times
            if start_time >= self.duration:
                print(f"Warning: Segment {i+1} starts after video ends. Skipping.")
                continue

            end_time = min(end_time, self.duration)
            duration = end_time - start_time

            output_segment = f"{temp_prefix}{i:03d}.mp4"

            # FFmpeg command for high-fidelity extraction
            # -crf 17: Visually lossless quality
            # -preset slow: Better compression efficiency
            # -c:a copy: Keep original audio exactly
            cmd = [
                self.ffmpeg_cmd,
                '-y',  # Overwrite output
                '-ss', f'{start_time:.3f}',
                '-i', str(self.video_file),
                '-t', f'{duration:.3f}',
                '-map', '0',  # Map all streams
                '-c:v', 'libx264',
                '-crf', '17',
                '-preset', 'slow',
                '-c:a', 'copy',
                output_segment
            ]

            print(f"Processing clip {i+1} ({start_time:.2f}s - {end_time:.2f}s)...")

            try:
                subprocess.run(cmd, capture_output=True, check=True, **_sp_args())
                temp_clips.append(output_segment)
            except subprocess.CalledProcessError as e:
                print(f"Error on segment {i+1}: {e.stderr.decode()}")
                # Cleanup on error
                for clip in temp_clips:
                    if os.path.exists(clip):
                        os.remove(clip)
                raise

        if not temp_clips:
            raise RuntimeError("No clips were successfully created")

        # Join segments using concat demuxer
        list_file = 'join_list.txt'
        with open(list_file, 'w') as f:
            for clip in temp_clips:
                # Use relative path with proper escaping
                f.write(f"file '{clip}'\n")

        print("Joining clips (Stream Copy)...")

        # Concat command (no re-encoding)
        concat_cmd = [
            self.ffmpeg_cmd,
            '-y',
            '-f', 'concat',
            '-safe', '0',
            '-i', list_file,
            '-c', 'copy',  # Stream copy, no re-encoding
            output_name
        ]

        try:
            subprocess.run(concat_cmd, capture_output=True, check=True, **_sp_args())

            # Cleanup temporary files
            os.remove(list_file)
            for clip in temp_clips:
                if os.path.exists(clip):
                    os.remove(clip)

            print("Done!")
            print("=" * 50)
            print(f"SUCCESS! High fidelity video saved as:")
            print(output_name)
            print("=" * 50)

            return output_name

        except subprocess.CalledProcessError as e:
            print(f"Error joining videos: {e.stderr.decode()}")
            raise


def clip_and_join_video_interactive(segments: np.ndarray,
                                    video_file: Optional[str] = None,
                                    output_name: str = 'final_video_joined.mp4') -> str:
    """
    Interactive wrapper for video clipping.

    Args:
        segments: Nx2 array of [start_time, end_time] in seconds
        video_file: Path to video (if None, will use file dialog)
        output_name: Output filename

    Returns:
        Path to output file
    """
    if video_file is None:
        from qtpy.QtWidgets import QFileDialog
        video_file, _ = QFileDialog.getOpenFileName(
            None,
            "Select Video Source",
            "",
            "Video Files (*.mp4 *.mkv *.mov *.avi);;All Files (*.*)"
        )
        if not video_file:
            raise ValueError("No file selected")

    clipper = VideoClipper(video_file)
    return clipper.clip_and_join(segments, output_name)


if __name__ == "__main__":
    # Test example
    import sys

    if len(sys.argv) > 1:
        video_path = sys.argv[1]
    else:
        print("Usage: python video_clipper.py <video_file>")
        sys.exit(1)

    # Example: Extract first 10-20s and 30-40s
    test_segments = np.array([
        [10, 20],
        [30, 40]
    ])

    clipper = VideoClipper(video_path)
    output = clipper.clip_and_join(test_segments, 'test_output.mp4')
    print(f"Output saved to: {output}")
