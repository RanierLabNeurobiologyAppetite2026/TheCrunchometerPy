# Guía: Exportar Modelo SVM desde MATLAB

**Problema:** Error "Unrecognized function or variable 'mdl'"
**Solución:** Identificar correctamente el nombre y estructura del modelo

---

## 🔍 Paso 1: Identificar Tu Modelo

### Opción A: Verificar Contenido del Archivo .mat

**En MATLAB, ejecuta:**
```matlab
% Cargar el archivo y ver qué contiene
load('nombre_de_tu_archivo.mat');

% Ver todas las variables cargadas
whos

% Esto te mostrará algo como:
%   Name              Size            Bytes  Class
%   modeloSVM         1x1             12345  ClassificationSVM
%   X_train           100x10          8000   double
%   Y_train           100x1           800    double
```

**El modelo SVM probablemente se llama diferente** (ej: `modeloSVM`, `svmModel`, `classifier`, `trained_model`, etc.)

---

### Opción B: Ver Variables Sin Cargar

```matlab
% Ver qué hay dentro del .mat sin cargar
matInfo = whos('-file', 'nombre_de_tu_archivo.mat');

% Mostrar nombres de variables
for i = 1:length(matInfo)
    fprintf('Variable %d: %s (clase: %s)\n', i, matInfo(i).name, matInfo(i).class);
end
```

---

## 📋 Paso 2: Cargar Correctamente el Modelo

### Una vez identificado el nombre correcto:

```matlab
% Ejemplo si tu modelo se llama 'modeloSVM'
load('tu_archivo.mat', 'modeloSVM');

% Verificar que se cargó
disp(modeloSVM);

% Ver el tipo de modelo
class(modeloSVM)  % Debería ser 'ClassificationSVM' o similar
```

---

## 🔄 Paso 3: Exportar a ONNX

### Método 1: Export Directo (MATLAB R2020b+)

**IMPORTANTE:** MATLAB no soporta export directo de SVM tradicional a ONNX.
La función `exportONNXNetwork` es solo para **redes neuronales** (Deep Learning).

**Verificar versión de MATLAB:**
```matlab
version
```

**Si intentas exportar SVM tradicional:**
```matlab
% ESTO NO FUNCIONARÁ para SVM tradicional
exportONNXNetwork(modeloSVM, 'model.onnx');
% Error: First argument must be a network
```

---

### Método 2: Exportar Parámetros del SVM (RECOMENDADO)

Ya que MATLAB no exporta SVM directamente a ONNX, exporta los parámetros:

```matlab
% ========================================
% SCRIPT COMPLETO DE EXPORTACIÓN
% ========================================

% 1. Cargar modelo (ajusta el nombre)
load('tu_modelo_svm.mat');  % Carga todas las variables

% 2. Identificar el modelo SVM (ajusta 'modeloSVM' al nombre correcto)
% Ejemplos comunes: modeloSVM, svmModel, classifier, Mdl, trainedModel
miModelo = modeloSVM;  % CAMBIAR 'modeloSVM' por el nombre correcto

% 3. Verificar que es un SVM
if ~isa(miModelo, 'ClassificationSVM')
    error('El modelo no es un ClassificationSVM');
end

% 4. Extraer parámetros del modelo
svm_params = struct();

% Parámetros básicos del SVM
svm_params.SupportVectors = miModelo.SupportVectors;
svm_params.Alpha = miModelo.Alpha;
svm_params.Bias = miModelo.Bias;

% Información del kernel
svm_params.KernelFunction = func2str(miModelo.KernelFunction);
if isprop(miModelo, 'KernelScale')
    svm_params.KernelScale = miModelo.KernelScale;
end
if isprop(miModelo, 'KernelOffset')
    svm_params.KernelOffset = miModelo.KernelOffset;
end

% Parámetros de regularización
if isprop(miModelo, 'BoxConstraint')
    svm_params.BoxConstraint = miModelo.BoxConstraint;
end

% Información de las clases
svm_params.ClassNames = miModelo.ClassNames;

% Estandarización (si se usó)
if isprop(miModelo, 'Mu') && ~isempty(miModelo.Mu)
    svm_params.Mu = miModelo.Mu;  % Media para estandarización
end
if isprop(miModelo, 'Sigma') && ~isempty(miModelo.Sigma)
    svm_params.Sigma = miModelo.Sigma;  % Desv. estándar para estandarización
end

% Nombres de features (si existen)
if isprop(miModelo, 'PredictorNames')
    svm_params.PredictorNames = miModelo.PredictorNames;
end

% 5. Guardar parámetros
save('svm_params.mat', 'svm_params');

% 6. Mostrar resumen
fprintf('\n=== PARÁMETROS EXPORTADOS ===\n');
fprintf('Kernel: %s\n', svm_params.KernelFunction);
fprintf('Support Vectors: %d x %d\n', size(svm_params.SupportVectors));
fprintf('Alpha: %d x %d\n', size(svm_params.Alpha));
fprintf('Bias: %.4f\n', svm_params.Bias);
if isfield(svm_params, 'Mu')
    fprintf('Estandarización: SÍ (Mu y Sigma presentes)\n');
else
    fprintf('Estandarización: NO\n');
end
fprintf('\nArchivo guardado: svm_params.mat\n');
```

---

## 📊 Paso 4: Exportar Información de Features

**CRÍTICO:** También necesitas documentar qué features usaste para entrenar:

```matlab
% ========================================
% DOCUMENTAR FEATURES USADOS
% ========================================

% Crear estructura con información de features
feature_info = struct();

% AJUSTA ESTO según tu implementación
feature_info.names = {
    'mean_band_power',
    'max_band_power',
    'std_band_power',
    'spectral_centroid',
    'spectral_bandwidth'
};

% Parámetros de extracción de features
feature_info.freq_band = [500, 950];  % Hz
feature_info.window_size = 0.1;       % segundos
feature_info.overlap = 0.05;          % segundos
feature_info.fs = 44100;              % sampling rate
feature_info.nfft = 8192;             % FFT size

% Información adicional
feature_info.description = 'Features extraídos del espectrograma en banda 500-950 Hz';

% Guardar
save('feature_info.mat', 'feature_info');

fprintf('\nInformación de features guardada en: feature_info.mat\n');
```

---

## 🧪 Paso 5: Verificar Export (Prueba en MATLAB)

```matlab
% ========================================
% VERIFICAR EXPORTACIÓN
% ========================================

% Cargar parámetros exportados
clear all;
load('svm_params.mat');

% Verificar estructura
disp('Campos en svm_params:');
disp(fieldnames(svm_params));

% Verificar dimensiones
fprintf('\nDimensiones:\n');
fprintf('  Support Vectors: %s\n', mat2str(size(svm_params.SupportVectors)));
fprintf('  Alpha: %s\n', mat2str(size(svm_params.Alpha)));
fprintf('  Bias: %.6f\n', svm_params.Bias);

% Verificar kernel
fprintf('\nKernel Function: %s\n', svm_params.KernelFunction);
if isfield(svm_params, 'KernelScale')
    fprintf('Kernel Scale: %.6f\n', svm_params.KernelScale);
end
```

---

## 🔄 Paso 6: Alternativa - Usar saveLearnerForCoder

Si tu versión de MATLAB lo soporta (R2019a+):

```matlab
% Exportar modelo para uso en código generado
% Esto crea un archivo .mat más portable
saveLearnerForCoder(miModelo, 'svm_model_coder');

% Este archivo puede ser más fácil de reconstruir en Python
```

---

## 🐍 Paso 7: Reconstruir en Python

Una vez que tengas `svm_params.mat`, úsalo en Python:

```python
# ========================================
# RECONSTRUIR SVM EN PYTHON
# ========================================

import numpy as np
from scipy.io import loadmat
from sklearn.svm import SVC

# Cargar parámetros de MATLAB
mat_data = loadmat('svm_params.mat')
params = mat_data['svm_params'][0, 0]

# Extraer parámetros
support_vectors = params['SupportVectors']
alpha = params['Alpha'].flatten()
bias = params['Bias'][0, 0]
kernel = str(params['KernelFunction'][0])

# Crear SVM en sklearn
svm_model = SVC(kernel='rbf')  # Ajustar según tu kernel

# Asignar parámetros aprendidos
svm_model.support_vectors_ = support_vectors
svm_model.dual_coef_ = alpha.reshape(1, -1)
svm_model.intercept_ = np.array([bias])
svm_model._n_support = np.array([len(support_vectors)])

# Si hay estandarización
if 'Mu' in params.dtype.names:
    mu = params['Mu'].flatten()
    sigma = params['Sigma'].flatten()

    def predict_standardized(X):
        X_std = (X - mu) / sigma
        return svm_model.predict(X_std)

    # Usar predict_standardized para predicciones
else:
    # Usar directamente
    def predict_standardized(X):
        return svm_model.predict(X)

print("SVM reconstruido exitosamente!")
```

---

## 📝 Checklist de Exportación

### Antes de exportar:
- [ ] Identificar nombre correcto de la variable del modelo
- [ ] Verificar que es ClassificationSVM
- [ ] Verificar versión de MATLAB

### Durante exportación:
- [ ] Exportar parámetros del SVM (svm_params.mat)
- [ ] Exportar información de features (feature_info.mat)
- [ ] Exportar parámetros de normalización (si aplica)
- [ ] Verificar que los archivos se crearon correctamente

### Información a documentar:
- [ ] Lista exacta de features usados
- [ ] Banda de frecuencia
- [ ] Tamaño de ventana
- [ ] Sampling rate
- [ ] Si se aplicó normalización (media y desv. estándar)
- [ ] Kernel usado (RBF, linear, etc.)

---

## 🆘 Solución de Problemas Comunes

### Error: "Undefined function or variable"
**Causa:** El nombre de la variable es diferente
**Solución:** Usar `whos` para ver el nombre correcto

### Error: "Not a ClassificationSVM"
**Causa:** Cargaste la variable incorrecta
**Solución:** Verificar con `class(tuVariable)`

### Error: "Property does not exist"
**Causa:** Tu modelo no tiene esa propiedad
**Solución:** Comentar o verificar con `isprop(modelo, 'NombrePropiedad')`

### No sé qué features usé
**Solución:** Buscar en tu código de entrenamiento:
```matlab
% Buscar en tus scripts de entrenamiento
% Palabras clave: extract, feature, spectrogram, band
```

---

## ✅ Resumen de Archivos a Generar

Al finalizar deberías tener:

1. **svm_params.mat** - Parámetros del modelo SVM
2. **feature_info.mat** - Información de features
3. **ejemplo_audio.wav** - Audio de ejemplo para testing
4. **ejemplo_labels.mat** - Labels del ejemplo (opcional)

---

## 📧 Información para Compartir

Cuando tengas los archivos, comparte:

```
# Información del modelo SVM

Kernel: rbf
Support Vectors: [dimensiones]
Features usados:
  1. mean_band_power (500-950 Hz)
  2. max_band_power
  3. ...

Normalización: Sí/No
Si normalización:
  - Media: [valores]
  - Desv. Std: [valores]

Ventana: 0.1 seg
Overlap: 0.05 seg
Sampling rate: 44100 Hz
```

---

**Siguiente paso:** Una vez que identifiques el nombre correcto de tu modelo y ejecutes el script de exportación, avísame y puedo ayudarte a reconstruir el SVM en Python.
