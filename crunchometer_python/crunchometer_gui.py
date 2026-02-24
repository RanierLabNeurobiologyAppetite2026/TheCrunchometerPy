#!/usr/bin/env python3
"""
The Crunchometer Master App - Python Edition
=============================================
GUI application for acoustic analysis of feeding microstructure in rodents.

Python port of TheCrunchometerMasterApp.m with Tkinter interface.
"""

import sys
import os
from pathlib import Path
from datetime import datetime
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, scrolledtext
import numpy as np
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg, NavigationToolbar2Tk
from matplotlib.figure import Figure
import subprocess

# Add crunchometer module to path
sys.path.insert(0, str(Path(__file__).parent))
from crunchometer import Crunchometer
from crunchometer.core.audio import AudioProcessor
from crunchometer.core.detection import EventLabel


class CrunchometerMasterApp:
    """
    Main GUI Application for The Crunchometer.

    Provides 6-tab interface for complete feeding behavior analysis:
    - Tab 1: Preprocessing (audio extraction, video clipping)
    - Tab 2: Audio Detection (load files, run detection, view spectrograms)
    - Tab 3: Snippets & ROIs (define regions, classify events)
    - Tab 4: Results (ethograms, metrics, export)
    - Tab 5: Trajectory Analysis (Kalman tracking)
    - Tab 6: License & Info
    """

    def __init__(self, root):
        self.root = root
        self.root.title("The Crunchometer - Master Application v2.0 (Python)")
        self.root.geometry("1200x800")

        # Data storage (similar to MATLAB app properties)
        self.audio_file = None
        self.video_file = None
        self.video_path = None

        self.crunchometer = None
        self.results = None
        self.spectrogram = None
        self.band_power = None
        self.times = None

        # Detection parameters
        self.method = tk.StringVar(value="Threshold Method")
        self.use_dynamic = tk.BooleanVar(value=True)
        self.threshold_value = tk.DoubleVar(value=1.5)
        self.min_pause = tk.DoubleVar(value=5.0)

        # ROI positions (saved/loaded from preferences)
        self.roi_chow = None
        self.roi_hfd = None

        # Setup GUI
        self.setup_gui()
        self.log("Application started. Welcome to The Crunchometer!")

    def setup_gui(self):
        """Create the main GUI structure with 6 tabs."""
        # Create main notebook (tabs)
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill='both', expand=True, padx=5, pady=5)

        # Create tabs
        self.tab_preprocessing = ttk.Frame(self.notebook)
        self.tab_detection = ttk.Frame(self.notebook)
        self.tab_snippets = ttk.Frame(self.notebook)
        self.tab_results = ttk.Frame(self.notebook)
        self.tab_trajectory = ttk.Frame(self.notebook)
        self.tab_license = ttk.Frame(self.notebook)

        self.notebook.add(self.tab_preprocessing, text="1. Preprocessing")
        self.notebook.add(self.tab_detection, text="2. Audio Detection")
        self.notebook.add(self.tab_snippets, text="3. Snippets & ROIs")
        self.notebook.add(self.tab_results, text="4. Results")
        self.notebook.add(self.tab_trajectory, text="5. Trajectory Analysis")
        self.notebook.add(self.tab_license, text="6. License")

        # Setup each tab
        self.setup_tab_preprocessing()
        self.setup_tab_detection()
        self.setup_tab_snippets()
        self.setup_tab_results()
        self.setup_tab_trajectory()
        self.setup_tab_license()

    def setup_tab_preprocessing(self):
        """Tab 1: Preprocessing tools."""
        frame = ttk.LabelFrame(self.tab_preprocessing, text="Preprocessing Tools", padding=10)
        frame.pack(fill='both', expand=True, padx=10, pady=10)

        ttk.Label(frame, text="Extract audio from video or prepare files for analysis:",
                 font=('Arial', 10)).pack(pady=10)

        # Audio Extraction button
        btn_extract = ttk.Button(frame, text="Extract Audio from Video",
                                command=self.launch_audio_extractor, width=30)
        btn_extract.pack(pady=5)

        # Video Clipper button
        btn_clip = ttk.Button(frame, text="Clip Video (Time Range)",
                            command=self.launch_video_clipper, width=30)
        btn_clip.pack(pady=5)

        # Format Converter button
        btn_convert = ttk.Button(frame, text="Convert Audio/Video Format",
                               command=self.launch_converter, width=30)
        btn_convert.pack(pady=5)

        # Instructions
        info_text = """
        Preprocessing Steps:
        1. Extract Audio: Get .wav/.ogg audio from .mp4 video files
        2. Clip Video: Cut specific time ranges from recordings
        3. Convert Format: Convert between audio/video formats

        Once preprocessing is complete, move to 'Audio Detection' tab.
        """
        ttk.Label(frame, text=info_text, justify='left',
                 font=('Arial', 9)).pack(pady=20)

    def setup_tab_detection(self):
        """Tab 2: Audio Detection - Main analysis tab."""
        # Top: File loading section
        file_frame = ttk.LabelFrame(self.tab_detection, text="1. Load Files", padding=10)
        file_frame.pack(fill='x', padx=10, pady=5)

        # Audio file
        audio_row = ttk.Frame(file_frame)
        audio_row.pack(fill='x', pady=5)
        ttk.Button(audio_row, text="Load Audio File",
                  command=self.load_audio_file, width=20).pack(side='left', padx=5)
        self.label_audio = ttk.Label(audio_row, text="No audio loaded",
                                     foreground='gray')
        self.label_audio.pack(side='left', padx=10)

        # Video file
        video_row = ttk.Frame(file_frame)
        video_row.pack(fill='x', pady=5)
        ttk.Button(video_row, text="Load Video File",
                  command=self.load_video_file, width=20).pack(side='left', padx=5)
        self.label_video = ttk.Label(video_row, text="No video loaded",
                                     foreground='gray')
        self.label_video.pack(side='left', padx=10)

        # Middle: Detection settings
        settings_frame = ttk.LabelFrame(self.tab_detection,
                                       text="2. Detection Settings", padding=10)
        settings_frame.pack(fill='x', padx=10, pady=5)

        # Method selection
        method_row = ttk.Frame(settings_frame)
        method_row.pack(fill='x', pady=5)
        ttk.Label(method_row, text="Method:", width=15).pack(side='left')
        method_combo = ttk.Combobox(method_row, textvariable=self.method,
                                   values=["Threshold Method", "SVM Method", "ResNet Method"],
                                   state='readonly', width=20)
        method_combo.pack(side='left', padx=5)
        method_combo.bind('<<ComboboxSelected>>', self.method_changed)

        # Dynamic threshold checkbox
        dynamic_row = ttk.Frame(settings_frame)
        dynamic_row.pack(fill='x', pady=5)
        self.check_dynamic = ttk.Checkbutton(dynamic_row, text="Use Dynamic Threshold",
                                            variable=self.use_dynamic,
                                            command=self.dynamic_changed)
        self.check_dynamic.pack(side='left', padx=15)

        # Threshold value
        threshold_row = ttk.Frame(settings_frame)
        threshold_row.pack(fill='x', pady=5)
        self.label_threshold = ttk.Label(threshold_row, text="Std Dev (Dynamic):", width=20)
        self.label_threshold.pack(side='left')
        self.spin_threshold = ttk.Spinbox(threshold_row, from_=0.1, to=10.0,
                                         increment=0.1, textvariable=self.threshold_value,
                                         width=10, command=self.threshold_changed)
        self.spin_threshold.pack(side='left', padx=5)

        # Min pause
        pause_row = ttk.Frame(settings_frame)
        pause_row.pack(fill='x', pady=5)
        ttk.Label(pause_row, text="Min Pause (sec):", width=20).pack(side='left')
        ttk.Spinbox(pause_row, from_=0.1, to=30.0, increment=0.5,
                   textvariable=self.min_pause, width=10).pack(side='left', padx=5)

        # Run detection button
        ttk.Button(settings_frame, text="▶ RUN DETECTION",
                  command=self.run_detection, style='Accent.TButton',
                  width=30).pack(pady=10)

        # Bottom: Visualization area
        viz_frame = ttk.LabelFrame(self.tab_detection, text="3. Visualization", padding=5)
        viz_frame.pack(fill='both', expand=True, padx=10, pady=5)

        # Create matplotlib figure for spectrogram
        self.fig_detection = Figure(figsize=(10, 6))
        self.canvas_detection = FigureCanvasTkAgg(self.fig_detection, viz_frame)
        self.canvas_detection.get_tk_widget().pack(fill='both', expand=True)

        # Add toolbar
        toolbar_frame = ttk.Frame(viz_frame)
        toolbar_frame.pack(fill='x')
        toolbar = NavigationToolbar2Tk(self.canvas_detection, toolbar_frame)
        toolbar.update()

    def setup_tab_snippets(self):
        """Tab 3: ROI definition and classification."""
        # Top: Instructions
        info_frame = ttk.Frame(self.tab_snippets)
        info_frame.pack(fill='x', padx=10, pady=5)
        ttk.Label(info_frame,
                 text="Define ROIs (Regions of Interest) to classify feeding events:",
                 font=('Arial', 10, 'bold')).pack(pady=5)

        # Middle: ROI controls + Video preview
        content_frame = ttk.Frame(self.tab_snippets)
        content_frame.pack(fill='both', expand=True, padx=10, pady=5)

        # Left: Controls
        controls_frame = ttk.LabelFrame(content_frame, text="ROI Controls", padding=10)
        controls_frame.pack(side='left', fill='y', padx=5)

        ttk.Label(controls_frame, text="Draw feeding zones:").pack(pady=5)
        ttk.Button(controls_frame, text="🟡 Draw CHOW Zone",
                  command=self.draw_chow_roi, width=25).pack(pady=5)
        ttk.Button(controls_frame, text="🔴 Draw HFD Zone",
                  command=self.draw_hfd_roi, width=25).pack(pady=5)

        ttk.Separator(controls_frame, orient='horizontal').pack(fill='x', pady=10)

        ttk.Label(controls_frame, text="Full Pipeline:").pack(pady=5)
        ttk.Button(controls_frame, text="▶ Run Complete Analysis",
                  command=self.run_full_pipeline, width=25,
                  style='Accent.TButton').pack(pady=5)

        # Right: Video preview with ROIs
        preview_frame = ttk.LabelFrame(content_frame, text="Video Frame (First)", padding=5)
        preview_frame.pack(side='right', fill='both', expand=True, padx=5)

        self.fig_roi = Figure(figsize=(8, 6))
        self.canvas_roi = FigureCanvasTkAgg(self.fig_roi, preview_frame)
        self.canvas_roi.get_tk_widget().pack(fill='both', expand=True)

        # Bottom: Log area
        log_frame = ttk.LabelFrame(self.tab_snippets, text="Processing Log", padding=5)
        log_frame.pack(fill='both', expand=True, padx=10, pady=5)

        self.log_text = scrolledtext.ScrolledText(log_frame, height=8,
                                                 font=('Courier', 9))
        self.log_text.pack(fill='both', expand=True)

    def setup_tab_results(self):
        """Tab 4: Results visualization and export."""
        # Top: Controls
        controls_frame = ttk.Frame(self.tab_results)
        controls_frame.pack(fill='x', padx=10, pady=5)

        # View options
        ttk.Label(controls_frame, text="View Options:").pack(side='left', padx=5)
        ttk.Button(controls_frame, text="Show Metrics Table",
                  command=self.show_metrics_table).pack(side='left', padx=5)

        ttk.Separator(controls_frame, orient='vertical').pack(side='left',
                                                             fill='y', padx=10)

        # Export options
        ttk.Label(controls_frame, text="Export:").pack(side='left', padx=5)
        ttk.Button(controls_frame, text="📊 Excel",
                  command=self.export_excel).pack(side='left', padx=5)
        ttk.Button(controls_frame, text="🎬 Video",
                  command=self.export_video).pack(side='left', padx=5)
        ttk.Button(controls_frame, text="📈 Figure (PNG)",
                  command=self.export_figure).pack(side='left', padx=5)

        # Middle: Visualization area
        viz_frame = ttk.LabelFrame(self.tab_results, text="Results Visualization",
                                   padding=5)
        viz_frame.pack(fill='both', expand=True, padx=10, pady=5)

        self.fig_results = Figure(figsize=(12, 8))
        self.canvas_results = FigureCanvasTkAgg(self.fig_results, viz_frame)
        self.canvas_results.get_tk_widget().pack(fill='both', expand=True)

        # Toolbar
        toolbar_frame = ttk.Frame(viz_frame)
        toolbar_frame.pack(fill='x')
        toolbar = NavigationToolbar2Tk(self.canvas_results, toolbar_frame)
        toolbar.update()

    def setup_tab_trajectory(self):
        """Tab 5: Trajectory analysis with Kalman filter."""
        frame = ttk.LabelFrame(self.tab_trajectory, text="Trajectory Analysis",
                              padding=10)
        frame.pack(fill='both', expand=True, padx=10, pady=10)

        # Setup panel
        setup_frame = ttk.LabelFrame(frame, text="Setup", padding=10)
        setup_frame.pack(fill='x', pady=5)

        method_row = ttk.Frame(setup_frame)
        method_row.pack(fill='x', pady=5)
        ttk.Label(method_row, text="Tracking Method:", width=20).pack(side='left')
        ttk.Combobox(method_row, values=["Kalman Filter", "Adaptive GMM"],
                    state='readonly', width=20).pack(side='left', padx=5)

        ttk.Button(setup_frame, text="▶ Run Trajectory Analysis",
                  command=self.run_trajectory, width=30).pack(pady=10)

        # Visualization panel
        viz_frame = ttk.LabelFrame(frame, text="Visualization", padding=10)
        viz_frame.pack(fill='both', expand=True, pady=5)

        ttk.Button(viz_frame, text="Plot Static Trajectory",
                  command=self.plot_trajectory, width=25).pack(pady=5)
        ttk.Button(viz_frame, text="Launch Interactive Explorer",
                  command=self.launch_trajectory_explorer, width=25).pack(pady=5)

    def setup_tab_license(self):
        """Tab 6: License and citation information."""
        frame = ttk.Frame(self.tab_license, padding=20)
        frame.pack(fill='both', expand=True)

        # Title
        ttk.Label(frame, text="🐭 The Crunchometer",
                 font=('Arial', 18, 'bold')).pack(pady=10)
        ttk.Label(frame, text="Acoustic Analysis of Feeding Microstructure in Rodents",
                 font=('Arial', 11)).pack()

        ttk.Separator(frame, orient='horizontal').pack(fill='x', pady=15)

        # Citation
        citation_text = """
Citation:
If you use this software, please cite:

Gil-Lievana Elvi, Arroyo Benjamin, Pérez-Ortega Jesús, Lopez Axl,
Rodriguez Blanco Luis Alfredo, Diaz Xarenny, Hernandez Gustavo, Coss Alam,
Alway Emily, Reicher Naama, Lemus Enrique Hernández, Kaelberer Maya,
Bohórquez Diego V, Gutierrez Ranier (2025) The Crunchometer: A Low-Cost,
Open-Source Acoustic Analysis of Feeding Microstructure. eLife 14:RP108663
https://doi.org/10.7554/eLife.108663.1

License:
MIT License - Laboratory Neurobiology of Appetite, CINVESTAV

Version: 2.0 (Python)
Python Port by: Claude (Anthropic)
Original MATLAB version by: Laboratory Neurobiology of Appetite, CINVESTAV
        """

        text_widget = scrolledtext.ScrolledText(frame, height=20, width=80,
                                               font=('Courier', 10), wrap='word')
        text_widget.pack(pady=10, fill='both', expand=True)
        text_widget.insert('1.0', citation_text)
        text_widget.config(state='disabled')

    # ===== CALLBACK METHODS =====

    def log(self, message):
        """Add timestamped message to log."""
        timestamp = datetime.now().strftime('%H:%M:%S')
        log_msg = f"[{timestamp}] {message}\n"
        if hasattr(self, 'log_text'):
            self.log_text.insert('end', log_msg)
            self.log_text.see('end')
        print(log_msg.strip())

    def method_changed(self, event=None):
        """Update UI when detection method changes."""
        method = self.method.get()
        if method == "Threshold Method":
            self.check_dynamic.config(state='normal')
            self.spin_threshold.config(state='normal')
            self.dynamic_changed()
        else:
            self.check_dynamic.config(state='disabled')
            self.spin_threshold.config(state='disabled')
            self.label_threshold.config(text="Model Driven")

    def dynamic_changed(self):
        """Update UI when dynamic threshold checkbox changes."""
        if self.use_dynamic.get():
            self.label_threshold.config(text="Std Dev (Dynamic):")
            self.threshold_value.set(1.5)
        else:
            self.label_threshold.config(text="Fixed Threshold (dB):")
            self.threshold_value.set(-88.0)

    def threshold_changed(self):
        """Update visualization when threshold changes."""
        # TODO: Update threshold line in spectrogram
        pass

    # Placeholder methods (to be implemented)
    def launch_audio_extractor(self):
        messagebox.showinfo("Audio Extractor",
                           "Audio extraction tool will be implemented.\n\n"
                           "For now, use ffmpeg:\n"
                           "ffmpeg -i video.mp4 -vn -acodec pcm_s16le audio.wav")

    def launch_video_clipper(self):
        messagebox.showinfo("Video Clipper",
                           "Video clipping tool will be implemented.")

    def launch_converter(self):
        messagebox.showinfo("Format Converter",
                           "Format converter will be implemented.")

    def load_audio_file(self):
        """Load audio file for analysis."""
        filename = filedialog.askopenfilename(
            title="Select Audio File",
            filetypes=[("Audio Files", "*.wav *.ogg *.mp3 *.flac"),
                      ("All Files", "*.*")]
        )
        if filename:
            self.audio_file = filename
            self.label_audio.config(text=Path(filename).name, foreground='black')
            self.log(f"Loaded audio: {Path(filename).name}")

    def load_video_file(self):
        """Load video file for analysis."""
        filename = filedialog.askopenfilename(
            title="Select Video File",
            filetypes=[("Video Files", "*.mp4 *.avi *.mov *.mkv"),
                      ("All Files", "*.*")]
        )
        if filename:
            self.video_file = filename
            self.video_path = str(Path(filename).parent)
            self.label_video.config(text=Path(filename).name, foreground='black')
            self.log(f"Loaded video: {Path(filename).name}")

            # Load first frame for ROI drawing
            self.load_video_frame()

    def load_video_frame(self):
        """Load first video frame for ROI visualization."""
        # TODO: Extract and display first frame
        self.log("Video frame preview not yet implemented")

    def run_detection(self):
        """Run audio detection analysis."""
        if not self.audio_file:
            messagebox.showerror("Error", "Please load an audio file first!")
            return

        try:
            self.log("Starting detection...")

            # Create Crunchometer instance
            audio_processor = AudioProcessor(window_size=0.18, overlap=0.0, nfft=8192)
            self.crunchometer = Crunchometer(
                threshold_db=-88.0 if not self.use_dynamic.get() else -88.0,
                dynamic_threshold=self.use_dynamic.get(),
                dynamic_std=self.threshold_value.get() if self.use_dynamic.get() else 1.5,
                min_pause=self.min_pause.get()
            )
            self.crunchometer.audio_processor = audio_processor

            # Load audio
            self.log("Loading audio...")
            self.crunchometer.load_audio(self.audio_file)

            # Run detection
            self.log("Detecting feeding events...")
            self.crunchometer.detect_events()

            # Get results
            self.results = self.crunchometer.get_results()
            self.spectrogram = self.crunchometer._spectrogram

            # Update visualization
            self.plot_detection()

            # Log results
            detection = self.results.detection
            self.log(f"✓ Detection complete: {detection.n_bouts} bouts, "
                    f"{detection.total_duration:.1f}s total")

            messagebox.showinfo("Success",
                              f"Detection complete!\n\n"
                              f"Detected {detection.n_bouts} feeding bouts\n"
                              f"Total feeding time: {detection.total_duration:.1f} seconds")

        except Exception as e:
            self.log(f"❌ Error: {str(e)}")
            messagebox.showerror("Error", f"Detection failed:\n{str(e)}")

    def plot_detection(self):
        """Plot spectrogram and detection results."""
        self.fig_detection.clear()

        # Get data
        spec = self.spectrogram
        band_power = spec.get_band_power(500, 950)
        times = spec.times
        detection = self.results.detection

        # Create subplots
        ax1 = self.fig_detection.add_subplot(211)
        ax2 = self.fig_detection.add_subplot(212)

        # Plot band power
        ax1.plot(times, band_power, 'b-', linewidth=0.8)
        ax1.axhline(y=detection.threshold, color='r', linestyle='--',
                   linewidth=1.5, label=f'Threshold ({detection.threshold:.1f} dB)')
        ax1.set_ylabel('Power (dB)')
        ax1.set_title('Bite Frequency Band Power (500-950 Hz)')
        ax1.legend()
        ax1.grid(True, alpha=0.3)

        # Plot ethogram
        ax2.set_ylabel('Feeding')
        ax2.set_xlabel('Time (s)')
        ax2.set_title('Detected Events')
        ax2.set_ylim([0, 1])

        # Draw feeding bouts
        colors = {'CHOW': 'green', 'HFD': 'red', 'GNAWING': 'orange',
                 'ARTIFACT': 'gray'}
        for bout in detection.bouts:
            color = colors.get(bout.label.name, 'blue')
            ax2.barh(0.5, bout.duration, left=bout.start_time, height=0.8,
                    color=color, alpha=0.6)

        ax2.set_yticks([])
        ax2.grid(True, alpha=0.3, axis='x')

        self.fig_detection.tight_layout()
        self.canvas_detection.draw()

    def draw_chow_roi(self):
        self.log("ROI drawing not yet implemented - requires video frame")
        messagebox.showinfo("ROI", "ROI drawing will be implemented with video loading")

    def draw_hfd_roi(self):
        self.log("ROI drawing not yet implemented - requires video frame")
        messagebox.showinfo("ROI", "ROI drawing will be implemented with video loading")

    def run_full_pipeline(self):
        """Run complete analysis pipeline."""
        if not self.results:
            messagebox.showerror("Error",
                               "Please run detection first (Tab 2)!")
            return

        self.log("Running full classification pipeline...")
        # TODO: Implement full pipeline with ROI classification
        messagebox.showinfo("Pipeline", "Full pipeline will be implemented")

    def show_metrics_table(self):
        """Show metrics table in new window."""
        if not self.results:
            messagebox.showinfo("Info", "No results available. Run detection first.")
            return

        # Create new window
        window = tk.Toplevel(self.root)
        window.title("Feeding Metrics")
        window.geometry("600x400")

        # Create text widget
        text = scrolledtext.ScrolledText(window, font=('Courier', 10))
        text.pack(fill='both', expand=True, padx=10, pady=10)

        # Get metrics
        metrics = self.results.get_summary_metrics()

        # Format as table
        text.insert('end', "Feeding Behavior Metrics\n")
        text.insert('end', "=" * 60 + "\n\n")
        text.insert('end', f"{'Behavior':<12} {'N Events':<10} {'Total (s)':<12} "
                          f"{'Mean (s)':<12}\n")
        text.insert('end', "-" * 60 + "\n")

        for behavior, data in metrics.items():
            text.insert('end',
                       f"{behavior:<12} {data['n_events']:<10} "
                       f"{data['total_duration_s']:<12.2f} "
                       f"{data['mean_duration_s']:<12.2f}\n")

        text.config(state='disabled')

    def export_excel(self):
        """Export results to Excel."""
        if not self.results:
            messagebox.showinfo("Info", "No results to export. Run detection first.")
            return

        filename = filedialog.asksaveasfilename(
            defaultextension=".xlsx",
            filetypes=[("Excel Files", "*.xlsx"), ("All Files", "*.*")]
        )
        if filename:
            self.results.to_excel(filename)
            self.log(f"Results exported to: {Path(filename).name}")
            messagebox.showinfo("Success", f"Results exported to:\n{filename}")

    def export_video(self):
        messagebox.showinfo("Export", "Video export will be implemented")

    def export_figure(self):
        """Export current figure."""
        if not self.results:
            messagebox.showinfo("Info", "No results to export.")
            return

        filename = filedialog.asksaveasfilename(
            defaultextension=".png",
            filetypes=[("PNG Files", "*.png"), ("All Files", "*.*")]
        )
        if filename:
            self.fig_detection.savefig(filename, dpi=150, bbox_inches='tight')
            self.log(f"Figure exported to: {Path(filename).name}")
            messagebox.showinfo("Success", f"Figure saved to:\n{filename}")

    def run_trajectory(self):
        messagebox.showinfo("Trajectory", "Trajectory analysis will be implemented")

    def plot_trajectory(self):
        messagebox.showinfo("Trajectory", "Trajectory plotting will be implemented")

    def launch_trajectory_explorer(self):
        messagebox.showinfo("Explorer", "Interactive explorer will be implemented")


def main():
    """Launch the Crunchometer Master Application."""
    root = tk.Tk()
    app = CrunchometerMasterApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
