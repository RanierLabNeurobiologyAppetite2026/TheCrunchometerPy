#!/usr/bin/env python3
"""
Helper script to install The Crunchometer logo.

Usage:
    python install_logo.py /path/to/your/logo.png

This will copy the logo to the correct location for the GUI to use it.
"""

import sys
import shutil
import os
from pathlib import Path

def install_logo(source_path):
    """Install logo to the correct location."""
    # Get the directory where this script is located
    script_dir = Path(__file__).parent
    target_path = script_dir / 'logo_crunchometer.png'

    # Check if source exists
    if not os.path.exists(source_path):
        print(f"❌ Error: Source file not found: {source_path}")
        return False

    # Check if it's a PNG file
    if not source_path.lower().endswith('.png'):
        print(f"⚠️  Warning: File doesn't have .png extension. Proceeding anyway...")

    # Copy the file
    try:
        shutil.copy2(source_path, target_path)
        print(f"✓ Logo installed successfully!")
        print(f"  Source: {source_path}")
        print(f"  Target: {target_path}")
        print(f"\n✓ The logo will appear in Tab 1 when you restart the GUI.")
        return True
    except Exception as e:
        print(f"❌ Error copying file: {e}")
        return False

def main():
    """Main function."""
    print("=" * 60)
    print("THE CRUNCHOMETER - LOGO INSTALLER")
    print("=" * 60)

    if len(sys.argv) < 2:
        print("\nUsage: python install_logo.py /path/to/your/logo.png")
        print("\nExample:")
        print("  python install_logo.py ~/Downloads/logo_crunchometer.png")
        print("\nOr simply drag and drop your logo file onto this script.")
        sys.exit(1)

    source_path = sys.argv[1]
    install_logo(source_path)

if __name__ == '__main__':
    main()
