# Estructura Organizada de Carpetas - The Crunchometer

## Fecha: 2026-01-31

## Objetivo

Mantener los archivos organizados y evitar anidamiento de carpetas cuando se analizan múltiples videos.

---

## 📁 Estructura Recomendada

### Ejemplo 1: Proyecto CrunchometerRunexample

```
CrunchometerRunexample/
├── Audio_Data/
│   ├── testaudio.ogg
│   ├── mouse01.ogg
│   └── mouse02.ogg
│
├── Video_Data/
│   ├── testvideo.mp4      (o .mkv en Windows)
│   ├── mouse01.mp4
│   └── mouse02.mp4
│
├── Snippets_Threshold_testaudio/    ← Generado automáticamente
│   ├── Artifact/
│   │   └── testaudio_Snippet_001_withAudio.mp4
│   ├── Chow/
│   │   └── testaudio_Snippet_002_withAudio.mp4
│   ├── HFD/
│   └── Gnawing/
│
├── Snippets_Threshold_mouse01/      ← Otro experimento
│   ├── Artifact/
│   ├── Chow/
│   ├── HFD/
│   └── Gnawing/
│
└── Snippets_Threshold_mouse02/      ← Otro experimento
    ├── Artifact/
    ├── Chow/
    ├── HFD/
    └── Gnawing/
```

---

## 🎯 Ventajas de Esta Estructura

### ✅ Organización Clara
- Audio y video separados en carpetas dedicadas
- Todos los snippets al mismo nivel (fácil de encontrar)
- No hay anidamiento confuso

### ✅ Escalabilidad
- Puedes analizar múltiples videos sin desorden
- Cada experimento tiene su propia carpeta de snippets
- Fácil de navegar y comparar resultados

### ✅ Compatibilidad Multi-OS
- Funciona en Windows (.mkv), Mac (.mp4) y Linux
- Nombres consistentes entre plataformas

---

## ⚙️ Lógica Automática Implementada

### Regla 1: Video en carpeta que contiene "Video"
Si el video está en una carpeta cuyo nombre contiene "Video" (case-insensitive):

```python
# Ejemplos que activan Regla 1:
# Video path: /Users/ranier/Project/Video_Data/testvideo.mp4
# Snippets:   /Users/ranier/Project/Snippets_Threshold_testvideo/

# Video path: /Users/ranier/Project/Videos/testvideo.mp4
# Snippets:   /Users/ranier/Project/Snippets_Threshold_testvideo/

# Video path: /Users/ranier/Project/MyVideos/testvideo.mp4
# Snippets:   /Users/ranier/Project/Snippets_Threshold_testvideo/
```

**Resultado:** Snippets se crean al mismo nivel que la carpeta de video (un nivel arriba)

### Regla 2: Video en otra ubicación
Si el video NO está en `Video_Data/`:

```python
# Video path: /Users/ranier/Desktop/myvideo.mp4
# Snippets:   /Users/ranier/Desktop/Snippets_Threshold_myvideo/
```

**Resultado:** Snippets se crean junto al archivo de video

---

## 🔧 Archivos Modificados

### `full_pipeline.py` (líneas 88-112)
```python
# Determine output location based on video path
if video_path.parent.name == 'Video_Data':
    # Video is in Video_Data folder, go up one level
    snippets_base = video_path.parent.parent
    snippets_folder = snippets_base / snippets_folder_name
    gui_app.log(f"Video in Video_Data/ - snippets at parent level")
else:
    # Video is elsewhere, create snippets next to video file
    snippets_folder = video_path.parent / snippets_folder_name
```

### `snippet_maker.py` (líneas 38-53)
```python
if self.video_file.parent.name == 'Video_Data':
    # Video in Video_Data/ → create snippets at parent level
    self.output_folder = self.video_file.parent.parent / snippets_folder_name
else:
    # Video elsewhere → create snippets next to video
    self.output_folder = self.video_file.parent / snippets_folder_name
```

---

## 📝 Convenciones de Nombres

### Nombres de Archivos
- **Audio:** `{nombre}.ogg` (en `Audio_Data/`)
- **Video:** `{nombre}.mp4` o `{nombre}.mkv` (en `Video_Data/`)
- **Mismo nombre base:** `testaudio.ogg` ↔ `testvideo.mp4` (solo cambia extensión)

### Carpetas de Snippets
- **Threshold:** `Snippets_Threshold_{nombre}/`
- **SVM:** `Snippets_SVM_{nombre}/`
- **ResNet:** `Snippets_RTN_{nombre}/`

### Nombres de Snippets
Formato: `{VideoName}_Snippet_{###}_withAudio.mp4`

Ejemplos:
- `testvideo_Snippet_001_withAudio.mp4`
- `testvideo_Snippet_002_withAudio.mp4`
- `mouse01_Snippet_001_withAudio.mp4`

---

## 🚀 Cómo Usar

### Paso 1: Organiza tus archivos
```bash
mkdir -p CrunchometerRunexample/Audio_Data
mkdir -p CrunchometerRunexample/Video_Data

# Copia tus archivos
cp testaudio.ogg CrunchometerRunexample/Audio_Data/
cp testvideo.mp4 CrunchometerRunexample/Video_Data/
```

### Paso 2: Carga los archivos en la GUI
1. Tab 2: "Load Audio" → selecciona `Audio_Data/testaudio.ogg`
2. Tab 2: "Load Video" → selecciona `Video_Data/testvideo.mp4`

### Paso 3: Ejecuta el análisis
1. Tab 2: "RUN DETECTION"
2. Tab 3: Draw CHOW ROI
3. Tab 3: Draw HFD ROI
4. Tab 3: "🚀 RUN FULL PIPELINE"

### Paso 4: Revisa los resultados
Los snippets se crean automáticamente en:
```
CrunchometerRunexample/Snippets_Threshold_testvideo/
```

---

## 🗂️ Estructura Alternativa (Múltiples Experimentos)

Si tienes muchos experimentos, puedes organizar por fecha o sujeto:

```
CrunchometerProjects/
├── 2026-01-30_Experiment1/
│   ├── Audio_Data/
│   │   └── mouse01.ogg
│   ├── Video_Data/
│   │   └── mouse01.mp4
│   └── Snippets_Threshold_mouse01/
│
├── 2026-01-31_Experiment2/
│   ├── Audio_Data/
│   │   └── mouse02.ogg
│   ├── Video_Data/
│   │   └── mouse02.mp4
│   └── Snippets_Threshold_mouse02/
│
└── 2026-02-01_ControlGroup/
    ├── Audio_Data/
    │   ├── control01.ogg
    │   └── control02.ogg
    ├── Video_Data/
    │   ├── control01.mp4
    │   └── control02.mp4
    ├── Snippets_Threshold_control01/
    └── Snippets_Threshold_control02/
```

---

## ⚠️ Nota Importante

**La carpeta debe contener la palabra "Video" en su nombre** (mayúsculas o minúsculas) para que la lógica automática funcione.

✅ Correcto (todos estos funcionan):
- `Video_Data/`
- `video_data/`
- `VideoData/`
- `Videos/`
- `Video/`
- `MyVideos/`
- `RawVideo/`

❌ Incorrecto (no activa la lógica automática):
- `data/`
- `Movies/`
- `Recordings/`

Lo mismo aplica para carpetas de audio que contengan "Audio" en el nombre.

Si usas un nombre diferente (sin "Video"), los snippets se crearán junto al archivo de video (Regla 2).

---

## 🔍 Verificación

Para verificar que la estructura está correcta:

```bash
# En terminal:
cd CrunchometerRunexample
tree -L 2

# Deberías ver:
# .
# ├── Audio_Data
# │   └── testaudio.ogg
# ├── Video_Data
# │   └── testvideo.mp4
# └── Snippets_Threshold_testvideo  ← Generado automáticamente
#     ├── Artifact
#     ├── Chow
#     ├── HFD
#     └── Gnawing
```

---

## 💡 Tips

1. **Nombres consistentes:** Usa el mismo nombre base para audio y video
   - ✅ `mouse01.ogg` + `mouse01.mp4`
   - ❌ `audio_mouse01.ogg` + `video_m1.mp4`

2. **Evita espacios:** Usa guiones bajos en nombres de archivos
   - ✅ `test_video.mp4`
   - ❌ `test video.mp4`

3. **Múltiples análisis:** Si re-ejecutas el pipeline, la carpeta de snippets se limpia automáticamente

4. **Respaldo:** Los archivos `.mat` se guardan en el mismo directorio que el script Python por defecto

---

## 📊 Archivos de Resultados

Además de los snippets, se generan:

```
CrunchometerRunexample/
├── testvideo_short.mat              ← Resultados MATLAB
├── Snippets_Threshold_testvideo/    ← Snippets
│   └── ...
├── Audio_Data/
└── Video_Data/
```

El archivo `.mat` se guarda en el directorio de trabajo actual (donde ejecutas el script).

---

## ✅ Implementación Completa

Las modificaciones están activas en:
- ✅ `full_pipeline.py` - Determina ubicación de snippets
- ✅ `snippet_maker.py` - Crea carpetas en ubicación correcta

**¡Todo listo para usar!** 🎯
