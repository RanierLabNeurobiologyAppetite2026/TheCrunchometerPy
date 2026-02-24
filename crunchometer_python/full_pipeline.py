"""
Full Pipeline Integration - Python port of BtnRunFullPipelinePushed from MATLAB
Complete pipeline following EXACT MATLAB flow (lines 504-615)

Author: Ranier Gutiérrez (Python Port)
"""

import numpy as np
from pathlib import Path
import shutil
from qtpy.QtWidgets import QMessageBox, QProgressDialog, QApplication
from qtpy.QtCore import Qt
from typing import Tuple, Optional


def run_full_pipeline(gui_app) -> bool:
    """
    Execute complete pipeline following EXACT MATLAB flow.

    Port of BtnRunFullPipelinePushed from TheCrunchometerMasterApp.m

    Args:
        gui_app: Reference to main GUI application

    Returns:
        True if successful, False otherwise

    Pipeline Steps (MATLAB lines 504-615):
    1. Lock UI
    2. Data validation checks
    3. Clean old snippet folder
    4. Generate snippets (SnippetMakerAudio_Optimized)
    5. Sort by motion energy (Mass_Center + Motion_Energy)
    6. Launch validation (TheCrunchometerMontage)
    7. Wait for user to finish
    8. Sync changes (sorted_snippets)
    9. Calculate tables
    10. Auto-save
    11. Switch to Tab 4 and plot results
    12. Unlock UI
    """

    # ===== STEP 0: LOCK UI =====
    gui_app.log("=" * 50)
    gui_app.log("STARTING FULL PIPELINE")
    gui_app.log("=" * 50)

    # Disable button
    original_enabled = gui_app.btn_run_pipeline.isEnabled()
    gui_app.btn_run_pipeline.setEnabled(False)
    gui_app.setCursor(Qt.WaitCursor)

    def unlock_ui():
        """Helper to unlock UI"""
        gui_app.btn_run_pipeline.setEnabled(original_enabled)
        gui_app.setCursor(Qt.ArrowCursor)

    try:
        # ===== STEP 1: DATA CHECKS =====
        gui_app.log("Step 1: Validating data...")

        if gui_app.results is None or not hasattr(gui_app.results, 'detection'):
            unlock_ui()
            QMessageBox.warning(gui_app, "No Detection Data",
                              "No detection data found.\n\n"
                              "Please run detection first in Tab 2.")
            return False

        if gui_app.roi_chow_coords is None or gui_app.roi_hfd_coords is None:
            unlock_ui()
            QMessageBox.warning(gui_app, "Missing ROIs",
                              "PLEASE DRAW ROIS FIRST.\n\n"
                              "Use the 'Draw CHOW ROI' and 'Draw HFD ROI' buttons.")
            return False

        if not gui_app.video_file or not Path(gui_app.video_file).exists():
            unlock_ui()
            QMessageBox.warning(gui_app, "Missing Video",
                              "Video file not found.\n\n"
                              "Please load video in Tab 2.")
            return False

        if not gui_app.audio_file or not Path(gui_app.audio_file).exists():
            unlock_ui()
            QMessageBox.warning(gui_app, "Missing Audio",
                              "Audio file not found.\n\n"
                              "Please load audio in Tab 2.")
            return False

        # Validate file extensions
        video_ext = Path(gui_app.video_file).suffix.lower()
        audio_ext = Path(gui_app.audio_file).suffix.lower()

        # VIDEO: Accept all formats - no restrictions
        # Just log what format is being used
        common_video_exts = ['.mp4', '.mkv', '.avi', '.mov', '.wmv', '.flv', '.webm']
        if video_ext in common_video_exts:
            gui_app.log(f"Video format: {video_ext}")
        else:
            gui_app.log(f"Video format: {video_ext} (unusual, but accepted)")

        # AUDIO: Preferred .ogg, but accepts others
        valid_audio_exts = ['.ogg', '.wav', '.mp3', '.flac', '.m4a', '.aac']
        if audio_ext not in valid_audio_exts:
            # Show warning but allow to continue
            result = QMessageBox.question(
                gui_app, "Unusual Audio Format",
                f"Audio format '{audio_ext}' is not commonly used.\n\n"
                f"Recommended format: .ogg\n"
                f"Also supported: {', '.join(valid_audio_exts)}\n\n"
                f"Do you want to continue anyway?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No
            )
            if result == QMessageBox.No:
                unlock_ui()
                return False
            gui_app.log(f"⚠ Warning: Using non-standard audio format: {audio_ext}")
        else:
            gui_app.log(f"Audio format: {audio_ext}")
            if audio_ext != '.ogg':
                gui_app.log(f"ℹ Recommended audio format is .ogg for best compatibility")

        gui_app.log("✓ Data validation passed")

        # Save ROI preferences
        gui_app._save_roi_preferences()

        # ===== STEP 2: DETERMINE PATHS AND METHOD =====
        video_path = Path(gui_app.video_file)
        video_name = video_path.stem

        # Determine method from results
        method = gui_app.results.method if hasattr(gui_app.results, 'method') else "Threshold"

        prefix = "Snippets_Threshold_"
        if "SVM" in method:
            prefix = "Snippets_SVM_"
        elif "ResNet" in method:
            prefix = "Snippets_RTN_"

        snippets_folder_name = f"{prefix}{video_name}"

        # Determine output location based on video path
        # If video is in a folder containing "Video" (case-insensitive), create snippets at parent level
        # Examples: Video_Data/, video_data/, VideoData/, Videos/, Video/, MyVideos/
        parent_folder_name = video_path.parent.name.lower()

        if 'video' in parent_folder_name:
            # Video is in a Video* folder, go up one level
            snippets_base = video_path.parent.parent
            snippets_folder = snippets_base / snippets_folder_name
            gui_app.log(f"Video in '{video_path.parent.name}/' - snippets at parent level")
        else:
            # Video is elsewhere, create snippets next to video file
            snippets_folder = video_path.parent / snippets_folder_name
            gui_app.log(f"Video path: {video_path.parent}")

        gui_app.log(f"Snippets folder: {snippets_folder}")

        # ===== STEP 3: CLEAN OLD FOLDER =====
        if snippets_folder.exists():
            gui_app.log(f"Cleaning old folder: {snippets_folder_name}")
            try:
                shutil.rmtree(snippets_folder)
            except Exception as e:
                unlock_ui()
                QMessageBox.critical(gui_app, "Error",
                                   f"Cannot delete old snippets folder.\n\n"
                                   f"Please close any programs using this folder and try again.\n\n"
                                   f"Error: {str(e)}")
                return False

        # ===== STEP 4: GENERATE SNIPPETS =====
        gui_app.log("Step 2: Generating snippets...")

        from snippet_maker import create_snippets_from_detection

        try:
            snippets_folder_created = create_snippets_from_detection(
                gui_app.video_file,
                gui_app.audio_file,
                gui_app.results,
                video_name,
                method
            )

            if not Path(snippets_folder_created).exists():
                raise RuntimeError("Snippets folder was not created")

            gui_app.log(f"✓ Snippets generated: {len(list(Path(snippets_folder_created).glob('*.mp4')))} files")

        except Exception as e:
            unlock_ui()
            QMessageBox.critical(gui_app, "Snippet Generation Error",
                               f"Failed to generate snippets:\n\n{str(e)}")
            return False

        # ===== STEP 5: SORT BY MOTION ENERGY =====
        gui_app.log("Step 3: Sorting via Motion Energy...")

        # Create category subfolders
        categories = ['Artifact', 'Chow', 'HFD', 'Gnawing']
        for category in categories:
            category_folder = Path(snippets_folder_created) / category
            category_folder.mkdir(exist_ok=True)

        # Get all snippet files (handles both formats: Snippet_*.mp4 and VideoName_Snippet_*.mp4)
        snippet_files = list(Path(snippets_folder_created).glob('*Snippet_*.mp4'))
        snippet_files = [f for f in snippet_files if 'AllBites' not in f.name]

        gui_app.log(f"Found snippet files (sample): {[f.name for f in snippet_files[:3]]}")

        n_files = len(snippet_files)
        gui_app.log(f"Classifying {n_files} snippets...")

        # Progress dialog
        progress = QProgressDialog("Sorting snippets by motion...",
                                  None, 0, n_files, gui_app)
        progress.setWindowTitle("Processing")
        progress.setWindowModality(Qt.WindowModal)
        progress.setMinimumDuration(0)

        # Import motion classification
        from motion_energy import classify_snippet_by_motion

        # Classify each snippet
        new_labels = {}

        for idx, snippet_file in enumerate(snippet_files):
            progress.setValue(idx)
            progress.setLabelText(f"Sorting... {idx + 1} / {n_files}")

            # CRITICAL: Process events to keep UI responsive
            QApplication.processEvents()

            try:
                # Classify using motion energy
                label = classify_snippet_by_motion(
                    str(snippet_file),
                    gui_app.roi_chow_coords,
                    gui_app.roi_hfd_coords
                )

                # Extract snippet number from filename
                import re
                match = re.search(r'Snippet_(\d+)', snippet_file.name)
                if match:
                    snippet_num = int(match.group(1))
                    new_labels[snippet_num] = label

                    # Move to appropriate subfolder
                    category = categories[label]
                    dest = Path(snippets_folder_created) / category / snippet_file.name

                    shutil.move(str(snippet_file), str(dest))

            except Exception as e:
                gui_app.log(f"Warning: Failed to classify {snippet_file.name}: {str(e)}")
                continue

        progress.setValue(n_files)
        gui_app.log(f"✓ Sorting complete: {len(new_labels)} snippets classified")

        # Update detection labels with initial classifications
        # Access bouts list and update labels
        for snippet_num, label in new_labels.items():
            array_idx = snippet_num - 1  # Convert to 0-based
            if 0 <= array_idx < len(gui_app.results.detection.bouts):
                from crunchometer.core.detection import EventLabel
                gui_app.results.detection.bouts[array_idx].label = EventLabel(label)

        # ===== STEP 6: LAUNCH VALIDATION AND WAIT =====
        gui_app.log("Step 4: Launching Visual Validator...")
        gui_app.log("Please validate snippets and close the window when done.")

        # Use OPTIMIZED version to prevent UI freeze
        from visual_validator_optimized import launch_visual_validator

        try:
            # Launch modal validator (BLOCKS until user closes)
            # Optimized version loads thumbnails asynchronously
            launch_visual_validator(snippets_folder_created, parent=gui_app)

            gui_app.log("✓ Validation complete")

        except Exception as e:
            unlock_ui()
            QMessageBox.critical(gui_app, "Validation Error",
                               f"Error during validation:\n\n{str(e)}")
            return False

        # ===== STEP 7: SYNC CHANGES =====
        gui_app.log("Step 5: Syncing changes from validation...")

        from sorted_snippets import sorted_snippets
        from crunchometer.core.detection import EventLabel

        try:
            # Get current matrix for sync
            current_matrix = gui_app.results.detection.to_matrix()

            # Sync user changes back to matrix
            updated_matrix = sorted_snippets(
                snippets_folder_created,
                current_matrix,
                categories
            )

            # Update bouts with new labels
            for i, bout in enumerate(gui_app.results.detection.bouts):
                if i < len(updated_matrix):
                    bout.label = EventLabel(int(updated_matrix[i, 5]))

            gui_app.log("✓ Matrix synchronized")

        except Exception as e:
            gui_app.log(f"Warning: Could not sync changes: {str(e)}")
            import traceback
            traceback.print_exc()
            # Continue anyway with original labels

        # ===== STEP 8: CALCULATE TABLES =====
        gui_app.log("Step 6: Calculating metrics...")

        try:
            gui_app._calculate_tables()
            gui_app.log("✓ Metrics calculated")
        except Exception as e:
            gui_app.log(f"Warning: Metric calculation failed: {str(e)}")

        # ===== STEP 9: AUTO-SAVE =====
        gui_app.log("Step 7: Auto-saving...")

        try:
            gui_app._save_mat_file()
            gui_app.log("✓ Data saved")
        except Exception as e:
            gui_app.log(f"Warning: Auto-save failed: {str(e)}")

        # ===== STEP 10: SWITCH TO TAB 4 AND PLOT =====
        gui_app.log("Step 8: Updating results display...")

        try:
            gui_app.tabs.setCurrentIndex(3)  # Tab 4 (0-indexed)
            gui_app._plot_results()
            gui_app.log("✓ Results updated")
        except Exception as e:
            gui_app.log(f"Warning: Plot failed: {str(e)}")

        # ===== STEP 11: UNLOCK UI =====
        unlock_ui()

        gui_app.log("=" * 50)
        gui_app.log("✓ PIPELINE COMPLETE!")
        gui_app.log("Results displayed in Tab 4. Data auto-saved.")
        gui_app.log("=" * 50)

        # No popup needed - results are visible in Tab 4 and log shows completion
        return True

    except Exception as e:
        unlock_ui()
        gui_app.log(f"✗ Pipeline failed: {str(e)}")

        import traceback
        traceback.print_exc()

        QMessageBox.critical(gui_app, "Pipeline Error",
                           f"Pipeline failed:\n\n{str(e)}\n\n"
                           "Check the log for details.")
        return False
