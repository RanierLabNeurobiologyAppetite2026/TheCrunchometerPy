"""
Audio Extractor Module - Python port of TheCrunchometerAudioExtractor.m

Batch extraction of audio from video files using ffmpeg.
Supports parallel processing for high throughput.

Author: Ranier Gutiérrez (Python Port)
"""

import subprocess
import os
import time
import platform
from pathlib import Path
from typing import List, Tuple, Optional, Callable, Dict
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from enum import Enum
import logging

from app_paths import ffmpeg_path as _get_ffmpeg, ffprobe_path as _get_ffprobe, subprocess_args as _sp_args

logger = logging.getLogger(__name__)


class ExtractionStatus(Enum):
    """Status of individual file extraction."""
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    SKIPPED = "skipped"
    ERROR = "error"


@dataclass
class ExtractionResult:
    """
    Result of a single file extraction.

    Attributes
    ----------
    input_file : str
        Path to source video file
    output_file : str
        Path to output audio file
    status : ExtractionStatus
        Status of the extraction
    message : str
        Human-readable status message
    duration_ms : float
        Time taken for extraction in milliseconds
    """
    input_file: str
    output_file: str
    status: ExtractionStatus
    message: str
    duration_ms: float = 0.0


@dataclass
class BatchProgress:
    """
    Progress information for batch extraction.

    Attributes
    ----------
    current : int
        Current file index (1-based)
    total : int
        Total number of files
    current_file : str
        Name of current file being processed
    status : str
        Current status message
    percent : float
        Completion percentage (0-100)
    """
    current: int
    total: int
    current_file: str
    status: str
    percent: float = field(init=False)

    def __post_init__(self):
        self.percent = (self.current / self.total * 100) if self.total > 0 else 0


class AudioExtractor:
    """
    Batch audio extractor from video files.

    Python equivalent of TheCrunchometerAudioExtractor.m
    Uses ffmpeg for high-quality audio extraction.

    Parameters
    ----------
    ffmpeg_path : str, optional
        Manual path to ffmpeg executable. If None, auto-detects.

    Attributes
    ----------
    SUPPORTED_VIDEO_FORMATS : set
        Set of supported video file extensions
    SUPPORTED_AUDIO_FORMATS : set
        Set of supported output audio formats

    Examples
    --------
    >>> extractor = AudioExtractor()
    >>> videos = extractor.scan_folder("/path/to/videos")
    >>> results = extractor.extract_batch(videos, "/output/folder")
    """

    # Supported formats (matching MATLAB original)
    SUPPORTED_VIDEO_FORMATS = {'.mp4', '.avi', '.mov', '.mkv', '.m4v'}
    SUPPORTED_AUDIO_FORMATS = {'.ogg', '.wav', '.mp3', '.flac', '.aac'}

    # FFmpeg quality settings for OGG Vorbis (0=worst, 10=best)
    OGG_QUALITY_MAP = {
        'low': 3,
        'medium': 5,
        'high': 8,
        'maximum': 10
    }

    def __init__(self, ffmpeg_path: Optional[str] = None):
        """
        Initialize extractor with ffmpeg detection.

        Parameters
        ----------
        ffmpeg_path : str, optional
            Manual path to ffmpeg. If None, auto-detects.

        Raises
        ------
        RuntimeError
            If ffmpeg is not found
        """
        self.ffmpeg_cmd, self.ffprobe_cmd = self._detect_ffmpeg(ffmpeg_path)
        self.cancelled = False
        self._active_processes: List[subprocess.Popen] = []

        logger.info(f"AudioExtractor initialized with ffmpeg: {self.ffmpeg_cmd}")

    def _detect_ffmpeg(self, manual_path: Optional[str] = None) -> Tuple[str, str]:
        """
        Detect ffmpeg installation.
        Uses centralized app_paths module which checks bundled binaries first,
        then system PATH, then common platform-specific locations.

        Parameters
        ----------
        manual_path : str, optional
            Manual path to ffmpeg executable

        Returns
        -------
        tuple
            (ffmpeg_path, ffprobe_path)

        Raises
        ------
        RuntimeError
            If ffmpeg is not found
        """
        if manual_path:
            ffprobe_p = str(Path(manual_path).parent / 'ffprobe')
            if platform.system() == 'Windows':
                ffprobe_p += '.exe'
            return manual_path, ffprobe_p

        # Use centralized detection (checks bundle, PATH, platform paths)
        ff = _get_ffmpeg()
        fp = _get_ffprobe()

        # Verify ffmpeg is actually accessible
        try:
            subprocess.run(
                [ff, '-version'],
                capture_output=True,
                check=True,
                **_sp_args()
            )
            return ff, fp
        except (subprocess.CalledProcessError, FileNotFoundError):
            raise RuntimeError(
                "FFmpeg not found! Please install ffmpeg:\n"
                "  macOS: brew install ffmpeg\n"
                "  Ubuntu: sudo apt install ffmpeg\n"
                "  Windows: Download from https://ffmpeg.org/download.html"
            )

    def scan_folder(self, folder: str, recursive: bool = False) -> List[Path]:
        """
        Scan folder for supported video files.

        Parameters
        ----------
        folder : str
            Path to folder to scan
        recursive : bool
            If True, scan subfolders recursively

        Returns
        -------
        list
            List of Path objects for found video files
        """
        folder_path = Path(folder)

        if not folder_path.exists():
            logger.warning(f"Folder does not exist: {folder}")
            return []

        if not folder_path.is_dir():
            logger.warning(f"Path is not a folder: {folder}")
            return []

        video_files = []

        if recursive:
            pattern_func = folder_path.rglob
        else:
            pattern_func = folder_path.glob

        for ext in self.SUPPORTED_VIDEO_FORMATS:
            # Handle case sensitivity
            video_files.extend(pattern_func(f'*{ext}'))
            video_files.extend(pattern_func(f'*{ext.upper()}'))

        # Remove duplicates and sort
        video_files = sorted(set(video_files))

        logger.info(f"Found {len(video_files)} video files in {folder}")
        return video_files

    def get_video_duration(self, video_path: str) -> float:
        """
        Get video duration in seconds using ffprobe.

        Parameters
        ----------
        video_path : str
            Path to video file

        Returns
        -------
        float
            Duration in seconds, or 0.0 if unable to determine
        """
        try:
            cmd = [
                self.ffprobe_cmd,
                '-v', 'error',
                '-show_entries', 'format=duration',
                '-of', 'default=noprint_wrappers=1:nokey=1',
                str(video_path)
            ]

            result = subprocess.run(cmd, capture_output=True, text=True, check=True, **_sp_args())
            return float(result.stdout.strip())
        except Exception as e:
            logger.warning(f"Could not get duration for {video_path}: {e}")
            return 0.0

    def extract_single(
        self,
        video_path: str,
        output_path: str,
        audio_format: str = 'ogg',
        quality: str = 'maximum',
        sample_rate: int = 44100,
        channels: int = 1,
    ) -> ExtractionResult:
        """
        Extract audio from a single video file.

        Parameters
        ----------
        video_path : str
            Path to input video file
        output_path : str
            Path for output audio file
        audio_format : str
            Output audio format ('ogg', 'wav', 'mp3', 'flac')
        quality : str
            Quality preset ('low', 'medium', 'high', 'maximum')
        sample_rate : int
            Output sample rate in Hz
        channels : int
            Number of audio channels (1=mono, 2=stereo)

        Returns
        -------
        ExtractionResult
            Result object with status and details
        """
        start_time = time.time()
        video_path = Path(video_path)
        output_path = Path(output_path)

        # Validate input
        if not video_path.exists():
            return ExtractionResult(
                input_file=str(video_path),
                output_file=str(output_path),
                status=ExtractionStatus.ERROR,
                message=f"Input file not found: {video_path.name}"
            )

        # Build ffmpeg command based on format
        cmd = [self.ffmpeg_cmd, '-y', '-i', str(video_path), '-vn']

        if audio_format == 'ogg':
            # OGG Vorbis
            q = self.OGG_QUALITY_MAP.get(quality, 10)
            cmd.extend(['-acodec', 'libvorbis', '-q:a', str(q)])
        elif audio_format == 'wav':
            # WAV PCM
            cmd.extend(['-acodec', 'pcm_s16le'])
        elif audio_format == 'mp3':
            # MP3 VBR
            q_map = {'low': 7, 'medium': 4, 'high': 2, 'maximum': 0}
            q = q_map.get(quality, 0)
            cmd.extend(['-acodec', 'libmp3lame', '-q:a', str(q)])
        elif audio_format == 'flac':
            # FLAC lossless
            cmd.extend(['-acodec', 'flac'])
        else:
            # Default to copy if format unknown
            cmd.extend(['-acodec', 'copy'])

        # Add sample rate and channels
        cmd.extend(['-ar', str(sample_rate), '-ac', str(channels)])

        # Output path
        cmd.append(str(output_path))

        try:
            # Run ffmpeg
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                **_sp_args()
            )

            # Track active process for cancellation
            self._active_processes.append(process)

            stdout, stderr = process.communicate()

            # Remove from active processes
            if process in self._active_processes:
                self._active_processes.remove(process)

            elapsed_ms = (time.time() - start_time) * 1000

            if process.returncode == 0:
                return ExtractionResult(
                    input_file=str(video_path),
                    output_file=str(output_path),
                    status=ExtractionStatus.COMPLETED,
                    message=f"Extracted successfully ({elapsed_ms:.0f}ms)",
                    duration_ms=elapsed_ms
                )
            else:
                error_msg = stderr.decode()[:200] if stderr else "Unknown error"
                return ExtractionResult(
                    input_file=str(video_path),
                    output_file=str(output_path),
                    status=ExtractionStatus.ERROR,
                    message=f"FFmpeg error: {error_msg}",
                    duration_ms=elapsed_ms
                )

        except Exception as e:
            elapsed_ms = (time.time() - start_time) * 1000
            return ExtractionResult(
                input_file=str(video_path),
                output_file=str(output_path),
                status=ExtractionStatus.ERROR,
                message=f"Exception: {str(e)}",
                duration_ms=elapsed_ms
            )

    def extract_batch(
        self,
        video_files: List[str],
        output_dir: str,
        audio_format: str = 'ogg',
        quality: str = 'maximum',
        sample_rate: int = 44100,
        channels: int = 1,
        max_workers: int = 4,
        skip_existing: bool = True,
        progress_callback: Optional[Callable[[BatchProgress], None]] = None,
    ) -> List[ExtractionResult]:
        """
        Extract audio from multiple videos in parallel.

        Equivalent to MATLAB's parfor loop with DataQueue for progress.

        Parameters
        ----------
        video_files : list
            List of video file paths
        output_dir : str
            Directory for output audio files
        audio_format : str
            Output format ('ogg', 'wav', 'mp3', 'flac')
        quality : str
            Quality preset ('low', 'medium', 'high', 'maximum')
        sample_rate : int
            Output sample rate in Hz
        channels : int
            Number of channels (1=mono, 2=stereo)
        max_workers : int
            Number of parallel extraction workers
        skip_existing : bool
            If True, skip files that already have output
        progress_callback : callable, optional
            Function called with BatchProgress for each file

        Returns
        -------
        list
            List of ExtractionResult for each file
        """
        self.cancelled = False
        results = []
        output_path = Path(output_dir)

        # Ensure output directory exists
        output_path.mkdir(parents=True, exist_ok=True)

        total_files = len(video_files)

        if total_files == 0:
            logger.warning("No video files to process")
            return results

        logger.info(f"Starting batch extraction: {total_files} files, {max_workers} workers")

        def process_file(idx: int, video_file: str) -> ExtractionResult:
            """Process a single file (worker function)."""
            video_path = Path(video_file)
            output_file = output_path / f"{video_path.stem}.{audio_format}"

            # Check if should skip
            if skip_existing and output_file.exists():
                return ExtractionResult(
                    input_file=str(video_path),
                    output_file=str(output_file),
                    status=ExtractionStatus.SKIPPED,
                    message="Output file already exists"
                )

            # Check for cancellation
            if self.cancelled:
                return ExtractionResult(
                    input_file=str(video_path),
                    output_file=str(output_file),
                    status=ExtractionStatus.ERROR,
                    message="Cancelled by user"
                )

            return self.extract_single(
                str(video_path),
                str(output_file),
                audio_format=audio_format,
                quality=quality,
                sample_rate=sample_rate,
                channels=channels
            )

        # Process files with thread pool
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            # Submit all tasks
            future_to_idx = {
                executor.submit(process_file, i, str(video_file)): i
                for i, video_file in enumerate(video_files)
            }

            # Collect results as they complete
            completed = 0
            for future in as_completed(future_to_idx):
                if self.cancelled:
                    # Cancel remaining futures
                    for f in future_to_idx:
                        f.cancel()
                    break

                idx = future_to_idx[future]
                try:
                    result = future.result()
                    results.append(result)

                    completed += 1

                    # Report progress
                    if progress_callback:
                        progress = BatchProgress(
                            current=completed,
                            total=total_files,
                            current_file=Path(result.input_file).name,
                            status=f"{result.status.value}: {result.message}"
                        )
                        progress_callback(progress)

                except Exception as e:
                    logger.error(f"Error processing file {idx}: {e}")
                    results.append(ExtractionResult(
                        input_file=str(video_files[idx]),
                        output_file="",
                        status=ExtractionStatus.ERROR,
                        message=str(e)
                    ))

        # Summary
        completed_count = sum(1 for r in results if r.status == ExtractionStatus.COMPLETED)
        skipped_count = sum(1 for r in results if r.status == ExtractionStatus.SKIPPED)
        error_count = sum(1 for r in results if r.status == ExtractionStatus.ERROR)

        logger.info(
            f"Batch extraction complete: "
            f"{completed_count} completed, {skipped_count} skipped, {error_count} errors"
        )

        return results

    def cancel(self):
        """
        Request cancellation of batch processing.

        Terminates any active ffmpeg processes.
        """
        self.cancelled = True

        # Terminate active processes
        for process in self._active_processes:
            try:
                process.terminate()
            except Exception:
                pass

        self._active_processes.clear()
        logger.info("Extraction cancelled by user")


def extract_audio_interactive(
    video_file: Optional[str] = None,
    output_file: Optional[str] = None,
    audio_format: str = 'ogg'
) -> ExtractionResult:
    """
    Interactive wrapper for single file audio extraction.

    Opens file dialogs if paths not provided.

    Parameters
    ----------
    video_file : str, optional
        Path to video file (uses dialog if None)
    output_file : str, optional
        Path for output (uses dialog if None)
    audio_format : str
        Output format

    Returns
    -------
    ExtractionResult
        Extraction result
    """
    from qtpy.QtWidgets import QFileDialog, QApplication

    # Ensure QApplication exists
    app = QApplication.instance()
    if app is None:
        app = QApplication([])

    if video_file is None:
        video_file, _ = QFileDialog.getOpenFileName(
            None,
            "Select Video File",
            "",
            "Video Files (*.mp4 *.avi *.mov *.mkv *.m4v);;All Files (*.*)"
        )
        if not video_file:
            raise ValueError("No video file selected")

    if output_file is None:
        video_path = Path(video_file)
        default_output = str(video_path.parent / f"{video_path.stem}.{audio_format}")

        output_file, _ = QFileDialog.getSaveFileName(
            None,
            "Save Audio As",
            default_output,
            f"Audio Files (*.{audio_format});;All Files (*.*)"
        )
        if not output_file:
            raise ValueError("No output file selected")

    extractor = AudioExtractor()
    return extractor.extract_single(video_file, output_file, audio_format)


if __name__ == "__main__":
    # Test example
    import sys

    logging.basicConfig(level=logging.INFO)

    if len(sys.argv) > 1:
        folder = sys.argv[1]
    else:
        print("Usage: python audio_extractor.py <video_folder>")
        print("       python audio_extractor.py <video_file> <output_file>")
        sys.exit(1)

    extractor = AudioExtractor()

    if Path(folder).is_dir():
        # Batch mode
        videos = extractor.scan_folder(folder)
        print(f"Found {len(videos)} videos")

        if videos:
            output_dir = Path(folder) / "extracted_audio"

            def on_progress(p: BatchProgress):
                print(f"[{p.current}/{p.total}] {p.current_file}: {p.status}")

            results = extractor.extract_batch(
                [str(v) for v in videos],
                str(output_dir),
                progress_callback=on_progress
            )

            print(f"\nCompleted: {sum(1 for r in results if r.status == ExtractionStatus.COMPLETED)}")
            print(f"Skipped: {sum(1 for r in results if r.status == ExtractionStatus.SKIPPED)}")
            print(f"Errors: {sum(1 for r in results if r.status == ExtractionStatus.ERROR)}")
    else:
        # Single file mode
        output_file = sys.argv[2] if len(sys.argv) > 2 else None
        if output_file is None:
            output_file = str(Path(folder).with_suffix('.ogg'))

        result = extractor.extract_single(folder, output_file)
        print(f"Result: {result.status.value} - {result.message}")
