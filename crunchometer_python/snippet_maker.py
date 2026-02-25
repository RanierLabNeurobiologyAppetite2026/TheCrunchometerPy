#!/usr/bin/env python3
"""
Snippet Maker - Create video clips for each detected bite event
Equivalent to SnippetMakerAudio_Optimized.m
"""

import subprocess
from pathlib import Path
import numpy as np
import cv2
from typing import List, Tuple
import json

from app_paths import ffmpeg_path as _get_ffmpeg, subprocess_args as _sp_args


class SnippetMaker:
    """
    Create video and audio snippets for each detected feeding event.

    Equivalent to MATLAB's SnippetMakerAudio_Optimized function.
    """

    def __init__(self, video_file: str, audio_file: str, output_base_name: str,
                 method_name: str = "Threshold"):
        """
        Initialize snippet maker.

        Parameters
        ----------
        video_file : str
            Path to video file
        audio_file : str
            Path to audio file
        output_base_name : str
            Base name for output files
        method_name : str
            Detection method used ("Threshold", "SVM", "ResNet")
        """
        self.video_file = Path(video_file)
        self.audio_file = Path(audio_file)
        self.output_base_name = output_base_name
        self.method_name = method_name

        # Validate file extensions
        video_ext = self.video_file.suffix.lower()
        audio_ext = self.audio_file.suffix.lower()

        # VIDEO: Accept all formats - no restrictions
        common_video_exts = ['.mp4', '.mkv', '.avi', '.mov', '.wmv', '.flv', '.webm']
        if video_ext not in common_video_exts:
            print(f"ℹ Video format: {video_ext} (unusual format, but will attempt to process)")

        # AUDIO: Preferred .ogg, but accepts others
        valid_audio_exts = ['.ogg', '.wav', '.mp3', '.flac', '.m4a', '.aac']
        if audio_ext not in valid_audio_exts:
            print(f"⚠ Warning: Audio format '{audio_ext}' may not be fully compatible.")
            print(f"  Recommended: .ogg | Also supported: .wav, .mp3, .flac, .m4a, .aac")
        elif audio_ext != '.ogg':
            print(f"ℹ Note: Recommended audio format is .ogg for best compatibility")

        # Create output folder
        # Organized structure: if video is in a folder containing "Video", create snippets at parent level
        # Examples: Video_Data/, video_data/, VideoData/, Videos/, Video/, MyVideos/
        subject = output_base_name.split('_')[0]
        snippets_folder_name = f"Snippets_{method_name}_{subject}"

        parent_folder_name = self.video_file.parent.name.lower()

        if 'video' in parent_folder_name:
            # Video in Video* folder → create snippets at parent level
            # Example: /path/Video_Data/video.mp4 → /path/Snippets_Threshold_video/
            self.output_folder = self.video_file.parent.parent / snippets_folder_name
        else:
            # Video elsewhere → create snippets next to video
            self.output_folder = self.video_file.parent / snippets_folder_name

        self.output_folder.mkdir(exist_ok=True)

        # Get video info
        cap = cv2.VideoCapture(str(self.video_file))
        self.fps = cap.get(cv2.CAP_PROP_FPS)
        self.total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        self.duration = self.total_frames / self.fps
        cap.release()

    def create_snippets(self, time_intervals: np.ndarray,
                       categories: List[str] = None,
                       padding: float = 0.5) -> str:
        """
        Create video snippets for each time interval.

        Parameters
        ----------
        time_intervals : np.ndarray
            Array of [start_time, end_time] pairs in seconds
        categories : List[str], optional
            Category for each interval (CHOW, HFD, etc.)
        padding : float
            Extra seconds to add before/after each interval

        Returns
        -------
        str
            Path to output folder
        """
        n_snippets = len(time_intervals)
        print(f"Creating {n_snippets} snippets in: {self.output_folder}")

        # Create category folders
        if categories:
            for cat in set(categories):
                (self.output_folder / cat).mkdir(exist_ok=True)

        for i, interval in enumerate(time_intervals):
            try:
                start_time = max(0, interval[0] - padding)
                end_time = min(self.duration, interval[1] + padding)

                # Determine output folder/file
                if categories and i < len(categories):
                    category = categories[i]
                    output_subdir = self.output_folder / category
                else:
                    category = "Uncategorized"
                    output_subdir = self.output_folder

                snippet_name = f"{self.output_base_name}_Snippet_{i+1}.mp4"
                output_file = output_subdir / snippet_name

                # Create snippet using ffmpeg
                success = self._create_snippet_ffmpeg(
                    start_time, end_time, output_file
                )

                if success:
                    print(f"  ✓ Snippet {i+1}/{n_snippets}: {category} ({end_time-start_time:.2f}s)")
                else:
                    print(f"  ✗ Failed: Snippet {i+1}")

            except Exception as e:
                print(f"  ✗ Error creating snippet {i+1}: {e}")

        # Save metadata
        self._save_metadata(time_intervals, categories)

        return str(self.output_folder)

    def _create_snippet_ffmpeg(self, start_time: float, end_time: float,
                               output_file: Path) -> bool:
        """Create a single snippet using ffmpeg."""
        try:
            duration = end_time - start_time

            cmd = [
                _get_ffmpeg(),
                '-ss', str(start_time),
                '-i', str(self.video_file),
                '-t', str(duration),
                '-c:v', 'libx264',
                '-c:a', 'aac',
                '-preset', 'fast',
                '-y',
                str(output_file)
            ]

            result = subprocess.run(
                cmd,
                capture_output=True,
                check=True,
                **_sp_args()
            )
            return True

        except subprocess.CalledProcessError as e:
            print(f"FFmpeg error: {e.stderr.decode()}")
            return False
        except FileNotFoundError:
            print("FFmpeg not found. Please install ffmpeg.")
            return False

    def _save_metadata(self, time_intervals: np.ndarray,
                      categories: List[str] = None):
        """Save snippet metadata to JSON."""
        metadata = {
            'video_file': str(self.video_file),
            'audio_file': str(self.audio_file),
            'method': self.method_name,
            'n_snippets': len(time_intervals),
            'fps': self.fps,
            'snippets': []
        }

        for i, interval in enumerate(time_intervals):
            snippet_info = {
                'index': i + 1,
                'start_time': float(interval[0]),
                'end_time': float(interval[1]),
                'duration': float(interval[1] - interval[0]),
                'category': categories[i] if categories and i < len(categories) else 'Uncategorized'
            }
            metadata['snippets'].append(snippet_info)

        metadata_file = self.output_folder / 'snippets_metadata.json'
        with open(metadata_file, 'w') as f:
            json.dump(metadata, f, indent=2)

        print(f"✓ Metadata saved to: {metadata_file}")


def create_snippets_from_detection(video_file: str, audio_file: str,
                                   detection_results, output_base: str,
                                   method: str = "Threshold") -> str:
    """
    Convenience function to create snippets from detection results.

    Parameters
    ----------
    video_file : str
        Path to video
    audio_file : str
        Path to audio
    detection_results : CrunchometerResults
        Detection results object
    output_base : str
        Base name for outputs
    method : str
        Detection method name

    Returns
    -------
    str
        Path to snippets folder
    """
    maker = SnippetMaker(video_file, audio_file, output_base, method)

    # Extract time intervals from results
    # DO NOT pass categories - generate all snippets in root folder first
    # Motion energy will classify and move them later
    bouts = detection_results.detection.bouts
    time_intervals = np.array([[b.start_time, b.end_time] for b in bouts])

    # Pass None for categories to generate all snippets in root folder
    return maker.create_snippets(time_intervals, categories=None)


if __name__ == "__main__":
    print("Snippet Maker - Use via GUI or import as module")
