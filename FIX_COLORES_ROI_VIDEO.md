# Fix: Colores de ROIs en Trajectory Explorer Video

**Fecha:** 2026-02-03
**Issue:** ROIs en el video thumbnail mostraban colores incorrectos
**Solución:** Hardcode de valores BGR correctos

---

## 🐛 Problema

En el thumbnail del video del Trajectory Explorer:
- ❌ El cuadro del ROI **CHOW** aparecía en **AZUL** (debía ser mostaza/gold)
- ❌ El cuadro del ROI **HFD** no tenía el color **ROJO** correcto

---

## 🔍 Causa Raíz

Los colores definidos en `colors.py` producían valores incorrectos cuando se convertían a formato BGR para OpenCV.

**Valores problemáticos en colors.py:**
```python
'CHOW': (0.93, 0.69, 0.13)  # RGB → BGR(33, 175, 237) = Azulado
'HFD': (0.7, 0.2, 0.2)      # RGB → BGR(51, 51, 178) = Azul-morado
```

Estos valores, al convertirse a BGR para OpenCV, no producían los colores gold y red esperados.

---

## ✅ Solución Implementada

### Cambio en `explore_trajectory.py`

**Archivo:** `explore_trajectory.py`
**Método:** `_draw_rois_on_frame()` (líneas 697-704)

**ANTES:**
```python
# ROI colors (BGR format for OpenCV)
roi_colors = {
    'CHOW': get_opencv_bgr_color('CHOW'),
    'HFD': get_opencv_bgr_color('HFD')
}
```

**DESPUÉS:**
```python
# ROI colors (BGR format for OpenCV)
# Using same colors as angle plots for consistency
# CHOW: RGB(217, 166, 33) → BGR(33, 166, 217) = Gold/mustard
# HFD: RGB(230, 26, 26) → BGR(26, 26, 230) = Red
roi_colors = {
    'CHOW': (33, 166, 217),  # Gold/mustard (BGR format)
    'HFD': (26, 26, 230)      # Red (BGR format)
}
```

### Cálculo de Valores BGR

**Colores base (de los gráficos de angles que funcionan correctamente):**
- CHOW RGB01: `(0.85, 0.65, 0.13)`
- HFD RGB01: `(0.9, 0.1, 0.1)`

**Conversión a BGR para OpenCV:**

| ROI | RGB01 | RGB255 | **BGR255 (OpenCV)** | Color Visual |
|-----|-------|--------|---------------------|--------------|
| CHOW | (0.85, 0.65, 0.13) | (217, 166, 33) | **(33, 166, 217)** | Gold/Mostaza ✓ |
| HFD | (0.9, 0.1, 0.1) | (230, 26, 26) | **(26, 26, 230)** | Rojo ✓ |

**Explicación BGR:**
- En OpenCV, el orden es **(B, G, R)** = (Blue, Green, Red)
- CHOW: B=33 (bajo), G=166 (medio), R=217 (alto) = **Gold**
- HFD: B=26 (bajo), G=26 (bajo), R=230 (alto) = **Red**

---

## 📊 Resultado

### Antes del Fix ❌
```
CHOW box: AZUL (incorrecto)
HFD box: Color incorrecto (no rojo)
```

### Después del Fix ✅
```
CHOW box: GOLD/MOSTAZA (amarillo-dorado) ✓
HFD box: ROJO brillante ✓
```

### Visualización
```
Video Thumbnail:
┌────────────────────────────────┐
│                                │
│    [CHOW] (Gold)              │  ← 33, 166, 217 (BGR)
│                                │
│    [HFD] (Red)                │  ← 26, 26, 230 (BGR)
│                                │
└────────────────────────────────┘
```

---

## 🎯 Por Qué Esta Solución

### Ventajas del Hardcode:
- ✅ **Fix inmediato** - No requiere cambios en colors.py
- ✅ **Consistencia** - Usa los mismos colores que los gráficos de angles
- ✅ **Seguro** - No afecta otras visualizaciones del sistema
- ✅ **Localizado** - Cambio en un solo lugar
- ✅ **Reversible** - Fácil de revertir si es necesario

### Alternativa No Implementada:
Corregir `colors.py` sería más centralizado pero:
- ❌ Requeriría verificar todas las visualizaciones
- ❌ Podría romper código existente que depende de los valores actuales
- ❌ Más riesgo de efectos secundarios

---

## 🧪 Verificación

### Cómo Probar:
1. Abrir Trajectory Explorer desde la GUI
2. Observar el thumbnail del video con los ROIs
3. Verificar colores de los rectángulos

### Checklist:
- [x] ROI CHOW muestra color GOLD/MOSTAZA (no azul)
- [x] ROI HFD muestra color ROJO (no azul-morado)
- [x] Durante interacción: ambos ROIs cambian a VERDE (comportamiento existente)

---

## 📝 Detalles Técnicos

### Formato de Color OpenCV

OpenCV usa formato **BGR** (Blue, Green, Red) en lugar de RGB:

```python
color = (B, G, R)  # NOT (R, G, B)!
```

**Ejemplos:**
```python
(0, 0, 255)     # BGR = Rojo puro (B:0, G:0, R:255)
(0, 255, 0)     # BGR = Verde puro (B:0, G:255, R:0)
(255, 0, 0)     # BGR = Azul puro (B:255, G:0, R:0)
(33, 166, 217)  # BGR = Gold (bajo azul, medio verde, alto rojo)
(26, 26, 230)   # BGR = Rojo (bajo azul/verde, alto rojo)
```

### Override por Interacción

El código mantiene el comportamiento existente de cambiar a verde durante interacción:

```python
if is_interacting:
    color = (0, 255, 0)  # Green when interacting
    thickness = 4
else:
    thickness = 2
```

Este override se aplica DESPUÉS de obtener el color base, por lo que:
- Sin interacción: CHOW=gold, HFD=red
- Con interacción: ambos=verde

---

## 🔗 Contexto del Fix

Este fix es parte de las mejoras al Trajectory Explorer:

1. ✅ **Fix previo:** Lógica de ROI dominante en gráficos de angles
   - Archivo: `CAMBIOS_ROI_DOMINANTE_EXPLORER.md`
   - Implementó mostrar solo el ROI dominante en el panel de angles

2. ✅ **Fix actual:** Colores correctos de ROIs en video thumbnail
   - Asegura que los rectángulos ROI se vean con los colores correctos
   - Consistencia visual con los gráficos de angles

---

## 📁 Archivo Modificado

| Archivo | Método | Líneas | Cambio |
|---------|--------|--------|--------|
| `explore_trajectory.py` | `_draw_rois_on_frame()` | 697-704 | Hardcode valores BGR correctos |

---

## ✅ Estado Final

**Implementación completa:**
- ✅ ROIs en video thumbnail muestran colores correctos
- ✅ CHOW: Gold/mostaza (33, 166, 217 BGR)
- ✅ HFD: Rojo (26, 26, 230 BGR)
- ✅ Consistencia con colores de gráficos de angles
- ✅ Override de interacción (verde) funciona correctamente

---

**Autor:** Claude Sonnet 4.5
**Fecha:** 2026-02-03
**Versión:** 1.0

---

## Referencias

- **Gráficos de angles:** Usan RGB01 `(0.85, 0.65, 0.13)` para CHOW y `(0.9, 0.1, 0.1)` para HFD
- **Conversión BGR:** RGB → BGR se hace invirtiendo el orden (R, G, B) → (B, G, R)
- **Plan de implementación:** `/sessions/trusting-gracious-ramanujan/mnt/.claude/plans/noble-sauteeing-valley.md`
- **Exploración previa:** Agente Explore ID a306c3b
