"""
SVM-based feeding event detector using ECOC (Error-Correcting Output Codes).

This module implements feeding detection using a trained SVM model exported from MATLAB.
The model uses 3 binary linear SVMs combined via ECOC for multiclass classification.

CRITICAL: Only windows classified as class 1 are considered feeding events.

v2 Changelog (matching MATLAB spectrogram behavior):
- Added _compute_spectrogram_matlab() for MATLAB-compatible spectrogram computation
- Uses native sample rate with hamming(Fs) window (no resampling to 8192 Hz)
- Implements datawrap for nfft < window_length (circular time-domain aliasing)
- MATLAB 'power' normalization: |X|^2 / sum(w)^2
- detect() now accepts raw audio + sample_rate in addition to pre-computed spectrogram

Key differences fixed from v1:
- v1: Resampled audio to 8192 Hz -> features spanned 0-4096 Hz (WRONG)
- v2: Uses native sample rate -> features span 0-Fs/2 Hz (matches MATLAB training data)
- v1: scipy spectrogram with scaling='spectrum' (|X|^2 / sum(w^2))
- v2: MATLAB 'power' normalization (|X|^2 / sum(w)^2)
- v1: scipy doesn't support nfft < nperseg
- v2: Implements MATLAB's datawrap for nfft < window_length
"""

import json
from dataclasses import dataclass
from typing import List, Optional
import numpy as np


@dataclass
class _SpectrogramCompat:
    """
    Lightweight spectrogram container compatible with SpectrogramResult interface.

    Used internally by SVMDetector to avoid importing audio.py (and its
    librosa dependency). Has the same .power and .times interface used
    by the detection pipeline.
    """

    power: np.ndarray       # Power spectrogram in dB, shape (n_freqs, n_times)
    frequencies: np.ndarray  # Frequency bins in Hz, shape (n_freqs,)
    times: np.ndarray        # Time centers in seconds, shape (n_times,)
    sample_rate: int         # Audio sample rate in Hz


class ECOCClassifier:
    """
    ECOC (Error-Correcting Output Codes) classifier using 3 Binary Linear SVMs.

    For multiclass classification (3 classes: 0, 1, 2).
    CRITICAL: Only class 1 is considered as feeding events in the detector.
    """

    def __init__(self, model_path: str):
        """
        Load ECOC model from JSON file.

        Args:
            model_path: Path to svm_model_data.json file containing model parameters
        """
        self.model_data = None
        self.num_classes = 3
        self.num_learners = 3
        self.num_features = 4097
        self.coding_matrix = None
        self.learners = []  # List of binary SVM learners

        self.load_model(model_path)

    def load_model(self, model_path: str):
        """
        Load model parameters from JSON file.

        Args:
            model_path: Path to JSON file with model data
        """
        with open(model_path, 'r') as f:
            self.model_data = json.load(f)

        self.num_classes = self.model_data['num_classes']
        self.num_learners = self.model_data['num_learners']
        self.num_features = self.model_data['num_features']
        self.coding_matrix = np.array(self.model_data['coding_matrix'])

        # Load each binary learner
        for learner_data in self.model_data['learners']:
            learner = {
                'beta': np.array(learner_data['beta']),  # (4097,) coefficients
                'bias': learner_data['bias'],
                'kernel': learner_data['kernel'],
                'kernel_scale': learner_data['kernel_scale']
            }
            self.learners.append(learner)

    def predict_binary(self, X: np.ndarray, learner_idx: int) -> np.ndarray:
        """
        Predict using a single binary SVM.

        For linear SVM: y = sign(beta' * X + bias)

        Args:
            X: Features matrix (n_samples, 4097)
            learner_idx: Index of binary learner (0, 1, or 2)

        Returns:
            predictions: Array of shape (n_samples,) with values +1 or -1
        """
        learner = self.learners[learner_idx]
        beta = learner['beta']  # (4097,) coefficient vector
        bias = learner['bias']   # Scalar bias term

        # Linear decision function: f(x) = beta' * x + bias
        scores = X @ beta + bias  # Matrix multiplication: (n_samples,)

        # Convert scores to binary predictions (+1 or -1)
        predictions = np.sign(scores)
        predictions[predictions == 0] = 1  # Handle zeros as +1

        return predictions

    def predict(self, X: np.ndarray) -> np.ndarray:
        """
        Predict class labels using ECOC decoding.

        Combines predictions from all 3 binary SVMs and decodes using
        the coding matrix to get final class labels.

        Args:
            X: Features matrix (n_samples, 4097)

        Returns:
            predictions: Array of shape (n_samples,) with class labels (0, 1, or 2)
        """
        n_samples = X.shape[0]

        # Get predictions from all 3 binary learners
        # Shape: (n_samples, 3)
        binary_predictions = np.zeros((n_samples, self.num_learners))

        for i in range(self.num_learners):
            binary_predictions[:, i] = self.predict_binary(X, i)

        # ECOC decoding: for each sample, find class with minimum Hamming distance
        predictions = np.zeros(n_samples, dtype=int)

        for i in range(n_samples):
            pred_code = binary_predictions[i, :]  # (3,) predictions from 3 SVMs

            # Calculate Hamming distance to each class code
            distances = np.zeros(self.num_classes)
            for c in range(self.num_classes):
                class_code = self.coding_matrix[c, :]  # Expected code for class c
                # Hamming distance = number of disagreements
                distances[c] = np.sum(pred_code != class_code)

            # Assign class with minimum distance
            predictions[i] = np.argmin(distances)

        return predictions


class SVMDetector:
    """
    SVM-based feeding event detector.

    Uses ECOC classifier to classify 1-second audio windows as feeding or non-feeding.
    CRITICAL: Only windows classified as class 1 are considered feeding events.

    This follows the MATLAB implementation:
        [~, F, T, pw_s] = spectrogram(data, Fs, 0, 8192, Fs, 'power');
        STPS = 10*log10(pw_s);
        labels = predict(multiSVM_R4Saline, STPS');
        bite = labels == 1;  % Only class 1!

    v2: Computes MATLAB-compatible spectrogram internally when given raw audio,
    matching the exact behavior of MATLAB's spectrogram with datawrap and
    'power' normalization. Uses native sample rate (no resampling).
    """

    # FFT length matching MATLAB: Parameters.nfft = 2^13
    DEFAULT_NFFT = 8192

    def __init__(
        self,
        model_path: str,
        min_pause: float = 5.0,
        min_events_per_bout: int = 1,
        min_bout_duration: float = -1.0,
    ):
        """
        Initialize SVM detector.

        Args:
            model_path: Path to svm_model_data.json
            min_pause: Minimum pause duration (seconds) between bouts
            min_events_per_bout: Minimum number of events to form a bout
            min_bout_duration: Minimum bout duration (seconds), -1 = no limit
        """
        self.model_path = model_path
        self.min_pause = min_pause
        self.min_events_per_bout = min_events_per_bout
        self.min_bout_duration = min_bout_duration

        # Load ECOC classifier
        self.classifier = ECOCClassifier(model_path)

    # ------------------------------------------------------------------
    # MATLAB-compatible spectrogram computation (v2)
    # ------------------------------------------------------------------

    @staticmethod
    def _datawrap(x: np.ndarray, n: int) -> np.ndarray:
        """
        Wrap signal x to length n using circular time-domain aliasing.

        Equivalent to MATLAB's datawrap function used internally by
        spectrogram() when nfft < segment length. Folds extra samples
        back into the array using modular arithmetic so that all signal
        energy contributes to the FFT output.

        This is NOT the same as truncation (fft(x, n) in MATLAB truncates,
        but spectrogram uses datawrap). datawrap preserves all spectral
        information at reduced frequency resolution.

        Args:
            x: Input signal array
            n: Target length (typically nfft)

        Returns:
            Wrapped signal of length n
        """
        length = len(x)
        if length <= n:
            # Zero-pad if signal is shorter than target
            result = np.zeros(n, dtype=x.dtype)
            result[:length] = x
            return result

        # Circular fold: accumulate chunks of size n
        result = np.zeros(n, dtype=x.dtype)
        n_full = length // n
        remainder = length % n

        for k in range(n_full):
            result += x[k * n : (k + 1) * n]
        if remainder > 0:
            result[:remainder] += x[n_full * n :]

        return result

    def _compute_spectrogram_matlab(
        self,
        audio_data: np.ndarray,
        sample_rate: int,
        nfft: int = None,
    ) -> _SpectrogramCompat:
        """
        Compute spectrogram matching MATLAB's behavior exactly.

        Replicates MATLAB's:
            [~, F, T, pw_s] = spectrogram(data, Fs, 0, 8192, Fs, 'power');
            STPS = 10*log10(pw_s);

        Key behaviors that differ from scipy.signal.spectrogram:
        1. Uses native sample rate with hamming(Fs) window (1-second)
        2. Applies datawrap when nfft < window_length (scipy raises error)
        3. Frequency range spans 0 to Fs/2 (not 0 to resampled_rate/2)
        4. MATLAB 'power' normalization: |X|^2 / sum(w)^2
           (scipy 'spectrum' uses |X|^2 / sum(w^2) which is different)

        Args:
            audio_data: Raw audio signal at native sample rate
            sample_rate: Native sample rate in Hz (e.g. 44100)
            nfft: FFT length (default 8192 = 2^13, matching MATLAB)

        Returns:
            _SpectrogramCompat with power in dB, frequencies, and times
        """
        if nfft is None:
            nfft = self.DEFAULT_NFFT

        # Window = hamming(Fs) → 1-second window at native sample rate
        # MATLAB: spectrogram(x, Fs, ...) creates hamming(Fs) internally
        win_length = sample_rate
        window = np.hamming(win_length).astype(np.float64)

        # MATLAB 'power' normalization factor: sum(window)^2
        # Note: this is different from scipy's sum(window^2)
        win_sum_squared = np.sum(window) ** 2

        # Number of complete 1-second segments (no overlap)
        n_segments = len(audio_data) // win_length
        n_freqs = nfft // 2 + 1  # 4097 for nfft=8192

        power_db = np.zeros((n_freqs, n_segments), dtype=np.float32)
        times = np.zeros(n_segments, dtype=np.float64)

        for i in range(n_segments):
            start = i * win_length
            segment = audio_data[start : start + win_length].astype(np.float64)

            # Apply Hamming window
            windowed = segment * window

            # Datawrap to nfft points when window > nfft
            # This is MATLAB's internal behavior: circular time-domain aliasing
            # preserves all spectral information at reduced frequency resolution
            wrapped = SVMDetector._datawrap(windowed, nfft)

            # Compute one-sided FFT (returns nfft//2 + 1 complex values)
            X = np.fft.rfft(wrapped, n=nfft)

            # Power spectrum with MATLAB 'power' normalization: |X|^2 / sum(w)^2
            P = np.abs(X) ** 2 / win_sum_squared

            # One-sided spectrum: double bins 1 to nfft/2-1
            # (DC at index 0 and Nyquist at last index stay as-is)
            P[1:-1] *= 2.0

            # Convert to dB (matching MATLAB: STPS = 10*log10(pw_s))
            power_db[:, i] = (10.0 * np.log10(P + 1e-12)).astype(np.float32)

            # Time at center of window (MATLAB convention)
            times[i] = (start + (win_length - 1) / 2.0) / sample_rate

        # Frequency vector: 0 to Fs/2
        frequencies = np.linspace(0, sample_rate / 2.0, n_freqs)

        return _SpectrogramCompat(
            power=power_db,
            frequencies=frequencies,
            times=times,
            sample_rate=sample_rate,
        )

    def _extract_features(self, spectrogram) -> np.ndarray:
        """
        Extract 4097-dimensional features from spectrogram.

        Each 1-second window → 4097 features (full frequency spectrum).

        CRITICAL: Transpose spectrogram.power to match MATLAB STPS' format.
        MATLAB: STPS' converts (4097, n_windows) to (n_windows, 4097)

        Args:
            spectrogram: SpectrogramResult with power attribute (4097, n_windows)

        Returns:
            features: Array of shape (n_windows, 4097)
        """
        # spectrogram.power shape: (n_freq_bins, n_time_bins) = (4097, n_windows)
        # We need: (n_time_bins, n_freq_bins) = (n_windows, 4097) like MATLAB STPS'
        features = spectrogram.power.T  # Transpose

        return features

    def detect(
        self,
        spectrogram=None,
        threshold_override: Optional[float] = None,
        audio_data: Optional[np.ndarray] = None,
        sample_rate: Optional[int] = None,
    ):
        """
        Detect feeding events using SVM classification.

        CRITICAL: Only class 1 = feeding (bite = labels == 1)
        Follows MATLAB implementation exactly.

        Can accept either a pre-computed spectrogram (legacy) or raw audio data.
        When audio_data and sample_rate are provided, computes a MATLAB-compatible
        spectrogram internally for accurate results matching the training pipeline.

        Args:
            spectrogram: SpectrogramResult from AudioProcessor (legacy, v1 behavior)
            threshold_override: Not used (for interface compatibility with FeedingDetector)
            audio_data: Raw audio signal at native sample rate (preferred, v2)
            sample_rate: Native sample rate in Hz (required with audio_data)

        Returns:
            DetectionResult with detected feeding bouts
        """
        from crunchometer.core.detection import DetectionResult, FeedingBout

        # v2: Compute MATLAB-compatible spectrogram from raw audio
        if audio_data is not None and sample_rate is not None:
            spectrogram = self._compute_spectrogram_matlab(audio_data, sample_rate)
        elif spectrogram is None:
            raise ValueError(
                "Either 'spectrogram' or both 'audio_data' and 'sample_rate' "
                "must be provided."
            )

        # Extract features (n_windows, 4097)
        features = self._extract_features(spectrogram)

        # Predict class for each window using ECOC classifier
        predictions = self.classifier.predict(features)  # (n_windows,)

        # CRITICAL: Only class 1 = feeding (not class 2!)
        # MATLAB: bite = labels == 1;
        feeding_mask = (predictions == 1)

        # Fill gaps shorter than min_pause
        # MATLAB: feeding = Fill_Gaps(bite, min_pause)
        feeding_mask_filled = self._fill_gaps(feeding_mask, spectrogram.times)

        # Get feeding windows after gap filling
        times = spectrogram.times
        feeding_indices = np.where(feeding_mask_filled)[0]

        if len(feeding_indices) == 0:
            # No feeding detected
            return DetectionResult(
                bouts=[],
                threshold=0.5,  # Placeholder (SVM doesn't use threshold)
                method="svm",
                parameters=self._get_parameters(),
            )

        # Generate bouts from contiguous feeding windows
        # MATLAB: Matrix_Result = Get_Feeding_Times(feeding, 1)
        bin_size = times[1] - times[0] if len(times) > 1 else 1.0
        event_times = times[feeding_indices]

        # Use pseudo-power (confidence = 1.0 for all class 1 predictions)
        event_powers = np.ones(len(feeding_indices))

        bouts = self._generate_bouts(event_times, event_powers, bin_size)

        return DetectionResult(
            bouts=bouts,
            threshold=0.5,  # Placeholder
            method="svm",
            parameters=self._get_parameters(),
        )

    def _fill_gaps(self, feeding_mask: np.ndarray, times: np.ndarray) -> np.ndarray:
        """
        Fill gaps shorter than min_pause.

        Equivalent to MATLAB: feeding = Fill_Gaps(bite, min_pause)

        If two feeding regions are separated by a gap shorter than min_pause,
        fill the gap to make them contiguous.

        Args:
            feeding_mask: Boolean array (n_windows,) indicating feeding windows
            times: Time array (n_windows,) corresponding to each window

        Returns:
            filled_mask: Boolean array with short gaps filled
        """
        filled_mask = feeding_mask.copy()

        if len(filled_mask) < 2:
            return filled_mask

        # Find transitions between feeding and non-feeding
        diff = np.diff(filled_mask.astype(int))

        # Find start/end of gaps (feeding → non-feeding → feeding)
        gap_starts = np.where(diff == -1)[0] + 1  # End of feeding region
        gap_ends = np.where(diff == 1)[0]          # Start of next feeding region

        # Fill gaps shorter than min_pause
        for gap_start in gap_starts:
            # Find next gap end after this gap start
            next_ends = gap_ends[gap_ends > gap_start]
            if len(next_ends) == 0:
                continue

            gap_end = next_ends[0]
            gap_duration = times[gap_end] - times[gap_start]

            # If gap duration < min_pause, fill it
            if gap_duration < self.min_pause:
                filled_mask[gap_start:gap_end] = True

        return filled_mask

    def _generate_bouts(
        self,
        event_times: np.ndarray,
        event_powers: np.ndarray,
        bin_size: float,
    ) -> List:
        """
        Generate feeding bouts from individual events.

        Equivalent to MATLAB: Matrix_Result = Get_Feeding_Times(feeding, 1)

        Groups contiguous events into bouts based on min_pause criterion.

        Args:
            event_times: Times of feeding events (n_events,)
            event_powers: Power values for events (n_events,)
            bin_size: Duration of each time bin (typically 1.0 second for SVM)

        Returns:
            bouts: List of FeedingBout objects
        """
        from crunchometer.core.detection import FeedingBout, EventLabel

        if len(event_times) == 0:
            return []

        bouts = []
        bout_start = event_times[0]
        bout_events = [event_times[0]]
        bout_powers = [event_powers[0]]

        for i in range(1, len(event_times)):
            time_gap = event_times[i] - event_times[i-1]

            if time_gap <= self.min_pause:
                # Continue current bout
                bout_events.append(event_times[i])
                bout_powers.append(event_powers[i])
            else:
                # End current bout and save it
                bout_end = bout_events[-1] + bin_size
                bout_duration = bout_end - bout_start

                # Check if bout meets minimum criteria
                if (len(bout_events) >= self.min_events_per_bout and
                    (self.min_bout_duration < 0 or bout_duration >= self.min_bout_duration)):

                    bout = FeedingBout(
                        start_time=bout_start,
                        end_time=bout_end,
                        event_count=len(bout_events),
                        power_db=float(np.mean(bout_powers)),
                        label=EventLabel.CHOW,  # Default, can be reclassified later
                    )
                    bouts.append(bout)

                # Start new bout
                bout_start = event_times[i]
                bout_events = [event_times[i]]
                bout_powers = [event_powers[i]]

        # Add final bout
        bout_end = bout_events[-1] + bin_size
        bout_duration = bout_end - bout_start

        if (len(bout_events) >= self.min_events_per_bout and
            (self.min_bout_duration < 0 or bout_duration >= self.min_bout_duration)):

            bout = FeedingBout(
                start_time=bout_start,
                end_time=bout_end,
                event_count=len(bout_events),
                power_db=float(np.mean(bout_powers)),
                label=EventLabel.CHOW,
            )
            bouts.append(bout)

        return bouts

    def _get_parameters(self) -> dict:
        """
        Return detector parameters as dictionary.

        Returns:
            parameters: Dictionary with all detector settings
        """
        return {
            'method': 'svm',
            'version': 'v2 (MATLAB-compatible spectrogram)',
            'model_path': self.model_path,
            'min_pause': self.min_pause,
            'min_events_per_bout': self.min_events_per_bout,
            'min_bout_duration': self.min_bout_duration,
            'num_features': self.classifier.num_features,
            'num_classes': self.classifier.num_classes,
            'num_learners': self.classifier.num_learners,
            'nfft': self.DEFAULT_NFFT,
            'window': 'hamming(Fs) — 1 second at native sample rate',
            'normalization': 'MATLAB power: |X|^2 / sum(w)^2',
            'datawrap': True,
            'feeding_class': 1,  # Only class 1 is feeding
        }
