#!/bin/zsh
# Launch The Crunchometer - Double-click to run
# Works on any Mac regardless of username or folder location
#
# Requirements:
#   - conda environment named "crunchometer" with PyQt6, qtpy, and all deps
#   - OR a venv/system Python with the same packages installed
#
# If you prefer a venv instead of conda, comment out the conda lines below
# and activate your venv before running this script.

# Get the folder where this script lives
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"

# Let qtpy auto-detect the available Qt backend (PyQt5 or PyQt6).
# The build script (build_macos.sh) forces QT_API=pyqt6 for the frozen .app,
# but for development use we let qtpy pick whichever is installed.

# Try to activate conda environment
if command -v conda &> /dev/null; then
    source "$(conda info --base)/etc/profile.d/conda.sh" 2>/dev/null
    if conda activate crunchometer 2>/dev/null; then
        echo "Conda environment 'crunchometer' activated."
    else
        echo "WARNING: Conda environment 'crunchometer' not found."
        echo "Trying system Python instead..."
    fi
else
    echo "Conda not found. Using system Python."
fi

# Navigate to the app folder and launch
cd "$SCRIPT_DIR/crunchometer_python"
python crunchometer_gui_pyqt.py
