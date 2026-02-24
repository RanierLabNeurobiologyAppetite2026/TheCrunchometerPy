"""
ResNet-based feeding event detector using ONNX inference.

This module implements feeding detection using a trained CNN model exported from MATLAB
as ONNX. The model classifies audio segments into 4 categories using Bark spectrograms:
  - artifact: Non-biological noise/interference
  - background: Ambient/non-eating sounds
  - bites: Actual chewing/bite events
  - gnawing: Sustained gnawing/grinding behavior

Equivalent to MATLAB's comportamiento_bite.mlx function.

Pipeline:
    Audio -> Segment (~3s chunks)
         -> STFT (periodic Hann, FFT=2048, 25ms frame, 10ms hop)
         -> Normalize power by stft_scale factor
         -> Area-normalized Zwicker Bark filterbank (64 bands)
         -> log10(bark_spectrum + 1e-6)
         -> Bicubic resize to [298, 64]
         -> ONNX inference (batch)
         -> Post-process (bite threshold 0.95)
         -> Ethogram -> Fill gaps -> Feeding bouts

Key differences from initial implementation (v1 -> v2):
  - Bark formula: Traunmuller -> Zwicker (matches MATLAB's designAuditoryFilterBank)
  - Filterbank: peak-normalized -> area-normalized (matches MATLAB)
  - Log function: ln -> log10 (matches MATLAB's log10(feat + 1e-6))
  - STFT scaling: raw |X|^2 -> |X|^2 / stft_scale (aligns feature distribution)
  - Resize: bilinear -> bicubic (matches MATLAB's imresize default)
"""

from __future__ import annotations

import json
import logging
import os
from typing import Dict, List, Optional, Tuple

import numpy as np

# Try to import resource_path from app_paths (works in development and frozen)
# If import fails, define fallback for submodule
try:
    from app_paths import resource_path
except ImportError:
    import sys
    def resource_path(p):
        return os.path.join(
            os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))),
            p
        )

# Use cv2 for image resizing (fallback to PIL if cv2 not available)
try:
    import cv2
    _HAS_CV2 = True
except ImportError:
    _HAS_CV2 = False

# scipy is optional - we implement STFT with numpy if scipy is not available
try:
    from scipy import signal as scipy_signal
    from scipy.ndimage import zoom as scipy_zoom
    _HAS_SCIPY = True
except ImportError:
    _HAS_SCIPY = False

logger = logging.getLogger(__name__)


class ResNetDetector:
    """
    ResNet-based feeding event detector using ONNX runtime.

    Loads a pre-trained CNN model exported from MATLAB and classifies
    audio segments based on Bark spectrogram features.

    This follows the MATLAB implementation in comportamiento_bite.mlx:
        1. Segment audio into fixed-duration chunks
        2. Compute Bark spectrum for each segment (64 bands)
        3. Apply log10 normalization
        4. Resize to model input dimensions
        5. Batch inference with ONNX runtime
        6. Post-process with decision rules (bite threshold = 0.95)
        7. Generate feeding bouts from ethogram

    Parameters
    ----------
    model_path : str
        Path to the ONNX model file (trained_model.onnx)
    metadata_path : str, optional
        Path to JSON metadata file with model parameters.
        If None, looks for resnet_metadata.json next to the model.
    segment_duration : float
        Duration of each audio segment in seconds (default: 3.0)
    bite_threshold : float
        Probability threshold to classify a segment as 'bites'
        vs 'gnawing' (default: 0.95). From MATLAB: threshold_bite = 0.95
    """

    # Default audio processing parameters (from comportamiento_bite.mlx)
    DEFAULT_FFT_LENGTH = 2048
    DEFAULT_FRAME_DURATION = 0.025   # 25 ms
    DEFAULT_HOP_DURATION = 0.010     # 10 ms
    DEFAULT_BARK_BANDS = 64
    DEFAULT_SEGMENT_DURATION = 3.0
    DEFAULT_BITE_THRESHOLD = 0.95

    # STFT normalization factor.
    # Empirically determined to align Python feature distribution with
    # MATLAB's audioFeatureExtractor output. Without this factor, the
    # raw |X|^2 power values produce features that are too large for
    # the model's batch normalization layers, resulting in excessive
    # artifact classification. This factor compensates for differences
    # in how MATLAB and numpy compute and normalize the power spectrum.
    DEFAULT_STFT_SCALE = 10.0

    # Class labels in model output order
    DEFAULT_CLASSES = ["artifact", "background", "bites", "gnawing"]

    def __init__(
        self,
        model_path: str,
        metadata_path: Optional[str] = None,
        segment_duration: Optional[float] = None,
        bite_threshold: Optional[float] = None,
        stft_scale: Optional[float] = None,
    ):
        # Validate model file exists
        if not os.path.exists(model_path):
            raise FileNotFoundError(
                f"ONNX model not found at: {model_path}\n"
                "Please ensure trained_model.onnx is in the models folder."
            )

        self.model_path = model_path

        # Load metadata if available
        metadata = self._load_metadata(metadata_path)

        # Set parameters from metadata or defaults
        self.segment_duration = (
            segment_duration
            or metadata.get("segment_duration", self.DEFAULT_SEGMENT_DURATION)
        )
        self.bite_threshold = (
            bite_threshold
            or metadata.get("bite_threshold", self.DEFAULT_BITE_THRESHOLD)
        )
        self.stft_scale = (
            stft_scale
            or metadata.get("stft_scale", self.DEFAULT_STFT_SCALE)
        )
        self.classes = metadata.get("classes", self.DEFAULT_CLASSES)
        self.n_bark_bands = metadata.get("bark_bands", self.DEFAULT_BARK_BANDS)
        self.fft_length = metadata.get("fft_length", self.DEFAULT_FFT_LENGTH)
        self.frame_duration = metadata.get("frame_duration", self.DEFAULT_FRAME_DURATION)
        self.hop_duration = metadata.get("hop_duration", self.DEFAULT_HOP_DURATION)

        # Find class indices for post-processing decision logic
        self._idx_artifact = self._find_class_index("artifact")
        self._idx_background = self._find_class_index("background")
        self._idx_bites = self._find_class_index("bites")
        self._idx_gnawing = self._find_class_index("gnawing")

        # Load ONNX model
        self.session = None
        self.input_name = None
        self.input_shape = None  # [batch, channels, height, width]
        self._load_onnx_model()

        # Cache the Bark filterbank (built on first use per sample rate)
        self._filterbank_cache: Dict[int, np.ndarray] = {}

        logger.info(
            f"ResNetDetector initialized: model={os.path.basename(model_path)}, "
            f"input_shape={self.input_shape}, classes={self.classes}, "
            f"segment_duration={self.segment_duration}s, "
            f"bite_threshold={self.bite_threshold}, "
            f"stft_scale={self.stft_scale}"
        )

    def _load_metadata(self, metadata_path: Optional[str]) -> dict:
        """
        Load model metadata from JSON file.

        Args:
            metadata_path: Explicit path to metadata JSON, or None to auto-detect

        Returns:
            Dictionary with metadata, or empty dict if not found
        """
        if metadata_path is None:
            # Look for resnet_metadata.json next to the model
            model_dir = os.path.dirname(self.model_path)
            metadata_path = os.path.join(model_dir, "resnet_metadata.json")

        if os.path.exists(metadata_path):
            with open(metadata_path, "r") as f:
                metadata = json.load(f)
            logger.info(f"Loaded ResNet metadata from: {metadata_path}")
            return metadata

        logger.warning(
            f"Metadata file not found at: {metadata_path}. Using defaults."
        )
        return {}

    def _load_onnx_model(self):
        """
        Load the ONNX model using onnxruntime.

        Sets self.session, self.input_name, and self.input_shape.
        Input shape is expected to be [batch, 1, height, width] where
        height=298 (time frames) and width=64 (Bark bands).
        """
        try:
            import onnxruntime as ort
        except ImportError:
            raise ImportError(
                "onnxruntime is required for ResNet detection.\n"
                "Install it with: pip install onnxruntime"
            )

        # Create inference session
        self.session = ort.InferenceSession(
            self.model_path,
            providers=["CPUExecutionProvider"],
        )

        # Get input specifications
        input_info = self.session.get_inputs()[0]
        self.input_name = input_info.name
        self.input_shape = input_info.shape  # e.g., ['BatchSize', 1, 298, 64]

        # Extract expected spatial dimensions (ignore batch and channel dims)
        # Shape format: [batch, channels, height, width]
        self._expected_height = (
            self.input_shape[2] if isinstance(self.input_shape[2], int) else 298
        )
        self._expected_width = (
            self.input_shape[3] if isinstance(self.input_shape[3], int) else 64
        )

        # Verify output
        output_info = self.session.get_outputs()[0]
        logger.info(
            f"ONNX model loaded: input={self.input_name} {self.input_shape}, "
            f"output={output_info.name} {output_info.shape}"
        )

    def _find_class_index(self, class_name: str) -> Optional[int]:
        """
        Find the index of a class name in the classes list.

        Args:
            class_name: Class name to find (case-insensitive)

        Returns:
            Index of the class, or None if not found
        """
        for i, name in enumerate(self.classes):
            if name.lower() == class_name.lower():
                return i
        logger.warning(f"Class '{class_name}' not found in {self.classes}")
        return None

    # -------------------------------------------------------------------------
    # Main detection pipeline
    # -------------------------------------------------------------------------

    def detect(
        self,
        audio_data: np.ndarray,
        sample_rate: int,
        min_pause: float = 5.0,
    ):
        """
        Detect feeding events using ResNet classification.

        This is the main entry point, equivalent to MATLAB's comportamiento_bite()
        followed by the post-processing in TheCrunchometerMasterApp.m (lines 462-477).

        Args:
            audio_data: Raw audio signal as 1D numpy array
            sample_rate: Audio sample rate in Hz
            min_pause: Minimum pause (seconds) between bouts for gap filling
                       (default: 5.0, matching MATLAB Fill_Gaps default)

        Returns:
            DetectionResult with detected feeding bouts
        """
        from crunchometer.core.detection import DetectionResult, FeedingBout

        logger.info(
            f"ResNet detection starting: {len(audio_data)/sample_rate:.1f}s audio, "
            f"sr={sample_rate} Hz"
        )

        # Step 1: Segment audio into fixed-duration chunks
        segments = self._segment_audio(audio_data, sample_rate)
        n_segments = len(segments)
        logger.info(
            f"Audio segmented into {n_segments} chunks of "
            f"{self.segment_duration:.2f}s"
        )

        if n_segments == 0:
            logger.warning("No segments generated (audio too short?)")
            return DetectionResult(
                bouts=[],
                threshold=self.bite_threshold,
                method="resnet",
                parameters=self._get_parameters(),
            )

        # Step 2: Compute Bark spectrogram features for all segments
        features = self._compute_all_features(segments, sample_rate)
        logger.info(f"Features computed: batch shape {features.shape}")

        # Diagnostic: show feature statistics for debugging
        print(f"  [ResNet] Features shape: {features.shape}, "
              f"range: [{features.min():.2f}, {features.max():.2f}], "
              f"mean: {features.mean():.2f}")

        # Step 3: Run ONNX inference (batch prediction)
        probabilities = self._predict_batch(features)
        logger.info(
            f"Inference complete: {probabilities.shape[0]} segments, "
            f"{probabilities.shape[1]} classes"
        )

        # Diagnostic: show probability statistics
        mean_probs = probabilities.mean(axis=0)
        print(f"  [ResNet] Mean probs: "
              f"artifact={mean_probs[0]:.3f}, background={mean_probs[1]:.3f}, "
              f"bites={mean_probs[2]:.3f}, gnawing={mean_probs[3]:.3f}")

        # Step 4: Post-process predictions with decision rules
        labels = self._postprocess(probabilities)

        # Diagnostic: show classification summary
        from collections import Counter
        counts = Counter(labels)
        summary = ", ".join(f"{cls}={cnt}" for cls, cnt in sorted(counts.items()))
        print(f"  [ResNet] Classification: {summary}")

        logger.info(
            f"Classification: "
            + ", ".join(
                f"{cls}={labels.count(cls)}"
                for cls in set(labels)
            )
        )

        # Step 5: Convert segment labels to feeding bouts
        bouts = self._labels_to_bouts(labels, min_pause, sample_rate, audio_data)

        logger.info(
            f"ResNet detection complete: {len(bouts)} feeding bouts detected"
        )

        return DetectionResult(
            bouts=bouts,
            threshold=self.bite_threshold,
            method="resnet",
            parameters=self._get_parameters(),
        )

    # -------------------------------------------------------------------------
    # Audio segmentation
    # -------------------------------------------------------------------------

    def _segment_audio(
        self, audio_data: np.ndarray, sample_rate: int
    ) -> List[np.ndarray]:
        """
        Divide audio into fixed-duration non-overlapping segments.

        Equivalent to MATLAB:
            samplesPerSegment = segmentDuration * Fs;
            numSegments = floor(length(audioData) / samplesPerSegment);
            for i = 1:numSegments
                segments{i} = audioData(idxStart:idxEnd);
            end

        Args:
            audio_data: Raw audio signal (1D array)
            sample_rate: Audio sample rate in Hz

        Returns:
            List of audio segments, each of length samples_per_segment
        """
        samples_per_segment = int(self.segment_duration * sample_rate)
        n_segments = len(audio_data) // samples_per_segment

        segments = []
        for i in range(n_segments):
            start = i * samples_per_segment
            end = start + samples_per_segment
            segments.append(audio_data[start:end])

        return segments

    # -------------------------------------------------------------------------
    # Bark spectrum feature extraction
    # -------------------------------------------------------------------------

    @staticmethod
    def _hz_to_bark_zwicker(f: np.ndarray) -> np.ndarray:
        """
        Convert Hz to Bark using Zwicker's (1961) formula.

        This matches MATLAB's designAuditoryFilterBank which uses
        Zwicker's perceptual scale internally.

        Formula: bark = 13 * arctan(0.00076 * f) + 3.5 * arctan((f/7500)^2)

        Args:
            f: Frequency values in Hz

        Returns:
            Corresponding Bark scale values
        """
        return 13.0 * np.arctan(0.00076 * f) + 3.5 * np.arctan((f / 7500.0) ** 2)

    def _build_bark_filterbank(
        self, sample_rate: int, n_fft: int, n_bands: int = 64
    ) -> np.ndarray:
        """
        Build an area-normalized triangular Bark-scale filterbank.

        Replicates MATLAB's audioFeatureExtractor with barkSpectrum=true.
        Uses Zwicker's (1961) Bark formula and area normalization to match
        MATLAB's designAuditoryFilterBank behavior. Area normalization
        ensures each filter integrates to 1 over frequency, which produces
        features in the correct range for the ONNX model.

        Args:
            sample_rate: Audio sample rate in Hz
            n_fft: FFT length
            n_bands: Number of Bark bands (default: 64)

        Returns:
            Filterbank matrix of shape (n_bands, n_fft // 2 + 1)
        """
        # Check cache first
        cache_key = (sample_rate, n_fft, n_bands)
        if cache_key in self._filterbank_cache:
            return self._filterbank_cache[cache_key]

        n_freqs = n_fft // 2 + 1
        freqs = np.linspace(0, sample_rate / 2, n_freqs)
        freq_step = freqs[1] - freqs[0] if n_freqs > 1 else 1.0

        # Convert Hz to Bark using Zwicker's formula
        # (matches MATLAB's designAuditoryFilterBank)
        barks = self._hz_to_bark_zwicker(freqs)

        # Create linearly-spaced Bark band edges
        bark_min = barks[1]  # Skip DC
        bark_max = barks[-1]
        bark_edges = np.linspace(bark_min, bark_max, n_bands + 2)

        # Build triangular filters
        filterbank = np.zeros((n_bands, n_freqs))

        for i in range(n_bands):
            low = bark_edges[i]
            center = bark_edges[i + 1]
            high = bark_edges[i + 2]

            # Rising slope: from low to center
            mask_up = (barks >= low) & (barks <= center)
            denom_up = center - low
            if denom_up > 0:
                filterbank[i, mask_up] = (barks[mask_up] - low) / denom_up

            # Falling slope: from center to high
            mask_down = (barks > center) & (barks <= high)
            denom_down = high - center
            if denom_down > 0:
                filterbank[i, mask_down] = (high - barks[mask_down]) / denom_down

        # Area normalization: each filter integrates to 1 over frequency.
        # This matches MATLAB's designAuditoryFilterBank which normalizes
        # filters for consistent energy representation across bands.
        for i in range(n_bands):
            area = np.sum(filterbank[i, :]) * freq_step
            if area > 0:
                filterbank[i, :] /= area

        # Cache for reuse
        self._filterbank_cache[cache_key] = filterbank

        logger.debug(
            f"Built Bark filterbank: {n_bands} bands, "
            f"{n_freqs} freq bins, sr={sample_rate} Hz, "
            f"area-normalized (Zwicker scale)"
        )

        return filterbank

    @staticmethod
    def _hann_window(length: int) -> np.ndarray:
        """
        Generate a periodic Hann window (matching MATLAB's hann(N, 'periodic')).

        Args:
            length: Window length in samples

        Returns:
            Hann window array of shape (length,)
        """
        n = np.arange(length)
        return 0.5 * (1 - np.cos(2 * np.pi * n / length))

    def _stft_numpy(
        self,
        signal_data: np.ndarray,
        n_fft: int,
        frame_samples: int,
        hop_samples: int,
    ) -> np.ndarray:
        """
        Compute Short-Time Fourier Transform using pure numpy.

        Fallback implementation when scipy is not available.

        Args:
            signal_data: 1D audio signal
            n_fft: FFT length
            frame_samples: Window/frame length in samples
            hop_samples: Hop length in samples

        Returns:
            STFT magnitude squared (power) of shape (n_fft//2 + 1, n_frames)
        """
        window = self._hann_window(frame_samples)
        n_frames = 1 + (len(signal_data) - frame_samples) // hop_samples
        n_freqs = n_fft // 2 + 1

        power = np.zeros((n_freqs, n_frames))

        for i in range(n_frames):
            start = i * hop_samples
            frame = signal_data[start : start + frame_samples] * window

            # Zero-pad to n_fft if needed
            if len(frame) < n_fft:
                frame = np.pad(frame, (0, n_fft - len(frame)))

            # FFT and take one-sided spectrum
            spectrum = np.fft.rfft(frame, n=n_fft)
            power[:, i] = np.abs(spectrum) ** 2

        return power

    @staticmethod
    def _resize_2d(array: np.ndarray, target_h: int, target_w: int) -> np.ndarray:
        """
        Resize a 2D array to target dimensions.

        Uses cv2 bicubic interpolation to match MATLAB's imresize default.
        Falls back to scipy zoom or numpy nearest-neighbor if cv2 unavailable.

        Args:
            array: Input 2D array
            target_h: Target height (rows)
            target_w: Target width (columns)

        Returns:
            Resized array of shape (target_h, target_w)
        """
        if _HAS_CV2:
            # cv2.resize expects (width, height) for dsize
            # Use INTER_CUBIC to match MATLAB's imresize default (bicubic)
            resized = cv2.resize(
                array.astype(np.float32),
                (target_w, target_h),
                interpolation=cv2.INTER_CUBIC,
            )
            return resized.astype(np.float64)

        if _HAS_SCIPY:
            zoom_h = target_h / array.shape[0]
            zoom_w = target_w / array.shape[1]
            # order=3 for cubic interpolation (matches MATLAB's bicubic)
            return scipy_zoom(array, (zoom_h, zoom_w), order=3)

        # Pure numpy fallback: nearest-neighbor resize
        rows = np.linspace(0, array.shape[0] - 1, target_h).astype(int)
        cols = np.linspace(0, array.shape[1] - 1, target_w).astype(int)
        return array[np.ix_(rows, cols)]

    def _compute_bark_spectrum(
        self, segment: np.ndarray, sample_rate: int
    ) -> np.ndarray:
        """
        Compute Bark spectrum features for a single audio segment.

        Equivalent to MATLAB:
            afe = audioFeatureExtractor(SampleRate=Fs, FFTLength=2048,
                  Window=hann(frameSamples,'periodic'),
                  OverlapLength=overlapSamples, barkSpectrum=true);
            setExtractorParameters(afe, 'barkSpectrum', NumBands=64);
            feat = extract(afe, x);
            feat = log10(feat + 1e-6);
            feat = imresize(feat, imageSize);

        Args:
            segment: Audio segment (1D array, length = segment_duration * sr)
            sample_rate: Audio sample rate in Hz

        Returns:
            Feature array of shape (1, expected_height, expected_width) ready
            for model input (channel dimension included)
        """
        # Audio processing parameters
        frame_samples = int(self.frame_duration * sample_rate)
        hop_samples = int(self.hop_duration * sample_rate)

        # Ensure segment is the right length (pad or truncate)
        segment_samples = int(self.segment_duration * sample_rate)
        if len(segment) < segment_samples:
            segment = np.pad(segment, (0, segment_samples - len(segment)))
        segment = segment[:segment_samples]

        # Ensure segment is 1D float
        segment = segment.ravel().astype(np.float64)

        # Compute STFT power spectrum
        # IMPORTANT: Always use our numpy STFT implementation for consistency.
        # scipy.signal.stft in newer versions (>=1.9) applies window scaling
        # by default (scaling='spectrum') which divides power by sum(window)^2,
        # producing completely different feature values than what the ONNX model
        # was trained on in MATLAB. Our numpy STFT matches MATLAB's behavior.
        power = self._stft_numpy(
            segment, self.fft_length, frame_samples, hop_samples
        )

        # Apply STFT normalization scale factor.
        # MATLAB's audioFeatureExtractor uses internal STFT normalization
        # that differs from numpy's raw |X|^2. This empirically-determined
        # factor aligns our feature distribution with the model's expected
        # input range. Without it, features are too large, causing the
        # model's batch normalization layers to over-classify as artifacts.
        if self.stft_scale != 1.0:
            power = power / self.stft_scale

        # Apply Bark filterbank: (n_bands, n_freqs) @ (n_freqs, n_time) = (n_bands, n_time)
        # Uses area-normalized Zwicker Bark filterbank to match MATLAB's
        # designAuditoryFilterBank behavior.
        filterbank = self._build_bark_filterbank(
            sample_rate, self.fft_length, self.n_bark_bands
        )
        bark_spectrum = filterbank @ power  # (64, n_time_frames)

        # Transpose to (n_time_frames, n_bands) to match MATLAB output format
        # MATLAB's extract(afe, x) returns (n_frames, n_bands)
        bark_spectrum = bark_spectrum.T

        # Log10 normalization (matches MATLAB: feat = log10(feat + 1e-6))
        # MATLAB's comportamiento_bite.mlx explicitly uses log10.
        bark_spectrum = np.log10(bark_spectrum + 1e-6)

        # Resize to model expected dimensions
        # MATLAB: feat = imresize(feat, imageSize) where imageSize = [298, 64]
        # Using bicubic interpolation to match MATLAB's imresize default.
        target_h = self._expected_height
        target_w = self._expected_width

        if bark_spectrum.shape[0] != target_h or bark_spectrum.shape[1] != target_w:
            bark_spectrum = self._resize_2d(bark_spectrum, target_h, target_w)

        # Add channel dimension: (height, width) -> (1, height, width)
        return bark_spectrum[np.newaxis, :, :]

    def _compute_all_features(
        self, segments: List[np.ndarray], sample_rate: int
    ) -> np.ndarray:
        """
        Compute Bark spectrum features for all segments.

        Equivalent to MATLAB:
            for k = 1:numSegments
                XCell{k} = reshape(feat, size(feat,1), size(feat,2), 1);
            end
            Xnew = cat(4, XCell{:});

        Args:
            segments: List of audio segments
            sample_rate: Audio sample rate in Hz

        Returns:
            Batch feature array of shape (N, 1, height, width)
            where N = number of segments
        """
        features_list = []

        for i, segment in enumerate(segments):
            feat = self._compute_bark_spectrum(segment, sample_rate)
            features_list.append(feat)

        # Stack along batch dimension: (N, 1, height, width)
        return np.stack(features_list, axis=0).astype(np.float32)

    # -------------------------------------------------------------------------
    # ONNX inference
    # -------------------------------------------------------------------------

    def _predict_batch(self, features: np.ndarray) -> np.ndarray:
        """
        Run batch inference through the ONNX model.

        Equivalent to MATLAB:
            dlX = dlarray(single(Xnew), "SSCB");
            YPredNumeric = predict(trainedNet, dlX);
            P = gather(extractdata(YPredNumeric));

        Args:
            features: Batch feature array of shape (N, 1, height, width), float32

        Returns:
            Probability matrix of shape (N, n_classes) with softmax outputs
        """
        result = self.session.run(
            None,  # Request all outputs
            {self.input_name: features},
        )

        # Output shape: (N, n_classes) - softmax probabilities
        probabilities = result[0]

        return probabilities

    # -------------------------------------------------------------------------
    # Post-processing / decision logic
    # -------------------------------------------------------------------------

    def _postprocess(self, probabilities: np.ndarray) -> List[str]:
        """
        Apply post-processing decision rules to classify each segment.

        Replicates the MATLAB decision logic from comportamiento_bite.mlx:
            1. If max probability class is 'background' -> background
            2. If max probability class is 'artifact' -> artifact
            3. If max probability class is 'bites' or 'gnawing':
               - If P(bites) >= threshold_bite -> bites
               - Else -> gnawing
            4. Default: raw max probability class

        Args:
            probabilities: Shape (N, n_classes) softmax probability matrix

        Returns:
            List of class label strings, one per segment
        """
        n_segments = probabilities.shape[0]
        labels = []

        for z in range(n_segments):
            probs = probabilities[z, :]  # (n_classes,)
            raw_idx = int(np.argmax(probs))

            # Decision rule: respect background and artifact directly
            if (
                self._idx_background is not None
                and raw_idx == self._idx_background
            ):
                final_idx = self._idx_background

            elif (
                self._idx_artifact is not None
                and raw_idx == self._idx_artifact
            ):
                final_idx = self._idx_artifact

            # If the network thinks bites or gnawing, apply bite threshold rule
            elif raw_idx == self._idx_bites or raw_idx == self._idx_gnawing:
                p_bite = probs[self._idx_bites] if self._idx_bites is not None else 0.0
                if p_bite >= self.bite_threshold:
                    final_idx = self._idx_bites
                else:
                    final_idx = self._idx_gnawing

            else:
                # Fallback: use raw max class
                final_idx = raw_idx

            labels.append(self.classes[final_idx])

        return labels

    # -------------------------------------------------------------------------
    # Ethogram to bouts conversion
    # -------------------------------------------------------------------------

    def _labels_to_bouts(
        self,
        labels: List[str],
        min_pause: float,
        sample_rate: int,
        audio_data: np.ndarray,
    ) -> List:
        """
        Convert segment-level labels to feeding bouts.

        Replicates the MATLAB logic in TheCrunchometerMasterApp.m (lines 462-477):
            1. Create binary feeding vector (1 where label == 'bites')
            2. Expand segments to time-bin resolution
            3. Fill gaps shorter than min_pause
            4. Generate FeedingBout objects

        Args:
            labels: List of class labels per segment (from _postprocess)
            min_pause: Minimum gap duration (seconds) to keep separate bouts
            sample_rate: Audio sample rate (for total duration calculation)
            audio_data: Original audio data (for length reference)

        Returns:
            List of FeedingBout objects
        """
        from crunchometer.core.detection import (
            DetectionResult,
            EventLabel,
            FeedingBout,
            fill_gaps,
        )

        n_segments = len(labels)
        if n_segments == 0:
            return []

        # Create binary feeding mask at segment resolution
        # MATLAB: ethogram(3,r) == 1 checks for 'bites' class
        bite_mask = np.array(
            [1 if lbl.lower() == "bites" else 0 for lbl in labels],
            dtype=int,
        )

        # Also track gnawing segments for labeling
        gnawing_mask = np.array(
            [1 if lbl.lower() == "gnawing" else 0 for lbl in labels],
            dtype=int,
        )

        # Expand segment-level mask to 1-second time bins
        # MATLAB logic (lines 467-476):
        #   if segmentDuration < 2: Matrix_Data_DeepL(r) = 1
        #   else: fill segmentDuration consecutive bins
        # Total time bins = total audio duration in seconds (1 bin per second)
        total_duration = len(audio_data) / sample_rate
        n_time_bins = int(np.ceil(total_duration))

        feeding_vector = np.zeros(n_time_bins, dtype=int)
        gnawing_vector = np.zeros(n_time_bins, dtype=int)

        seg_dur_int = max(1, int(np.round(self.segment_duration)))

        for r in range(n_segments):
            # Start bin for this segment
            start_bin = int(r * self.segment_duration)

            if bite_mask[r] == 1:
                if self.segment_duration < 2:
                    # Single bin mapping
                    if start_bin < n_time_bins:
                        feeding_vector[start_bin] = 1
                else:
                    # Fill multiple consecutive bins
                    for t in range(seg_dur_int):
                        idx = start_bin + t
                        if idx < n_time_bins:
                            feeding_vector[idx] = 1

            if gnawing_mask[r] == 1:
                if self.segment_duration < 2:
                    if start_bin < n_time_bins:
                        gnawing_vector[start_bin] = 1
                else:
                    for t in range(seg_dur_int):
                        idx = start_bin + t
                        if idx < n_time_bins:
                            gnawing_vector[idx] = 1

        # Fill gaps in feeding vector
        # MATLAB: feeding = Fill_Gaps(Matrix_Data_DeepL, 5)
        max_gap_bins = int(min_pause)  # 1 bin = 1 second
        if max_gap_bins > 0 and np.any(feeding_vector):
            feeding_vector = fill_gaps(feeding_vector, max_gap_bins).astype(int)

        # Generate bouts from the binary feeding vector
        # MATLAB: Matrix_Result = Get_Feeding_Times(feeding, 1)
        bouts = []
        in_bout = False
        bout_start = 0

        for i in range(n_time_bins):
            if feeding_vector[i] == 1 and not in_bout:
                # Start of a new bout
                in_bout = True
                bout_start = i
            elif feeding_vector[i] == 0 and in_bout:
                # End of current bout
                in_bout = False
                bout_end = i  # End time in seconds
                bout = FeedingBout(
                    start_time=float(bout_start),
                    end_time=float(bout_end),
                    event_count=bout_end - bout_start,
                    power_db=0.0,  # ResNet doesn't produce power values
                    label=EventLabel.CHOW,  # Default, reclassified by ROI later
                )
                bouts.append(bout)

        # Handle bout that extends to end of recording
        if in_bout:
            bout = FeedingBout(
                start_time=float(bout_start),
                end_time=float(n_time_bins),
                event_count=n_time_bins - bout_start,
                power_db=0.0,
                label=EventLabel.CHOW,
            )
            bouts.append(bout)

        # Also create bouts for gnawing events (separate from feeding)
        if np.any(gnawing_vector):
            # Fill gaps in gnawing vector
            if max_gap_bins > 0:
                gnawing_vector = fill_gaps(gnawing_vector, max_gap_bins).astype(int)

            # Remove overlap with feeding (feeding takes priority)
            gnawing_vector = gnawing_vector & (~feeding_vector.astype(bool)).astype(int)

            in_bout = False
            for i in range(n_time_bins):
                if gnawing_vector[i] == 1 and not in_bout:
                    in_bout = True
                    bout_start = i
                elif gnawing_vector[i] == 0 and in_bout:
                    in_bout = False
                    bout_end = i
                    bout = FeedingBout(
                        start_time=float(bout_start),
                        end_time=float(bout_end),
                        event_count=bout_end - bout_start,
                        power_db=0.0,
                        label=EventLabel.GNAWING,
                    )
                    bouts.append(bout)

            if in_bout:
                bout = FeedingBout(
                    start_time=float(bout_start),
                    end_time=float(n_time_bins),
                    event_count=n_time_bins - bout_start,
                    power_db=0.0,
                    label=EventLabel.GNAWING,
                )
                bouts.append(bout)

        # Sort all bouts by start time
        bouts.sort(key=lambda b: b.start_time)

        return bouts

    # -------------------------------------------------------------------------
    # Ethogram generation (for visualization)
    # -------------------------------------------------------------------------

    def get_ethogram(
        self, labels: List[str]
    ) -> np.ndarray:
        """
        Generate one-hot encoded ethogram matrix from labels.

        Equivalent to MATLAB:
            ethogram = zeros(numClases, numSegments);
            ethogram(final_idx, z) = 1;

        Args:
            labels: List of class label strings per segment

        Returns:
            One-hot ethogram of shape (n_classes, n_segments)
        """
        n_classes = len(self.classes)
        n_segments = len(labels)

        ethogram = np.zeros((n_classes, n_segments), dtype=int)

        for z, lbl in enumerate(labels):
            idx = self._find_class_index(lbl)
            if idx is not None:
                ethogram[idx, z] = 1

        return ethogram

    # -------------------------------------------------------------------------
    # Parameters / info
    # -------------------------------------------------------------------------

    def _get_parameters(self) -> dict:
        """
        Return all detector parameters as a dictionary.

        Returns:
            Dictionary with all detector configuration
        """
        return {
            "method": "resnet",
            "model_path": self.model_path,
            "segment_duration": self.segment_duration,
            "bite_threshold": self.bite_threshold,
            "stft_scale": self.stft_scale,
            "classes": self.classes,
            "n_bark_bands": self.n_bark_bands,
            "fft_length": self.fft_length,
            "frame_duration": self.frame_duration,
            "hop_duration": self.hop_duration,
            "input_shape": str(self.input_shape),
        }
