% ========================================
% SCRIPT TO EXPORT SVM PARAMETERS
% Run this in MATLAB with your model loaded
% ========================================

% 1. Load your model
load('multiSVM_R4Saline.mat');

% 2. Show all variables to identify the SVM model
disp('=== Variables in file ===');
whos

% 3. PAUSE HERE - Look at the output above and identify which variable
%    is the SVM model (look for ClassificationSVM class)
%    Then update the line below with the correct variable name
%
%    Common names: Mdl, model, svmModel, classifier, trained_model, etc.

% CHANGE THIS LINE - Replace 'YourModelName' with the actual variable name:
% miModelo = YourModelName;  % ← UPDATE THIS!

% 4. Uncomment the lines below once you've identified the model name
% and updated the line above

% % Verify it's a Classification SVM
% if ~isa(miModelo, 'ClassificationSVM')
%     error('The model is not a ClassificationSVM. Check the variable name.');
% end
%
% % 5. Extract SVM parameters
% svm_params = struct();
%
% % Basic SVM parameters
% svm_params.SupportVectors = miModelo.SupportVectors;
% svm_params.Alpha = miModelo.Alpha;
% svm_params.Bias = miModelo.Bias;
%
% % Kernel information
% svm_params.KernelFunction = func2str(miModelo.KernelFunction);
% if isprop(miModelo, 'KernelScale')
%     svm_params.KernelScale = miModelo.KernelScale;
% end
% if isprop(miModelo, 'KernelOffset')
%     svm_params.KernelOffset = miModelo.KernelOffset;
% end
%
% % Regularization
% if isprop(miModelo, 'BoxConstraint')
%     svm_params.BoxConstraint = miModelo.BoxConstraint;
% end
%
% % Class information
% svm_params.ClassNames = miModelo.ClassNames;
%
% % Standardization (if used)
% if isprop(miModelo, 'Mu') && ~isempty(miModelo.Mu)
%     svm_params.Mu = miModelo.Mu;  % Mean for standardization
% end
% if isprop(miModelo, 'Sigma') && ~isempty(miModelo.Sigma)
%     svm_params.Sigma = miModelo.Sigma;  % Std for standardization
% end
%
% % Feature names (if exist)
% if isprop(miModelo, 'PredictorNames')
%     svm_params.PredictorNames = miModelo.PredictorNames;
% end
%
% % 6. Save parameters
% save('svm_params_exported.mat', 'svm_params', '-v7');
%
% % 7. Display summary
% fprintf('\n=== EXPORTED PARAMETERS ===\n');
% fprintf('Kernel: %s\n', svm_params.KernelFunction);
% fprintf('Support Vectors: %d x %d\n', size(svm_params.SupportVectors));
% fprintf('Alpha: %d x %d\n', size(svm_params.Alpha));
% fprintf('Bias: %.4f\n', svm_params.Bias);
% if isfield(svm_params, 'Mu')
%     fprintf('Standardization: YES (Mu and Sigma present)\n');
% else
%     fprintf('Standardization: NO\n');
% end
% fprintf('\nFile saved: svm_params_exported.mat (MATLAB 7.0 format)\n');
% fprintf('This file can be read by Python/scipy\n');

disp(' ');
disp('=== INSTRUCTIONS ===');
disp('1. Look at the "whos" output above');
disp('2. Find the variable with class "ClassificationSVM"');
disp('3. Edit this script and replace "YourModelName" with that variable name');
disp('4. Uncomment the code block (remove the % symbols)');
disp('5. Run the script again');
