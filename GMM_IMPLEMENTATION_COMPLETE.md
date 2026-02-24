# Implementación Completa del Método GMM

## 📋 Resumen

Se implementó **completamente** el método GMM (Gaussian Mixture Model) como alternativa independiente al método Kalman para tracking de ratones en The Crunchometer.

**Estado:** ✅ **COMPLETO Y FUNCIONAL**

---

## 🎯 Dos Métodos Independientes

### **Método 1: Kalman** (Ya existía - CORREGIDO)
- Background Subtraction estático + Kalman Filter
- **Correcciones aplicadas:**
  - ✅ Ángulos ahora calculan orientación del cuerpo (no ángulo hacia ROI)
  - ✅ Filtro de estabilidad aplicado (NaN donde rolling std >= 1.2°)
  - ✅ Compatible con visualizaciones

### **Método 2: GMM** (NUEVO - IMPLEMENTADO)
- Gaussian Mixture Model adaptativo
- Aprende background dinámicamente (no necesita background estático)
- **SIN Kalman Filter** (GMM ya adapta el background)
- Mejor para videos con cambios de iluminación

---

## 🏗️ Arquitectura

```
INPUT: Video + Matrix_Data + ROIs
           ↓
    ┌──────┴──────┐
    │             │
MÉTODO 1      MÉTODO 2
Kalman          GMM
(BG Sub +     (Adaptive
 Kalman)       Learning)
    │             │
    └──────┬──────┘
           ↓
   TrackingResult (ESTRUCTURA COMÚN)
   ├─ centroids (N x 2)
   ├─ timestamps (N x 1)
   ├─ velocities (N x 1)
   ├─ eccentricity (N x 1)
   ├─ roi_pixels (N x n_rois)
   ├─ roi_interaction (N x n_rois)
   ├─ angles (N x n_rois)           ✅ Corregido
   └─ feeding_events (N x n_rois)
           ↓
    ┌──────┴──────┐
    │             │
Plot          Mouse
Interaction   Explorer
```

---

## 🔧 Implementación GMM

### Archivos Modificados

#### 1. `crunchometer/core/tracker.py`

**Parámetros GMM agregados:**
```python
gmm_learning_rate: float = 0.00005  # MATLAB default
gmm_num_gaussians: int = 3
gmm_initial_variance: float = 900.0  # 30*30 from MATLAB
gmm_background_ratio: float = 0.7
```

**Nuevo método: `_detect_mouse_gmm()`**
```python
def _detect_mouse_gmm(self, frame, gmm_detector, learning_rate):
    """
    Detect mouse using GMM background subtraction.
    MATLAB equivalent: vision.ForegroundDetector

    - Applies GMM with adaptive learning
    - Calculates same properties as Kalman method
    - Returns identical structure
    """
```

**Inicialización GMM:**
```python
if self.method == TrackingMethod.GMM:
    gmm_bg_subtractor = cv2.createBackgroundSubtractorMOG2(
        history=50,
        varThreshold=16,
        detectShadows=False
    )
    gmm_bg_subtractor.setVarInit(self.gmm_initial_variance)
    gmm_bg_subtractor.setBackgroundRatio(self.gmm_background_ratio)
```

**Loop de tracking bifurcado:**
```python
# Detection
if self.method == TrackingMethod.GMM:
    detection_props = self._detect_mouse_gmm(frame, gmm_bg_subtractor, learning_rate)
else:
    detection_props = self._detect_mouse_with_properties(frame)

# Position update
if self.method == TrackingMethod.GMM:
    # Use detection directly (no Kalman smoothing)
    position = np.array(detection) if detection else last_position
else:
    # Use Kalman filter
    position = kalman.predict_and_update(detection)
```

---

## 📊 Parámetros GMM

### Learning Rate (Tasa de Aprendizaje)
- **Default:** `0.00005` (MATLAB default)
- **Rango:** `0.00001 - 0.005`

**Efecto:**
- **Bajo (0.00001):** Background se actualiza MUY lento
  - ✅ Bueno para ratón quieto (eating, freezing)
  - ❌ Malo para cambios de iluminación
- **Alto (0.001+):** Background se actualiza rápido
  - ✅ Se adapta a cambios de luz
  - ❌ Ratón quieto desaparece del foreground

**Cuándo ajustar:**
- Ratón desaparece cuando está quieto → **REDUCIR** learning rate
- Muchos falsos positivos por luz → **AUMENTAR** learning rate

### Num Gaussians
- **Default:** `3`
- Número de gaussianas en el modelo GMM
- Más gaussianas = más complejo pero más robusto

### Initial Variance
- **Default:** `900.0` (30² de MATLAB)
- Varianza inicial del background model

### Background Ratio
- **Default:** `0.7`
- Proporción mínima de frames para considerar algo como background

---

## 🧪 Cómo Probar

### Opción 1: Script de Prueba

```bash
cd /ruta/a/TheCrunchometerPy

# Probar GMM
python test_gmm_tracker.py video.mp4

# Probar Kalman (para comparar)
python test_kalman_angles.py video.mp4
```

### Opción 2: Código Python

```python
from crunchometer.core.tracker import MouseTracker, TrackingMethod

# Método GMM
tracker_gmm = MouseTracker(
    method=TrackingMethod.GMM,
    gmm_learning_rate=0.00005,
    min_area=120
)

tracker_gmm.load_video("video.mp4")
# GMM NO necesita generate_background() - aprende solo
tracker_gmm.add_roi_from_rect("chow", 100, 100, 150, 150)
tracker_gmm.add_roi_from_rect("hfd", 300, 100, 150, 150)

results_gmm = tracker_gmm.track()

# Método Kalman (para comparar)
tracker_kalman = MouseTracker(
    method=TrackingMethod.KALMAN,
    threshold=60,
    min_area=120
)

tracker_kalman.load_video("video.mp4")
tracker_kalman.generate_background()  # Kalman SÍ necesita background
tracker_kalman.add_roi_from_rect("chow", 100, 100, 150, 150)
tracker_kalman.add_roi_from_rect("hfd", 300, 100, 150, 150)

results_kalman = tracker_kalman.track()

# Ambos generan la misma estructura
assert results_gmm.angles.shape == results_kalman.angles.shape
```

### Opción 3: GUI PyQt

1. Tab 5 → Seleccionar método "GMM"
2. Run Trajectory
3. Plot Interaction Results
4. Explore Mouse Trajectory

**Verifica que:**
- ✅ Ángulos se muestran como puntos dispersos (no línea)
- ✅ Estructura idéntica a Kalman
- ✅ Compatible con todas las visualizaciones

---

## 📈 GMM vs Kalman - Cuándo Usar Cada Uno

### Usa **GMM** cuando:
- ✅ Video tiene cambios de iluminación (día/noche, luces que prenden/apagan)
- ✅ Background cambia durante el video (objetos que se mueven)
- ✅ Quieres que el sistema aprenda automáticamente
- ✅ No tienes un background estático claro

### Usa **Kalman** cuando:
- ✅ Background es estático durante todo el video
- ✅ Iluminación es constante
- ✅ Quieres suavizado adicional (Kalman filter)
- ✅ Sabes que el método funciona bien para tus videos

### Diferencias Técnicas

| Aspecto | Kalman | GMM |
|---------|--------|-----|
| Background | Estático (mediana frames) | Adaptativo (aprende) |
| Smoothing | Kalman Filter | Ninguno (directo) |
| Iluminación | Sensible a cambios | Robusto a cambios |
| Inicialización | Necesita `generate_background()` | No necesita |
| Learning | No aprende | Aprende continuamente |
| MATLAB equiv | Analyze_Interaction_Visualv3_Kalman.m | Analyze_Interaction_Visualv8_TunableGMM.m |

---

## ✅ Validación Completa

### Estructura Generada (Ambos Métodos)

```python
results.centroids        # (N, 2) - Posiciones X,Y
results.timestamps       # (N,)   - Tiempo en segundos
results.velocities       # (N,)   - Velocidad px/frame
results.eccentricity     # (N,)   - Elongación del cuerpo
results.roi_pixels       # (N, n_rois) - Píxeles blancos por ROI
results.roi_interaction  # (N, n_rois) - Bool: ratón en ROI
results.angles           # (N, n_rois) - Orientación del cuerpo (con NaN)
results.feeding_events   # (N, n_rois) - Eventos de feeding detectados
```

**Todas las métricas son idénticas en estructura entre GMM y Kalman.**

### Ángulos Corregidos (Ambos Métodos)

✅ **Orientación del cuerpo hacia cada ROI:**
- Se calculan los tips del eje mayor (cabeza y cola)
- Para cada ROI, se determina cuál tip está más cerca (cabeza)
- Se calcula ángulo de cola → cabeza (orientación)
- Valores en grados: -180° a 180°

✅ **Filtro de estabilidad:**
- Rolling std con ventana de 10 frames
- Ángulos con std >= 1.2° se ponen en NaN
- Solo se muestran ángulos estables en gráficos

### Visualizaciones Compatibles

✅ **Plot Interaction Results:**
- Muestra 6 gráficas completas
- Ángulos como puntos dispersos (color según ROI dominante)
- Funciona idénticamente con GMM y Kalman

✅ **Mouse Trajectory Explorer:**
- Ángulos como puntos (no líneas)
- Velocity auto-ajustable
- Funciona idénticamente con GMM y Kalman

---

## 🐛 Troubleshooting

### GMM: Ratón desaparece cuando está quieto
**Causa:** Learning rate demasiado alto (background "aprende" al ratón)
**Solución:**
```python
tracker = MouseTracker(
    method=TrackingMethod.GMM,
    gmm_learning_rate=0.00001  # Reducir (era 0.00005)
)
```

### GMM: Muchos falsos positivos
**Causa:** Learning rate demasiado bajo o min_area muy pequeño
**Solución:**
```python
tracker = MouseTracker(
    method=TrackingMethod.GMM,
    gmm_learning_rate=0.0001,  # Aumentar
    min_area=200  # Aumentar área mínima
)
```

### Kalman vs GMM dan resultados muy diferentes
**Normal:** Son métodos diferentes con filosofías distintas
- GMM se adapta continuamente
- Kalman usa background fijo

**Recomendación:** Prueba ambos y elige el que funcione mejor para tu video específico.

---

## 📝 Resumen de Cambios

### Archivos Creados
1. ✅ `test_gmm_tracker.py` - Script de prueba GMM
2. ✅ `GMM_IMPLEMENTATION_COMPLETE.md` - Esta documentación

### Archivos Modificados
1. ✅ `crunchometer/core/tracker.py`
   - Parámetros GMM agregados al constructor
   - Método `_detect_mouse_gmm()` implementado
   - Loop de tracking bifurcado (GMM vs Kalman)
   - Parámetros method-specific en resultados

2. ✅ `crunchometer/core/tracker.py` (Kalman)
   - Cálculo de ángulos corregido
   - Filtro de estabilidad aplicado

3. ✅ `plot_interaction_results.py`
   - Plot de ángulos mejorado (solo ROI dominante)

4. ✅ `explore_trajectory.py`
   - Ángulos como puntos (no líneas)
   - Velocity auto-ajustable

---

## 🎉 Conclusión

**El método GMM está completamente implementado y funcional.**

✅ Genera la misma estructura que Kalman (compatible con todas las visualizaciones)
✅ Los ángulos están corregidos en AMBOS métodos
✅ Todo funciona con Plot Interaction y Mouse Explorer
✅ Código documentado y con tests

**Puedes usar GMM y Kalman indistintamente según las necesidades de tu video.**

---

## 📚 Referencias

- MATLAB Original: `Analyze_Interaction_Visualv8_TunableGMM.m`
- OpenCV GMM: `cv2.createBackgroundSubtractorMOG2()`
- Paper: "Improved adaptive Gaussian mixture model for background subtraction" (Zivkovic, 2004)
