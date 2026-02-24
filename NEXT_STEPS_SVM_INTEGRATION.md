# Próximos Pasos: Integración del Modelo SVM

**Fecha:** 2026-02-03
**Problema:** No puedo leer el archivo .mat directamente porque el entorno no tiene scipy/h5py
**Solución:** Necesito que exportes los parámetros del modelo usando MATLAB

---

## 🎯 Lo que Necesito del Modelo SVM

Para integrar tu modelo SVM en Python, necesito conocer:

### Parámetros del Modelo:
1. **Support Vectors** - Los vectores de soporte (matriz)
2. **Alpha** - Coeficientes de los vectores de soporte
3. **Bias** - El término de sesgo/intercept
4. **Kernel Function** - Tipo de kernel usado (linear, rbf, polynomial, etc.)
5. **Kernel Parameters** - KernelScale, KernelOffset (si aplica)
6. **Box Constraint** - Parámetro de regularización C
7. **Class Names** - Nombres de las clases
8. **Standardization** - Mu y Sigma (si el modelo usa normalización)

### Información de Features:
1. **Feature Names** - Nombres de los features que usa el modelo
2. **Feature Extraction** - Cómo se extrajeron (banda de frecuencia, window size, etc.)
3. **Number of Features** - Cuántos features usa el modelo
4. **Audio Preprocessing** - Sampling rate, FFT size, etc.

---

## 📋 Opción 1: Exportar desde MATLAB (RECOMENDADO)

He creado un script MATLAB que te ayudará a exportar los parámetros.

### Pasos:

1. **Abre MATLAB** en tu computadora

2. **Copia el archivo** que creé:
   - Busca: `export_svm_params.m` (lo guardé en el workspace folder)
   - O usa el script de la guía: `GUIA_EXPORT_MATLAB_SVM.md` (líneas 88-157)

3. **Ejecuta el script:**
   ```matlab
   >> cd 'ruta/donde/está/el/script'
   >> export_svm_params
   ```

4. **Identifica el nombre del modelo:**
   - El script mostrará todas las variables con `whos`
   - Busca la variable con clase `ClassificationSVM`
   - Anota el nombre exacto

5. **Edita el script:**
   - Abre `export_svm_params.m`
   - Encuentra la línea: `% miModelo = YourModelName;`
   - Reemplaza `YourModelName` con el nombre real
   - Descomenta todo el bloque (quita los `%`)

6. **Ejecuta de nuevo:**
   ```matlab
   >> export_svm_params
   ```

7. **Comparte el archivo generado:**
   - Se creará: `svm_params_exported.mat` (formato MATLAB 7.0)
   - Este archivo SÍ lo puedo leer con scipy
   - Súbelo aquí

---

## 📋 Opción 2: Script Python en tu Máquina

Si tienes Python con scipy o h5py instalado en tu máquina:

1. **Descarga el script:**
   - Busca: `inspect_matlab_svm.py` (lo guardé en el workspace folder)

2. **Instala dependencias** (si no las tienes):
   ```bash
   pip install scipy
   # o
   pip install h5py
   ```

3. **Ejecuta el script:**
   ```bash
   python inspect_matlab_svm.py multiSVM_R4Saline.mat
   ```

4. **Comparte el resultado:**
   - Se generará: `multiSVM_R4Saline_info.json`
   - Súbelo aquí

---

## 📋 Opción 3: Información Manual

Si las opciones anteriores no funcionan, por favor dame esta información manualmente desde MATLAB:

```matlab
% En MATLAB, con tu modelo cargado:
load('multiSVM_R4Saline.mat');

% Reemplaza 'miModelo' con el nombre real de tu variable:
% whos  % ← Ejecuta esto primero para ver el nombre

% Una vez identificado el nombre, ejecuta:
disp('=== SVM MODEL INFO ===');
disp(['Kernel: ', func2str(miModelo.KernelFunction)]);
disp(['Support Vectors: ', mat2str(size(miModelo.SupportVectors))]);
disp(['Alpha: ', mat2str(size(miModelo.Alpha))]);
disp(['Bias: ', num2str(miModelo.Bias)]);
disp(['Class Names: ', strjoin(string(miModelo.ClassNames), ', ')]);

% Si tiene estandarización:
if ~isempty(miModelo.Mu)
    disp(['Mu (mean): ', mat2str(miModelo.Mu)]);
    disp(['Sigma (std): ', mat2str(miModelo.Sigma)]);
end

% Si tiene KernelScale:
if isprop(miModelo, 'KernelScale')
    disp(['KernelScale: ', num2str(miModelo.KernelScale)]);
end

% Feature names (si existen):
if isprop(miModelo, 'PredictorNames')
    disp('Feature Names:');
    disp(miModelo.PredictorNames);
end
```

Copia y pega el output aquí.

---

## 🔍 Información Adicional Importante

Además de los parámetros del modelo, necesito saber:

### 1. Features Usados para Entrenar

¿Qué features extrajiste del audio? Ejemplos:
- Mean band power
- Max band power
- Spectral centroid
- Spectral bandwidth
- Zero crossing rate
- MFCC coefficients
- RMS energy
- Etc.

### 2. Parámetros de Extracción de Features

- **Banda de frecuencia:** ¿500-950 Hz? ¿Otra?
- **Window size:** ¿0.1 segundos? ¿Otra?
- **Overlap:** ¿50%? ¿Otra?
- **Sampling rate:** ¿44100 Hz? ¿Otra?
- **FFT size:** ¿8192? ¿Otra?

### 3. Preprocesamiento

- ¿Normalizaste los features? (Z-score, min-max, etc.)
- ¿Aplicaste algún filtro al audio?
- ¿Usaste log-scale para el espectrograma?

---

## 📊 Ejemplo de Output Esperado

Cuando ejecutes el script de MATLAB correctamente, deberías ver algo así:

```
=== EXPORTED PARAMETERS ===
Kernel: rbf
Support Vectors: 250 x 5
Alpha: 250 x 1
Bias: -0.3456
Standardization: YES (Mu and Sigma present)

File saved: svm_params_exported.mat (MATLAB 7.0 format)
This file can be read by Python/scipy
```

---

## 🚀 Una Vez que Tenga los Parámetros

Con esa información podré:

1. ✅ Reconstruir el modelo SVM en Python usando sklearn
2. ✅ Implementar la extracción de features en `audio_processing.py`
3. ✅ Crear la clase `SVMDetector` en `crunchometer_gui_pyqt.py`
4. ✅ Integrar el método SVM en el Tab 2
5. ✅ Testear con audio real

---

## ❓ Preguntas Frecuentes

### ¿Por qué no puedes leer el .mat directamente?

El archivo que subiste es formato MATLAB 7.3 (HDF5), que requiere librerías especiales (h5py o scipy) que no están disponibles en este entorno y no puedo instalarlas debido a restricciones del sistema.

### ¿Qué formato de .mat SÍ puedes leer?

Archivos guardados con `-v7` o `-v7.3` en formato no-HDF5. Por eso el script de exportación usa:
```matlab
save('svm_params_exported.mat', 'svm_params', '-v7');
```

### ¿Puedo usar ONNX en lugar de exportar parámetros?

MATLAB no soporta export directo de SVM a ONNX (solo redes neuronales). La mejor opción es exportar los parámetros y reconstruir el SVM en Python.

---

## ✅ Checklist de Información Necesaria

Por favor proporciona:

- [ ] Support Vectors (matriz)
- [ ] Alpha coefficients
- [ ] Bias/Intercept
- [ ] Kernel type (linear, rbf, poly, etc.)
- [ ] Kernel parameters (scale, offset si aplica)
- [ ] Class names
- [ ] Standardization parameters (Mu, Sigma si aplica)
- [ ] Lista de features usados
- [ ] Parámetros de extracción (freq band, window, overlap, etc.)
- [ ] Sampling rate y FFT size
- [ ] Método de normalización (si aplica)

---

**Siguiente Paso:** Elige una de las 3 opciones y comparte la información del modelo.

Una vez que tenga los parámetros, podré implementar el SVM Method en el Tab 2 del Crunchometer.
