# Installation Guide - The Crunchometer Python

Complete installation instructions for different platforms.

## Table of Contents
- [Prerequisites](#prerequisites)
- [macOS Installation](#macos-installation)
- [Linux Installation](#linux-installation)
- [Windows Installation](#windows-installation)
- [Verification](#verification)
- [Troubleshooting](#troubleshooting)

---

## Prerequisites

### Python Version
- **Required:** Python 3.9 or higher
- **Recommended:** Python 3.10 or 3.11

Check your Python version:
```bash
python3 --version
```

### FFmpeg (Required for Video Recording)
FFmpeg is needed for:
- Recording trajectory explorer sessions with audio
- Audio extraction from MP4 video files

---

## macOS Installation

### 1. Install Homebrew (if not installed)
```bash
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
```

### 2. Install FFmpeg
```bash
brew install ffmpeg
```

### 3. Install Python Dependencies

**Option A: Using pip directly**
```bash
cd crunchometer_python
pip3 install -r requirements.txt
```

**Option B: Using virtual environment (recommended)**
```bash
cd crunchometer_python

# Create virtual environment
python3 -m venv venv

# Activate it
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

### 4. Verify Installation
```bash
python3 -c "from qtpy.QtWidgets import QApplication; print('✓ PyQt6/qtpy OK')"
python3 -c "from moviepy import VideoFileClip; print('✓ moviepy OK')"
python3 -c "import librosa; print('✓ librosa OK')"
ffmpeg -version | head -1
```

---

## Linux Installation

### Ubuntu/Debian

### 1. Install System Dependencies
```bash
sudo apt update
sudo apt install -y \
    python3-pip \
    python3-venv \
    ffmpeg \
    libportaudio2 \
    libsndfile1
```

### 2. Install Python Dependencies
```bash
cd crunchometer_python

# Create virtual environment
python3 -m venv venv

# Activate it
source venv/bin/activate

# Upgrade pip
pip install --upgrade pip

# Install dependencies
pip install -r requirements.txt
```

### Fedora/RHEL/CentOS

### 1. Install System Dependencies
```bash
sudo dnf install -y \
    python3-pip \
    ffmpeg \
    portaudio-devel \
    libsndfile-devel
```

### 2. Install Python Dependencies
```bash
cd crunchometer_python
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

---

## Windows Installation

### 1. Install Python
- Download Python 3.10+ from [python.org](https://www.python.org/downloads/)
- **Important:** Check "Add Python to PATH" during installation

### 2. Install FFmpeg

**Option A: Using Chocolatey (recommended)**
```powershell
# Install Chocolatey first (if not installed)
# See: https://chocolatey.org/install

# Install FFmpeg
choco install ffmpeg
```

**Option B: Manual Installation**
1. Download FFmpeg from [ffmpeg.org/download.html](https://ffmpeg.org/download.html)
2. Extract to `C:\ffmpeg`
3. Add `C:\ffmpeg\bin` to System PATH:
   - Open "Environment Variables" in System Properties
   - Edit "Path" variable
   - Add new entry: `C:\ffmpeg\bin`
   - Click OK and restart terminal

### 3. Install Python Dependencies

**Using Command Prompt:**
```cmd
cd crunchometer_python

:: Create virtual environment
python -m venv venv

:: Activate it
venv\Scripts\activate

:: Install dependencies
pip install -r requirements.txt
```

**Using PowerShell:**
```powershell
cd crunchometer_python

# Create virtual environment
python -m venv venv

# Activate it
.\venv\Scripts\Activate.ps1

# Install dependencies
pip install -r requirements.txt
```

---

## Verification

After installation, verify everything works:

### 1. Test Python Imports
```bash
python3 << EOF
# Test all critical imports
from qtpy.QtWidgets import QApplication
from moviepy import VideoFileClip
import librosa
import cv2
import numpy as np
import scipy
import matplotlib
print("✓ All imports successful!")
EOF
```

### 2. Test FFmpeg
```bash
ffmpeg -version
```
Should show FFmpeg version information.

### 3. Run Test Script (if available)
```bash
python3 test_crunchometer.py
```

### 4. Launch GUI
```bash
python3 crunchometer_gui_pyqt.py
```

---

## Troubleshooting

### PyQt6 / qtpy Installation Issues

**macOS:**
If you get Qt platform plugin errors:
```bash
pip uninstall PyQt6 PyQt6-Qt6 PyQt6-sip
pip install PyQt6>=6.5 qtpy>=2.0
```

**Linux:**
If PyQt6 fails to install:
```bash
# Ubuntu/Debian
sudo apt install python3-pyqt6

# Or install from pip
pip install PyQt6>=6.5 qtpy>=2.0
```

**Windows:**
- Make sure Visual C++ Redistributable is installed
- Download from: https://aka.ms/vs/17/release/vc_redist.x64.exe
- Then: `pip install PyQt6>=6.5 qtpy>=2.0`

### moviepy Installation Issues

**Error: "No module named 'moviepy.editor'"**

This is normal for moviepy 2.x. The import changed:
```python
# OLD (moviepy 1.x)
from moviepy.editor import VideoFileClip

# NEW (moviepy 2.x)
from moviepy import VideoFileClip
```

The Crunchometer code already uses the correct import.

### FFmpeg Not Found

**Error: "FFmpeg not found in system PATH"**

Verify FFmpeg is installed and in PATH:
```bash
# macOS/Linux
which ffmpeg

# Windows
where ffmpeg
```

If not found:
- **macOS:** `brew install ffmpeg`
- **Linux:** `sudo apt install ffmpeg`
- **Windows:** Add FFmpeg to PATH (see installation steps above)

### Audio Processing Issues

**Error: "soundfile failed: ..."**

Install system audio libraries:
```bash
# macOS
brew install libsndfile portaudio

# Ubuntu/Debian
sudo apt install libsndfile1 libportaudio2

# Fedora
sudo dnf install libsndfile portaudio
```

### OpenCV Video Issues

**Error: "Video codec not available"**

Try reinstalling opencv-python:
```bash
pip uninstall opencv-python opencv-python-headless
pip install opencv-python
```

### Memory Issues

If processing large videos causes memory errors:
1. Process videos in shorter segments
2. Reduce spectrogram resolution
3. Use motion energy threshold to filter events

---

## Platform-Specific Notes

### macOS Apple Silicon (M1/M2/M3)

Some packages may require Rosetta:
```bash
# If you get "no module named numpy" or similar
arch -x86_64 pip install -r requirements.txt
```

Or use native ARM builds:
```bash
# Recommended: Use native ARM Python
brew install python@3.10
/opt/homebrew/bin/python3.10 -m pip install -r requirements.txt
```

### Linux ARM (Raspberry Pi, etc.)

Some packages may take longer to install (built from source):
```bash
# Increase pip timeout
pip install -r requirements.txt --timeout=300

# Or install system packages when available
sudo apt install python3-numpy python3-scipy python3-matplotlib
pip install -r requirements.txt
```

### Windows Subsystem for Linux (WSL)

GUI requires X server:
1. Install VcXsrv or X410
2. Set DISPLAY variable:
```bash
export DISPLAY=:0
```

Or use Windows native Python (recommended for GUI).

---

## macOS Standalone App (No Python Required)

For Apple Silicon Macs (M1/M2/M3/M4), a pre-built `.app` bundle is available that includes everything — Python, all packages, and FFmpeg/FFprobe/FFplay.

### Using the DMG

1. Download from the [Releases page](https://github.com/RanierLabNeurobiologyAppetite2026/TheCrunchometerPy/releases).
2. Open the `.dmg` file.
3. Drag **The Crunchometer** to your Applications folder.
4. Double-click to launch. If macOS Gatekeeper blocks it, right-click → **Open** → **Open**.

### Building from Source

```bash
cd crunchometer_python
./build_macos.sh
```

This script downloads ARM64 FFmpeg binaries, builds the `.app` via PyInstaller, signs it with ad-hoc codesign, and creates `dist/TheCrunchometer.dmg`.

---

## Windows Standalone EXE (No Python Required)

A pre-built Windows executable is available that includes everything — Python, all packages, and FFmpeg binaries.

### Option A: Setup Installer (recommended)

1. Download `Setup_TheCrunchometer-*-Windows-x64.exe` from the [Releases page](https://github.com/RanierLabNeurobiologyAppetite2026/TheCrunchometerPy/releases).
2. Run the installer — it will guide you through a setup wizard.
3. Choose an install location (default: `C:\Program Files\TheCrunchometer`).
4. The installer creates a Start Menu shortcut and an optional Desktop icon.
5. If Windows SmartScreen shows a warning, click **"More info"** → **"Run anyway"**.
6. To uninstall, use **"Add/Remove Programs"** in Windows Settings.

### Option B: Portable ZIP (no install)

1. Download `TheCrunchometer-*-Windows-x64.zip` from the [Releases page](https://github.com/RanierLabNeurobiologyAppetite2026/TheCrunchometerPy/releases).
2. Extract the ZIP file to any location (e.g., `C:\TheCrunchometer`).
3. Run `TheCrunchometer.exe`.
4. If Windows SmartScreen shows a warning, click **"More info"** → **"Run anyway"**.

### Building from Source (via GitHub Actions)

The Windows build is produced automatically by GitHub Actions when a Release is published. To trigger a manual build, go to the **Actions** tab in the repository, select **"Build Windows EXE"**, and click **"Run workflow"**.

---

## Getting Help

If you encounter issues not covered here:

1. **Check existing issues:** [GitHub Issues](https://github.com/LabNeurobiologyAppetite/crunchometer/issues)
2. **Create new issue:** Provide:
   - Operating system and version
   - Python version (`python --version`)
   - Complete error message
   - Installation method used
3. **Contact:** ranier@cinvestav.mx

---

## Next Steps

After successful installation:
1. Read [README.md](README.md) for usage examples
2. Test with sample data
3. Review the GUI documentation
4. Try the trajectory explorer with your own videos

Enjoy using The Crunchometer! 🐭
