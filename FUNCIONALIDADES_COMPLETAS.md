# 🐭 THE CRUNCHOMETER - FUNCIONALIDADES COMPLETAS

## ✅ TODO IMPLEMENTADO - Lista Completa

### 📋 TAB 1: Preprocessing
- ✅ Extracción de audio con ffmpeg
- ✅ Carga automática después de extracción
- ✅ Sugerencia inteligente de nombres de archivo
- ✅ Navegación automática a Tab 2

### 📋 TAB 2: Audio Detection
- ✅ Carga de archivos de audio
- ✅ Carga de archivos de video
- ✅ Detección con Threshold Method
- ✅ Threshold dinámico/fijo configurable
- ✅ Parámetros ajustables (Std Dev, Min Pause)
- ✅ Visualización de espectrograma
- ✅ Visualización de eventos detectados
- ✅ Corrección automática de nfft
- ✅ Actualización automática de Tab 4

### 📋 TAB 3: Snippets & ROIs ⭐ COMPLETO
- ✅ Carga automática de primer frame del video
- ✅ Dibujo interactivo de ROI CHOW (click y arrastra)
- ✅ Dibujo interactivo de ROI HFD (click y arrastra)
- ✅ Guardado automático de ROIs en JSON
- ✅ Carga automática de ROIs guardados
- ✅ Pipeline completo con tracking
- ✅ Clasificación de eventos por posición
- ✅ **📹 Snippet Maker** - Crear clips de video ⭐ NUEVO
- ✅ **👁️ Visual Validator** - Validación humana ⭐ NUEVO
- ✅ Log en tiempo real

### 📋 TAB 4: Results
- ✅ Visualización triple panel:
  - Panel 1: Potencia de frecuencia con umbral
  - Panel 2: Ethogram con colores por comportamiento
  - Panel 3: Gráfica de barras por categoría
- ✅ Tabla de métricas detalladas
- ✅ Exportación a Excel (.xlsx)
- ✅ Exportación a PNG (alta resolución)
- ✅ Actualización automática después de detección

### 📋 TAB 5: Trajectory Analysis
- ✅ Análisis con Kalman Filter
- ✅ Tracking frame por frame
- ✅ Visualización de trayectorias
- ✅ Integración con ROIs
- ✅ Plot estático de trayectorias
- ✅ Colores por tiempo

### 📋 TAB 6: License
- ✅ Información de citación
- ✅ Licencia MIT
- ✅ Créditos completos

---

## 🆕 NUEVAS FUNCIONALIDADES CRÍTICAS

### 📹 Snippet Maker (SnippetMakerAudio_Optimized)

**¿Qué hace?**
Crea clips de video individuales para cada evento de mordida detectado.

**Cómo usar:**
1. Tab 3 → Click "📹 Create Snippets"
2. Espera 1-5 minutos (depende del número de eventos)
3. Los clips se guardan en: `Snippets_[Method]_[Subject]/`
4. Organizados en carpetas: CHOW, HFD, Gnawing, Artifact

**Características:**
- ✅ Usa ffmpeg para extracción rápida
- ✅ Crea carpetas por categoría automáticamente
- ✅ Guarda metadata en JSON
- ✅ Padding configurable antes/después de evento
- ✅ Preserva audio sincronizado
- ✅ Formato MP4 optimizado

**Estructura de salida:**
```
Snippets_Threshold_R0/
├── Chow/
│   ├── R0_Snippet_1.mp4
│   ├── R0_Snippet_2.mp4
│   └── ...
├── HFD/
│   └── ...
├── Gnawing/
│   └── ...
├── Artifact/
│   └── ...
└── snippets_metadata.json
```

---

### 👁️ Visual Validator (TheCrunchometerMontage)

**¿Qué hace?**
Interfaz visual tipo "lightbox" para validación humana de mordidas detectadas.

**Cómo usar:**
1. Después de crear snippets, click "👁️ Visual Validator"
2. O: Launch independiente desde Tab 3
3. Selecciona carpeta de snippets si se solicita

**Características:**
- ✅ Vista en grilla con miniaturas
- ✅ 200+ snippets simultáneos
- ✅ Selección múltiple con checkboxes
- ✅ **Double-click** para reproducir video
- ✅ **Reclasificar** snippets arrastrando o clickeando botones
- ✅ Filtro por categoría
- ✅ Contador en tiempo real
- ✅ Tema oscuro profesional
- ✅ Auto-guardado al salir

**Interfaz:**
```
┌─────────────────────────────────────────────────┐
│ 🐭 THE CRUNCHOMETER | Visual Validator          │
│  [Category: CHOW ▼] [⟳] [17 Snippets] [SAVE]    │
├─────────────────────────────────────────────────┤
│  ┌──────┐ ┌──────┐ ┌──────┐ ┌──────┐ ┌──────┐  │
│  │ [img]│ │ [img]│ │ [img]│ │ [img]│ │ [img]│  │
│  │ 📹#1 │ │ 📹#2 │ │ 📹#3 │ │ 📹#4 │ │ 📹#5 │  │
│  │ [✓]  │ │ [ ]  │ │ [✓]  │ │ [ ]  │ │ [ ]  │  │
│  └──────┘ └──────┘ └──────┘ └──────┘ └──────┘  │
│  ... (scrollable)                                │
├─────────────────────────────────────────────────┤
│ RECLASSIFY SELECTED AS:                         │
│  [ARTIFACT] [CHOW] [HFD] [GNAWING]              │
└─────────────────────────────────────────────────┘
```

**Flujo de validación:**
1. Doble-click en snippet → Se reproduce en reproductor
2. ¿Es una mordida real? → Dejar en categoría actual
3. ¿Es artefacto/ruido? → Seleccionar + Click "ARTIFACT"
4. ¿Clasificación incorrecta? → Seleccionar + Click categoría correcta
5. Snippets se mueven automáticamente entre carpetas
6. Click "SAVE & EXIT" cuando termines

---

## 📊 FLUJO DE TRABAJO COMPLETO CON VALIDACIÓN

### Pipeline Completo (De inicio a fin)

```
PASO 1: EXTRACCIÓN
├─ Tab 1: Extract Audio from Video
└─ Audio se carga automáticamente

PASO 2: DETECCIÓN
├─ Tab 2: Load Video File
├─ Tab 2: RUN DETECTION
└─ Ver resultados preliminares

PASO 3: ROIs Y CLASIFICACIÓN
├─ Tab 3: Draw CHOW Zone
├─ Tab 3: Draw HFD Zone
└─ Tab 3: Run Complete Analysis

PASO 4: CREAR SNIPPETS ⭐
├─ Tab 3: Click "📹 Create Snippets"
├─ Espera 2-5 minutos
└─ Clips creados en carpetas por categoría

PASO 5: VALIDACIÓN HUMANA ⭐
├─ Tab 3: Click "👁️ Visual Validator"
├─ Revisa cada snippet (double-click para ver)
├─ Reclasifica si es necesario:
│  ├─ Artefactos → ARTIFACT
│  ├─ Mordidas Chow → CHOW
│  ├─ Mordidas HFD → HFD
│  └─ Gnawing → GNAWING
└─ Click "SAVE & EXIT"

PASO 6: ANÁLISIS FINAL
├─ Vuelve a Tab 3: Run Complete Analysis
│  (Ahora con snippets validados)
└─ Tab 4: Export Excel con clasificación validada

PASO 7 (Opcional): TRAYECTORIAS
├─ Tab 5: Run Trajectory Analysis
└─ Tab 5: Plot Static Trajectory
```

---

## 🎯 CASOS DE USO

### Caso 1: Solo Detección (Sin Validación)
```
1. Extract Audio
2. Run Detection
3. Export Excel
```
**Tiempo:** ~5 minutos

### Caso 2: Con ROIs (Sin Validación Visual)
```
1. Extract Audio
2. Run Detection
3. Draw ROIs
4. Run Complete Analysis
5. Export Excel
```
**Tiempo:** ~10 minutos

### Caso 3: Análisis Completo con Validación ⭐
```
1. Extract Audio
2. Load Video + Run Detection
3. Draw ROIs
4. Create Snippets
5. Visual Validator (human review)
6. Run Complete Analysis (with validated data)
7. Export Excel + Figures
8. (Optional) Trajectory Analysis
```
**Tiempo:** 15-30 minutos (incluye revisión humana)

---

## 🔧 DEPENDENCIAS NECESARIAS

### Python Packages
```bash
pip install PyQt6 qtpy scipy librosa scikit-learn soundfile \
            matplotlib pandas openpyxl opencv-python
```

### External Tools
```bash
# macOS
brew install ffmpeg

# Linux
sudo apt install ffmpeg

# Windows
# Download from: https://ffmpeg.org/download.html
```

---

## 💡 TIPS PROFESIONALES

### Para Snippet Creation:
1. **Crea snippets solo después de detección inicial**
   - Los snippets se basan en los eventos detectados
   - Si re-ejecutas detección, crea snippets nuevamente

2. **Usa nombres descriptivos**
   - Base name debería identificar experimento
   - Ej: "Rat05_Day3_Chow" → `Snippets_Threshold_Rat05/`

3. **Los snippets incluyen padding**
   - Default: 0.5 segundos antes y después
   - Ayuda a ver contexto del evento

### Para Visual Validation:
1. **Revisa categoría por categoría**
   - Empieza con la más poblada (usualmente CHOW)
   - Usa dropdown para cambiar entre categorías

2. **Double-click para verificar dudosos**
   - Si no estás seguro, reproduce el video
   - Mejor ser conservador (reclasificar a ARTIFACT)

3. **Selección múltiple para eficiencia**
   - Puedes seleccionar varios snippets similares
   - Reclasificar todos a la vez

4. **Los cambios son permanentes**
   - Los archivos se MUEVEN entre carpetas
   - No hay "undo" - ten cuidado

---

## 📈 MÉTRICAS DE CALIDAD

Después de validación humana, espera:

**Tasa de Artefactos típica:** 5-15%
- Más alto → Threshold muy sensible (aumentar Std Dev)
- Más bajo → Threshold muy estricto (reducir Std Dev)

**Distribución CHOW vs HFD:**
- Depende del diseño experimental
- Validación asegura clasificación correcta por posición

**Gnawing:**
- Típicamente <5% de eventos
- Diferente patrón acústico
- Importante diferenciar de mordidas reales

---

## 🆘 PREGUNTAS FRECUENTES

### "¿Necesito validar TODOS los snippets?"
No necesariamente. Puedes:
- Validar una muestra aleatoria
- Validar solo los dudosos (cerca del threshold)
- Validar completamente para máxima precisión

### "¿Qué hago si un snippet no se reproduce?"
- Verifica que ffmpeg esté instalado
- El snippet puede estar corrupto (elimínalo)
- Intenta abrir manualmente en VLC

### "¿Puedo reclasificar después de cerrar el validator?"
Sí, simplemente vuelve a abrir el Visual Validator:
- Tab 3 → "👁️ Visual Validator"
- Selecciona la carpeta de snippets
- Los cambios previos se conservan

### "¿Los snippets ocupan mucho espacio?"
Depende del número de eventos:
- ~1-5 MB por snippet
- 100 snippets ≈ 100-500 MB
- Puedes eliminar snippets después de validar

---

**Versión:** 2.0 Complete (PyQt6)
**Última actualización:** Enero 2026
**Estado:** ✅ TODAS LAS FUNCIONALIDADES IMPLEMENTADAS

**Incluyendo:**
- ✅ SnippetMakerAudio_Optimized (migrado)
- ✅ TheCrunchometerMontage (migrado)
- ✅ Todas las pestañas funcionales
- ✅ Pipeline completo de validación humana

---

## 🆕 FUNCIONALIDADES ADICIONALES IMPLEMENTADAS (Versión 2.1)

### 1. ✂️ Video Clipper (clipAndJoinVideo)

**Ubicación:** Tab 1 - Preprocessing

**¿Qué hace?**
Recorta y une segmentos de video con calidad visualmente sin pérdida (visually lossless).

**Cómo usar:**
1. Tab 1 → Click "✂️ Clip Video (Time Range)"
2. Selecciona el video fuente
3. Ingresa segmentos de tiempo (formato: START_SEC END_SEC)
   ```
   Ejemplo:
   10 20
   30 45
   60 90
   ```
4. Guarda el video resultante

**Características:**
- ✅ Calidad CRF 17 (visually lossless)
- ✅ Preserva audio original (stream copy)
- ✅ Usa concat demuxer para unir sin re-encoding
- ✅ Soporte multiplataforma (macOS, Linux, Windows)
- ✅ Detección automática de ffmpeg
- ✅ Validación de duración del video
- ✅ Limpieza automática de archivos temporales

**Casos de uso:**
- Remover períodos de inactividad de experimentos largos
- Crear videos de highlights con solo eventos de interés
- Unir múltiples sesiones en un solo archivo
- Preparar datos para análisis posterior

---

### 2. 📊 Ethogram Plot (ethogramPlot)

**Ubicación:** Tab 4 - Results

**¿Qué hace?**
Crea visualización tipo etograma con matriz actualizada del Montage (validación humana).

**Cómo usar:**
1. Completa el pipeline completo:
   - Tab 2 → Detectar eventos
   - Tab 3 → Crear snippets → Validar con Visual Validator
   - Tab 3 → Run Complete Analysis
2. Tab 4 → Click "📊 Plot Ethogram"
3. Guarda la figura

**Características:**
- ✅ Visualización vectorizada de comportamientos
- ✅ Colores personalizables por tipo:
  - Amarillo: Chow
  - Rojo: HFD
  - Negro: Gnawing
  - Verde: Grooming
  - Azul: Licks (opcional)
- ✅ Modo vector (comportamientos separados) o modo compacto
- ✅ Leyenda automática horizontal
- ✅ Gráfico acumulativo opcional
- ✅ Cálculo de métricas:
  - Número de eventos
  - Duración total
  - Duración promedio
  - Inter-event interval (ISI) promedio
  - Latencia al primer evento
- ✅ Exportación a PNG o PDF

**Métricas calculadas:**
```
Behavior    n_Events  TotalDuration_s  MeanDuration_s  MeanISI_s  Latency_1st_s
Chow             45           234.5           5.2          12.3          45.2
HFD              23           156.8           6.8          18.9         123.4
Chow+HFD         68           391.3           5.8          14.1          45.2
Gnawing          12            34.2           2.9           8.7         234.1
Artifact          3             4.5           1.5          23.4          89.3
```

---

### 3. 📊 Plot Interaction Results (Plot_Interaction_Results)

**Ubicación:** Tab 5 - Trajectory Analysis

**¿Qué hace?**
Crea visualización multi-panel para análisis de interacción con ROIs.

**Cómo usar:**
1. Tab 5 → Run Trajectory Analysis
2. Tab 5 → Click "📊 Plot Interaction Results"
3. Guarda la figura

**Características:**
- ✅ 7 paneles sincronizados:
  1. **General Interaction:** Etograma de interacción por ROI
  2. **Intensity (Dominant Only):** Píxeles de interacción solo cuando ROI es dominante
  3. **Velocity:** Velocidad global del ratón (px/frame)
  4. **Angle (Dominant Only):** Ángulo corporal solo cuando ROI es dominante
  5. **Eccentricity (Raw):** Excentricidad corporal completa sin filtros
  6. **Algorithm Feeding:** Detección de alimentación (stable + dominant)
  7. **Ground Truth:** Comparación con datos de Crunchometer (opcional)

- ✅ Colores consistentes por ROI
- ✅ Zoom sincronizado entre paneles
- ✅ Solo muestra ROI dominante en ciertos paneles (reduce ruido visual)
- ✅ Comparación automática con ground truth si está disponible

**Casos de uso:**
- Validar algoritmo de detección vs tracking visual
- Identificar patrones de alimentación por ROI
- Analizar velocidad y orientación durante alimentación
- Comparar detección acústica vs visual

---

### 4. 🔍 Explore Mouse Trajectory (explore_mouse_trajectory_FFmpeg_improved)

**Ubicación:** Tab 5 - Trajectory Analysis

**⭐ FUNCIONALIDAD MÁS IMPORTANTE ⭐**

**¿Qué hace?**
Interfaz interactiva completa para explorar trayectorias con video sincronizado.

**Cómo usar:**
1. Tab 5 → Run Trajectory Analysis
2. Tab 5 → Click "🔍 Explore Mouse Trajectory (Interactive)"
3. Se abre ventana independiente con:
   - Video con trayectoria superpuesta
   - Controles de reproducción
   - Múltiples plots sincronizados
   - Grabación con audio sincronizado

**Características:**

**Video Player:**
- ✅ Reproducción de múltiples videos concatenados
- ✅ Trayectoria superpuesta en tiempo real:
  - Trail history (rojo, transparente): todo el historial
  - Recent trail (cian, opaco): últimos 10 segundos
  - Marker actual (amarillo con borde negro)
- ✅ Overlay de elipse basada en eccentricity
  - Tamaño adaptativo según velocidad
  - Orientación según ángulo corporal
  - Color verde para visualización clara

**Controles de Reproducción:**
- ✅ Play/Pause
- ✅ Step forward/backward (1 frame)
- ✅ Fast forward/backward (100 frames)
- ✅ Slider sincronizado
- ✅ Auto-stop al final del video

**Plots Sincronizados:**
- ✅ Crunch Detection (con clasificación por tipo si disponible)
- ✅ Feeding Events (por ROI)
- ✅ Body Angles (por ROI, solo dominante)
- ✅ Eccentricity (completo, sin filtros)
- ✅ Velocity (global, px/frame)
- ✅ Cursores verticales sincronizados en todos los plots

**Grabación de Video:**
- ✅ Botón Record/Stop
- ✅ Graba toda la interfaz (video + plots)
- ✅ Audio sincronizado perfectamente con ffmpeg
- ✅ FPS adaptativo calculado automáticamente
- ✅ Auto-stop de reproducción al terminar grabación
- ✅ Limpieza automática de archivos temporales

**Adaptive Sensor Tracking:**
- ✅ Usa eccentricity para representar forma corporal
- ✅ Ajusta tamaño de elipse según velocidad
- ✅ Orientación basada en ángulos de ROI
- ✅ Visualización en tiempo real

**Información en Pantalla:**
- ✅ Nombre del archivo actual
- ✅ Tiempo en formato MM:SS.FF
- ✅ Número de frame local
- ✅ Sampling rate de audio

**Casos de uso:**
- Validación manual de detecciones
- Creación de videos para presentaciones
- Exploración interactiva de patrones de comportamiento
- Identificación de falsos positivos/negativos
- Generación de material suplementario para publicaciones
- Entrenamiento de nuevos usuarios
- Demostración del método Crunchometer

**Atajos de teclado:**
(Los controles están en botones en la interfaz)

**Requisitos:**
- ffmpeg instalado (para grabación con audio)
- opencv-python (para video playback)
- PyQt6 + qtpy (para interfaz)

---

## 📊 RESUMEN DE TODAS LAS FUNCIONALIDADES

### Tab 1: Preprocessing
1. Extracción de audio con ffmpeg
2. **✂️ Video Clipper** (recortar y unir segmentos)
3. Conversor de formato (placeholder)

### Tab 2: Audio Detection
1. Carga de audio/video
2. Detección con Threshold Method
3. Parámetros configurables
4. Visualización de resultados

### Tab 3: Snippets & ROIs
1. Dibujo interactivo de ROIs
2. **📹 Snippet Maker** (crear clips por evento)
3. **👁️ Visual Validator** (validación humana tipo montage)
4. Pipeline completo de análisis

### Tab 4: Results
1. Visualización multi-panel
2. Tabla de métricas
3. Exportación Excel/PNG
4. **📊 Ethogram Plot** (con matriz actualizada)

### Tab 5: Trajectory Analysis
1. Tracking con Kalman Filter
2. **📊 Plot Interaction Results** (7 paneles sincronizados)
3. **🔍 Explore Trajectory** (interfaz interactiva completa)

### Tab 6: License
1. Citación
2. Licencia MIT
3. Créditos

---

**Versión:** 2.1 Extended (PyQt6)
**Última actualización:** Enero 2026
**Estado:** ✅ TODAS LAS FUNCIONALIDADES MATLAB MIGRADAS

**Migración completa incluye:**
- ✅ SnippetMakerAudio_Optimized
- ✅ TheCrunchometerMontage
- ✅ clipAndJoinVideo
- ✅ ethogramPlot
- ✅ Plot_Interaction_Results
- ✅ explore_mouse_trajectory_FFmpeg_improved
- ✅ Todas las pestañas funcionales
- ✅ Pipeline completo end-to-end
