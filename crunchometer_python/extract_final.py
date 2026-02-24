#!/usr/bin/env python3
"""
Final extraction of ECOC SVM model with Beta coefficients
"""
from scipy.io import loadmat
import numpy as np
import json

filepath = 'ecoc_params_exported.mat'

print("Loading ECOC model...\n")
data = loadmat(filepath)
ecoc = data['ecoc_params'][0, 0]

print("="*70)
print("ECOC LINEAR SVM MODEL - FINAL EXTRACTION")
print("="*70)

# Classes
class_names = ecoc['ClassNames'].flatten()
num_classes = int(ecoc['NumClasses'][0, 0])
print(f"\nClasses ({num_classes}): {class_names}")

# Coding Matrix
coding_matrix = ecoc['CodingMatrix']
print(f"\nCoding Matrix ({coding_matrix.shape}):")
print(coding_matrix)

# Features
pred_names = ecoc['PredictorNames']
num_features = pred_names.size
print(f"\nNumber of Features: {num_features}")
print(f"Feature names: x1, x2, x3, ..., x{num_features}")

# Binary Learners
binary_learners = ecoc['BinaryLearners']
num_learners = int(ecoc['NumBinaryLearners'][0, 0])

print(f"\n" + "="*70)
print(f"BINARY LINEAR SVM LEARNERS ({num_learners})")
print("="*70)

model_data = {
    'model_type': 'ECOC',
    'num_classes': int(num_classes),
    'class_names': class_names.tolist(),
    'coding_matrix': coding_matrix.tolist(),
    'num_features': int(num_features),
    'num_learners': int(num_learners),
    'learners': []
}

for i in range(num_learners):
    print(f"\n{'='*70}")
    print(f"LEARNER {i+1}")
    print('='*70)

    # Get learner
    learner = binary_learners[0, i]
    if learner.shape == (1, 1):
        learner = learner[0, 0]

    learner_data = {}

    # Beta (linear coefficients)
    if 'Beta' in learner.dtype.names:
        beta = learner['Beta']
        if beta.shape == (1, 1):
            beta = beta[0, 0]
        print(f"✓ Beta (linear coefficients): {beta.shape}")
        print(f"  - Min: {beta.min():.6f}, Max: {beta.max():.6f}")
        print(f"  - Mean: {beta.mean():.6f}, Std: {beta.std():.6f}")
        print(f"  - Non-zero: {np.count_nonzero(beta)}/{beta.size}")
        learner_data['beta'] = beta.flatten().tolist()
    else:
        print("✗ Beta: NOT FOUND")
        beta = None

    # Bias
    bias = learner['Bias']
    if bias.shape == (1, 1):
        bias = bias[0, 0]
    if isinstance(bias, np.ndarray):
        bias = float(bias)
    print(f"✓ Bias: {bias:.6f}")
    learner_data['bias'] = float(bias)

    # Kernel Function
    kernel = learner['KernelFunction']
    if kernel.shape == (1, 1):
        kernel = kernel[0, 0]
    if isinstance(kernel, np.ndarray) and kernel.size > 0:
        kernel = str(kernel[0] if kernel.ndim > 0 else kernel)
    print(f"✓ Kernel: {kernel}")
    learner_data['kernel'] = str(kernel)

    # Kernel Scale
    ks = learner['KernelScale']
    if ks.shape == (1, 1):
        ks = ks[0, 0]
    if isinstance(ks, np.ndarray):
        ks = float(ks)
    print(f"✓ Kernel Scale: {ks:.6f}")
    learner_data['kernel_scale'] = float(ks)

    model_data['learners'].append(learner_data)

# Save to JSON
output_json = 'svm_model_data.json'
with open(output_json, 'w') as f:
    json.dump(model_data, f, indent=2)

print("\n" + "="*70)
print("EXTRACTION SUMMARY")
print("="*70)
print(f"✓ Model type: ECOC (Error-Correcting Output Codes)")
print(f"✓ Classes: {num_classes}")
print(f"✓ Binary Linear SVMs: {num_learners}")
print(f"✓ Features per SVM: {num_features}")
print(f"✓ Kernel type: linear")
print(f"✓ Total parameters extracted: {num_learners} x ({num_features} + 1 bias)")
print(f"\n✓ Model data saved to: svm_model_data.json")
print("="*70)

print("\n" + "="*70)
print("NEXT STEPS FOR INTEGRATION")
print("="*70)
print("1. ✓ Model parameters extracted successfully")
print("2. □ Implement ECOCClassifier in Python")
print("3. □ Implement feature extraction (4097 features)")
print("4. □ Integrate into Crunchometer GUI Tab 2")
print("5. □ Test with real audio data")
print("="*70)
