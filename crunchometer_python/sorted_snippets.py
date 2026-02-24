"""
Sorted Snippets Sync - Python port of sorted_snippets.m
Syncs user changes from Visual Validator back to detection matrix.

Author: Ranier Gutiérrez (Python Port)
"""

import numpy as np
from pathlib import Path
import re
from typing import List


def sorted_snippets(snippets_folder: str,
                   matrix_data: np.ndarray,
                   behaviors: List[str] = None) -> np.ndarray:
    """
    Synchronize snippet classifications back to detection matrix.

    Port of sorted_snippets.m

    After human validation in TheCrunchometerMontage/VisualValidator,
    snippets may have been moved between category folders.
    This function updates the matrix to reflect these changes.

    Args:
        snippets_folder: Path to snippets folder
        matrix_data: Nx6 detection matrix [start, end, duration, bins, power, label]
        behaviors: List of behavior names (default: ['Artifact', 'Chow', 'HFD', 'Gnawing'])

    Returns:
        Updated matrix with corrected labels (column 6)
    """
    if behaviors is None:
        behaviors = ['Artifact', 'Chow', 'HFD', 'Gnawing']

    snippets_path = Path(snippets_folder)

    if not snippets_path.exists():
        print(f"Warning: Snippets folder not found: {snippets_folder}")
        return matrix_data

    # Create a copy to modify
    updated_matrix = matrix_data.copy()

    # Behavior codes: 0=Artifact, 1=Chow, 2=HFD, 3=Gnawing
    behavior_codes = {
        'Artifact': 0,
        'Chow': 1,
        'HFD': 2,
        'Gnawing': 3
    }

    # Scan each behavior folder
    for behavior in behaviors:
        behavior_folder = snippets_path / behavior

        if not behavior_folder.exists():
            continue

        # Get code for this behavior
        behavior_code = behavior_codes.get(behavior, 0)

        # Find all snippet files in this folder (handles both formats)
        snippet_files = list(behavior_folder.glob('*Snippet_*.mp4'))

        for snippet_file in snippet_files:
            # Extract snippet index from filename
            # Pattern: Snippet_001.mp4 → index 1
            match = re.search(r'Snippet_(\d+)', snippet_file.name)

            if match:
                snippet_idx = int(match.group(1))

                # Update matrix (snippet index is 1-based, array is 0-based)
                array_idx = snippet_idx - 1

                if 0 <= array_idx < len(updated_matrix):
                    # Update label (column 5, 0-indexed = column 6 in MATLAB)
                    updated_matrix[array_idx, 5] = behavior_code

    print(f"Synchronized {len(updated_matrix)} events from {snippets_folder}")

    # Print summary of changes
    original_counts = {}
    updated_counts = {}

    for behavior, code in behavior_codes.items():
        original_counts[behavior] = np.sum(matrix_data[:, 5] == code)
        updated_counts[behavior] = np.sum(updated_matrix[:, 5] == code)

    print("\nLabel distribution:")
    print("Behavior      | Before | After | Change")
    print("-" * 45)
    for behavior in behaviors:
        before = original_counts[behavior]
        after = updated_counts[behavior]
        change = after - before
        change_str = f"+{change}" if change > 0 else str(change)
        print(f"{behavior:12} | {before:6} | {after:5} | {change_str:6}")

    return updated_matrix


if __name__ == "__main__":
    # Test
    import sys

    if len(sys.argv) < 2:
        print("Usage: python sorted_snippets.py <snippets_folder>")
        sys.exit(1)

    folder = sys.argv[1]

    # Create dummy matrix for testing
    dummy_matrix = np.array([
        [0, 1, 1, 10, -80, 1],
        [2, 3, 1, 10, -80, 1],
        [5, 6, 1, 10, -80, 2],
    ])

    updated = sorted_snippets(folder, dummy_matrix)
    print("\nUpdated matrix:")
    print(updated)
