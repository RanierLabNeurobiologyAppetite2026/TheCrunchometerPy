# Plan: Implementar SVM Method Usando Modelo ONNX de MATLAB

**Fecha:** 2026-02-03
**Objetivo:** Integrar modelo SVM entrenado en MATLAB mediante conversión a ONNX
**Viabilidad:** ✅ **Altamente Factible**

---

## ✅ Factibilidad Técnica

### ¿Es Posible?
**SÍ, completamente factible.** ONNX (Open Neural Network Exchange) es el formato estándar para interoperabilidad de modelos ML entre diferentes frameworks.

### Ventajas de ONNX:
- ✅ Compatible con MATLAB (desde R2020b)
- ✅ Compatible con Python (onnxruntime, onnx)
- ✅ Optimizado para inferencia rápida
- ✅ Formato neutral independiente del framework
- ✅ Soporta SVM y otros modelos tradicionales de ML

---

## 📋 Pasos de Implementación

### Fase 1: Exportar Modelo SVM desde MATLAB a ONNX

#### Opción A: Usando MATLAB R2020b o posterior

**En MATLAB:**
```matlab
% Cargar modelo SVM entrenado
load('svm_model.mat');  % Tu modelo SVM

% Exportar a ONNX
% Suponiendo que tu modelo se llama 'mdl'
exportONNXNetwork(mdl, 'svm_crunch_detector.onnx');

% O si es un clasificador SVM tradicional:
% Necesitas usar la función de conversión específica
% Verificar versión de MATLAB para función exacta
```

#### Opción B: Usando MATLAB con Deep Learning Toolbox

```matlab
% Si tu SVM está en un objeto fitcsvm o ClassificationSVM
svmModel = fitcsvm(X_train, Y_train, 'KernelFunction', 'rbf');

% Para exportar necesitas convertir a formato compatible
% MATLAB puede requerir pasos adicionales para SVM tradicional
```

#### Opción C: Alternativa - Exportar Parámetros del Modelo

Si MATLAB no exporta directamente a ONNX, exportar parámetros:
```matlab
% Exportar parámetros del modelo SVM
model_params = struct();
model_params.SupportVectors = mdl.SupportVectors;
model_params.Alpha = mdl.Alpha;
model_params.Bias = mdl.Bias;
model_params.KernelFunction = mdl.KernelFunction;
model_params.KernelScale = mdl.KernelScale;

% Guardar como .mat
save('svm_params.mat', 'model_params');

% Luego reconstruir en Python con sklearn
```

---

### Fase 2: Preparar Infraestructura Python para ONNX

#### Instalar Dependencias

```bash
# ONNX Runtime (inferencia rápida)
pip install onnxruntime --break-system-packages

# ONNX (manipulación de modelos)
pip install onnx --break-system-packages

# Scikit-learn (alternativa si no funciona ONNX)
pip install scikit-learn --break-system-packages
```

#### Verificar Modelo ONNX

```python
import onnx
import onnxruntime as ort

# Cargar y verificar modelo
model_path = "svm_crunch_detector.onnx"
onnx_model = onnx.load(model_path)
onnx.checker.check_model(onnx_model)

# Ver inputs/outputs del modelo
print("Inputs:", [input.name for input in onnx_model.graph.input])
print("Outputs:", [output.name for output in onnx_model.graph.output])
```

---

### Fase 3: Crear Clase SVMDetector en Python

#### Archivo Nuevo: `crunchometer/core/svm_detector.py`

```python
"""
SVM-based feeding event detector using ONNX model from MATLAB.
"""

import numpy as np
import onnxruntime as ort
from pathlib import Path
from typing import Tuple, Optional, List
import logging

logger = logging.getLogger(__name__)


class SVMDetector:
    """
    SVM-based detector for feeding events using ONNX model.

    The model was trained in MATLAB and exported to ONNX format.
    """

    def __init__(self,
                 model_path: str,
                 freq_band: Tuple[float, float] = (500, 950),
                 window_size: float = 0.1,
                 hop_size: float = 0.05):
        """
        Initialize SVM detector with ONNX model.

        Args:
            model_path: Path to ONNX model file
            freq_band: Frequency band for features (Hz)
            window_size: Window size for feature extraction (seconds)
            hop_size: Hop size for sliding window (seconds)
        """
        self.model_path = Path(model_path)
        self.freq_band = freq_band
        self.window_size = window_size
        self.hop_size = hop_size

        # Load ONNX model
        self._load_model()

    def _load_model(self):
        """Load ONNX model for inference."""
        if not self.model_path.exists():
            raise FileNotFoundError(f"ONNX model not found: {self.model_path}")

        try:
            # Create inference session
            self.session = ort.InferenceSession(
                str(self.model_path),
                providers=['CPUExecutionProvider']  # Use CPU (can add GPU if available)
            )

            # Get model metadata
            self.input_name = self.session.get_inputs()[0].name
            self.output_name = self.session.get_outputs()[0].name

            logger.info(f"Loaded ONNX SVM model from {self.model_path}")
            logger.info(f"Input: {self.input_name}, Output: {self.output_name}")

        except Exception as e:
            logger.error(f"Failed to load ONNX model: {e}")
            raise

    def extract_features(self,
                        spectrogram: np.ndarray,
                        freqs: np.ndarray,
                        times: np.ndarray) -> np.ndarray:
        """
        Extract features from spectrogram for SVM input.

        Must match the feature extraction used during MATLAB training.

        Args:
            spectrogram: Power spectrogram (dB scale)
            freqs: Frequency bins
            times: Time bins

        Returns:
            features: Feature matrix (n_windows, n_features)
        """
        # Find frequency band indices
        freq_mask = (freqs >= self.freq_band[0]) & (freqs <= self.freq_band[1])
        band_spec = spectrogram[freq_mask, :]

        # Extract features per time window
        # Common features for audio detection:
        # 1. Mean band power
        # 2. Max band power
        # 3. Std of band power
        # 4. Spectral centroid
        # 5. Spectral bandwidth

        features_list = []

        for i in range(band_spec.shape[1]):
            window_spec = band_spec[:, i]

            # Feature 1: Mean power in band
            mean_power = np.mean(window_spec)

            # Feature 2: Max power in band
            max_power = np.max(window_spec)

            # Feature 3: Std of power in band
            std_power = np.std(window_spec)

            # Feature 4: Spectral centroid (weighted mean frequency)
            freqs_band = freqs[freq_mask]
            power_linear = 10 ** (window_spec / 10)  # Convert dB to linear
            spectral_centroid = np.sum(freqs_band * power_linear) / np.sum(power_linear)

            # Feature 5: Spectral bandwidth
            spectral_bandwidth = np.sqrt(
                np.sum(((freqs_band - spectral_centroid) ** 2) * power_linear) / np.sum(power_linear)
            )

            # Combine features
            features = np.array([
                mean_power,
                max_power,
                std_power,
                spectral_centroid,
                spectral_bandwidth
            ])

            features_list.append(features)

        return np.array(features_list, dtype=np.float32)

    def predict(self, features: np.ndarray) -> np.ndarray:
        """
        Run SVM inference on features using ONNX model.

        Args:
            features: Feature matrix (n_samples, n_features)

        Returns:
            predictions: Binary predictions (0 or 1) for each sample
        """
        # Ensure correct data type
        features = features.astype(np.float32)

        # Run inference
        outputs = self.session.run(
            [self.output_name],
            {self.input_name: features}
        )

        predictions = outputs[0]

        return predictions

    def detect_events(self,
                     spectrogram: np.ndarray,
                     freqs: np.ndarray,
                     times: np.ndarray,
                     fs: float) -> List[Tuple[float, float]]:
        """
        Detect feeding events using SVM model.

        Args:
            spectrogram: Power spectrogram (dB scale)
            freqs: Frequency bins
            times: Time bins
            fs: Sampling rate

        Returns:
            events: List of (start_time, end_time) tuples
        """
        # Extract features
        features = self.extract_features(spectrogram, freqs, times)

        # Run SVM prediction
        predictions = self.predict(features)

        # Convert predictions to events (start/end times)
        events = self._predictions_to_events(predictions, times)

        return events

    def _predictions_to_events(self,
                               predictions: np.ndarray,
                               times: np.ndarray) -> List[Tuple[float, float]]:
        """
        Convert frame-by-frame predictions to event intervals.

        Args:
            predictions: Binary predictions per frame
            times: Time stamps per frame

        Returns:
            events: List of (start_time, end_time) tuples
        """
        events = []
        in_event = False
        start_time = None

        for i, pred in enumerate(predictions):
            if pred == 1 and not in_event:
                # Start of new event
                in_event = True
                start_time = times[i]
            elif pred == 0 and in_event:
                # End of event
                in_event = False
                end_time = times[i - 1]
                events.append((start_time, end_time))

        # Handle case where event extends to end
        if in_event:
            events.append((start_time, times[-1]))

        return events


class SVMDetectorFallback:
    """
    Fallback SVM detector using sklearn if ONNX fails.

    Requires loading SVM parameters from MATLAB .mat file.
    """

    def __init__(self, params_path: str):
        """Load SVM parameters from MATLAB export."""
        from scipy.io import loadmat
        from sklearn.svm import SVC

        # Load parameters
        mat_data = loadmat(params_path)
        params = mat_data['model_params']

        # Reconstruct SVM in sklearn
        self.model = SVC(
            kernel=str(params['KernelFunction'][0]),
            C=float(params['C'][0]) if 'C' in params else 1.0,
            gamma=float(params['KernelScale'][0]) if 'KernelScale' in params else 'scale'
        )

        # Set learned parameters
        self.model.support_vectors_ = params['SupportVectors']
        self.model.dual_coef_ = params['Alpha'].T
        self.model.intercept_ = params['Bias']

        logger.info("Loaded SVM from MATLAB parameters (sklearn fallback)")
```

---

### Fase 4: Integrar SVM en el Analyzer

#### Modificar: `crunchometer/core/analyzer.py`

```python
# Agregar import
from crunchometer.core.svm_detector import SVMDetector

class Crunchometer:
    def __init__(
        self,
        method: str = "threshold",  # Ahora puede ser "threshold", "svm", o "resnet"
        model_path: Optional[str] = None,  # Path to ONNX model
        threshold_db: float = -88.0,
        dynamic_threshold: bool = True,
        dynamic_std: float = 1.5,
        min_pause: float = 5.0,
        freq_band: Tuple[float, float] = (500, 950),
        session_duration: float = 7200.0,
    ):
        # Store parameters
        self.method = method
        self.model_path = model_path

        # Initialize detector based on method
        if method == "threshold":
            self.detector = FeedingDetector(
                threshold_db=threshold_db,
                dynamic_threshold=dynamic_threshold,
                dynamic_std=dynamic_std,
                min_pause=min_pause,
                freq_band=freq_band,
            )
        elif method == "svm":
            if model_path is None:
                raise ValueError("model_path required for SVM method")
            self.detector = SVMDetector(
                model_path=model_path,
                freq_band=freq_band
            )
        elif method == "resnet":
            # TODO: Implement ResNet detector
            raise NotImplementedError("ResNet method not yet implemented")
        else:
            raise ValueError(f"Unknown method: {method}")
```

---

### Fase 5: Modificar GUI para Usar SVM

#### Modificar: `crunchometer_gui_pyqt.py`

```python
def run_detection(self, show_dialog=True):
    """Run audio detection analysis."""
    if not self.audio_file:
        if show_dialog:
            QMessageBox.critical(self, "Error", "Please load an audio file first!")
        return

    try:
        # Get selected method
        method_text = self.combo_method.currentText()

        # Map UI text to method name
        method_map = {
            "Threshold Method": "threshold",
            "SVM Method": "svm",
            "ResNet Method": "resnet"
        }
        method = method_map.get(method_text, "threshold")

        self.log(f"Starting detection using {method} method...")

        # Create audio processor
        audio_processor = AudioProcessor(window_size=0.1, overlap=0.0, nfft=8192)

        # Determine parameters based on method
        if method == "threshold":
            # Threshold method parameters
            self.crunchometer = Crunchometer(
                method="threshold",
                threshold_db=self.spin_threshold.value() if not self.check_dynamic.isChecked() else -88.0,
                dynamic_threshold=self.check_dynamic.isChecked(),
                dynamic_std=self.spin_threshold.value() if self.check_dynamic.isChecked() else 1.5,
                min_pause=self.spin_pause.value(),
                session_duration=self.spin_session_duration.value()
            )
        elif method == "svm":
            # SVM method - use ONNX model
            model_path = Path(__file__).parent / "models" / "svm_crunch_detector.onnx"

            if not model_path.exists():
                QMessageBox.critical(
                    self,
                    "Error",
                    f"SVM model not found at {model_path}\n"
                    "Please place the ONNX model in the models/ directory"
                )
                return

            self.crunchometer = Crunchometer(
                method="svm",
                model_path=str(model_path),
                min_pause=self.spin_pause.value(),
                session_duration=self.spin_session_duration.value()
            )
        elif method == "resnet":
            QMessageBox.warning(
                self,
                "Not Implemented",
                "ResNet method is not yet implemented.\n"
                "Please use Threshold or SVM method."
            )
            return

        # Set audio processor
        self.crunchometer.audio_processor = audio_processor

        # Load and analyze
        self.log("Loading audio...")
        self.crunchometer.load_audio(self.audio_file)

        self.log(f"Detecting feeding events using {method} method...")
        self.crunchometer.detect_events()

        self.results = self.crunchometer.get_results()
        # ... rest of the function
```

---

### Fase 6: Estructura de Directorios

```
crunchometer_python/
├── crunchometer/
│   ├── core/
│   │   ├── detection.py          # Threshold detector (existente)
│   │   ├── svm_detector.py       # SVM detector (NUEVO)
│   │   ├── analyzer.py           # Modificado para soportar SVM
│   │   └── ...
│   └── ...
├── models/                        # NUEVO directorio
│   ├── svm_crunch_detector.onnx  # Modelo ONNX desde MATLAB
│   ├── README.md                  # Documentación del modelo
│   └── model_info.json            # Metadata del modelo
└── crunchometer_gui_pyqt.py      # Modificado
```

---

## 📝 Metadata del Modelo (models/model_info.json)

```json
{
  "model_name": "svm_crunch_detector",
  "version": "1.0",
  "format": "ONNX",
  "source": "MATLAB R2023a",
  "training_date": "2026-02-03",
  "input_features": [
    "mean_band_power",
    "max_band_power",
    "std_band_power",
    "spectral_centroid",
    "spectral_bandwidth"
  ],
  "input_shape": [null, 5],
  "output_shape": [null, 1],
  "frequency_band": [500, 950],
  "sampling_rate": 44100,
  "notes": "SVM model trained on labeled feeding events using RBF kernel"
}
```

---

## 🧪 Testing del Modelo ONNX

#### Script de Test: `test_svm_onnx.py`

```python
"""Test script for SVM ONNX model."""

import numpy as np
import onnxruntime as ort
from pathlib import Path

def test_onnx_model():
    """Test that ONNX model loads and runs."""
    model_path = "models/svm_crunch_detector.onnx"

    # Load model
    session = ort.InferenceSession(model_path)

    # Get input/output info
    input_name = session.get_inputs()[0].name
    output_name = session.get_outputs()[0].name
    input_shape = session.get_inputs()[0].shape

    print(f"Model loaded: {model_path}")
    print(f"Input: {input_name}, shape: {input_shape}")
    print(f"Output: {output_name}")

    # Create dummy input (batch_size=10, features=5)
    n_samples = 10
    n_features = 5
    dummy_input = np.random.randn(n_samples, n_features).astype(np.float32)

    # Run inference
    outputs = session.run([output_name], {input_name: dummy_input})
    predictions = outputs[0]

    print(f"\nTest inference successful!")
    print(f"Input shape: {dummy_input.shape}")
    print(f"Output shape: {predictions.shape}")
    print(f"Sample predictions: {predictions[:5]}")

    return True

if __name__ == "__main__":
    test_onnx_model()
```

---

## ⚠️ Consideraciones Importantes

### 1. Feature Extraction Consistency
**CRÍTICO:** El feature extraction en Python debe coincidir EXACTAMENTE con el usado en MATLAB durante el entrenamiento.

**Preguntas a responder:**
- ¿Qué features usaste para entrenar el SVM en MATLAB?
- ¿Qué preprocesamiento se aplicó (normalización, scaling)?
- ¿Qué ventana de tiempo se usó?
- ¿Qué banda de frecuencia?

### 2. Normalización/Scaling
Si normalizaste los features en MATLAB, necesitas:
```python
# Guardar los parámetros de normalización en MATLAB
mean_values = mean(X_train);
std_values = std(X_train);
save('normalization_params.mat', 'mean_values', 'std_values');

# Cargar y aplicar en Python
from scipy.io import loadmat
norm_params = loadmat('normalization_params.mat')
features_normalized = (features - norm_params['mean_values']) / norm_params['std_values']
```

### 3. MATLAB ONNX Export Versions
- **R2020b+**: Mejor soporte para ONNX
- **R2023a+**: Soporte mejorado para modelos tradicionales ML

Si tu versión de MATLAB no soporta export directo a ONNX, usa la **Opción C** (exportar parámetros y reconstruir en sklearn).

---

## 🎯 Plan de Acción Recomendado

### Paso 1: Preparación (Tu lado)
1. [ ] Verificar versión de MATLAB
2. [ ] Exportar modelo SVM a ONNX desde MATLAB
3. [ ] Documentar features usados para entrenamiento
4. [ ] Exportar parámetros de normalización (si aplica)
5. [ ] Proporcionar archivo .onnx

### Paso 2: Implementación (Código Python)
1. [ ] Crear `svm_detector.py` con clase SVMDetector
2. [ ] Implementar feature extraction (matching MATLAB)
3. [ ] Modificar `analyzer.py` para soportar método SVM
4. [ ] Modificar GUI `run_detection()` para usar SVM
5. [ ] Crear directorio `models/` y README

### Paso 3: Testing
1. [ ] Test carga de modelo ONNX
2. [ ] Test feature extraction
3. [ ] Test inferencia con datos reales
4. [ ] Comparar resultados con MATLAB (mismo audio)
5. [ ] Validar performance y accuracy

### Paso 4: Integración
1. [ ] Integrar en GUI
2. [ ] Manejar errores (modelo no encontrado, etc.)
3. [ ] Documentar uso
4. [ ] Crear guía de troubleshooting

---

## 📊 Alternativas si ONNX No Funciona

### Alternativa 1: Exportar Parámetros y Usar sklearn
```python
# Cargar parámetros de MATLAB y reconstruir SVM en Python
from sklearn.svm import SVC
from scipy.io import loadmat

params = loadmat('svm_params.mat')
svm = SVC(kernel='rbf')
svm.support_vectors_ = params['SupportVectors']
svm.dual_coef_ = params['Alpha'].T
svm.intercept_ = params['Bias']
```

### Alternativa 2: Re-entrenar en Python
Si tienes los datos de entrenamiento:
```python
from sklearn.svm import SVC

# Entrenar SVM en Python con mismos datos
svm = SVC(kernel='rbf', C=1.0, gamma='scale')
svm.fit(X_train, y_train)

# Guardar modelo
import joblib
joblib.dump(svm, 'svm_model.pkl')
```

---

## ✅ Resumen

**Viabilidad:** ✅ **MUY FACTIBLE**

**Ventajas de ONNX:**
- ✅ Estándar de industria
- ✅ Inferencia rápida
- ✅ Portabilidad entre frameworks
- ✅ No requiere re-entrenamiento

**Siguiente Paso:**
Proporcionar el modelo SVM exportado desde MATLAB en formato ONNX y documentación de features usados, y podemos implementar la integración completa.

---

**¿Necesitas ayuda con la exportación desde MATLAB o prefieres que prepare el código Python primero?**
