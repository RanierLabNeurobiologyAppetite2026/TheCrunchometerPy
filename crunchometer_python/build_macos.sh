#!/bin/bash
# ============================================================
# Build script for TheCrunchometer.app (macOS Apple Silicon)
#
# This script:
#   1. Checks prerequisites (Python, PyQt5)
#   2. Installs/updates PyInstaller
#   3. Downloads FFmpeg & FFprobe static ARM64 binaries
#   4. Creates macOS .icns icon from the logo PNG
#   5. Runs PyInstaller to build the .app bundle
#   6. Ad-hoc signs the .app for Apple Silicon
#   7. Creates a .dmg installer with drag-to-Applications
#
# Usage:
#   cd crunchometer_python
#   chmod +x build_macos.sh
#   ./build_macos.sh
#
# Requirements:
#   - macOS 12+ on Apple Silicon (M1/M2/M3/M4)
#   - Python 3.9+ with all dependencies from requirements.txt
#   - Internet connection (for FFmpeg download, first run only)
# ============================================================
set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"

APP_NAME="TheCrunchometer"
APP_VERSION="2.0.0"
ARCH="$(uname -m)"

echo ""
echo "============================================"
echo "  ${APP_NAME} macOS Build Script"
echo "  Version: ${APP_VERSION}"
echo "  Architecture: ${ARCH}"
echo "============================================"
echo ""

# -------------------------------------------------------
# 1. Check prerequisites
# -------------------------------------------------------
echo ">>> [1/7] Checking prerequisites..."

if ! command -v python3 &>/dev/null; then
    echo "ERROR: python3 not found. Install Python 3.9+ first."
    exit 1
fi

PYTHON_VERSION=$(python3 -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')")
echo "  Python version: ${PYTHON_VERSION}"

python3 -c "import PyQt6.QtCore" 2>/dev/null || {
    echo "ERROR: PyQt6 not installed. Run: pip install PyQt6>=6.5"
    exit 1
}
echo "  PyQt6: OK"

python3 -c "import numpy" 2>/dev/null || {
    echo "ERROR: numpy not installed. Run: pip install -r requirements.txt"
    exit 1
}
echo "  Core dependencies: OK"

# -------------------------------------------------------
# 2. Install/update PyInstaller
# -------------------------------------------------------
echo ""
echo ">>> [2/7] Installing PyInstaller..."
pip install --upgrade pyinstaller 2>&1 | tail -1

PYINSTALLER_VERSION=$(python3 -c "import PyInstaller; print(PyInstaller.__version__)")
echo "  PyInstaller version: ${PYINSTALLER_VERSION}"

# -------------------------------------------------------
# 3. Download FFmpeg static binaries (ARM64)
# -------------------------------------------------------
echo ""
echo ">>> [3/7] Checking FFmpeg binaries..."
mkdir -p bin

FFMPEG_BASE_URL="https://ffmpeg.martin-riedl.de/redirect/latest/macos/arm64/release"

if [ ! -f bin/ffmpeg ]; then
    echo "  Downloading ffmpeg for ARM64..."
    curl -L "${FFMPEG_BASE_URL}/ffmpeg.zip" -o /tmp/ffmpeg_arm64.zip
    unzip -o /tmp/ffmpeg_arm64.zip -d bin/
    chmod +x bin/ffmpeg
    # Ad-hoc sign for Apple Silicon (required for unsigned binaries)
    codesign --force -s - bin/ffmpeg
    rm -f /tmp/ffmpeg_arm64.zip
    echo "  ffmpeg downloaded and signed."
else
    echo "  ffmpeg already present in bin/"
fi

if [ ! -f bin/ffprobe ]; then
    echo "  Downloading ffprobe for ARM64..."
    curl -L "${FFMPEG_BASE_URL}/ffprobe.zip" -o /tmp/ffprobe_arm64.zip
    unzip -o /tmp/ffprobe_arm64.zip -d bin/
    chmod +x bin/ffprobe
    codesign --force -s - bin/ffprobe
    rm -f /tmp/ffprobe_arm64.zip
    echo "  ffprobe downloaded and signed."
else
    echo "  ffprobe already present in bin/"
fi

if [ ! -f bin/ffplay ]; then
    echo "  Downloading ffplay for ARM64..."
    curl -L "${FFMPEG_BASE_URL}/ffplay.zip" -o /tmp/ffplay_arm64.zip
    unzip -o /tmp/ffplay_arm64.zip -d bin/
    chmod +x bin/ffplay
    codesign --force -s - bin/ffplay
    rm -f /tmp/ffplay_arm64.zip
    echo "  ffplay downloaded and signed."
else
    echo "  ffplay already present in bin/"
fi

# Verify FFmpeg works
if bin/ffmpeg -version &>/dev/null; then
    FFMPEG_VER=$(bin/ffmpeg -version 2>&1 | head -1)
    echo "  ${FFMPEG_VER}"
else
    echo "WARNING: bin/ffmpeg cannot execute. Build may fail."
fi

# -------------------------------------------------------
# 4. Create .icns icon
# -------------------------------------------------------
echo ""
echo ">>> [4/7] Creating app icon..."

if [ ! -f "${APP_NAME}.icns" ]; then
    if [ ! -f logo_crunchometer.png ]; then
        echo "WARNING: logo_crunchometer.png not found. Skipping icon creation."
    else
        mkdir -p "${APP_NAME}.iconset"
        sips -z 1024 1024 logo_crunchometer.png --out "${APP_NAME}.iconset/icon_512x512@2x.png" >/dev/null
        sips -z 512 512   logo_crunchometer.png --out "${APP_NAME}.iconset/icon_512x512.png"    >/dev/null
        sips -z 256 256   logo_crunchometer.png --out "${APP_NAME}.iconset/icon_256x256@2x.png" >/dev/null
        sips -z 256 256   logo_crunchometer.png --out "${APP_NAME}.iconset/icon_256x256.png"    >/dev/null
        sips -z 128 128   logo_crunchometer.png --out "${APP_NAME}.iconset/icon_128x128@2x.png" >/dev/null
        sips -z 128 128   logo_crunchometer.png --out "${APP_NAME}.iconset/icon_128x128.png"    >/dev/null
        sips -z 64 64     logo_crunchometer.png --out "${APP_NAME}.iconset/icon_32x32@2x.png"   >/dev/null
        sips -z 32 32     logo_crunchometer.png --out "${APP_NAME}.iconset/icon_32x32.png"      >/dev/null
        sips -z 32 32     logo_crunchometer.png --out "${APP_NAME}.iconset/icon_16x16@2x.png"   >/dev/null
        sips -z 16 16     logo_crunchometer.png --out "${APP_NAME}.iconset/icon_16x16.png"      >/dev/null
        iconutil -c icns "${APP_NAME}.iconset" -o "${APP_NAME}.icns"
        rm -rf "${APP_NAME}.iconset"
        echo "  Icon created: ${APP_NAME}.icns"
    fi
else
    echo "  Icon already exists: ${APP_NAME}.icns"
fi

# -------------------------------------------------------
# 5. Run PyInstaller
# -------------------------------------------------------
echo ""
echo ">>> [5/7] Building .app bundle with PyInstaller..."
echo "  This may take several minutes..."
echo ""

# Force qtpy and matplotlib to use PyQt6 backend
export QT_API=pyqt6

pyinstaller --clean --noconfirm "${APP_NAME}.spec"

echo ""
echo "  Build complete."

# -------------------------------------------------------
# 6. Ad-hoc sign the .app bundle
# -------------------------------------------------------
echo ""
echo ">>> [6/7] Signing .app bundle..."
codesign --force --deep --sign - "dist/${APP_NAME}.app"
echo "  Signed with ad-hoc identity."

# -------------------------------------------------------
# 7. Create DMG
# -------------------------------------------------------
echo ""
echo ">>> [7/7] Creating DMG installer..."

DMG_NAME="${APP_NAME}-${APP_VERSION}-macOS-${ARCH}.dmg"
rm -f "dist/${DMG_NAME}"

# Create a temporary staging directory for the DMG contents
DMG_STAGING="dist/dmg_staging"
rm -rf "${DMG_STAGING}"
mkdir -p "${DMG_STAGING}"

# Copy the .app and create an Applications symlink
cp -R "dist/${APP_NAME}.app" "${DMG_STAGING}/"
ln -sf /Applications "${DMG_STAGING}/Applications"

# Create the DMG (compressed, read-only)
hdiutil create \
    -volname "${APP_NAME}" \
    -srcfolder "${DMG_STAGING}" \
    -ov \
    -format UDZO \
    "dist/${DMG_NAME}"

rm -rf "${DMG_STAGING}"

# -------------------------------------------------------
# Done
# -------------------------------------------------------
APP_SIZE=$(du -sh "dist/${APP_NAME}.app" | cut -f1)
DMG_SIZE=$(du -sh "dist/${DMG_NAME}" | cut -f1)

echo ""
echo "============================================"
echo "  BUILD SUCCESSFUL"
echo "============================================"
echo ""
echo "  .app bundle:  dist/${APP_NAME}.app  (${APP_SIZE})"
echo "  DMG installer: dist/${DMG_NAME}  (${DMG_SIZE})"
echo ""
echo "  To install:"
echo "    1. Open the .dmg file"
echo "    2. Drag ${APP_NAME}.app to Applications"
echo "    3. First launch: right-click -> Open (to bypass Gatekeeper)"
echo ""
echo "  To notarize for distribution (requires Apple Developer ID):"
echo "    xcrun notarytool submit dist/${DMG_NAME} \\"
echo "      --apple-id YOUR_APPLE_ID \\"
echo "      --password YOUR_APP_SPECIFIC_PASSWORD \\"
echo "      --team-id YOUR_TEAM_ID"
echo ""
