# The Crunchometer — Usage Guide

This guide walks through every tab of The Crunchometer application, explains each parameter, and describes the recommended workflow from raw recordings to publication-ready results.

---

## Table of Contents

1. [Installation](#installation)
2. [Launching the Application](#launching-the-application)
3. [Tab 1: Preprocessing Tools](#tab-1-preprocessing-tools)
4. [Tab 2: Audio Detection](#tab-2-audio-detection)
5. [Tab 3: Snippets & ROIs](#tab-3-snippets--rois)
6. [Tab 4: Results](#tab-4-results)
7. [Tab 5: Trajectory Analysis](#tab-5-trajectory-analysis)
8. [Tab 6: Group Analysis](#tab-6-group-analysis)
9. [Tab 7: License & Citation](#tab-7-license--citation)
10. [Recommended Workflows](#recommended-workflows)
11. [Parameter Reference](#parameter-reference)
12. [File Formats](#file-formats)
13. [Frequently Asked Questions](#frequently-asked-questions)

---

## Installation

### System Requirements

- Python 3.9 or later (3.10+ recommended)
- FFmpeg (command-line tool, installed separately)
- 4 GB RAM minimum (8 GB recommended for files longer than 1 hour)
- macOS, Linux, or Windows

### Step-by-Step Setup

```bash
# 1. Clone or download the repository
git clone https://github.com/your-org/TheCrunchometerPy.git
cd TheCrunchometerPy

# 2. Create a virtual environment
python3 -m venv venv
source venv/bin/activate        # macOS / Linux
# venv\Scripts\activate         # Windows

# 3. Install Python dependencies
pip install -r crunchometer_python/requirements.txt

# 4. Install FFmpeg
# macOS:
brew install ffmpeg
# Ubuntu/Debian:
sudo apt install ffmpeg
# Windows: download from https://ffmpeg.org/download.html and add to PATH

# 5. Verify installation
python -c "import qtpy; import cv2; import librosa; print('All dependencies OK')"
```

---

## Launching the Application

```bash
python crunchometer_python/crunchometer_gui_pyqt.py
```

The application opens with the dark-themed GUI showing seven tabs across the top. Work through them left to right for the standard analysis pipeline.

---

## Tab 1: Preprocessing Tools

**Purpose:** Prepare raw recordings before analysis.

This tab provides three standalone tools:

### Audio Extractor

Extracts audio tracks from video files. Use this when your recording system saves audio embedded in a video container (e.g., MKV, MP4).

- Click **Extract Audio from Video** to open the extraction dialog.
- Select one or more video files.
- Choose the output format (OGG Vorbis is recommended for best quality-to-size ratio).
- Set the sample rate (44100 Hz is standard) and channels (Mono for single-microphone setups).
- Choose a quality level: Maximum (10), High (8), Medium (5), or Low (3).
- Click **Extract** to begin. Progress is shown per file. Multiple files are processed in parallel.

**Output:** One audio file per video, saved in the same directory as the source video.

### Video Clipper

Trim video segments interactively. Useful for isolating specific time windows or removing dead time before/after the experiment.

- Click **Clip Video** to open the clipper.
- Load a video file. A preview frame is shown with a timeline bar.
- Set start and end times (in seconds or MM:SS format).
- Add multiple segments if needed.
- Click **Export** to generate the clipped video(s). Output uses H.264 (CRF 17) for visually lossless quality.

### Format Converter

Convert between audio or video formats.

- Click **Format Converter** to open the converter dialog.
- Select input file(s). Supported formats: MKV, AVI, MOV, MP4, WMV, FLV, WEBM, M4V, MTS.
- Choose output format and quality mode (High Quality re-encodes with libx264; Fast Copy remuxes without re-encoding).
- Click **Convert**.

---

## Tab 2: Audio Detection

**Purpose:** Load audio, run feeding event detection, and visualize results.

### Step 1: Load Files

- Click **Load Audio** and select an audio file (.ogg, .wav, .mp3, .flac, .m4a, .aac).
- Optionally click **Load Video** to load the corresponding video for synchronized playback in later tabs.

**Large file handling:** For files longer than approximately 1 hour, the application automatically switches to FFmpeg-based float32 loading and 1-second spectrogram windows to keep memory use manageable. A message in the status area confirms the loading strategy.

### Step 2: Configure Detection

**Method selection:** Choose from the dropdown:

- **Threshold Method** — fastest, configurable via dB or standard deviations. Best for quick screening and standard setups.
- **SVM Method** — ECOC multiclass classifier trained on labeled feeding data. Better at separating true feeding events from artifacts.
- **ResNet Method** — deep learning model (ONNX) that classifies events into Bite, Gnaw, Artifact, and Background. Highest accuracy.

**Threshold parameters** (Threshold Method only):

- **Dynamic checkbox:** When checked, the threshold is computed as mean + (k × σ) of the power signal. When unchecked, a fixed dB value is used.
- **Std Dev (Dynamic):** Number of standard deviations above the mean. Higher values detect fewer, louder events. Typical range: 1.0–3.0. Default: 1.5.
- **Threshold (Fixed dB):** Absolute power threshold. Events above this level are detected. Default: −86 dB.
- **Min Pause:** Minimum silence gap (in seconds) required to separate two consecutive bouts. Shorter gaps merge events into a single bout. Default: 5.0 s.

### Step 3: Run Detection

Click **RUN DETECTION**. The application computes the spectrogram, extracts power in the 500–950 Hz band, and identifies feeding bouts.

### Step 4: Visualization

Two plots appear:

1. **Bite Frequency Band Power (500–950 Hz):** Shows the power signal over time with a red dashed threshold line. The line is draggable — click and drag it vertically to adjust the threshold in real time. The detection reruns automatically when you release the mouse.
2. **Detected Events:** A binary timeline showing when feeding bouts were detected.

**Duration** is displayed on the right side of the Detection Settings section, showing the total length of the loaded audio in seconds.

---

## Tab 3: Snippets & ROIs

**Purpose:** Define food zones, classify events by location, create video snippets for validation.

### Drawing ROIs

After loading a video in Tab 2, the first frame is displayed.

- Click **Draw CHOW Zone** and draw a rectangle around the chow food area.
- Click **Draw HFD Zone** and draw a rectangle around the high-fat diet food area.
- ROI coordinates are saved automatically to `roi_coordinates.json` in the video directory and reload on subsequent sessions.

### Running Classification

Click **Run Complete Analysis** to classify each detected event based on the mouse's position relative to the defined ROIs during each bout.

### Creating Snippets

Click **Create Snippets** to extract short video clips (with 0.5 s padding before and after) for each detected event. Snippets are organized into category folders: `Chow/`, `HFD/`, `Gnawing/`, and `Artifact/`.

### Visual Validator

Click **Visual Validator** to open a grid-based interface for reviewing snippets:

- Thumbnails are displayed in a scrollable grid.
- Double-click any thumbnail to play the video snippet.
- Select one or more snippets using checkboxes.
- Use the reclassification buttons to move selected snippets to a different category.
- Filter by category using the dropdown at the top.
- Changes are saved automatically.

---

## Tab 4: Results

**Purpose:** View summary statistics, plot ethograms, and export data.

### Metrics Table

After running detection and classification, click **Show Metrics Table** to see a summary including event count, total duration, mean bout duration, inter-event intervals, and latency to first event, broken down by category (Chow, HFD, Gnawing, Artifact).

### Ethogram

Click **Plot Ethogram** to generate a publication-quality behavior timeline. Each event is displayed as a colored bar on a horizontal timeline:

- Yellow (mustard gold): Chow
- Dark red: HFD
- Dark gray: Gnawing
- Medium gray: Artifact

### Exporting Data

- **Export Excel:** Saves the full data matrix (Matrix_Data format) to `.xlsx`. Columns: Start time, End time, Duration, Event count, Power (dB), Classification code.
- **Export PNG:** Saves the current figure at 300 DPI.

---

## Tab 5: Trajectory Analysis

**Purpose:** Track mouse movement and analyze interaction with food zones.

### Running Tracking

Click **Run Trajectory Analysis** to process the loaded video with Kalman-filtered background subtraction. The tracker identifies the mouse centroid, body angle, eccentricity, and velocity for each frame.

### Interaction Results

Click **Plot Interaction Results** to generate a seven-panel synchronized visualization:

1. General Interaction — ethogram showing which ROI the mouse is nearest to
2. Intensity — dominant ROI only, filtered for stable interaction
3. Velocity — mouse speed in pixels/frame
4. Body Angle — orientation relative to dominant ROI
5. Eccentricity — body shape elongation (raw, no filters)
6. Algorithm Feeding — combined stable + dominant classification
7. Ground Truth — comparison with manually labeled data (if available)

### Interactive Explorer

Click **Explore Mouse Trajectory** to open a full interactive viewer:

- Video player with trajectory overlay (red trail = full history, cyan = last 10 s, yellow dot = current position, green ellipse = body shape).
- Synchronized plots (crunch detection, feeding events, angles, eccentricity, velocity) with a vertical time cursor that tracks across all panels.
- Playback controls: Play/Pause, step forward/backward, fast forward/backward, timeline slider.
- Recording: capture an annotated video with audio sync for presentations.

---

## Tab 6: Group Analysis

**Purpose:** Compare multiple subjects across treatment groups with statistical testing.

### Input Setup

1. **Select Experiment Folder:** Choose the root directory containing subdirectories for each subject. Each subject folder should contain a `.mat` file with Matrix_Data.
2. **Select Intake File:** Choose an Excel file with intake data organized by subject and treatment group.

### Configuration Parameters

| Parameter | Default | Description |
|-----------|---------|-------------|
| Bin Size (s) | 300 | Time bin width for cumulative intake curves |
| IBI Window (s) | 120 | Window for inter-bout interval time course |
| Exp Duration (s) | 7200 | Total experiment length. Events starting after this time are excluded. |
| Meal Gap (s) | 300 | Minimum inter-bout interval to separate meals |
| Alpha Level | 0.05 | Significance threshold for statistical tests |

### Running Analysis

Click **RUN GROUP ANALYSIS**. The pipeline:

1. Scans the experiment folder for subjects and treatment groups.
2. Loads and validates each subject's Matrix_Data (removes invalid rows, clips events to experiment duration).
3. Computes 12 metrics per subject: total events, total duration, mean bout duration, total intake, feeding rate, latency, mean IBI, bout rate, number of meals, mean meal duration, mean bouts per meal, and mean meal intake.
4. Runs statistical comparisons between groups (t-test or Mann-Whitney U depending on normality).
5. Detects outliers using the IQR method.
6. Generates five figures: cumulative intake, feeding rate time course, IBI time course, microstructure boxplots (bout duration distribution, IBI distribution, meal metrics), and activity heatmap.
7. Exports two Excel files: `Results_Summary.xlsx` (statistics) and `DeepAnalysis_Data.xlsx` (raw event data and time courses).

### Output Figures

- **Figure 1:** Cumulative intake over time (mean ± SEM per group)
- **Figure 2:** Feeding rate time course
- **Figure 3:** Inter-bout interval time course
- **Figure 4:** Microstructure analysis — bout duration boxplots, IBI boxplots, meal metrics bar charts, activity heatmap
- **Figure 5:** Summary bar charts for all 12 metrics with statistical significance markers

---

## Tab 7: License & Citation

Displays the full citation, MIT license text, and author credits. If you use The Crunchometer in your research, please cite:

> Gil-Lievana E, Arroyo B, Pérez-Ortega J, Lopez A, Rodriguez Blanco LA, Diaz X, Hernandez G, Coss A, Alway E, Reicher N, Lemus EH, Kaelberer M, Bohórquez DV, Gutierrez R (2025). **The Crunchometer: A Low-Cost, Open-Source Acoustic Analysis of Feeding Microstructure.** *eLife* 14:RP108663. https://doi.org/10.7554/eLife.108663.1

---

## Recommended Workflows

### Basic Workflow (Single Subject)

```
Tab 1 → Extract audio from video (.mkv → .ogg)
Tab 2 → Load audio → Run Threshold detection → Adjust threshold by dragging the red line
Tab 4 → Export ethogram and Excel (Matrix_Data)
```

### Full Workflow with Classification

```
Tab 1 → Extract audio
Tab 2 → Load audio + video → Run detection
Tab 3 → Draw ROIs → Run classification → Create snippets → Visual Validator
Tab 4 → Export validated ethogram and Excel
Tab 5 → Run trajectory analysis → Explore interaction results
```

### Batch Group Comparison

```
1. Process each subject individually through Tabs 1–4, exporting Matrix_Data .mat files
2. Organize folders: one subdirectory per subject, each containing its .mat file
3. Prepare an intake Excel file with treatment group assignments
4. Tab 6 → Select folder → Select intake file → Configure parameters → Run Group Analysis
5. Review generated figures and exported Excel files
```

---

## Parameter Reference

### Audio Loading

| Parameter | Value | Notes |
|-----------|-------|-------|
| Sample rate | Native (auto-detected) | Typically 44100 Hz |
| Bit depth | float32 | Converted from source format |
| Channels | Mono | Stereo is downmixed automatically |
| Loading strategy | Auto | librosa for small files, FFmpeg pipe for large files |
| Window auto-switch | 1.0 s | Triggered when spectrogram at 0.1 s would exceed 1 GB |

### Spectrogram

| Parameter | Value | Notes |
|-----------|-------|-------|
| Window function | Hamming | — |
| NFFT | 8192 | Auto-increased to ≥ nperseg for large windows |
| Overlap | 0 | Compatible with MATLAB parameters |
| Scaling | Power (dB) | — |
| Frequency band | 500–950 Hz | Optimized for rodent feeding |

### ROI Defaults

| Zone | x | y | width | height |
|------|---|---|-------|--------|
| Chow | 383 | 523 | 87 | 100 |
| HFD | 658 | 523 | 87 | 100 |

These default coordinates match the original MATLAB setup and can be adjusted by drawing new ROIs in Tab 3.

### SVM Model

| Property | Value |
|----------|-------|
| Type | ECOC (Error-Correcting Output Codes) |
| Learners | 3 binary linear SVMs |
| Features | 4097-dimensional power spectrum |
| Classes | 0 (non-feeding), 1 (feeding), 2 (non-feeding) |
| Decision rule | Only class 1 counts as a feeding event |

### ResNet Model

| Property | Value |
|----------|-------|
| Architecture | Convolutional neural network |
| Input | Bark spectrogram (64 bands) |
| Classes | Artifact, Background, Bites, Gnawing |
| Format | ONNX |
| Bite confidence threshold | 0.95 |

---

## File Formats

### Supported Input

| Type | Formats |
|------|---------|
| Video | MP4, MKV, AVI, MOV, M4V (others may work via FFmpeg) |
| Audio | OGG (recommended), WAV, MP3, FLAC, M4A, AAC |
| Data | .mat (MATLAB Matrix_Data), .xlsx (intake tables) |

### Output Files

| File | Format | Description |
|------|--------|-------------|
| Matrix_Data | .xlsx / .mat | Event table with start, end, duration, power, classification |
| Ethogram | .png | Publication-quality behavior timeline (300 DPI) |
| ROI coordinates | .json | Saved ROI positions for reuse |
| Snippets | .mp4 | Short video clips per event, organized by category |
| Snippet metadata | .json | Event timing and classification for each snippet |
| Group results | .xlsx | Two files: summary statistics + deep analysis |
| Group figures | .png | Five publication-ready figures |
| Trajectory recording | .mp4 | Annotated video with trajectory overlay and audio |

---

## Frequently Asked Questions

**Q: Why does the application switch to 1-second windows for large files?**
A: With the default 0.1 s window, a 2-hour recording generates a spectrogram of over 2 GB. Switching to 1.0 s windows reduces this to roughly 200 MB while remaining compatible with the SVM training parameters from the MATLAB version.

**Q: Can I use MKV files directly?**
A: Yes. The Python version uses OpenCV with FFmpeg as its backend, which supports MKV natively. No conversion to MP4 is needed (unlike the MATLAB version, which requires MP4 due to VideoReader limitations).

**Q: What does the Dynamic threshold checkbox do?**
A: When enabled, the threshold is calculated as mean + (k × σ) of the power signal, where k is the Std Dev value you set. This adapts to the noise floor of each recording. When disabled, a fixed dB value is used.

**Q: How do I drag the threshold line?**
A: In the power plot on Tab 2, click and hold the red dashed line, then drag it up or down. When you release, the threshold updates and detection reruns automatically.

**Q: What classification codes does Matrix_Data use?**
A: 0 = Artifact, 1 = Chow, 2 = HFD, 3 = Gnawing. These match the MATLAB version.

**Q: How should I organize folders for Group Analysis?**
A: Create one root folder. Inside it, create one subdirectory per subject (e.g., `Subject01/`, `Subject02/`). Each subdirectory should contain the subject's Matrix_Data `.mat` file. The intake Excel file maps subjects to treatment groups.

**Q: Can I run the pipeline from the command line without the GUI?**
A: Yes. Use `full_pipeline.py` for a scriptable command-line interface to the core processing modules.

**Q: What if FFmpeg is not found?**
A: The application searches standard installation paths (`/opt/homebrew/bin/ffmpeg` on macOS, `/usr/bin/ffmpeg` on Linux, `C:\ffmpeg\bin\ffmpeg.exe` on Windows). If FFmpeg is installed elsewhere, ensure it is in your system PATH.

---

## macOS Standalone App

A pre-built `.app` bundle is available for Apple Silicon Macs (M1/M2/M3/M4). It includes Python, all dependencies, and FFmpeg/FFprobe/FFplay — no installation required.

To use it, open the `.dmg` file, drag the app to your Applications folder, and double-click. On first launch, macOS Gatekeeper may block the app because it is not notarized. Right-click the app and select **Open**, then click **Open** in the confirmation dialog. You only need to do this once.

Audio playback in the Trajectory Explorer and Video Clipper uses a bundled `ffplay` binary for frame-accurate synchronization. The Visual Validator hover preview uses the native macOS `afplay` command.

To rebuild the `.app` from source, run `./build_macos.sh` inside the `crunchometer_python/` directory.

---

*The Crunchometer — Laboratory Neurobiology of Appetite, CINVESTAV*
