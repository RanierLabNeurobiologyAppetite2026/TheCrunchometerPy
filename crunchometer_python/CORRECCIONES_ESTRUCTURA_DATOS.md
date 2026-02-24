# Correcciones de Estructura de Datos - The Crunchometer

## Fecha: 2026-01-31

## Problemas Encontrados y Solucionados

### 1. Error: `AttributeError: 'DetectionResult' object has no attribute 'matrix'`

**Causa raíz:**
El código intentaba acceder a `gui_app.results.detection.matrix`, pero `DetectionResult` NO tiene un atributo `.matrix`, solo tiene un **método** `.to_matrix()`.

**Estructura real de datos:**
```python
# crunchometer/core/detection.py
class DetectionResult:
    bouts: List[FeedingBout]  # Lista de eventos detectados
    threshold: float
    method: str
    parameters: dict

    def to_matrix(self) -> np.ndarray:
        """Convierte bouts a formato MATLAB Matrix_Data [N x 6]"""
        # Columns: [start, end, duration, event_count, power_db, label]
```

**Archivos corregidos:**

#### `full_pipeline.py`
```python
# ❌ ANTES (INCORRECTO):
detection_matrix = gui_app.results.detection.matrix.copy()
gui_app.results.detection.matrix = updated_matrix

# ✅ DESPUÉS (CORRECTO):
# Obtener matriz actual
current_matrix = gui_app.results.detection.to_matrix()

# Actualizar bouts directamente (no existe atributo matrix)
for i, bout in enumerate(gui_app.results.detection.bouts):
    if i < len(updated_matrix):
        bout.label = EventLabel(int(updated_matrix[i, 5]))
```

#### `crunchometer_gui_pyqt.py`
```python
# ❌ ANTES (línea 973):
matrix = detection.matrix

# ✅ DESPUÉS:
matrix = detection.to_matrix()

# ❌ ANTES (línea 1037):
'Matrix_Data': self.results.detection.matrix

# ✅ DESPUÉS:
'Matrix_Data': self.results.detection.to_matrix()
```

---

### 2. Formato de Nombres de Snippets Incorrecto

**Problema:**
El código buscaba archivos con patrón `Snippet_*.mp4`, pero el formato real es:
```
VideoName_Snippet_001_withAudio.mp4
VideoName_Snippet_002_withAudio.mp4
...
```

**Archivos corregidos:**

#### `full_pipeline.py` (línea 154)
```python
# ❌ ANTES:
snippet_files = list(Path(snippets_folder_created).glob('Snippet_*.mp4'))

# ✅ DESPUÉS:
snippet_files = list(Path(snippets_folder_created).glob('*Snippet_*.mp4'))
```

#### `sorted_snippets.py` (línea 65)
```python
# ❌ ANTES:
snippet_files = list(behavior_folder.glob('Snippet_*.mp4'))

# ✅ DESPUÉS:
snippet_files = list(behavior_folder.glob('*Snippet_*.mp4'))
```

---

### 3. Actualización de Labels en Bouts

**Problema:**
Como `DetectionResult` usa una lista de objetos `FeedingBout`, no se puede simplemente reemplazar una matriz. Hay que actualizar cada bout individualmente.

**Solución implementada:**
```python
# Importar EventLabel para conversión
from crunchometer.core.detection import EventLabel

# Actualizar cada bout
for snippet_num, label in new_labels.items():
    array_idx = snippet_num - 1  # Convert to 0-based
    if 0 <= array_idx < len(gui_app.results.detection.bouts):
        gui_app.results.detection.bouts[array_idx].label = EventLabel(label)
```

---

## Estructura de Datos Completa

### Jerarquía de objetos:
```
gui_app.results                          # CrunchometerResults
    ├─ .detection                        # DetectionResult
    │   ├─ .bouts                        # List[FeedingBout]
    │   │   └─ [0]                       # FeedingBout
    │   │       ├─ .start_time           # float
    │   │       ├─ .end_time             # float
    │   │       ├─ .duration             # float (property)
    │   │       ├─ .event_count          # int
    │   │       ├─ .power_db             # float
    │   │       └─ .label                # EventLabel (0-4)
    │   ├─ .threshold                    # float
    │   ├─ .method                       # str
    │   ├─ .to_matrix()                  # → np.ndarray [N x 6]
    │   └─ .to_dataframe()               # → pd.DataFrame
    ├─ .tracking                         # TrackingResult (opcional)
    ├─ .audio_path                       # str
    ├─ .video_path                       # str
    └─ .to_matrix()                      # Wrapper para .detection.to_matrix()
```

### EventLabel (Enum):
```python
class EventLabel(IntEnum):
    ARTIFACT = 0
    CHOW = 1
    HFD = 2
    GNAWING = 3
    GROOMING = 4
```

---

## Cómo Trabajar con Detecciones

### ✅ CORRECTO - Obtener matriz:
```python
matrix = gui_app.results.detection.to_matrix()
# o equivalente:
matrix = gui_app.results.to_matrix()
```

### ✅ CORRECTO - Actualizar labels:
```python
from crunchometer.core.detection import EventLabel

# Opción 1: Actualizar un bout específico
gui_app.results.detection.bouts[0].label = EventLabel.CHOW

# Opción 2: Actualizar desde matriz
matrix = gui_app.results.detection.to_matrix()
# ... modificar matriz ...
for i, bout in enumerate(gui_app.results.detection.bouts):
    bout.label = EventLabel(int(matrix[i, 5]))
```

### ❌ INCORRECTO:
```python
# Esto NO funciona:
matrix = gui_app.results.detection.matrix  # ❌ No existe
gui_app.results.detection.matrix = new_matrix  # ❌ No se puede asignar
```

---

## Archivos Modificados

1. ✅ `full_pipeline.py` - Corregido acceso a matriz y patrón de archivos
2. ✅ `sorted_snippets.py` - Corregido patrón de archivos
3. ✅ `crunchometer_gui_pyqt.py` - Corregido acceso a matriz (2 lugares)
4. ✅ `visual_validator.py` - Corregido previamente (QDialog bugs)

---

## Testing

Para verificar que las correcciones funcionan:

```bash
cd /Users/raniergutierrez/Library/CloudStorage/Dropbox/ClaudeCrunchometer/TheCrunchometerPy/crunchometer_python
python3 crunchometer_gui_pyqt.py
```

**Flujo de prueba:**
1. Tab 2: Cargar Audio + Video
2. Tab 2: RUN DETECTION (debe completar sin errores)
3. Tab 3: Draw CHOW ROI
4. Tab 3: Draw HFD ROI
5. Tab 3: Click "🚀 RUN FULL PIPELINE"
6. **Verificar:** Ya no debe aparecer `AttributeError: 'DetectionResult' object has no attribute 'matrix'`
7. **Verificar:** Los snippets se deben clasificar correctamente
8. Validar en el montage
9. Ver resultados en Tab 4

---

## Notas Técnicas

### ¿Por qué `to_matrix()` en lugar de `.matrix`?

El diseño orientado a objetos de la versión Python usa `FeedingBout` objects que son más flexibles que matrices puras. El método `to_matrix()` convierte dinámicamente los bouts a formato MATLAB cuando se necesita, pero internamente los datos se mantienen como objetos para mejor mantenibilidad.

**Ventajas:**
- ✅ Type safety (EventLabel es Enum, no int crudo)
- ✅ Propiedades calculadas (duration = end - start)
- ✅ Métodos convenientes (filter_by_label, get_metrics)
- ✅ Compatible con pandas DataFrames

**Compatibilidad MATLAB:**
Cuando se exporta a `.mat`, se llama automáticamente a `to_matrix()` para generar el formato esperado por MATLAB.
