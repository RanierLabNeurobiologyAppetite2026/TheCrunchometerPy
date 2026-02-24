# Instalación y Uso - The Crunchometer PyQt6

## Instalación Rápida (macOS)

### 1. Instalar PyQt6 y qtpy

```bash
pip3 install PyQt6 qtpy
```

O si usas Homebrew Python:

```bash
/opt/homebrew/bin/python3 -m pip install PyQt6 qtpy
```

### 2. Verificar que tienes las dependencias

```bash
cd crunchometer_python
pip3 install -r requirements.txt
```

Si necesitas instalar dependencias adicionales:

```bash
pip3 install scipy librosa scikit-learn soundfile matplotlib pandas openpyxl
```

## 🎯 Ejecutar la Aplicación

```bash
cd crunchometer_python
python3 crunchometer_gui_pyqt.py
```

O con la ruta completa (ajusta la ruta a tu instalación):

```bash
/opt/homebrew/bin/python3 /ruta/a/TheCrunchometerPy/crunchometer_python/crunchometer_gui_pyqt.py
```

## ✅ Quick Test

Una vez que la aplicación se abra:

1. Ve a **Tab 2: Audio Detection**
2. Click "Load Audio File" → selecciona `extracted_audio.wav` (si ya lo tienes)
3. Click "▶ RUN DETECTION"
4. Deberías ver el espectrograma y los eventos detectados

## 🎬 Flujo de Trabajo Completo

### Opción A: Si tienes solo video

1. **Tab 1: Preprocessing**
   - Click "🎵 Extract Audio from Video"
   - Selecciona tu archivo MP4
   - Guarda el audio como .wav

2. **Tab 2: Audio Detection**
   - Load el archivo .wav que acabas de crear
   - Ajusta parámetros si es necesario
   - Click "▶ RUN DETECTION"

3. **Tab 4: Results**
   - Click "📊 Show Metrics Table" para ver estadísticas
   - Click "📊 Export Excel" para exportar resultados

### Opción B: Si ya tienes audio extraído

1. **Tab 2: Audio Detection**
   - Click "Load Audio File"
   - Click "▶ RUN DETECTION"

2. **Tab 4: Results**
   - Revisa y exporta resultados

## Ejemplo con Archivos Incluidos

```bash
cd crunchometer_python

# Si tienes extracted_audio.wav ya generado:
python3 crunchometer_gui_pyqt.py
# Luego en la GUI: Load Audio File → extracted_audio.wav → RUN DETECTION
```

## 🔧 Solución de Problemas

### "No module named 'PyQt6'" o "No module named 'qtpy'"
```bash
pip3 install PyQt6 qtpy
```

### "No module named 'crunchometer'"
Asegúrate de estar en el directorio correcto:
```bash
cd crunchometer_python
python3 crunchometer_gui_pyqt.py
```

### ffmpeg no encontrado (para extracción de audio)
```bash
brew install ffmpeg
```

## Características de la GUI PyQt6

Todas las funciones principales están completas:

- Carga de archivos de audio/video (incluyendo MKV nativo)
- Configuración de parámetros de detección
- Threshold dinámico o fijo (con línea arrastrable)
- Visualización de espectrogramas en tiempo real
- Detección automática con Threshold, SVM y ResNet
- Dibujo interactivo de ROIs (zonas Chow/HFD)
- Clasificación automática con SVM/ResNet
- Validación visual con rejilla de thumbnails
- Tabla de métricas y exportación a Excel/PNG
- Análisis de trayectorias Kalman con visor interactivo
- Grabación de video anotado con audio sincronizado
- Extracción de audio con FFmpeg integrado
- Análisis grupal con estadísticas y figuras

## Equivalencia con MATLAB

| Característica | MATLAB | Python PyQt6 | Estado |
|---------------|--------|--------------|---------|
| Detección Threshold | Si | Si | Completo |
| Detección SVM | Si | Si | Completo |
| Detección ResNet | Si | Si | Completo |
| Espectrogramas | Si | Si | Completo |
| ROIs interactivos | Si | Si | Completo |
| Exportar Excel | Si | Si | Completo |
| Exportar Figuras | Si | Si | Completo |
| Análisis Kalman | Si | Si | Completo |
| Soporte MKV nativo | No | Si | Exclusivo Python |
| Archivos grandes (>1h) | Limitado | Si | Exclusivo Python |

## 💡 Tips

- **Primera vez**: Usa los parámetros por defecto (Dynamic Threshold, Std Dev 1.5)
- **Muchos falsos positivos**: Aumenta Std Dev a 2.0-2.5
- **Pocos eventos detectados**: Reduce Std Dev a 1.0-1.2
- **Análisis rápido**: Usa solo threshold method (más rápido que SVM/ResNet)

---

**¿Necesitas ayuda?** Revisa el archivo `CRUNCHOMETER_GUI_README.md` para más detalles.
