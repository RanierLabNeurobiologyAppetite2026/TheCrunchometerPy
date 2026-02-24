#!/usr/bin/env python3
"""
Create visualization plot for Crunchometer results
"""

import sys
sys.path.insert(0, '/sessions/ecstatic-confident-dirac/mnt/TheCrunchometerPy/crunchometer_python')

import matplotlib.pyplot as plt
import matplotlib.patches as patches
import numpy as np
from crunchometer import Crunchometer
from crunchometer.core.audio import AudioProcessor

# Load the audio and compute analysis
audio_path = "extracted_audio.wav"
video_path = "/sessions/ecstatic-confident-dirac/mnt/TheCrunchometerPy/CrunchometerRunexample/Video_Data/R0ChowFastingexamplefinal.mp4"

print("Creating visualization...")

# Initialize with custom audio processor
audio_processor = AudioProcessor(window_size=0.18, overlap=0.0, nfft=8192)
crunch = Crunchometer(
    threshold_db=-88,
    dynamic_threshold=True,
    min_pause=5.0
)
crunch.audio_processor = audio_processor

# Load and analyze
crunch.load_audio(audio_path)
crunch.detect_events()

# Get results
results = crunch.get_results()
detection = results.detection

# Get band power data
spec = crunch._spectrogram
band_power = spec.get_band_power(500, 950)  # 500-950 Hz
times = spec.times

# Create figure with 2 subplots
fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12, 8),
                                gridspec_kw={'height_ratios': [2, 1]})

# Plot 1: Bite Frequency Band Power
ax1.plot(times, band_power, 'b-', linewidth=0.8)
ax1.axhline(y=detection.threshold, color='r', linestyle='--',
            linewidth=1.5, label=f'Threshold ({detection.threshold:.1f} dB)')
ax1.set_ylabel('Power (dB)', fontsize=11)
ax1.set_title('Bite Frequency Band Power (500-950 Hz)', fontsize=13, fontweight='bold')
ax1.grid(True, alpha=0.3)
ax1.legend(loc='upper right', fontsize=10)
ax1.set_xlim([0, times[-1]])

# Plot 2: Ethogram
ax2.set_ylabel('Feeding', fontsize=11)
ax2.set_xlabel('Time (s)', fontsize=11)
ax2.set_title('Ethogram', fontsize=13, fontweight='bold')
ax2.set_xlim([0, times[-1]])
ax2.set_ylim([0, 1])
ax2.set_yticks([])

# Add feeding bouts as colored bars
colors = {
    'CHOW': 'green',
    'HFD': 'red',
    'GNAWING': 'orange',
    'ARTIFACT': 'gray'
}

for bout in detection.bouts:
    color = colors.get(bout.label.name, 'blue')
    rect = patches.Rectangle(
        (bout.start_time, 0),
        bout.duration,
        1,
        linewidth=0,
        edgecolor=color,
        facecolor=color,
        alpha=0.6
    )
    ax2.add_patch(rect)

# Add grid
ax2.grid(True, alpha=0.3, axis='x')

# Adjust layout
plt.tight_layout()

# Save figure
output_path = "/sessions/ecstatic-confident-dirac/mnt/TheCrunchometerPy/crunchometer_python/real_video_plot.png"
plt.savefig(output_path, dpi=150, bbox_inches='tight')
print(f"Plot saved to: {output_path}")

# Also save to workspace for user
workspace_path = "/sessions/ecstatic-confident-dirac/mnt/TheCrunchometerPy/real_video_analysis.png"
plt.savefig(workspace_path, dpi=150, bbox_inches='tight')
print(f"Plot also saved to workspace: {workspace_path}")

# Print summary
print(f"\n✓ Visualization created successfully!")
print(f"  - Detected {detection.n_bouts} feeding bouts")
print(f"  - Total feeding time: {detection.total_duration:.2f}s")
