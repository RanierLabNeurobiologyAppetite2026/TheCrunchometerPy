"""
Motion Energy Classification - Python port of MATLAB functions
Mass_Center_From_MP4_Binary and Motion_Energy for snippet classification.

Author: Ranier Gutiérrez (Python Port)
"""

import cv2
import numpy as np
from pathlib import Path
from typing import Tuple, Optional


def mass_center_from_mp4_binary(video_path: str,
                                threshold: int = 30,
                                sample_rate: int = 10) -> Tuple[np.ndarray, Tuple[int, int]]:
    """
    Extract binary motion frames from video using background subtraction.

    OPTIMIZED: Samples every Nth frame for 10x speed improvement.

    Port of Mass_Center_From_MP4_Binary.m

    Args:
        video_path: Path to video file
        threshold: Threshold for background subtraction (default: 30)
        sample_rate: Process every Nth frame (default: 10 = every 10th frame)
                    Higher = faster but less accurate

    Returns:
        Tuple of (binary_frames, (height, width))
        - binary_frames: NxHxW array of binary motion masks
        - (height, width): Frame dimensions
    """
    cap = cv2.VideoCapture(str(video_path))

    if not cap.isOpened():
        raise ValueError(f"Cannot open video: {video_path}")

    # Get video properties
    n_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))

    # Read first frame as background
    ret, first_frame = cap.read()
    if not ret:
        raise ValueError("Cannot read first frame")

    # Convert to grayscale
    background = cv2.cvtColor(first_frame, cv2.COLOR_BGR2GRAY).astype(np.float32)

    # OPTIMIZATION: Use list instead of pre-allocated array (faster)
    binary_frames = []

    # Reset to beginning
    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)

    frame_idx = 0
    while True:
        ret, frame = cap.read()
        if not ret:
            break

        # OPTIMIZATION: Only process every Nth frame (10x speedup)
        if frame_idx % sample_rate == 0:
            # Convert to grayscale
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY).astype(np.float32)

            # Compute absolute difference from background
            diff = np.abs(gray - background)

            # Threshold to create binary mask
            binary_mask = (diff > threshold).astype(np.uint8)

            # Store
            binary_frames.append(binary_mask)

        frame_idx += 1

    cap.release()

    # Convert list to array
    if binary_frames:
        binary_frames = np.array(binary_frames)
    else:
        binary_frames = np.zeros((0, height, width), dtype=np.uint8)

    return binary_frames, (height, width)


def motion_energy(binary_frames: np.ndarray,
                 roi_mask: Optional[np.ndarray] = None) -> np.ndarray:
    """
    Calculate motion energy for each frame within ROI.

    Port of Motion_Energy.m

    Args:
        binary_frames: NxHxW array of binary motion masks
        roi_mask: HxW binary mask defining ROI (if None, use full frame)

    Returns:
        N-length array of motion energy values (0-1 range)
    """
    n_frames, height, width = binary_frames.shape

    # Create ROI mask if not provided
    if roi_mask is None:
        roi_mask = np.ones((height, width), dtype=np.uint8)

    # Ensure ROI mask is binary
    roi_mask = (roi_mask > 0).astype(np.uint8)

    # Count pixels in ROI
    roi_pixel_count = np.sum(roi_mask)

    if roi_pixel_count == 0:
        return np.zeros(n_frames)

    # Calculate motion energy for each frame
    energy = np.zeros(n_frames)

    for i in range(n_frames):
        # Apply ROI mask to binary frame
        masked_motion = binary_frames[i] * roi_mask

        # Count active pixels in ROI
        active_pixels = np.sum(masked_motion)

        # Normalize by ROI size
        energy[i] = active_pixels / roi_pixel_count

    return energy


def create_roi_mask_from_rectangle(position: list,
                                   frame_shape: Tuple[int, int]) -> np.ndarray:
    """
    Create binary ROI mask from rectangle position.

    Args:
        position: [x, y, width, height] rectangle coordinates
        frame_shape: (height, width) of frame

    Returns:
        HxW binary mask
    """
    height, width = frame_shape
    mask = np.zeros((height, width), dtype=np.uint8)

    x, y, w, h = position
    x, y, w, h = int(x), int(y), int(w), int(h)

    # Ensure coordinates are within bounds
    x1 = max(0, min(x, width))
    y1 = max(0, min(y, height))
    x2 = max(0, min(x + w, width))
    y2 = max(0, min(y + h, height))

    # Fill rectangle region
    mask[y1:y2, x1:x2] = 1

    return mask


def classify_snippet_by_motion(video_path: str,
                               roi_chow_position: list,
                               roi_hfd_position: list,
                               threshold: int = 30,
                               min_energy: float = 0.1) -> int:
    """
    Classify a video snippet based on motion energy in ROIs.

    Port of classification logic from TheCrunchometerMasterApp.m

    Args:
        video_path: Path to video snippet
        roi_chow_position: [x, y, width, height] for Chow ROI
        roi_hfd_position: [x, y, width, height] for HFD ROI
        threshold: Background subtraction threshold
        min_energy: Minimum energy to consider as valid (default: 0.1)

    Returns:
        Label code: 0=Artifact, 1=Chow, 2=HFD, 3=Gnawing
    """
    # Extract binary motion frames
    binary_frames, (height, width) = mass_center_from_mp4_binary(video_path, threshold)

    # Create ROI masks
    mask_chow = create_roi_mask_from_rectangle(roi_chow_position, (height, width))
    mask_hfd = create_roi_mask_from_rectangle(roi_hfd_position, (height, width))

    # Calculate motion energy in each ROI
    energy_chow = motion_energy(binary_frames, mask_chow)
    energy_hfd = motion_energy(binary_frames, mask_hfd)

    # Average energy across all frames
    avg_chow = np.mean(energy_chow)
    avg_hfd = np.mean(energy_hfd)

    # Debug output
    import os
    snippet_name = os.path.basename(video_path)
    print(f"\n[CLASSIFY] {snippet_name}")
    print(f"  ROI CHOW: {roi_chow_position}")
    print(f"  ROI HFD:  {roi_hfd_position}")
    print(f"  Avg Energy CHOW: {avg_chow:.4f}")
    print(f"  Avg Energy HFD:  {avg_hfd:.4f}")
    print(f"  Threshold: {threshold}, Min Energy: {min_energy}")

    # Classification logic (from MATLAB lines 569-571)
    if avg_chow > avg_hfd:
        if avg_chow > min_energy:
            print(f"  → Decision: CHOW (chow={avg_chow:.4f} > hfd={avg_hfd:.4f})")
            return 1  # Chow
        else:
            print(f"  → Decision: ARTIFACT (chow={avg_chow:.4f} below min_energy={min_energy})")
            return 0  # Artifact (insufficient motion)
    else:
        if avg_hfd > min_energy:
            print(f"  → Decision: HFD (hfd={avg_hfd:.4f} > chow={avg_chow:.4f})")
            return 2  # HFD
        else:
            print(f"  → Decision: ARTIFACT (hfd={avg_hfd:.4f} below min_energy={min_energy})")
            return 0  # Artifact (insufficient motion)


if __name__ == "__main__":
    # Test
    import sys

    if len(sys.argv) < 4:
        print("Usage: python motion_energy.py <video> <chow_roi> <hfd_roi>")
        print("Example: python motion_energy.py snippet.mp4 '383,523,87,100' '658,523,87,100'")
        sys.exit(1)

    video = sys.argv[1]
    chow_roi = [float(x) for x in sys.argv[2].split(',')]
    hfd_roi = [float(x) for x in sys.argv[3].split(',')]

    label = classify_snippet_by_motion(video, chow_roi, hfd_roi)

    labels_map = {0: 'Artifact', 1: 'Chow', 2: 'HFD', 3: 'Gnawing'}
    print(f"Classification: {labels_map[label]} (code: {label})")
