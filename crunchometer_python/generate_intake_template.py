#!/usr/bin/env python3
"""
Generate Intake Template
=========================
Scans an experiment folder for treatment group subfolders containing
Crunchometer .mat files (with Matrix_Data), and creates a pre-filled
Excel template with columns: Subject | Treatment | Intake_g.

The user only needs to fill in the Intake_g column.

Ported from Generate_Intake_Template.m (MATLAB)
Author: Benjamin Arroyo / AI Assistant (2026)
"""

import os
import sys
import numpy as np
import pandas as pd
from scipy.io import loadmat


def generate_intake_template(experiment_path: str) -> str:
    """
    Scan experiment folder and create intake template Excel file.

    Parameters
    ----------
    experiment_path : str
        Path to the experiment root folder containing treatment subfolders.

    Returns
    -------
    str
        Path to the generated Excel file.

    Raises
    ------
    FileNotFoundError
        If the experiment path does not exist.
    ValueError
        If no valid .mat files are found.
    """
    # Validate experiment path
    if not os.path.isdir(experiment_path):
        raise FileNotFoundError(f"Experiment folder not found: {experiment_path}")

    print("=" * 61)
    print("   INTAKE TEMPLATE GENERATOR")
    print("=" * 61)
    print(f"  Scanning: {experiment_path}\n")

    # Scan folder structure for treatment subfolders
    items = sorted(os.listdir(experiment_path))
    sub_folders = [
        d for d in items
        if os.path.isdir(os.path.join(experiment_path, d))
        and d not in ('.', '..', 'Results', '__pycache__')
    ]

    if not sub_folders:
        raise ValueError(f"No treatment group folders found in: {experiment_path}")

    # Build the template by scanning each treatment subfolder
    all_subjects = []
    all_treatments = []

    for treatment in sub_folders:
        treat_path = os.path.join(experiment_path, treatment)
        mat_files = sorted([
            f for f in os.listdir(treat_path)
            if f.endswith('.mat')
        ])

        for mat_file in mat_files:
            mat_path = os.path.join(treat_path, mat_file)

            # Verify this is a Crunchometer file (contains Matrix_Data)
            try:
                mat_contents = loadmat(mat_path, variable_names=['Matrix_Data'])
                if 'Matrix_Data' not in mat_contents:
                    print(f"  [SKIP] {treatment}/{mat_file} - No Matrix_Data found")
                    continue
            except Exception:
                print(f"  [SKIP] {treatment}/{mat_file} - Cannot read file")
                continue

            # Extract subject name (filename without extension)
            subject_name = os.path.splitext(mat_file)[0]
            all_subjects.append(subject_name)
            all_treatments.append(treatment)
            print(f"  [OK] {treatment} / {subject_name}")

    if not all_subjects:
        raise ValueError("No valid Crunchometer .mat files found in any group folder.")

    # Create the template DataFrame
    df = pd.DataFrame({
        'Subject': all_subjects,
        'Treatment': all_treatments,
        'Intake_g': [np.nan] * len(all_subjects)
    })

    # Save the template
    output_file = os.path.join(experiment_path, 'Manual_Intake_Template.xlsx')
    df.to_excel(output_file, sheet_name='Intake_Data', index=False)

    print(f"\n{'=' * 61}")
    print(f"  Template saved: {output_file}")
    print(f"  Subjects found: {len(all_subjects)}")
    print(f"  Groups found:   {len(sub_folders)} ({', '.join(sub_folders)})")
    print("=" * 61)
    print("\n  INSTRUCTIONS:")
    print("  1. Open the generated Excel file")
    print("  2. Fill in the Intake_g column with manual intake values")
    print("  3. Save and use as ground truth input for Group Analysis\n")

    return output_file


# Allow command-line usage: python generate_intake_template.py /path/to/experiment
if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Usage: python generate_intake_template.py <experiment_folder>")
        sys.exit(1)
    generate_intake_template(sys.argv[1])
