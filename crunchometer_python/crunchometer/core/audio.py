"""
Audio processing module for The Crunchometer.

This module handles audio loading and spectrogram computation,
equivalent to MATLAB's audioread() and spectrogram() functions.
"""

from __future__ import annotations

import gc
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Tuple, Union

import librosa
import numpy as np
from scipy import signal

# Try to import ffmpeg/ffprobe paths from app_paths (works in development and frozen)
# If import fails, define fallback for submodule
try:
    from app_paths import ffmpeg_path, ffprobe_path, subprocess_args as _sp_args
except ImportError:
    import os
    import shutil
    import sys
    def ffmpeg_path():
        found = shutil.which('ffmpeg')
        if found:
            return found
        for candidate in ['/opt/homebrew/bin/ffmpeg', '/usr/local/bin/ffmpeg']:
            if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
                return candidate
        return 'ffmpeg'

    def ffprobe_path():
        found = shutil.which('ffprobe')
        if found:
            return found
        for candidate in ['/opt/homebrew/bin/ffprobe', '/usr/local/bin/ffprobe']:
            if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
                return candidate
        return 'ffprobe'

    # Fallback: no-op on non-Windows (app_paths import failed)
    def _sp_args():
        import platform as _plat
        if _plat.system() == 'Windows':
            import subprocess as _sp
            return {'creationflags': _sp.CREATE_NO_WINDOW}
        return {}

logger = logging.getLogger(__name__)

# Maximum size (in bytes) for loading audio into a single numpy array.
# On some systems (macOS, certain numpy/conda builds), arrays exceeding ~2 GB
# trigger "array is too big" errors even on 64-bit machines. We use a
# conservative limit to account for librosa's internal float64 intermediates.
_MAX_AUDIO_LOAD_BYTES = 1_500_000_000  # 1.5 GB (~2.36h at 44100 Hz float32)

# Maximum size (in bytes) for a single scipy spectrogram call (float64 intermediate).
# Arrays larger than this are split into chunks to avoid numpy allocation errors.
_MAX_SCIPY_ARRAY_BYTES = 1_500_000_000  # 1.5 GB (conservative to avoid edge cases)


@dataclass
class SpectrogramResult:
    """
    Container for spectrogram computation results.
    
    Attributes
    ----------
    power : np.ndarray
        Power spectrogram in dB (frequency x time)
    frequencies : np.ndarray
        Frequency bins in Hz
    times : np.ndarray
        Time bins in seconds
    sample_rate : int
        Original audio sample rate
    """
    power: np.ndarray
    frequencies: np.ndarray
    times: np.ndarray
    sample_rate: int
    
    @property
    def shape(self) -> Tuple[int, int]:
        """Return (n_frequencies, n_time_bins)."""
        return self.power.shape
    
    @property
    def duration(self) -> float:
        """Total duration in seconds."""
        return self.times[-1] if len(self.times) > 0 else 0.0
    
    def get_band_power(
        self, 
        low_freq: float = 500, 
        high_freq: float = 950
    ) -> np.ndarray:
        """
        Extract mean power in a frequency band.
        
        Parameters
        ----------
        low_freq : float
            Lower frequency bound in Hz (default: 500)
        high_freq : float
            Upper frequency bound in Hz (default: 950)
            
        Returns
        -------
        np.ndarray
            Mean power (dB) across the frequency band for each time bin
            
        Notes
        -----
        The default band (500-950 Hz) is optimized for detecting
        rodent feeding sounds (crunching, gnawing).
        """
        band_mask = (self.frequencies > low_freq) & (self.frequencies < high_freq)
        
        if not np.any(band_mask):
            logger.warning(
                f"No frequencies found in band [{low_freq}, {high_freq}] Hz. "
                f"Available range: [{self.frequencies.min():.1f}, {self.frequencies.max():.1f}] Hz"
            )
            return np.zeros(len(self.times))
        
        return np.mean(self.power[band_mask, :], axis=0)


class AudioProcessor:
    """
    Audio loading and spectrogram computation.
    
    This class provides methods equivalent to MATLAB's audioread() 
    and spectrogram() functions, optimized for feeding behavior analysis.
    
    Parameters
    ----------
    window_size : float
        Window size in seconds for spectrogram (default: 1.0)
    overlap : float
        Overlap ratio between windows, 0-1 (default: 0.0)
    nfft : int
        FFT size, power of 2 (default: 8192 = 2^13)
    dtype : np.dtype
        Data type for audio (default: np.float32 for memory efficiency)
        
    Examples
    --------
    >>> processor = AudioProcessor(window_size=1.0)
    >>> audio, sr = processor.load_audio("recording.ogg")
    >>> spec = processor.compute_spectrogram(audio, sr)
    >>> bite_power = spec.get_band_power(500, 950)
    """
    
    # Supported audio formats
    SUPPORTED_FORMATS = {'.wav', '.ogg', '.mp3', '.flac', '.m4a', '.aac'}
    
    def __init__(
        self,
        window_size: float = 1.0,
        overlap: float = 0.0,
        nfft: int = 8192,
        dtype: np.dtype = np.float32,
        target_sr: Optional[int] = None,
    ):
        self.window_size = window_size
        self.overlap = overlap
        self.nfft = nfft
        self.dtype = dtype
        self.target_sr = target_sr  # Resample audio to this rate if set
        
    def load_audio(
        self,
        path: Union[str, Path],
        mono: bool = True,
        target_sr: Optional[int] = None,
    ) -> Tuple[np.ndarray, int]:
        """
        Load audio file with automatic strategy selection.

        Loading strategy (from fastest to most conservative):

        1. **Small files** — librosa.load() (default, handles all formats).
        2. **Medium-large files** — soundfile direct float32 load (bypasses
           librosa's internal float64 allocation that causes "array too big"
           on files ~50+ min at 44100 Hz).  Matches MATLAB's ``single()``
           precision: the raw samples are read as float32 with no float64
           intermediate.
        3. **Huge files** (>1.5 GB as float32, ~6+ hours) — chunked streaming
           with optional downsampling.

        Parameters
        ----------
        path : str or Path
            Path to audio file
        mono : bool
            Convert to mono if True (default: True)
        target_sr : int, optional
            Resample to this rate. If None, use native rate.

        Returns
        -------
        audio : np.ndarray
            Audio samples as 1D array (mono) or 2D (stereo)
        sample_rate : int
            Sample rate in Hz

        Raises
        ------
        FileNotFoundError
            If audio file doesn't exist
        ValueError
            If file format is not supported
        """
        path = Path(path)

        if not path.exists():
            raise FileNotFoundError(f"Audio file not found: {path}")

        if path.suffix.lower() not in self.SUPPORTED_FORMATS:
            raise ValueError(
                f"Unsupported audio format: {path.suffix}. "
                f"Supported: {self.SUPPORTED_FORMATS}"
            )

        logger.info(f"Loading audio: {path.name}")

        # Determine loading strategy based on estimated memory footprint.
        # librosa.load() converts to float64 internally before casting to
        # the requested dtype, so a 109-min / 44100 Hz file needs ~2.3 GB
        # of float64 — exceeding the numpy limit on many systems.  If the
        # file fits as float32 but NOT as float64 we bypass librosa and
        # read directly with soundfile (no float64 intermediate).
        file_info = self._get_audio_file_info(path)
        loading_strategy = "librosa"  # default for small files

        if file_info is not None and target_sr is None:
            duration_s, native_sr, file_channels = file_info
            channels = 1 if mono else file_channels
            itemsize_f32 = 4
            itemsize_f64 = 8
            n_samples = int(duration_s * native_sr)
            est_bytes_f32 = n_samples * channels * itemsize_f32
            est_bytes_f64 = n_samples * channels * itemsize_f64

            if est_bytes_f32 > _MAX_AUDIO_LOAD_BYTES:
                # Truly huge file (>1.5 GB even as float32) → chunked
                loading_strategy = "chunked"
            elif est_bytes_f64 > _MAX_AUDIO_LOAD_BYTES:
                # Medium-large: fits as float32 but librosa's float64
                # intermediate would exceed limit → direct float32
                loading_strategy = "soundfile_f32"

            logger.info(
                f"File estimate: {duration_s/60:.1f} min, {native_sr} Hz, "
                f"~{est_bytes_f32/1e9:.2f} GB (float32), "
                f"~{est_bytes_f64/1e9:.2f} GB (float64) → "
                f"strategy: {loading_strategy}"
            )

        # --- Execute chosen strategy ---

        if loading_strategy == "chunked":
            # Huge file: stream in chunks with downsampling
            safe_sr = self._get_safe_sample_rate(path, mono)
            if safe_sr is None:
                safe_sr = 2000  # Conservative fallback
            audio, sr = self._load_audio_chunked(path, mono, safe_sr)

        elif loading_strategy == "soundfile_f32":
            # Medium-large file: read directly as float32 at native rate.
            # This mirrors MATLAB's single() precision — no float64 stage.
            audio, sr = self._load_audio_soundfile(path, mono)

        else:
            # Small file: standard librosa path.
            # Includes safety fallback to soundfile if librosa's float64
            # intermediate still fails (e.g. file_info was unavailable).
            try:
                audio, sr = librosa.load(
                    str(path),
                    sr=target_sr,  # None = native sample rate
                    mono=mono,
                    dtype=self.dtype,
                )
            except ValueError as e:
                if "too big" in str(e):
                    logger.warning(
                        f"librosa.load failed ({e}). "
                        f"Retrying with direct float32 loading..."
                    )
                    audio, sr = self._load_audio_soundfile(path, mono)
                else:
                    raise

        logger.info(
            f"Loaded: {len(audio)/sr:.1f}s, {sr} Hz, "
            f"{'mono' if audio.ndim == 1 else 'stereo'}"
        )

        return audio, sr

    def _load_audio_soundfile(
        self,
        path: Path,
        mono: bool,
    ) -> Tuple[np.ndarray, int]:
        """
        Load audio directly as float32 at native sample rate.

        Uses ffmpeg as the primary decoder (much faster than libsndfile
        for compressed formats like OGG/Vorbis).  Falls back to
        soundfile sf.blocks() if ffmpeg is not available.

        The output array is pre-allocated using the duration from ffprobe
        and filled in-place to avoid doubling memory during concatenation.

        Parameters
        ----------
        path : Path
            Path to audio file
        mono : bool
            Convert to mono

        Returns
        -------
        audio : np.ndarray (float32)
            Audio samples at native sample rate
        sample_rate : int
            Native sample rate in Hz
        """
        import subprocess

        # Get reliable file info (duration + native sample rate) via ffprobe
        file_info = self._get_audio_file_info(path)
        if file_info is None:
            raise ValueError(
                f"Cannot determine duration of {path.name}. "
                f"Ensure ffprobe (ffmpeg) is installed."
            )

        duration_s, native_sr, _ = file_info
        channels = 1 if mono else 2
        expected_samples = int(duration_s * native_sr) + native_sr  # +1s pad

        logger.info(
            f"Loading with ffmpeg decoder → float32, {native_sr} Hz, "
            f"{'mono' if mono else 'stereo'} "
            f"(pre-allocated {expected_samples * 4 / 1e9:.2f} GB)..."
        )

        # Pre-allocate the output array — exactly 1x the audio size.
        # This avoids the 2x memory peak that np.concatenate would cause.
        audio = np.empty(expected_samples, dtype=self.dtype)
        pos = 0

        # Decode with ffmpeg: OGG/Vorbis decoding is ~10x faster than
        # libsndfile because ffmpeg uses an optimized native decoder.
        # Output is raw PCM float32 piped to stdout.
        cmd = [
            ffmpeg_path(), '-i', str(path),
            '-f', 'f32le',          # 32-bit float little-endian PCM
            '-acodec', 'pcm_f32le',
            '-ar', str(native_sr),  # Keep native sample rate (no resample)
            '-ac', str(channels),   # Mono or stereo
            '-v', 'error',          # Suppress verbose output
            'pipe:1'                # Output to stdout
        ]

        try:
            proc = subprocess.Popen(
                cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                **_sp_args()
            )
        except FileNotFoundError:
            # ffmpeg not available — fall back to soundfile streaming
            logger.warning(
                "ffmpeg not found, falling back to soundfile "
                "(slower for OGG files)..."
            )
            return self._load_audio_soundfile_sf(path, mono, native_sr,
                                                 expected_samples)

        # Read raw PCM from ffmpeg stdout directly into pre-allocated array
        bytes_per_sample = 4  # float32
        chunk_samples = native_sr * 30  # ~30 seconds per read
        chunk_bytes = chunk_samples * bytes_per_sample
        chunk_idx = 0

        while True:
            raw = proc.stdout.read(chunk_bytes)
            if not raw:
                break

            block = np.frombuffer(raw, dtype=np.float32)
            n = len(block)

            # Grow array if file is longer than expected (rare)
            if pos + n > len(audio):
                extra = max(n, native_sr * 60)
                audio = np.resize(audio, len(audio) + extra)

            audio[pos:pos + n] = block
            pos += n
            chunk_idx += 1

            if chunk_idx % 10 == 0:
                logger.info(f"  Decoding... {pos / native_sr:.0f}s loaded")

        # Wait for ffmpeg to finish
        _, stderr = proc.communicate()
        if proc.returncode != 0 and pos == 0:
            err_msg = stderr.decode('utf-8', errors='replace')
            raise RuntimeError(f"ffmpeg decoding failed: {err_msg}")

        if pos == 0:
            raise ValueError(
                f"Could not decode any audio from {path.name}"
            )

        # Trim to actual length
        audio = audio[:pos]

        logger.info(
            f"ffmpeg load complete: {pos / native_sr:.1f}s at "
            f"{native_sr} Hz ({pos * 4 / 1e9:.2f} GB)"
        )

        return audio, native_sr

    def _load_audio_soundfile_sf(
        self,
        path: Path,
        mono: bool,
        native_sr: int,
        expected_samples: int,
    ) -> Tuple[np.ndarray, int]:
        """
        Fallback: stream audio via soundfile when ffmpeg is unavailable.

        Slower than ffmpeg for compressed formats (OGG, MP3) but works
        without external dependencies beyond libsndfile.

        Parameters
        ----------
        path : Path
            Path to audio file
        mono : bool
            Convert to mono
        native_sr : int
            Native sample rate (already known)
        expected_samples : int
            Pre-allocation size

        Returns
        -------
        audio, sample_rate : tuple
        """
        import soundfile as sf

        logger.info(
            f"Streaming via soundfile (native {native_sr} Hz)..."
        )

        audio = np.empty(expected_samples, dtype=self.dtype)
        pos = 0
        chunk_frames = int(30 * native_sr)
        chunk_idx = 0

        for block in sf.blocks(str(path), blocksize=chunk_frames,
                               dtype='float32'):
            if mono and block.ndim > 1:
                block = block.mean(axis=1)

            n = len(block)
            if pos + n > len(audio):
                extra = max(n, native_sr * 60)
                audio = np.resize(audio, len(audio) + extra)

            audio[pos:pos + n] = block
            pos += n
            chunk_idx += 1

            if chunk_idx % 20 == 0:
                logger.info(f"  Reading... {pos / native_sr:.0f}s loaded")

        if pos == 0:
            raise ValueError(
                f"Could not read any audio data from {path.name}"
            )

        audio = audio[:pos]

        logger.info(
            f"soundfile load complete: {pos / native_sr:.1f}s "
            f"at {native_sr} Hz ({pos * 4 / 1e9:.2f} GB)"
        )

        return audio, native_sr

    def _load_audio_chunked(
        self,
        path: Path,
        mono: bool,
        target_sr: int,
    ) -> Tuple[np.ndarray, int]:
        """
        Load a large audio file by streaming in chunks with soundfile.

        Uses sf.blocks() to stream the file without needing the total
        frame count (which is unreliable for OGG/Vorbis files in
        libsndfile). Each chunk is downsampled immediately to save memory.

        If soundfile fails entirely (e.g. broken OGG support), falls back
        to decoding via ffmpeg subprocess.

        Parameters
        ----------
        path : Path
            Path to audio file
        mono : bool
            Convert to mono
        target_sr : int
            Target sample rate for downsampling

        Returns
        -------
        audio : np.ndarray
            Downsampled audio (float32)
        sample_rate : int
            Output sample rate (= target_sr)
        """
        # Try soundfile streaming first (fastest for supported formats)
        try:
            return self._load_audio_chunked_sf(path, mono, target_sr)
        except Exception as e:
            logger.warning(
                f"soundfile streaming failed ({e}). "
                f"Falling back to ffmpeg decoding..."
            )

        # Fallback: decode with ffmpeg (handles any format ffmpeg supports)
        return self._load_audio_ffmpeg(path, mono, target_sr)

    def _load_audio_chunked_sf(
        self,
        path: Path,
        mono: bool,
        target_sr: int,
    ) -> Tuple[np.ndarray, int]:
        """
        Stream audio from file using soundfile in chunks.

        Parameters
        ----------
        path : Path
            Path to audio file
        mono : bool
            Convert to mono
        target_sr : int
            Target sample rate

        Returns
        -------
        audio, sample_rate : tuple
        """
        import soundfile as sf

        # Get native sample rate (this IS reliable, unlike frame count)
        native_sr = sf.info(str(path)).samplerate

        # Read in 30-second chunks — sf.blocks() streams until EOF
        # without needing the (unreliable) total frame count
        chunk_duration_s = 30
        chunk_frames = int(chunk_duration_s * native_sr)

        # Get reliable duration for progress reporting (via ffprobe)
        file_info = self._get_audio_file_info(path)
        est_total_chunks = "?"
        if file_info is not None:
            est_total_chunks = max(1, int(np.ceil(file_info[0] / chunk_duration_s)))

        logger.info(
            f"Streaming large file in ~{est_total_chunks} chunks "
            f"({chunk_duration_s}s each, downsampling "
            f"{native_sr} → {target_sr} Hz)..."
        )

        audio_chunks = []
        chunk_idx = 0

        for block in sf.blocks(str(path), blocksize=chunk_frames, dtype='float32'):
            # Convert to mono if needed
            if mono and block.ndim > 1:
                block = block.mean(axis=1)

            # Downsample this chunk
            if target_sr != native_sr:
                block = librosa.resample(
                    block, orig_sr=native_sr, target_sr=target_sr
                )

            audio_chunks.append(block)
            chunk_idx += 1

            if chunk_idx % 10 == 0:
                logger.info(
                    f"  Loaded chunk {chunk_idx}/{est_total_chunks}"
                )

        if not audio_chunks:
            raise ValueError(f"Could not read any audio data from {path.name}")

        logger.info(
            f"  Loaded chunk {chunk_idx}/{est_total_chunks} (done)"
        )

        audio = np.concatenate(audio_chunks).astype(self.dtype)
        del audio_chunks
        gc.collect()

        logger.info(
            f"Chunked load complete: {len(audio)/target_sr:.1f}s at {target_sr} Hz"
        )

        return audio, target_sr

    def _load_audio_ffmpeg(
        self,
        path: Path,
        mono: bool,
        target_sr: int,
    ) -> Tuple[np.ndarray, int]:
        """
        Load audio by decoding with ffmpeg subprocess (ultimate fallback).

        ffmpeg handles virtually any audio format and lets us request a
        specific sample rate and channel layout directly, so the decoded
        PCM data is already at the target size.

        Parameters
        ----------
        path : Path
            Path to audio file
        mono : bool
            Convert to mono
        target_sr : int
            Target sample rate

        Returns
        -------
        audio : np.ndarray
            Audio samples (float32)
        sample_rate : int
            Output sample rate (= target_sr)

        Raises
        ------
        RuntimeError
            If ffmpeg is not available or decoding fails
        """
        import subprocess

        channels = 1 if mono else 2
        cmd = [
            ffmpeg_path(), '-i', str(path),
            '-f', 'f32le',          # 32-bit float little-endian PCM
            '-acodec', 'pcm_f32le',
            '-ar', str(target_sr),  # Resample to target rate
            '-ac', str(channels),   # Mono or stereo
            '-v', 'error',          # Suppress verbose output
            'pipe:1'                # Output to stdout
        ]

        logger.info(
            f"Decoding with ffmpeg → {target_sr} Hz, "
            f"{'mono' if mono else 'stereo'}..."
        )

        try:
            proc = subprocess.Popen(
                cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                **_sp_args()
            )
        except FileNotFoundError:
            raise RuntimeError(
                "ffmpeg not found. Install ffmpeg to load this audio file.\n"
                "  macOS: brew install ffmpeg\n"
                "  conda: conda install -c conda-forge ffmpeg"
            )

        # Read raw PCM bytes from ffmpeg stdout in chunks to avoid
        # loading the entire decoded stream into a single buffer
        chunk_bytes = 4 * target_sr * channels * 30  # ~30 seconds of PCM
        audio_chunks = []
        chunk_idx = 0

        while True:
            raw = proc.stdout.read(chunk_bytes)
            if not raw:
                break
            block = np.frombuffer(raw, dtype=np.float32)
            if channels > 1:
                block = block.reshape(-1, channels)
                if mono:
                    block = block.mean(axis=1)
            audio_chunks.append(block)
            chunk_idx += 1

            if chunk_idx % 10 == 0:
                samples_so_far = sum(len(c) for c in audio_chunks)
                logger.info(
                    f"  ffmpeg chunk {chunk_idx}: "
                    f"{samples_so_far/target_sr:.0f}s decoded"
                )

        # Wait for process to finish
        _, stderr = proc.communicate()
        if proc.returncode != 0:
            raise RuntimeError(
                f"ffmpeg decoding failed (exit {proc.returncode}): "
                f"{stderr.decode('utf-8', errors='replace')}"
            )

        if not audio_chunks:
            raise ValueError(f"ffmpeg produced no audio data from {path.name}")

        audio = np.concatenate(audio_chunks).astype(self.dtype)
        del audio_chunks
        gc.collect()

        logger.info(
            f"ffmpeg load complete: {len(audio)/target_sr:.1f}s "
            f"at {target_sr} Hz"
        )

        return audio, target_sr

    @staticmethod
    def _get_audio_file_info(
        path: Path,
    ) -> Optional[Tuple[float, int, int]]:
        """
        Get audio file duration and sample rate reliably.

        Uses ffprobe as primary method (reliable for all formats including
        OGG/Vorbis). Falls back to soundfile, with a sanity check for
        known issues with OGG frame counts in libsndfile.

        Parameters
        ----------
        path : Path
            Path to audio file

        Returns
        -------
        tuple (duration_s, sample_rate, channels) or None
            File info, or None if it could not be determined
        """
        # Method 1: ffprobe (most reliable for all formats)
        try:
            import subprocess
            result = subprocess.run(
                [
                    ffprobe_path(), '-v', 'error',
                    '-select_streams', 'a:0',
                    '-show_entries', 'format=duration',
                    '-show_entries', 'stream=sample_rate,channels',
                    '-of', 'default=noprint_wrappers=1',
                    str(path)
                ],
                capture_output=True, text=True, timeout=10,
                **_sp_args()
            )
            if result.returncode == 0:
                info = {}
                for line in result.stdout.strip().split('\n'):
                    if '=' in line:
                        key, val = line.split('=', 1)
                        info[key.strip()] = val.strip()

                duration = float(info.get('duration', 0))
                sr = int(info.get('sample_rate', 0))
                ch = int(info.get('channels', 1))

                if duration > 0 and sr > 0:
                    logger.info(
                        f"File info (ffprobe): {duration:.0f}s "
                        f"({duration/60:.1f} min), {sr} Hz, {ch}ch"
                    )
                    return duration, sr, ch
        except FileNotFoundError:
            logger.debug("ffprobe not available")
        except Exception as e:
            logger.debug(f"ffprobe failed: {e}")

        # Method 2: soundfile (unreliable for OGG frame counts)
        try:
            import soundfile as sf
            info = sf.info(str(path))
            n_frames = info.frames
            native_sr = info.samplerate
            duration = n_frames / native_sr if native_sr > 0 else 0

            # Sanity check: OGG files often report 2^63 frames via libsndfile
            # Any duration > 48 hours is almost certainly wrong
            MAX_SANE_DURATION = 48 * 3600  # 48 hours
            if duration > MAX_SANE_DURATION:
                logger.warning(
                    f"soundfile reported unreliable duration "
                    f"({duration/3600:.0f}h) for OGG file — ignoring"
                )
                return None

            if duration > 0:
                logger.info(
                    f"File info (soundfile): {duration:.0f}s "
                    f"({duration/60:.1f} min), {native_sr} Hz, "
                    f"{info.channels}ch"
                )
                return duration, native_sr, info.channels
        except Exception as e:
            logger.debug(f"soundfile info failed: {e}")

        return None

    def _get_safe_sample_rate(
        self,
        path: Path,
        mono: bool = True,
    ) -> Optional[int]:
        """
        Check if the audio file would be too large at native sample rate.

        If so, calculate a reduced sample rate that keeps the final array
        under the safe memory limit while preserving the feeding detection
        band (500-950 Hz).

        Parameters
        ----------
        path : Path
            Path to audio file
        mono : bool
            Whether loading as mono

        Returns
        -------
        int or None
            Safe sample rate to use, or None if native rate is fine
        """
        MIN_SAFE_SR = 2000  # Nyquist for 950 Hz band

        file_info = self._get_audio_file_info(path)
        if file_info is None:
            logger.warning("Could not determine file info — loading normally")
            return None

        duration_s, native_sr, file_channels = file_info
        channels = 1 if mono else file_channels
        itemsize = np.dtype(self.dtype).itemsize
        n_samples = int(duration_s * native_sr)
        estimated_bytes = n_samples * channels * itemsize

        logger.info(
            f"Estimated array: {estimated_bytes / 1e9:.2f} GB "
            f"({duration_s/60:.1f} min at {native_sr} Hz)"
        )

        if estimated_bytes > _MAX_AUDIO_LOAD_BYTES:
            # Calculate safe sample rate that keeps array under limit
            max_samples = _MAX_AUDIO_LOAD_BYTES // (channels * itemsize)
            safe_sr = int(max_samples / duration_s)
            safe_sr = max(safe_sr, MIN_SAFE_SR)

            # Round to a clean number for readability
            safe_sr = (safe_sr // 100) * 100
            safe_sr = max(safe_sr, MIN_SAFE_SR)

            logger.warning(
                f"Audio too large at native rate "
                f"({estimated_bytes / 1e9:.1f} GB, {duration_s/60:.1f} min). "
                f"Will downsample to {safe_sr} Hz."
            )
            return safe_sr

        return None  # Native rate is fine
    
    def compute_spectrogram(
        self,
        audio: np.ndarray,
        sample_rate: int,
        window_size: Optional[float] = None,
        overlap: Optional[float] = None,
        nfft: Optional[int] = None,
    ) -> SpectrogramResult:
        """
        Compute power spectrogram.

        Equivalent to MATLAB:
            [~, F, T, pw_s] = spectrogram(audio, win, noverlap, nfft, Fs, 'power');
            STPS = 10*log10(pw_s);

        For large audio files, the computation is automatically split into
        chunks to avoid memory allocation errors from numpy/scipy.

        Parameters
        ----------
        audio : np.ndarray
            Audio samples (1D array)
        sample_rate : int
            Sample rate in Hz
        window_size : float, optional
            Window size in seconds (overrides instance default)
        overlap : float, optional
            Overlap ratio 0-1 (overrides instance default)
        nfft : int, optional
            FFT size (overrides instance default)

        Returns
        -------
        SpectrogramResult
            Container with power (dB), frequencies, and times
        """
        # Use instance defaults if not specified
        win_size = window_size or self.window_size
        ovlp = overlap if overlap is not None else self.overlap
        n_fft = nfft or self.nfft

        # Convert window size from seconds to samples
        nperseg = int(win_size * sample_rate)
        noverlap_samples = int(nperseg * ovlp)

        # scipy requires nfft >= nperseg.  With 1s windows at 44100 Hz
        # nperseg=44100 exceeds the default nfft=8192, so we bump it up.
        # (MATLAB silently uses datawrap; here we simply increase nfft
        # which gives finer frequency resolution — harmless for detection.)
        if n_fft < nperseg:
            n_fft = nperseg
            logger.info(
                f"Adjusted nfft to {n_fft} (must be >= nperseg={nperseg})"
            )

        logger.info(
            f"Computing spectrogram: window={win_size}s ({nperseg} samples), "
            f"overlap={ovlp*100:.0f}%, nfft={n_fft}"
        )

        # Estimate the output array size (scipy uses float64 internally)
        step = max(1, nperseg - noverlap_samples)
        n_freq = n_fft // 2 + 1
        n_time_est = max(1, (len(audio) - noverlap_samples) // step)
        estimated_scipy_bytes = n_freq * n_time_est * 8  # float64

        # If the spectrogram would be too large for a single scipy call,
        # use chunked computation to avoid "array is too big" errors
        if estimated_scipy_bytes > _MAX_SCIPY_ARRAY_BYTES:
            logger.info(
                f"Large audio detected ({len(audio)/sample_rate:.0f}s, "
                f"est. spectrogram ~{estimated_scipy_bytes / 1e9:.1f} GB). "
                f"Using chunked computation."
            )
            return self._compute_spectrogram_chunked(
                audio, sample_rate, nperseg, noverlap_samples, n_fft
            )

        # Standard path: compute spectrogram in one call (matches MATLAB behavior)
        frequencies, times, Sxx = signal.spectrogram(
            audio,
            fs=sample_rate,
            nperseg=nperseg,
            noverlap=noverlap_samples,
            nfft=n_fft,
            scaling='spectrum',  # Power spectrum
            mode='psd',
        )

        # Convert to dB (add small epsilon to avoid log(0))
        power_db = 10 * np.log10(Sxx + 1e-12)

        logger.info(
            f"Spectrogram shape: {power_db.shape} "
            f"(freq bins: {len(frequencies)}, time bins: {len(times)})"
        )

        return SpectrogramResult(
            power=power_db.astype(self.dtype),
            frequencies=frequencies,
            times=times,
            sample_rate=sample_rate,
        )

    def _compute_spectrogram_chunked(
        self,
        audio: np.ndarray,
        sample_rate: int,
        nperseg: int,
        noverlap: int,
        n_fft: int,
    ) -> SpectrogramResult:
        """
        Compute spectrogram in chunks for large audio files.

        Splits the audio into manageable segments, computes the spectrogram
        for each, and concatenates the results. Each chunk is converted to
        float32 immediately to conserve memory.

        Parameters
        ----------
        audio : np.ndarray
            Audio samples (1D array)
        sample_rate : int
            Sample rate in Hz
        nperseg : int
            Window length in samples
        noverlap : int
            Overlap in samples
        n_fft : int
            FFT size

        Returns
        -------
        SpectrogramResult
            Combined spectrogram from all chunks
        """
        step = max(1, nperseg - noverlap)
        n_freq = n_fft // 2 + 1

        # Size each chunk to keep scipy intermediate output under ~400 MB
        target_chunk_bytes = 400_000_000  # 400 MB per chunk (float64)
        max_windows_per_chunk = max(1, target_chunk_bytes // (n_freq * 8))
        chunk_advance_samples = max_windows_per_chunk * step

        # Total windows for progress reporting
        total_windows = max(1, (len(audio) - noverlap) // step)
        total_chunks = max(1, int(np.ceil(total_windows / max_windows_per_chunk)))

        all_power = []
        all_times = []
        frequencies = None
        pos = 0
        chunk_idx = 0

        logger.info(
            f"Processing spectrogram in ~{total_chunks} chunks "
            f"({max_windows_per_chunk} windows each)..."
        )

        while pos + nperseg <= len(audio):
            # Define chunk boundaries
            chunk_end = min(pos + chunk_advance_samples + nperseg, len(audio))
            chunk = audio[pos:chunk_end]

            # Compute spectrogram for this chunk
            freqs, times, Sxx = signal.spectrogram(
                chunk,
                fs=sample_rate,
                nperseg=nperseg,
                noverlap=noverlap,
                nfft=n_fft,
                scaling='spectrum',
                mode='psd',
            )

            # Convert to dB and cast to float32 immediately to save memory
            power_db = (10 * np.log10(Sxx + 1e-12)).astype(self.dtype)
            del Sxx  # Free the large float64 intermediate array
            gc.collect()

            # Adjust times to absolute position in the full recording
            all_power.append(power_db)
            all_times.append(times + pos / sample_rate)

            if frequencies is None:
                frequencies = freqs

            # Advance position by the number of windows processed
            n_windows = len(times)
            pos += n_windows * step
            chunk_idx += 1

            logger.info(
                f"  Chunk {chunk_idx}/{total_chunks}: "
                f"{n_windows} windows (progress: {pos}/{len(audio)} samples)"
            )

        if not all_power:
            raise ValueError(
                "Audio too short for spectrogram computation "
                f"(need at least {nperseg} samples, got {len(audio)})"
            )

        # Concatenate all chunks along the time axis
        combined_power = np.hstack(all_power)
        combined_times = np.concatenate(all_times)

        # Free chunk lists
        del all_power, all_times
        gc.collect()

        logger.info(
            f"Chunked spectrogram complete: {combined_power.shape} "
            f"(freq bins: {len(frequencies)}, time bins: {len(combined_times)})"
        )

        return SpectrogramResult(
            power=combined_power,
            frequencies=frequencies,
            times=combined_times,
            sample_rate=sample_rate,
        )
    
    def process(
        self,
        path: Union[str, Path],
        **kwargs,
    ) -> Tuple[np.ndarray, int, SpectrogramResult]:
        """
        Convenience method: load audio and compute spectrogram.

        Parameters
        ----------
        path : str or Path
            Path to audio file
        **kwargs
            Additional arguments passed to compute_spectrogram

        Returns
        -------
        audio : np.ndarray
            Audio samples
        sample_rate : int
            Sample rate
        spectrogram : SpectrogramResult
            Computed spectrogram
        """
        # Use target_sr from constructor if set
        audio, sr = self.load_audio(path, target_sr=self.target_sr)
        spec = self.compute_spectrogram(audio, sr, **kwargs)
        return audio, sr, spec


# Convenience function for quick processing
def load_and_analyze_audio(
    path: Union[str, Path],
    freq_band: Tuple[float, float] = (500, 950),
    **kwargs,
) -> Tuple[np.ndarray, SpectrogramResult]:
    """
    Quick helper to load audio and extract bite frequency band power.
    
    Parameters
    ----------
    path : str or Path
        Path to audio file
    freq_band : tuple
        (low_freq, high_freq) in Hz for band extraction
    **kwargs
        Additional arguments for AudioProcessor
        
    Returns
    -------
    band_power : np.ndarray
        Power in the frequency band over time
    spectrogram : SpectrogramResult
        Full spectrogram data
        
    Example
    -------
    >>> power, spec = load_and_analyze_audio("audio.ogg")
    >>> threshold = np.mean(power) + 1.5 * np.std(power)
    >>> events = spec.times[power > threshold]
    """
    processor = AudioProcessor(**kwargs)
    _, _, spec = processor.process(path)
    band_power = spec.get_band_power(*freq_band)
    return band_power, spec
