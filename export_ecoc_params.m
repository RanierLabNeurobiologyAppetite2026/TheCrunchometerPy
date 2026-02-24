% ========================================
% SCRIPT TO EXPORT ECOC SVM PARAMETERS
% For ClassificationECOC models (multiclass SVM)
% ========================================

clc;
fprintf('=== ECOC MODEL PARAMETER EXTRACTION ===\n\n');

% 1. Load the model
load('multiSVM_R4Saline.mat');

% 2. Access the model
modelo = multiSVM_R4Saline;

% 3. Verify it's an ECOC model
if ~isa(modelo, 'ClassificationECOC')
    error('Model is not a ClassificationECOC. Check the variable name.');
end

fprintf('✓ Model loaded successfully\n');
fprintf('  Class: %s\n\n', class(modelo));

% 4. Extract ECOC structure
ecoc_params = struct();

% Class information
ecoc_params.ClassNames = modelo.ClassNames;
ecoc_params.NumClasses = numel(modelo.ClassNames);
fprintf('Classes (%d): ', ecoc_params.NumClasses);
for i = 1:ecoc_params.NumClasses
    fprintf('%s ', string(modelo.ClassNames(i)));
end
fprintf('\n\n');

% Coding matrix (how binary learners are combined)
ecoc_params.CodingMatrix = modelo.CodingMatrix;
fprintf('Coding Matrix: %d x %d\n', size(ecoc_params.CodingMatrix));

% Binary learners (the individual SVMs)
ecoc_params.NumBinaryLearners = numel(modelo.BinaryLearners);
fprintf('Number of Binary SVM Learners: %d\n\n', ecoc_params.NumBinaryLearners);

% Extract each binary SVM
ecoc_params.BinaryLearners = cell(1, ecoc_params.NumBinaryLearners);

fprintf('=== EXTRACTING BINARY SVMs ===\n');
for i = 1:ecoc_params.NumBinaryLearners
    svm = modelo.BinaryLearners{i};

    fprintf('\n--- Binary Learner %d ---\n', i);

    % Check if it's a compact model
    if isa(svm, 'ClassificationSVM') || isa(svm, 'classreg.learning.classif.CompactClassificationSVM')
        learner = struct();

        % Basic SVM parameters
        learner.SupportVectors = svm.SupportVectors;
        learner.Alpha = svm.Alpha;
        learner.Bias = svm.Bias;

        % For linear SVMs (compact models), extract Beta
        if isprop(svm, 'Beta')
            learner.Beta = svm.Beta;
            fprintf('  Beta (linear coefficients): %d x %d\n', size(learner.Beta));
        end

        fprintf('  Support Vectors: %d x %d\n', size(learner.SupportVectors));
        fprintf('  Alpha: %d x %d\n', size(learner.Alpha));
        fprintf('  Bias: %.6f\n', learner.Bias);

        % Kernel information - try different ways to access
        try
            % Try KernelParameters struct (for compact models)
            if isprop(svm, 'KernelParameters')
                kp = svm.KernelParameters;
                learner.KernelFunction = kp.Function;
                learner.KernelScale = kp.Scale;
                fprintf('  Kernel: %s\n', learner.KernelFunction);
                fprintf('  KernelScale: %.6f\n', learner.KernelScale);
            else
                % Try direct access (for full models)
                learner.KernelFunction = func2str(svm.KernelFunction);
                fprintf('  Kernel: %s\n', learner.KernelFunction);
            end
        catch
            learner.KernelFunction = 'unknown';
            fprintf('  Kernel: Could not extract\n');
        end

        % Try to get KernelScale if not already obtained
        if ~isfield(learner, 'KernelScale')
            try
                learner.KernelScale = svm.KernelScale;
                fprintf('  KernelScale: %.6f\n', learner.KernelScale);
            catch
                % KernelScale not available
            end
        end

        % Try to get KernelOffset
        try
            learner.KernelOffset = svm.KernelOffset;
            fprintf('  KernelOffset: %.6f\n', learner.KernelOffset);
        catch
            % KernelOffset not available
        end

        % Regularization - BoxConstraint
        try
            learner.BoxConstraint = svm.BoxConstraint;
            fprintf('  BoxConstraint: %.6f\n', learner.BoxConstraint);
        catch
            % BoxConstraint not available
        end

        % Standardization (if used)
        try
            if ~isempty(svm.Mu)
                learner.Mu = svm.Mu;
                learner.Sigma = svm.Sigma;
                fprintf('  Standardization: YES (Mu and Sigma present)\n');
                fprintf('  Mu size: %d\n', length(learner.Mu));
            else
                fprintf('  Standardization: NO\n');
            end
        catch
            fprintf('  Standardization: NO\n');
        end

        ecoc_params.BinaryLearners{i} = learner;
    else
        fprintf('  WARNING: Learner %d is not a SVM (%s)\n', i, class(svm));
        ecoc_params.BinaryLearners{i} = struct('Type', class(svm));
    end
end

% Feature information (if available)
if isprop(modelo, 'PredictorNames') && ~isempty(modelo.PredictorNames)
    ecoc_params.PredictorNames = modelo.PredictorNames;
    fprintf('\n\nFeature Names (%d):\n', length(ecoc_params.PredictorNames));
    for i = 1:min(10, length(ecoc_params.PredictorNames))
        fprintf('  %d. %s\n', i, ecoc_params.PredictorNames{i});
    end
    if length(ecoc_params.PredictorNames) > 10
        fprintf('  ... and %d more\n', length(ecoc_params.PredictorNames) - 10);
    end
end

% Get number of features from first SVM
if ~isempty(ecoc_params.BinaryLearners{1})
    ecoc_params.NumFeatures = size(ecoc_params.BinaryLearners{1}.SupportVectors, 2);
    fprintf('\nNumber of Features: %d\n', ecoc_params.NumFeatures);
end

% 5. Save parameters
save('ecoc_params_exported.mat', 'ecoc_params', '-v7');

fprintf('\n\n=== EXPORT COMPLETE ===\n');
fprintf('✓ File saved: ecoc_params_exported.mat (MATLAB 7.0 format)\n');
fprintf('✓ This file can be read by Python/scipy\n');
fprintf('✓ Contains %d binary SVM learners\n', ecoc_params.NumBinaryLearners);
fprintf('✓ For %d classes\n', ecoc_params.NumClasses);

fprintf('\n=== NEXT STEP ===\n');
fprintf('Upload "ecoc_params_exported.mat" to continue with Python integration\n\n');
