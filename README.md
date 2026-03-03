# The Crunchometer

**Open-source acoustic analysis of feeding microstructure in rodents**

[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](https://opensource.org/licenses/MIT)
[![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-green.svg)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/Platform-macOS%20%7C%20Linux%20%7C%20Windows-lightgrey.svg)]()
[![eLife](https://img.shields.io/badge/eLife-10.7554%2FeLife.108663.1-blue.svg)](https://doi.org/10.7554/eLife.108663.1)

The Crunchometer is a low-cost, open-source system for detecting, classifying, and analyzing feeding behavior in rodents from audio and video recordings. It provides a complete pipeline — from raw recordings to publication-ready ethograms, trajectory analyses, and group statistics.

> **Python port** of the original MATLAB application, built with PyQt6 (via the qtpy compatibility layer).

---

## Features

- **Acoustic event detection** in the 500–950 Hz feeding band using three methods: threshold (fixed/dynamic), SVM (ECOC multiclass), and ResNet (deep learning via ONNX)
- **Automated classification** of feeding events into Chow, High-Fat Diet (HFD), Gnawing, and Artifact categories via ROI-based spatial analysis
- **Video snippet extraction** with grid-based visual validation for human-in-the-loop quality control
- **Mouse trajectory tracking** using Kalman-filtered background subtraction with synchronized multi-panel visualization
- **Group-level statistical analysis** with automatic figure generation, outlier detection, and Excel export
- **Preprocessing toolkit**: batch audio extraction, video clipping, and format conversion powered by FFmpeg
- **Publication-quality output**: ethograms, interaction plots, and trajectory recordings — all export-ready at 300 DPI
- **Native MKV support**: unlike the MATLAB version, the Python port reads `.mkv` files directly via OpenCV + FFmpeg — no conversion needed
- **Large file handling**: files over 1 hour load in seconds using FFmpeg-piped float32 decoding with automatic 1-second window switching

---

## Quick Start

### Prerequisites

- Python 3.9 or later
- FFmpeg (for audio/video processing)

### Installation

```bash
# Clone the repository
git clone https://github.com/RanierLabNeurobiologyAppetite2026/TheCrunchometerPy.git
cd TheCrunchometerPy

# Create and activate a virtual environment (recommended)
python3 -m venv venv
source venv/bin/activate   # macOS / Linux
# venv\Scripts\activate    # Windows

# Install dependencies
pip install -r crunchometer_python/requirements.txt
```

**Install FFmpeg:**

```bash
# macOS
brew install ffmpeg

# Ubuntu / Debian
sudo apt install ffmpeg

# Windows — download from https://ffmpeg.org/download.html
```

### Launch

```bash
python crunchometer_python/crunchometer_gui_pyqt.py
```

---

## Application Tabs

The Crunchometer GUI is organized into seven tabs that follow a sequential analysis workflow:

### 1. Preprocessing Tools

Extract audio from video files, clip video segments, and convert between formats. Supports batch operations with parallel processing. Input: any FFmpeg-supported video format. Output: OGG (recommended), WAV, MP3, or FLAC audio; MP4 video.

### 2. Audio Detection

Load an audio file, configure detection parameters, and run acoustic event detection. Three detection methods are available:

| Method | Description | Best for |
|--------|-------------|----------|
| **Threshold** | Power-based detection with fixed dB or dynamic (mean + k×σ) threshold | Fast screening, standard setups |
| **SVM** | ECOC multiclass classifier with 3 binary linear SVMs | Distinguishing feeding from artifacts |
| **ResNet** | Convolutional neural network on Bark spectrograms (ONNX) | Highest accuracy, bite vs. gnaw separation |

The threshold line is draggable — click and drag the red dashed line to adjust in real time.

### 3. Snippets & ROIs

Draw rectangular regions of interest (Chow zone, HFD zone) on a video frame, then classify detected events by spatial location. Generate short video snippets for each event, organized into folders by category. Open the Visual Validator to review and reclassify snippets in a thumbnail grid with double-click playback.

### 4. Results

View summary metrics (event count, total duration, mean bout length, inter-event intervals, latency), plot publication-quality ethograms, and export data to Excel in Matrix_Data format compatible with the MATLAB version.

### 5. Trajectory Analysis

Run Kalman-filtered mouse tracking on video, then explore results in an interactive viewer with synchronized plots (velocity, body angle, eccentricity, ROI occupancy) and video playback with trajectory overlay. Record annotated videos with audio.

### 6. Group Analysis

Batch-analyze multiple subjects across treatment groups. Loads Matrix_Data files and intake records, computes 12 metrics per subject, runs statistical tests (t-test / Mann-Whitney), detects outliers, and generates five publication-ready figures including cumulative intake curves, microstructure boxplots, and activity heatmaps.

### 7. License & Citation

Displays citation information, license terms, and author credits.

---

## Typical Workflow

```
1. Preprocessing     →  Extract audio from video (.mkv/.mp4 → .ogg)
2. Audio Detection   →  Run threshold / SVM / ResNet detection
3. Snippets & ROIs   →  Draw food zones, classify events, create snippets
   └─ Visual Validator  →  Review and reclassify in thumbnail grid
4. Results           →  Export ethogram + Excel (Matrix_Data)
5. Trajectory        →  Track mouse, analyze interaction with food zones
6. Group Analysis    →  Compare treatment groups, generate figures
```

---

## Supported Formats

| Type | Formats | Notes |
|------|---------|-------|
| **Video input** | MP4, MKV, AVI, MOV, M4V | Primary formats; WMV, FLV, WEBM, MTS may also work via FFmpeg |
| **Audio input** | OGG, WAV, MP3, FLAC, M4A, AAC | OGG Vorbis recommended |
| **Audio output** | OGG, WAV, MP3, FLAC | Configurable quality |
| **Video output** | MP4 (H.264 + AAC) | CRF 17, visually lossless |
| **Data export** | XLSX, MAT, PNG, JSON | Matrix_Data format for MATLAB compatibility |

---

## Detection Parameters

| Parameter | Default | Range | Description |
|-----------|---------|-------|-------------|
| Threshold (fixed) | −86 dB | −100 to −50 | Power threshold in the 500–950 Hz band |
| Threshold (dynamic) | 1.5 σ | 0.5 – 3.0 | Standard deviations above mean power |
| Min Pause | 5.0 s | 0.1 – 30.0 | Minimum silence gap to separate bouts |
| Frequency Band | 500–950 Hz | Configurable | Optimized for rodent feeding sounds |
| Window Size | 0.1 s | Auto | Switches to 1.0 s for files > 1 hour |
| NFFT | 8192 | Auto | Adjusted to ≥ nperseg when needed |

---

## Project Structure

```
TheCrunchometerPy/
├── .github/
│   └── workflows/
│       └── build-windows.yml              # GitHub Actions: Windows .exe build
├── README.md                              # This file
├── USAGE_GUIDE.md                         # Detailed usage guide
├── crunchometer_python/
│   ├── crunchometer_gui_pyqt.py           # Main GUI application
│   ├── requirements.txt                   # Python dependencies
│   ├── crunchometer/                      # Core processing package
│   │   └── core/
│   │       ├── audio.py                   # Audio loading & spectrogram
│   │       ├── detection.py               # Threshold-based detection
│   │       ├── svm_detector.py            # ECOC SVM classifier
│   │       ├── resnet_detector.py         # ResNet ONNX detector
│   │       ├── classifier.py              # Event classification
│   │       ├── tracker.py                 # Kalman mouse tracking
│   │       ├── results.py                 # Results container & export
│   │       ├── analyzer.py                # Pipeline orchestrator
│   │       ├── colors.py                  # Unified color scheme
│   │       └── threshold_optimizer.py     # Threshold calibration
│   ├── audio_extractor_dialog.py          # Batch audio extraction
│   ├── video_clipper_app.py               # Interactive video clipper
│   ├── converter_dialog.py                # Format converter
│   ├── snippet_maker.py                   # Video snippet extraction
│   ├── visual_validator_optimized.py      # Thumbnail validation grid
│   ├── ethogram_plot.py                   # Publication ethograms
│   ├── explore_trajectory.py              # Interactive trajectory explorer
│   ├── plot_interaction_results.py        # ROI interaction plots
│   ├── group_analysis.py                  # Group statistical analysis
│   ├── audio_player.py                    # Audio playback (afplay/ffplay)
│   ├── app_paths.py                       # Resource & binary path resolution
│   ├── build_macos.sh                     # macOS .app + DMG build script
│   ├── TheCrunchometer.spec               # PyInstaller spec file (macOS)
│   ├── TheCrunchometer_windows.spec       # PyInstaller spec file (Windows)
│   └── models/                            # Pre-trained models
│       ├── svm_model_data.json            # ECOC SVM weights
│       └── resnet_metadata.json           # ResNet parameters
└── export_svm_params.m                    # MATLAB model export script
```

---

## MATLAB Equivalence

| MATLAB Function | Python Equivalent |
|----------------|-------------------|
| `audioread()` | `AudioProcessor.load_audio()` |
| `spectrogram()` | `AudioProcessor.compute_spectrogram()` |
| `Function_BoutgeneratorBites()` | `FeedingDetector.detect()` |
| `predict(multiSVM)` | `SVMDetector.predict()` |
| `Analyze_Interaction_Visualv3_Kalman()` | `MouseTracker.track()` |
| `ethogramPlot()` | `plot_ethogram()` |
| `Matrix_Data` | `CrunchometerResults.to_matrix()` |

The Matrix_Data format is fully compatible between MATLAB and Python:

| Column | Field | Units |
|--------|-------|-------|
| 0 | Start time | seconds |
| 1 | End time | seconds |
| 2 | Duration | seconds |
| 3 | Event count | bins above threshold |
| 4 | Power | dB |
| 5 | Classification | 0=Artifact, 1=Chow, 2=HFD, 3=Gnawing |

---

## Color Scheme

The application uses a consistent color scheme across all visualizations:

| Category | Color | Hex |
|----------|-------|-----|
| Chow | Mustard gold | `#EDAF21` |
| HFD | Dark red | `#B23333` |
| Gnawing | Dark gray | `#333333` |
| Artifact | Medium gray | `#7F7F7F` |

---

## Dependencies

### Python Packages

```
numpy>=1.21        scipy>=1.7         pandas>=1.3
librosa>=0.9       soundfile>=0.10    moviepy>=2.0
opencv-python>=4.5 pillow>=9.0        PyQt6>=6.5
qtpy>=2.0          scikit-learn>=1.0  filterpy>=1.4
onnxruntime>=1.14  matplotlib>=3.4    openpyxl>=3.0
tqdm>=4.62
```

### External Tools

- **FFmpeg** — required for audio extraction, video clipping, format conversion, and large OGG file decoding
- **FFprobe** — included with FFmpeg; used for file metadata queries
- **FFplay** — used for synchronized audio playback in the Trajectory Explorer and Video Clipper

All three binaries are bundled automatically inside the macOS `.app` and Windows `.exe` by their respective build scripts.

---

## Pre-built Downloads

Standalone executables are available on the [Releases page](https://github.com/RanierLabNeurobiologyAppetite2026/TheCrunchometerPy/releases) — no Python installation required.

| Platform | File | Notes |
|----------|------|-------|
| **macOS** (Apple Silicon) | `TheCrunchometer-2.0.0-macOS-arm64.dmg` | Drag to Applications. First launch: right-click → Open (Gatekeeper) |
| **Windows** (x64) Installer | `Setup_TheCrunchometer-2.0.0-Windows-x64.exe` | Setup wizard with Start Menu shortcut, Desktop icon, and uninstaller |
| **Windows** (x64) Portable | `TheCrunchometer-2.0.0-Windows-x64.zip` | Extract anywhere and run — no installation needed |

---

## macOS App Distribution

A standalone `.app` bundle (with DMG installer) is available for Apple Silicon Macs (M1/M2/M3/M4). It bundles Python, all dependencies, and FFmpeg binaries — no installation needed.

### Building from source

```bash
cd crunchometer_python
./build_macos.sh
```

The script downloads ARM64 FFmpeg/FFprobe/FFplay, builds the `.app` via PyInstaller, signs it with ad-hoc codesign, and creates `dist/TheCrunchometer.dmg`.

### Running the .app

Open the DMG, drag **The Crunchometer** to Applications, and double-click. On first launch macOS Gatekeeper may block it because the app is not notarized. To open it: right-click the app, select **Open**, then click **Open** in the dialog. Alternatively, go to **System Settings → Privacy & Security** and click **Open Anyway**.

---

## Windows EXE Distribution

A standalone Windows executable is built automatically via GitHub Actions whenever a new Release is published. It bundles Python, all dependencies, and FFmpeg binaries — no Python installation needed.

### Option A: Setup Installer (recommended)

Download `Setup_TheCrunchometer-*-Windows-x64.exe` from the [Releases page](https://github.com/RanierLabNeurobiologyAppetite2026/TheCrunchometerPy/releases) and run it. The setup wizard will install The Crunchometer with a Start Menu shortcut, optional Desktop icon, and an uninstaller in "Add/Remove Programs".

### Option B: Portable ZIP

Download `TheCrunchometer-*-Windows-x64.zip`, extract it anywhere, and run `TheCrunchometer.exe`. No installation required.

### Windows SmartScreen warning

Since the executable is not code-signed, Windows SmartScreen may show a warning on first launch. Click **"More info"** and then **"Run anyway"** to proceed.

### Building manually (GitHub Actions)

The Windows build is produced by a GitHub Actions workflow (`.github/workflows/build-windows.yml`). To trigger a build manually, go to the **Actions** tab in the repository, select **"Build Windows EXE"**, and click **"Run workflow"**. The build takes approximately 10–15 minutes.

---

## Troubleshooting

| Problem | Solution |
|---------|----------|
| `ModuleNotFoundError: PyQt6` | `pip install PyQt6>=6.5 qtpy>=2.0` |
| FFmpeg not found | Install FFmpeg and ensure it is in your PATH |
| Black text on dark dialogs (macOS light mode) | Fixed in v2.0 — update to latest |
| Large OGG files crash or hang | Fixed in v2.0 — FFmpeg-piped loading + auto 1s windows |
| Spectrogram error `nfft < nperseg` | Fixed in v2.0 — nfft auto-adjusts to ≥ nperseg |
| Dynamic threshold drag resets to 0.10 | Fixed in v2.0 — formula corrected |
| Windows SmartScreen blocks the app | Click "More info" → "Run anyway" |

---

## Citation

If you use this software in your research, please cite:

> Gil-Lievana E, Arroyo B, Pérez-Ortega J, Lopez A, Rodriguez Blanco LA, Diaz X, Hernandez G, Coss A, Alway E, Reicher N, Lemus EH, Kaelberer M, Bohórquez DV, Gutierrez R (2025). **The Crunchometer: A Low-Cost, Open-Source Acoustic Analysis of Feeding Microstructure.** *eLife* 14:RP108663. [https://doi.org/10.7554/eLife.108663.1](https://doi.org/10.7554/eLife.108663.1)

---

## License

This project is licensed under the MIT License.

Copyright © 2025 Laboratory Neurobiology of Appetite, CINVESTAV, Mexico City.

---

## Authors

- **Benjamin Arroyo** — Developer
- **Axl Lopez** — Developer
- **Jesús Pérez-Ortega** — Developer
- **Ranier Gutierrez** — Developer / ranier@cinvestav.mx Principal Investigator, Python port optimization

Laboratory Neurobiology of Appetite
Department of Pharmacology, CINVESTAV
CIE Cinvestav sede sur
Mexico City, Mexico

