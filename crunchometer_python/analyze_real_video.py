#!/usr/bin/env python3
"""
Analyze real video file with Crunchometer
"""

import sys
sys.path.insert(0, '/sessions/ecstatic-confident-dirac/mnt/TheCrunchometerPy/crunchometer_python')

from crunchometer import Crunchometer
import os

# File paths
video_path = "/sessions/ecstatic-confident-dirac/mnt/TheCrunchometerPy/CrunchometerRunexample/Video_Data/R0ChowFastingexamplefinal.mp4"
audio_path = "/sessions/ecstatic-confident-dirac/mnt/TheCrunchometerPy/crunchometer_python/extracted_audio.wav"

print("=" * 60)
print("  CRUNCHOMETER - Real Video Analysis")
print("=" * 60)
print(f"\nVideo file: {os.path.basename(video_path)}")
print(f"File size: {os.path.getsize(video_path) / (1024*1024):.2f} MB")

# Create analyzer with dynamic threshold
print("\nInitializing Crunchometer...")
# Note: Adjusted window_size to 0.18s to match nfft=8192 at 44.1kHz
# This prevents the "nfft must be >= nperseg" error
from crunchometer.core.audio import AudioProcessor
audio_processor = AudioProcessor(window_size=0.18, overlap=0.0, nfft=8192)

crunch = Crunchometer(
    threshold_db=-88,  # Initial threshold
    dynamic_threshold=True,  # Use dynamic threshold calculation
    min_pause=5.0  # Minimum pause between bouts (seconds)
)
crunch.audio_processor = audio_processor  # Replace with custom processor

# Analyze the video (it will extract audio automatically)
print("\nAnalyzing video...")
print("(This may take a few minutes...)\n")

try:
    # Load extracted audio
    print("Loading audio...")
    crunch.load_audio(audio_path)

    # Detect feeding events
    print("Detecting feeding events...")
    crunch.detect_events()

    # Load video for tracking (optional)
    print("Loading video for tracking...")
    crunch.load_video(video_path)

    # Get results
    results = crunch.get_results()

    print("\n" + "=" * 60)
    print("  RESULTS")
    print("=" * 60)

    # Print summary
    detection = results.detection
    total_events = sum(bout.event_count for bout in detection.bouts)
    print(f"\nTotal bouts detected: {detection.n_bouts}")
    print(f"Total feeding time: {detection.total_duration:.2f} seconds")
    print(f"Total events (bins above threshold): {total_events}")

    # Print metrics by type
    metrics = results.get_summary_metrics()
    print("\nSummary by behavior:")
    for behavior, data in metrics.items():
        print(f"  {behavior}: {data.get('n_events', 0)} events, "
              f"{data.get('total_duration_s', 0):.2f}s total")

    # Save results
    output_excel = "/sessions/ecstatic-confident-dirac/mnt/TheCrunchometerPy/crunchometer_python/real_video_results.xlsx"

    print(f"\nSaving results to: {os.path.basename(output_excel)}")
    results.to_excel(output_excel)

    print("\n✓ Analysis complete!")
    print("=" * 60)

except Exception as e:
    print(f"\n❌ Error during analysis: {str(e)}")
    import traceback
    traceback.print_exc()
    sys.exit(1)
