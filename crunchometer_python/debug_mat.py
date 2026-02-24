#!/usr/bin/env python3
from scipy.io import loadmat
import numpy as np

data = loadmat('ecoc_params_exported.mat')

print("Variables in file:")
for key in data.keys():
    if not key.startswith('__'):
        print(f"\n{key}:")
        print(f"  Type: {type(data[key])}")
        print(f"  Shape: {data[key].shape if hasattr(data[key], 'shape') else 'N/A'}")
        print(f"  Dtype: {data[key].dtype if hasattr(data[key], 'dtype') else 'N/A'}")

print("\n" + "="*70)
print("ecoc_params structure:")
print("="*70)

ecoc = data['ecoc_params']
print(f"Shape: {ecoc.shape}")
print(f"Dtype: {ecoc.dtype}")

if ecoc.dtype.names:
    print(f"\nField names: {ecoc.dtype.names}")
    
    for field in ecoc.dtype.names:
        print(f"\n{field}:")
        try:
            value = ecoc[field][0, 0]
            print(f"  Type: {type(value)}")
            print(f"  Shape: {value.shape if hasattr(value, 'shape') else 'N/A'}")
            if hasattr(value, 'dtype'):
                print(f"  Dtype: {value.dtype}")
                if value.dtype.names:
                    print(f"  Sub-fields: {value.dtype.names}")
        except Exception as e:
            print(f"  Error: {e}")

# Try to inspect BinaryLearners more deeply
print("\n" + "="*70)
print("BinaryLearners detailed inspection:")
print("="*70)

try:
    bl = ecoc['BinaryLearners'][0, 0]
    print(f"BinaryLearners type: {type(bl)}")
    print(f"BinaryLearners shape: {bl.shape}")
    print(f"BinaryLearners dtype: {bl.dtype}")
    
    if bl.size > 0:
        print(f"\nFirst element:")
        first = bl.flatten()[0]
        print(f"  Type: {type(first)}")
        print(f"  Shape: {first.shape if hasattr(first, 'shape') else 'N/A'}")
        if hasattr(first, 'dtype'):
            print(f"  Dtype: {first.dtype}")
            if first.dtype.names:
                print(f"  Fields: {first.dtype.names}")
                for fn in first.dtype.names:
                    try:
                        fval = first[fn]
                        print(f"    {fn}: shape={fval.shape if hasattr(fval, 'shape') else 'N/A'}")
                    except:
                        pass
except Exception as e:
    print(f"Error inspecting BinaryLearners: {e}")
    import traceback
    traceback.print_exc()
