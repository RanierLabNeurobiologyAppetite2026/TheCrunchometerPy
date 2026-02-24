# Formatos de Archivo Soportados - The Crunchometer

## Fecha: 2026-01-31

---

## 🎬 Formatos de Video

### ✅ Todos los Formatos Aceptados

**The Crunchometer acepta CUALQUIER formato de video** que pueda ser procesado por OpenCV y FFmpeg.

| Formato | Extensión | Plataforma | Notas |
|---------|-----------|------------|-------|
| **MP4** | `.mp4` | Todas | ⭐ Recomendado - Universal |
| **MKV** | `.mkv` | Todas | ⭐ Excelente calidad, común en Windows |
| **AVI** | `.avi` | Todas | ✅ Compatible, tamaños grandes |
| **MOV** | `.mov` | Todas | ✅ QuickTime, común en Mac |
| **WMV** | `.wmv` | Windows | ✅ Windows Media Video |
| **FLV** | `.flv` | Todas | ✅ Flash Video |
| **WEBM** | `.webm` | Todas | ✅ Video web |
| **Otros** | `.*` | Depende | ⚠️ Si FFmpeg lo soporta, funcionará |

### 📝 Recomendaciones

- **Preferido:** `.mp4` (H.264 codec)
  - Mayor compatibilidad
  - Buen balance calidad/tamaño
  - Funciona en todas las plataformas

- **Windows:** `.mkv` o `.mp4`
  - MKV es común en grabaciones de Windows
  - Ambos funcionan perfectamente

- **Mac/Linux:** `.mp4`
  - Formato estándar en Mac
  - Excelente compatibilidad

### ⚠️ Compatibilidad

**Todos los formatos son aceptados**, pero algunos pueden requerir codecs específicos instalados en tu sistema.

Si encuentras problemas con un formato específico:
1. Verifica que FFmpeg esté instalado: `ffmpeg -version`
2. Intenta convertir a `.mp4` para máxima compatibilidad:
   - **FFmpeg:** `ffmpeg -i input.mov -c:v libx264 -c:a aac output.mp4`
   - **HandBrake:** Interfaz gráfica para conversión
   - **VLC:** Media > Convert/Save

---

## 🎵 Formatos de Audio

### ✅ Formato Recomendado

| Formato | Extensión | Prioridad | Notas |
|---------|-----------|-----------|-------|
| **OGG Vorbis** | `.ogg` | ⭐ **RECOMENDADO** | Mejor calidad/compresión, código abierto |

### ✅ Formatos Alternativos Aceptados

| Formato | Extensión | Compatibilidad | Notas |
|---------|-----------|----------------|-------|
| **WAV** | `.wav` | ✅ Excelente | Sin compresión, archivos grandes |
| **MP3** | `.mp3` | ✅ Buena | Universal, con pérdida |
| **FLAC** | `.flac` | ✅ Excelente | Sin pérdida, archivos grandes |
| **M4A** | `.m4a` | ✅ Buena | AAC, usado por iTunes |
| **AAC** | `.aac` | ✅ Buena | Compresión eficiente |

### 📝 Recomendaciones de Audio

**Para análisis científico:**
1. **Primera opción:** `.ogg` (Vorbis)
   - Excelente calidad
   - Buen tamaño de archivo
   - Compatible con FFmpeg

2. **Segunda opción:** `.wav`
   - Calidad sin pérdida
   - Archivos muy grandes
   - Proceso de análisis más lento

3. **Tercera opción:** `.flac`
   - Sin pérdida comprimido
   - Archivos medianos
   - Muy buena calidad

**Para pruebas rápidas:** `.mp3` (más rápido de procesar)

### ⚠️ Advertencias

Si usas un formato no recomendado, verás una advertencia pero el programa permitirá continuar.

**Ejemplo de advertencia:**
```
⚠ Warning: Audio format '.mp3' may not be fully compatible.
  Recommended: .ogg | Also supported: .wav, .mp3, .flac, .m4a, .aac
```

---

## 🔄 Conversión de Formatos

### Convertir Video a MP4

```bash
# Usando FFmpeg (recomendado)
ffmpeg -i input.mkv -c:v libx264 -c:a aac -strict experimental output.mp4

# Mantener calidad original
ffmpeg -i input.avi -c:v libx264 -crf 18 -c:a aac output.mp4

# Comprimir para ahorrar espacio
ffmpeg -i input.mov -c:v libx264 -crf 23 -c:a aac output.mp4
```

### Convertir Audio a OGG

```bash
# Usando FFmpeg
ffmpeg -i input.wav -c:a libvorbis -q:a 5 output.ogg

# Desde MP3
ffmpeg -i input.mp3 -c:a libvorbis -q:a 5 output.ogg

# Desde cualquier formato
ffmpeg -i input.m4a -c:a libvorbis -q:a 5 output.ogg
```

**Parámetro `-q:a` (calidad):**
- `0` = Máxima calidad (archivos grandes)
- `5` = Alta calidad (recomendado)
- `10` = Calidad más baja (archivos pequeños)

### Extraer Audio de Video

```bash
# Extraer como OGG (recomendado)
ffmpeg -i video.mp4 -vn -c:a libvorbis -q:a 5 audio.ogg

# Extraer como WAV (sin compresión)
ffmpeg -i video.mp4 -vn -c:a pcm_s16le audio.wav

# Extraer como MP3
ffmpeg -i video.mp4 -vn -c:a libmp3lame -q:a 2 audio.mp3
```

---

## ✅ Validación Automática

The Crunchometer valida automáticamente los formatos al iniciar el pipeline:

### Validación de Video

```python
# VIDEO: Acepta TODOS los formatos

# Formatos comunes - solo informa
Common formats: ['.mp4', '.mkv', '.avi', '.mov', '.wmv', '.flv', '.webm']
Log: "Video format: .mp4"

# Formatos inusuales - informa pero continúa
Unusual format: .ogv, .3gp, etc.
Log: "Video format: .ogv (unusual, but accepted)"
```

**Acción:** Siempre continúa, sin importar el formato.

### Validación de Audio

```python
Valid audio extensions: ['.ogg', '.wav', '.mp3', '.flac', '.m4a', '.aac']

# Si el formato es no estándar:
Warning: "Audio format '.wma' is not commonly used.
Recommended format: .ogg
Also supported: .wav, .mp3, .flac, .m4a, .aac
Do you want to continue anyway?"
```

**Acción:** Muestra diálogo para confirmar si continuar.

---

## 📊 Comparación de Formatos

### Video

| Formato | Calidad | Tamaño | Compatibilidad | Velocidad |
|---------|---------|--------|----------------|-----------|
| MP4     | ⭐⭐⭐⭐ | Medio  | ⭐⭐⭐⭐⭐     | ⭐⭐⭐⭐   |
| MKV     | ⭐⭐⭐⭐⭐ | Grande | ⭐⭐⭐⭐       | ⭐⭐⭐     |
| AVI     | ⭐⭐⭐   | Grande | ⭐⭐⭐         | ⭐⭐⭐     |

### Audio

| Formato | Calidad | Tamaño | Recomendado | Velocidad |
|---------|---------|--------|-------------|-----------|
| OGG     | ⭐⭐⭐⭐⭐ | Medio  | ✅ SÍ       | ⭐⭐⭐⭐   |
| WAV     | ⭐⭐⭐⭐⭐ | Enorme | Para análisis | ⭐⭐      |
| FLAC    | ⭐⭐⭐⭐⭐ | Grande | Alta calidad | ⭐⭐⭐    |
| MP3     | ⭐⭐⭐   | Pequeño| Pruebas     | ⭐⭐⭐⭐⭐ |
| M4A     | ⭐⭐⭐⭐ | Medio  | Alternativa | ⭐⭐⭐⭐   |

---

## 🛠️ Herramientas de Conversión

### FFmpeg (Línea de Comandos)

**Instalación:**
```bash
# Mac
brew install ffmpeg

# Ubuntu/Debian
sudo apt install ffmpeg

# Windows
# Descargar desde: https://ffmpeg.org/download.html
```

**Uso básico:**
```bash
ffmpeg -i input.mov -c:v libx264 -c:a aac output.mp4
```

### HandBrake (Interfaz Gráfica)

- **Web:** https://handbrake.fr/
- **Ventajas:**
  - Interfaz amigable
  - Presets optimizados
  - Vista previa de calidad

### VLC Media Player

- **Web:** https://www.videolan.org/
- **Uso:** Media > Convert/Save
- **Ventajas:** Ya instalado en muchas computadoras

---

## 💡 Tips

### 1. Organización por Formato
```
Project/
├── Audio_Data/
│   └── mouse01.ogg          ✅ Formato recomendado
├── Video_Data/
│   └── mouse01.mp4          ✅ Formato recomendado
└── Snippets_Threshold_mouse01/
```

### 2. Batch Conversion
Para convertir múltiples archivos:

```bash
# Todos los MKV a MP4
for f in *.mkv; do
    ffmpeg -i "$f" -c:v libx264 -c:a aac "${f%.mkv}.mp4"
done

# Todos los WAV a OGG
for f in *.wav; do
    ffmpeg -i "$f" -c:a libvorbis -q:a 5 "${f%.wav}.ogg"
done
```

### 3. Verificar Formato

```bash
# Ver información del archivo
ffmpeg -i video.mp4

# Ver solo codec
ffprobe -v error -select_streams v:0 -show_entries stream=codec_name -of default=noprint_wrappers=1:nokey=1 video.mp4
```

### 4. Calidad vs Tamaño

**Para análisis científico (prioridad: calidad):**
- Video: MP4 con CRF 18 (alta calidad)
- Audio: OGG con q:a 5 o WAV (sin pérdida)

**Para compartir resultados (prioridad: tamaño):**
- Video: MP4 con CRF 23 (calidad balanceada)
- Audio: OGG con q:a 7 o MP3 (menor tamaño)

---

## 🔍 Solución de Problemas

### Error: "Video format not supported"

**Causa:** El archivo tiene extensión no soportada (.mov, .wmv, etc.)

**Solución:**
```bash
ffmpeg -i input.mov -c:v libx264 -c:a aac output.mp4
```

### Advertencia: "Audio format not commonly used"

**Causa:** Audio en formato raro (.wma, .opus, etc.)

**Solución:**
```bash
ffmpeg -i input.wma -c:a libvorbis -q:a 5 output.ogg
```

### Error: "Cannot open video file"

**Causa:** Codec dentro del contenedor no compatible

**Solución:** Re-encodear con codecs estándar:
```bash
ffmpeg -i problematic.mp4 -c:v libx264 -c:a aac fixed.mp4
```

---

## 📋 Checklist de Preparación

Antes de empezar el análisis, verifica:

- [ ] Video está en formato `.mp4`, `.mkv`, o `.avi`
- [ ] Audio está preferentemente en `.ogg` (o `.wav` para máxima calidad)
- [ ] Archivos están en carpetas organizadas (`Video_Data/`, `Audio_Data/`)
- [ ] Audio y video comparten el mismo nombre base
- [ ] Archivos se pueden reproducir sin errores

**Ejemplo de estructura correcta:**
```
✅ Project/Audio_Data/mouse01.ogg
✅ Project/Video_Data/mouse01.mp4

❌ Project/Audio_Data/audio_m1.wav
❌ Project/Video_Data/video-mouse-01.mov
```

---

## 🔧 Archivos Modificados

Validación implementada en:

1. ✅ `full_pipeline.py` - Valida formatos antes de iniciar pipeline
2. ✅ `snippet_maker.py` - Valida formatos al crear snippets

---

## ✅ Resumen

| Categoría | Recomendado | Aceptado | Validación |
|-----------|-------------|----------|------------|
| **Video** | `.mp4` | **TODOS** (.mkv, .avi, .mov, .wmv, .flv, .webm, etc.) | Solo informativa |
| **Audio** | `.ogg` | `.wav`, `.mp3`, `.flac`, `.m4a`, `.aac` | Pregunta si formato raro |

**Notas:**
- ✅ Video: Acepta cualquier formato sin restricciones
- ⚠️ Audio: Prefiere .ogg, pero acepta formatos comunes

**¡Todo listo para análisis con máxima flexibilidad!** 🎯
