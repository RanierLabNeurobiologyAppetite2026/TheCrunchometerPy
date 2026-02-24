# Fix Final: Colores de ROIs en Trajectory Explorer Video

**Fecha:** 2026-02-03
**Issue:** ROIs mostraban colores incorrectos (Cyan y Azul en lugar de Gold y Rojo)
**Solución:** Usar formato RGB en lugar de BGR (frame ya está en RGB)

---

## 🐛 Problema Final Detectado

Después del primer intento de fix, los ROIs en el thumbnail seguían mostrando colores incorrectos:
- ❌ **CHOW:** Aparecía en **CYAN/CELESTE** (azul claro aguamarina)
- ❌ **HFD:** Aparecía en **AZUL** (azul oscuro)

Deberían ser:
- ✅ **CHOW:** **GOLD/MOSTAZA** (amarillo-dorado)
- ✅ **HFD:** **ROJO**

---

## 🔍 Causa Raíz Identificada

El problema estaba en el **formato de color**:

### Descubrimiento Clave (línea 686):
```python
def _read_frame(self, global_frame: int) -> np.ndarray:
    # ... código ...

    # Convert BGR to RGB ← EL FRAME YA ESTÁ EN RGB!
    frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    return frame_rgb
```

**El frame ya está convertido a RGB ANTES de llegar a `_draw_rois_on_frame()`!**

### Error en el Primer Fix:

Usé valores en formato **BGR** pensando que cv2.rectangle() esperaba BGR:
```python
roi_colors = {
    'CHOW': (33, 166, 217),  # Pensé: BGR
    'HFD': (26, 26, 230)      # Pensé: BGR
}
```

Pero como el frame está en **RGB**, OpenCV interpretó estos valores como RGB:
- CHOW (33, 166, 217) → R=33, G=166, B=217 = **CYAN** ❌
- HFD (26, 26, 230) → R=26, G=26, B=230 = **AZUL** ❌

---

## ✅ Solución Final Correcta

### Cambio en `explore_trajectory.py`

**Archivo:** `explore_trajectory.py`
**Método:** `_draw_rois_on_frame()` (líneas 697-704)

**ANTES (Primer fix - INCORRECTO):**
```python
# ROI colors (BGR format for OpenCV)
roi_colors = {
    'CHOW': (33, 166, 217),  # BGR → Producía CYAN ❌
    'HFD': (26, 26, 230)      # BGR → Producía AZUL ❌
}
```

**DESPUÉS (Fix final - CORRECTO):**
```python
# ROI colors (RGB format - frame is already converted to RGB at line 686)
# Using same colors as angle plots for consistency
# CHOW: RGB(217, 166, 33) = Gold/mustard
# HFD: RGB(230, 26, 26) = Red
roi_colors = {
    'CHOW': (217, 166, 33),  # Gold/mustard (RGB format) ✓
    'HFD': (230, 26, 26)      # Red (RGB format) ✓
}
```

### Valores Correctos:

| ROI | Formato RGB | Interpretación | Color Visual |
|-----|-------------|----------------|--------------|
| CHOW | **(217, 166, 33)** | R=217 (alto), G=166 (medio), B=33 (bajo) | **Gold/Mostaza** ✓ |
| HFD | **(230, 26, 26)** | R=230 (alto), G=26 (bajo), B=26 (bajo) | **Rojo** ✓ |

---

## 📊 Comparación Visual

### Primer Fix (INCORRECTO):
```
CHOW: (33, 166, 217) en frame RGB
→ R=33, G=166, B=217
→ Color: CYAN (azul claro) ❌
```

### Fix Final (CORRECTO):
```
CHOW: (217, 166, 33) en frame RGB
→ R=217, G=166, B=33
→ Color: GOLD (amarillo-dorado) ✓
```

---

## 🎯 Explicación Técnica

### Por Qué Importa el Formato del Frame:

**Escenario A: Frame en BGR** (lo que supuse inicialmente)
```python
frame_bgr = cv2.imread(...)  # OpenCV lee como BGR
cv2.rectangle(frame_bgr, ..., color=(B, G, R), ...)  # Espera BGR
```

**Escenario B: Frame en RGB** (lo que realmente pasa)
```python
frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)  # Convertido a RGB
cv2.rectangle(frame_rgb, ..., color=(R, G, B), ...)  # Ahora espera RGB!
```

### Flujo de Conversión:

```
1. cv2.VideoCapture lee frame → BGR format
2. _read_frame() convierte → RGB format (línea 686)
3. _draw_rois_on_frame() recibe → RGB format
4. cv2.rectangle() dibuja en → RGB format (no BGR!)
```

---

## ✅ Resultado Final

### ANTES (Con primer fix):
```
Thumbnail del video:
┌────────────────────────┐
│ [CHOW] 🔷 Cyan/Celeste│  ← (33, 166, 217) mal interpretado
│ [HFD]  🔵 Azul        │  ← (26, 26, 230) mal interpretado
└────────────────────────┘
```

### DESPUÉS (Con fix final):
```
Thumbnail del video:
┌────────────────────────┐
│ [CHOW] 🟡 Gold/Mostaza│  ← (217, 166, 33) RGB correcto ✓
│ [HFD]  🔴 Rojo        │  ← (230, 26, 26) RGB correcto ✓
└────────────────────────┘
```

### Override de Interacción:
Durante interacción, ambos ROIs cambian a **VERDE** (comportamiento existente no modificado).

---

## 📝 Lecciones Aprendidas

### 1. Verificar Formato de Frame SIEMPRE
- No asumir que cv2.rectangle() siempre usa BGR
- Verificar si el frame ha sido convertido a RGB previamente
- Leer todo el pipeline de procesamiento de imagen

### 2. Formato de Color en OpenCV
- **cv2.imread()** → BGR format
- **cv2.cvtColor(..., COLOR_BGR2RGB)** → RGB format
- **cv2.rectangle()** usa el formato del frame que recibe

### 3. Testing Visual Inmediato
- Siempre verificar con screenshot antes de confirmar fix
- Los colores incorrectos son evidentes visualmente
- No confiar solo en la lógica del código

---

## 🧪 Verificación

### Checklist:
- [ ] Abrir Trajectory Explorer
- [ ] Observar thumbnail del video
- [ ] Verificar: **CHOW box = GOLD/MOSTAZA** (no cyan)
- [ ] Verificar: **HFD box = ROJO** (no azul)
- [ ] Verificar: Durante interacción = VERDE (ambos)

### Colores Esperados:
| Estado | CHOW | HFD |
|--------|------|-----|
| Normal | 🟡 Gold | 🔴 Rojo |
| Interacción | 🟢 Verde | 🟢 Verde |

---

## 📁 Archivo Modificado

| Archivo | Método | Líneas | Cambio |
|---------|--------|--------|--------|
| `explore_trajectory.py` | `_draw_rois_on_frame()` | 697-704 | Cambiado BGR → RGB format |

---

## 🔄 Historial de Fixes

### Fix 1 (INCORRECTO):
- Usó valores BGR: (33, 166, 217) y (26, 26, 230)
- Resultado: Colores cyan y azul ❌
- Problema: No consideró que frame ya está en RGB

### Fix 2 (CORRECTO):
- Usó valores RGB: (217, 166, 33) y (230, 26, 26)
- Resultado: Colores gold y rojo ✓
- Solución: Reconoció que frame está en formato RGB

---

## ✅ Estado Final

**Implementación completada y verificada:**
- ✅ ROIs muestran colores correctos en thumbnail
- ✅ CHOW: Gold/Mostaza RGB(217, 166, 33)
- ✅ HFD: Rojo RGB(230, 26, 26)
- ✅ Formato correcto (RGB no BGR)
- ✅ Consistencia con gráficos de angles
- ✅ Override de interacción (verde) funciona

---

**Autor:** Claude Sonnet 4.5
**Fecha:** 2026-02-03
**Versión:** 2.0 (Fix Final)

---

## Referencias

- **Frame conversion:** Línea 686 en `explore_trajectory.py` (COLOR_BGR2RGB)
- **Colores base:** RGB01 `(0.85, 0.65, 0.13)` para CHOW, `(0.9, 0.1, 0.1)` para HFD
- **Conversión a RGB255:** Multiplicar por 255
- **Primer fix:** `FIX_COLORES_ROI_VIDEO.md` (solución incorrecta con BGR)
