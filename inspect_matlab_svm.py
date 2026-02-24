#!/usr/bin/env python3
"""
Script to inspect MATLAB SVM model and export parameters to JSON
Run this on your local machine with scipy or h5py installed

Usage:
    python inspect_matlab_svm.py multiSVM_R4Saline.mat
"""

import sys
import json
import numpy as np

def try_scipy_loadmat(filepath):
    """Try loading with scipy.io.loadmat (for MATLAB < v7.3)"""
    try:
        from scipy.io import loadmat
        print("Using scipy.io.loadmat...")
        data = loadmat(filepath)
        return data, 'scipy'
    except ImportError:
        print("scipy not available")
        return None, None
    except Exception as e:
        print(f"scipy.io.loadmat failed: {e}")
        return None, None

def try_h5py(filepath):
    """Try loading with h5py (for MATLAB v7.3+)"""
    try:
        import h5py
        print("Using h5py for MATLAB v7.3 format...")
        f = h5py.File(filepath, 'r')
        return f, 'h5py'
    except ImportError:
        print("h5py not available")
        return None, None
    except Exception as e:
        print(f"h5py failed: {e}")
        return None, None

def inspect_matlab_file(filepath):
    """Inspect MATLAB file and extract SVM parameters"""

    # Try scipy first (for older .mat files)
    data, method = try_scipy_loadmat(filepath)

    # If scipy failed or not available, try h5py (for v7.3+)
    if data is None:
        data, method = try_h5py(filepath)

    if data is None:
        print("\nERROR: Could not load file. Install scipy or h5py:")
        print("  pip install scipy")
        print("  pip install h5py")
        return None

    print(f"\nSuccessfully loaded using {method}")
    print("\n" + "="*60)
    print("VARIABLES IN FILE:")
    print("="*60)

    svm_info = {}

    if method == 'scipy':
        # scipy.io.loadmat returns a dict
        for key in sorted(data.keys()):
            if not key.startswith('__'):
                value = data[key]
                print(f"\n{key}:")
                print(f"  Type: {type(value)}")
                print(f"  Shape: {getattr(value, 'shape', 'N/A')}")
                print(f"  Dtype: {getattr(value, 'dtype', 'N/A')}")

                # Check if it's a structured array (MATLAB object)
                if hasattr(value, 'dtype') and value.dtype.names:
                    print(f"  Fields: {value.dtype.names}")
                    svm_info[key] = extract_svm_params_scipy(value)

    elif method == 'h5py':
        # h5py returns a File object
        def print_h5_structure(name, obj):
            if isinstance(obj, h5py.Dataset):
                print(f"\n{name}:")
                print(f"  Type: Dataset")
                print(f"  Shape: {obj.shape}")
                print(f"  Dtype: {obj.dtype}")

        data.visititems(print_h5_structure)

        # Try to find and extract SVM model
        for key in data.keys():
            if not key.startswith('__'):
                svm_info[key] = extract_svm_params_h5py(data[key])

    return svm_info

def extract_svm_params_scipy(obj):
    """Extract SVM parameters from scipy loaded object"""
    params = {}

    if hasattr(obj, 'dtype') and obj.dtype.names:
        # It's a structured array
        obj_flat = obj[0, 0]  # Get the actual object

        for field in obj.dtype.names:
            try:
                value = obj_flat[field]
                params[field] = {
                    'shape': getattr(value, 'shape', 'N/A'),
                    'dtype': str(getattr(value, 'dtype', 'N/A')),
                    'sample': str(value) if value.size < 10 else f"Array of size {value.size}"
                }
            except:
                params[field] = "Could not extract"

    return params

def extract_svm_params_h5py(obj):
    """Extract SVM parameters from h5py object"""
    params = {}

    if isinstance(obj, h5py.Group):
        for key in obj.keys():
            if isinstance(obj[key], h5py.Dataset):
                params[key] = {
                    'shape': obj[key].shape,
                    'dtype': str(obj[key].dtype)
                }

    return params

if __name__ == '__main__':
    if len(sys.argv) < 2:
        print("Usage: python inspect_matlab_svm.py <path_to_mat_file>")
        sys.exit(1)

    filepath = sys.argv[1]
    print(f"Inspecting: {filepath}\n")

    svm_info = inspect_matlab_file(filepath)

    if svm_info:
        print("\n" + "="*60)
        print("SVM MODEL INFORMATION:")
        print("="*60)
        print(json.dumps(svm_info, indent=2, default=str))

        # Save to JSON
        output_file = filepath.replace('.mat', '_info.json')
        with open(output_file, 'w') as f:
            json.dump(svm_info, f, indent=2, default=str)
        print(f"\nInformation saved to: {output_file}")
