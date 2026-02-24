#!/usr/bin/env python3
from scipy.io import loadmat
import numpy as np

data = loadmat('ecoc_params_exported.mat')
ecoc = data['ecoc_params'][0, 0]

print("="*70)
print("ECOC MODEL - COMPLETE EXTRACTION")
print("="*70)

# Classes
class_names = ecoc['ClassNames'].flatten()
num_classes = int(ecoc['NumClasses'][0, 0])
print(f"\nClasses ({num_classes}): {class_names}")

# Coding Matrix
coding_matrix = ecoc['CodingMatrix']
print(f"\nCoding Matrix:\n{coding_matrix}")

# Features
num_features = int(ecoc['NumFeatures'][0, 0])
pred_names = ecoc['PredictorNames']
print(f"\nNumber of Features: {num_features}")
print(f"PredictorNames shape: {pred_names.shape}")

if pred_names.size > 0:
    print(f"\nFirst 10 feature names:")
    for i in range(min(10, pred_names.size)):
        fname = pred_names.flatten()[i]
        if isinstance(fname, np.ndarray) and fname.size > 0:
            fname = fname[0] if hasattr(fname[0], '__str__') else str(fname)
        print(f"  {i+1}. {fname}")

# Binary Learners
binary_learners = ecoc['BinaryLearners']
num_learners = int(ecoc['NumBinaryLearners'][0, 0])

print(f"\n" + "="*70)
print(f"BINARY SVM LEARNERS ({num_learners})")
print("="*70)

for i in range(num_learners):
    print(f"\n{'='*70}")
    print(f"LEARNER {i+1}")
    print('='*70)
    
    # Get learner (unwrap from nested structure)
    learner = binary_learners[0, i]
    if learner.shape == (1, 1):
        learner = learner[0, 0]
    
    # Support Vectors
    sv = learner['SupportVectors']
    if sv.shape == (1, 1):
        sv = sv[0, 0]
    print(f"Support Vectors: {sv.shape}")
    print(f"  - Num support vectors: {sv.shape[0]}")
    print(f"  - Num features: {sv.shape[1]}")
    
    # Alpha
    alpha = learner['Alpha']
    if alpha.shape == (1, 1):
        alpha = alpha[0, 0]
    print(f"Alpha: {alpha.shape}")
    print(f"  - Non-zero alphas: {np.count_nonzero(alpha)}")
    print(f"  - Min: {alpha.min():.6f}, Max: {alpha.max():.6f}")
    
    # Bias
    bias = learner['Bias']
    if bias.shape == (1, 1):
        bias = bias[0, 0]
    if isinstance(bias, np.ndarray):
        bias = float(bias)
    print(f"Bias: {bias:.6f}")
    
    # Kernel Function
    kernel = learner['KernelFunction']
    if kernel.shape == (1, 1):
        kernel = kernel[0, 0]
    if isinstance(kernel, np.ndarray) and kernel.size > 0:
        kernel = str(kernel[0] if kernel.ndim > 0 else kernel)
    print(f"Kernel Function: {kernel}")
    
    # Kernel Scale
    ks = learner['KernelScale']
    if ks.shape == (1, 1):
        ks = ks[0, 0]
    if isinstance(ks, np.ndarray):
        ks = float(ks)
    print(f"Kernel Scale: {ks:.6f}")
    
    # Check for standardization
    if 'Mu' in learner.dtype.names:
        mu = learner['Mu']
        if mu.shape == (1, 1):
            mu = mu[0, 0]
        if isinstance(mu, np.ndarray) and mu.size > 0:
            print(f"\nStandardization: YES")
            print(f"  Mu shape: {mu.shape}")
            print(f"  Mu (first 5): {mu.flatten()[:5]}")
            
            if 'Sigma' in learner.dtype.names:
                sigma = learner['Sigma']
                if sigma.shape == (1, 1):
                    sigma = sigma[0, 0]
                print(f"  Sigma shape: {sigma.shape}")
                print(f"  Sigma (first 5): {sigma.flatten()[:5]}")
        else:
            print(f"\nStandardization: NO")
    else:
        print(f"\nStandardization: NO")

print("\n" + "="*70)
print("SUMMARY")
print("="*70)
print(f"✓ Model type: ECOC (Error-Correcting Output Codes)")
print(f"✓ Classes: {num_classes}")
print(f"✓ Binary SVMs: {num_learners}")
print(f"✓ Features: {num_features}")
print(f"✓ Kernel: {kernel}")
print(f"✓ All data extracted successfully!")
print("="*70)
