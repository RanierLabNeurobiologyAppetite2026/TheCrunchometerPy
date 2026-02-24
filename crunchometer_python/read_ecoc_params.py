#!/usr/bin/env python3
import sys
from scipy.io import loadmat
import numpy as np

filepath = sys.argv[1] if len(sys.argv) > 1 else 'ecoc_params_exported.mat'
print(f"Loading: {filepath}\n")

data = loadmat(filepath)
ecoc = data['ecoc_params']

# Handle different array structures
if ecoc.shape == (1, 1):
    ecoc = ecoc[0, 0]

print("="*70)
print("ECOC MODEL SUMMARY")
print("="*70)

# Classes
try:
    class_names = ecoc['ClassNames']
    if hasattr(class_names, 'flatten'):
        class_names = class_names.flatten()
    num_classes = ecoc['NumClasses']
    if hasattr(num_classes, 'item'):
        num_classes = int(num_classes.item())
    else:
        num_classes = int(num_classes)
    
    print(f"\nClasses ({num_classes}):")
    for i, name in enumerate(class_names):
        if isinstance(name, np.ndarray):
            name = str(name[0]) if len(name) > 0 else 'Unknown'
        print(f"  {i+1}. {name}")
except Exception as e:
    print(f"Error reading classes: {e}")

# Binary learners
try:
    num_learners = ecoc['NumBinaryLearners']
    if hasattr(num_learners, 'item'):
        num_learners = int(num_learners.item())
    else:
        num_learners = int(num_learners)
    
    binary_learners = ecoc['BinaryLearners']
    if hasattr(binary_learners, 'flatten'):
        binary_learners = binary_learners.flatten()
    
    print(f"\nNumber of Binary SVM Learners: {num_learners}")
    print("\n" + "="*70)
    print("BINARY SVM LEARNERS")
    print("="*70)
    
    for i in range(min(num_learners, len(binary_learners))):
        print(f"\n--- Learner {i+1} ---")
        
        learner = binary_learners[i]
        
        # Handle scalar vs array
        if learner.ndim == 0:
            learner = learner.item()
        elif learner.shape == (1, 1):
            learner = learner[0, 0]
        
        if not isinstance(learner, (dict, np.void)):
            print(f"  Unexpected type: {type(learner)}")
            continue
        
        # Extract SVM parameters
        try:
            sv = learner['SupportVectors'] if isinstance(learner, dict) else learner['SupportVectors'][0, 0]
            alpha = learner['Alpha'] if isinstance(learner, dict) else learner['Alpha'][0, 0]
            bias = learner['Bias'] if isinstance(learner, dict) else learner['Bias'][0, 0]
            
            if hasattr(bias, 'item'):
                bias = float(bias.item())
            
            print(f"  Support Vectors: {sv.shape[0]} x {sv.shape[1]}")
            print(f"  Alpha: {alpha.shape[0]} x {alpha.shape[1]}")
            print(f"  Bias: {bias:.6f}")
            
            # Kernel
            if 'KernelFunction' in learner:
                kernel = learner['KernelFunction']
                if isinstance(kernel, np.ndarray):
                    kernel = str(kernel) if kernel.size == 0 else str(kernel.flatten()[0])
                print(f"  Kernel: {kernel}")
            
            # KernelScale
            if 'KernelScale' in learner:
                ks = learner['KernelScale']
                if hasattr(ks, 'item'):
                    ks = float(ks.item())
                elif isinstance(ks, np.ndarray) and ks.size > 0:
                    ks = float(ks.flatten()[0])
                print(f"  KernelScale: {ks:.6f}")
            
            # Standardization
            if 'Mu' in learner:
                mu = learner['Mu']
                if isinstance(mu, np.ndarray) and mu.size > 0:
                    print(f"  Standardization: YES")
                    print(f"    Mu (first 3): {mu.flatten()[:3]}")
                    if 'Sigma' in learner:
                        sigma = learner['Sigma']
                        print(f"    Sigma (first 3): {sigma.flatten()[:3]}")
                else:
                    print(f"  Standardization: NO")
            else:
                print(f"  Standardization: NO")
                
        except Exception as e:
            print(f"  Error extracting learner data: {e}")
            
except Exception as e:
    print(f"Error reading learners: {e}")
    import traceback
    traceback.print_exc()

# Features
print("\n" + "="*70)
print("FEATURES")
print("="*70)

try:
    num_features = ecoc['NumFeatures']
    if hasattr(num_features, 'item'):
        num_features = int(num_features.item())
    else:
        num_features = int(num_features)
    print(f"\nNumber of Features: {num_features}")
except Exception as e:
    print(f"Error reading features: {e}")

print("\n" + "="*70)
print("SUCCESS!")
print("="*70)
