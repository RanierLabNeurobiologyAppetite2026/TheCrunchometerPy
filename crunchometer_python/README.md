# 🐭 The Crunchometer - Python Edition

**Acoustic analysis of feeding microstructure in rodents**

Python port of the MATLAB Crunchometer software, maintaining the same architecture and functionality.

## Installation

### System Requirements

**Required:**
- Python 3.9 or higher
- FFmpeg (for video recording with audio sync)

**Install FFmpeg:**
```bash
# macOS
brew install ffmpeg

# Ubuntu/Debian
sudo apt install ffmpeg

# Windows
# Download from: https://ffmpeg.org/download.html
```

### Quick Install
```bash
pip install -r requirements.txt
```

### With Virtual Environment (Recommended)
```bash
# Create environment
python3 -m venv crunchometer_env

# Activate it
source crunchometer_env/bin/activate  # Mac/Linux
# or
crunchometer_env\Scripts\activate     # Windows

# Install dependencies
pip install -r requirements.txt
```

### Key Dependencies
- **PyQt6 + qtpy**: GUI interface for interactive analysis
- **moviepy**: Audio extraction from MP4 videos
- **librosa**: Audio signal processing
- **opencv-python**: Video processing and mouse tracking
- **matplotlib**: Visualization and plotting
- **scipy**: Scientific computing and MATLAB file I/O

## Quick Start

### Test Installation
```bash
python test_crunchometer.py
```

### Basic Analysis
```python
from crunchometer import Crunchometer

# Create analyzer
crunch = Crunchometer(
    threshold_db=-88,
    dynamic_threshold=True,
    min_pause=5.0
)

# Run analysis
results = crunch.analyze("audio.ogg", "video.mp4")

# Export results
results.to_excel("output.xlsx")
```

### Step-by-Step Analysis
```python
from crunchometer import Crunchometer
import numpy as np

crunch = Crunchometer()

# Load and process audio
crunch.load_audio("recording.ogg")
crunch.detect_events()

# Load video and track mouse
crunch.load_video("recording.mp4")
crunch.add_roi_rect("chow", x=100, y=100, width=100, height=100)
crunch.add_roi_rect("hfd", x=300, y=100, width=100, height=100)
crunch.track_mouse()

# Classify events based on mouse position
crunch.classify_events(method="motion")

# Get results
results = crunch.get_results()
print(results.to_dataframe())
```

## Architecture

```
crunchometer/
├── core/
│   ├── audio.py       # Audio loading & spectrogram (≈ audioread + spectrogram)
│   ├── detection.py   # Event detection (≈ Function_BoutgeneratorBites)
│   ├── tracker.py     # Video tracking (≈ Analyze_Interaction_Visual*)
│   ├── classifier.py  # Event classification (≈ SVM prediction)
│   ├── analyzer.py    # Main pipeline (≈ CrunchometerV2_main)
│   └── results.py     # Results & export (≈ Parameters + Matrix_Data)
├── io/
│   └── ...            # File I/O utilities
└── visualization/
    └── ...            # Plotting functions
```

## MATLAB Equivalence

| MATLAB Function | Python Equivalent |
|-----------------|-------------------|
| `audioread()` | `AudioProcessor.load_audio()` |
| `spectrogram()` | `AudioProcessor.compute_spectrogram()` |
| `Function_BoutgeneratorBites()` | `FeedingDetector.detect()` |
| `Analyze_Interaction_Visualv3_Kalman()` | `MouseTracker.track()` |
| `predict(multiSVM)` | `FeedingClassifier.classify_by_spectrogram()` |
| `ethogramPlot()` | `results.get_summary_metrics()` |
| `Matrix_Data` | `results.to_matrix()` |
| `Crunchometer_feeding_table` | `results.to_dataframe()` |

## Output Format

The `Matrix_Data` format is preserved:

| Column | Description |
|--------|-------------|
| 0 | Start time (seconds) |
| 1 | End time (seconds) |
| 2 | Duration (seconds) |
| 3 | Event count |
| 4 | Power (dB) |
| 5 | Label (0=Artifact, 1=Chow, 2=HFD, 3=Gnawing) |

## Citation

If you use this software, please cite:

> Gil-Lievana Elvi, Arroyo Benjamin, Pérez-Ortega Jesús, Lopez Axl,
> Rodriguez Blanco Luis Alfredo, Diaz Xarenny, Hernandez Gustavo, Coss Alam,
> Alway Emily, Reicher Naama, Lemus Enrique Hernández, Kaelberer Maya,
> Bohórquez Diego V, Gutierrez Ranier (2025) The Crunchometer: A Low-Cost,
> Open-Source Acoustic Analysis of Feeding Microstructure. eLife 14:RP108663
> https://doi.org/10.7554/eLife.108663.1

## License

MIT License - Laboratory Neurobiology of Appetite, CINVESTAV
