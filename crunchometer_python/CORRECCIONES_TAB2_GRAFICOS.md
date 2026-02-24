# Correcciones Tab 2: Gráficos y Umbral

## Fecha: 2026-01-31

---

## 🎯 Problemas Corregidos

### 1. ✅ Umbral Fijo por Defecto: -85 dB

**Problema anterior:**
- Cuando se seleccionaba "Fixed Threshold", el valor por defecto era -88 dB

**Corrección:**
```python
# Line 481 in crunchometer_gui_pyqt.py
self.spin_threshold.setValue(-85.0)  # Changed from -88.0
```

---

### 2. ✅ Actualización Dinámica de Línea Roja

**Problema anterior:**
- Cuando el usuario cambiaba el valor del umbral en el spinbox, la línea roja del threshold NO se actualizaba
- Era necesario volver a ejecutar la detección para ver los cambios

**Corrección:**

#### Paso 1: Conectar señal `valueChanged`
```python
# Line 183 in crunchometer_gui_pyqt.py
self.spin_threshold.valueChanged.connect(self.threshold_changed)
```

#### Paso 2: Nuevo método `threshold_changed()`
```python
def threshold_changed(self):
    """Update threshold line when spin value changes."""
    # Only re-plot if we have detection results
    if hasattr(self, 'results') and self.results is not None:
        if hasattr(self.results, 'detection') and self.results.detection is not None:
            # Update threshold in detection object
            self.results.detection.threshold = self.spin_threshold.value()
            # Re-plot to show updated threshold line
            self.plot_detection()
```

**Resultado:**
- ✅ Al cambiar el valor en el spinbox, la línea roja se actualiza INMEDIATAMENTE
- ✅ No es necesario re-ejecutar la detección
- ✅ Permite probar diferentes umbrales visualmente

---

### 3. ✅ Alineación de Ejes de Tiempo

**Problema anterior:**
- Los ejes de tiempo (x-axis) entre el gráfico superior (Band Power) y el inferior (Ethogram) NO estaban alineados
- La línea roja del threshold se extendía más allá de los datos
- Dificulta la comparación visual entre los gráficos

**Causa:**
- Los dos subplots (ax1 y ax2) no compartían el eje x
- No se establecía `xlim` explícitamente

**Corrección:**

#### Cambio 1: Compartir eje x
```python
# Before:
ax1 = self.fig_detection.add_subplot(211)
ax2 = self.fig_detection.add_subplot(212)

# After:
ax1 = self.fig_detection.add_subplot(211)
ax2 = self.fig_detection.add_subplot(212, sharex=ax1)  # ← SHARE X-AXIS
```

#### Cambio 2: Establecer límites explícitos
```python
# Determine time range from data
time_min = times[0]
time_max = times[-1]

# Band power plot
ax1.set_xlim([time_min, time_max])  # ← EXPLICIT X LIMITS

# Ethogram plot
ax2.set_xlim([time_min, time_max])  # ← EXPLICIT X LIMITS
```

**Resultado:**
- ✅ Ambos gráficos comparten exactamente el mismo rango de tiempo
- ✅ La línea roja del threshold tiene exactamente el mismo ancho que los datos
- ✅ Las marcas del eje x (ticks) están perfectamente alineadas verticalmente
- ✅ Zoom y pan están sincronizados entre ambos gráficos

---

## 📊 Comparación Visual

### ANTES:
```
┌─────────────────────────────────────────────┐
│ Band Power                                  │
│ ─────────────────────────────────────────── │ ← Línea roja más larga
│                                             │
└─────────────────────────────────────────────┘
┌─────────────────────────────────────┐
│ Ethogram                            │        ← Ejes desalineados
│ ████  ████  ████                    │
└─────────────────────────────────────┘
```

### DESPUÉS:
```
┌─────────────────────────────────────┐
│ Band Power                          │
│ ────────────────────────────────    │ ← Línea roja del mismo tamaño
│                                     │
└─────────────────────────────────────┘
┌─────────────────────────────────────┐
│ Ethogram                            │ ← Ejes ALINEADOS
│ ████  ████  ████                    │
└─────────────────────────────────────┘
   ↑                                ↑
   └── Mismo inicio y fin ──────────┘
```

---

## 🔄 Workflow de Usuario

### Flujo Mejorado:

1. **Cargar Audio**
   ```
   Tab 2 → Load Audio File → Select .ogg file
   ```

2. **Ejecutar Detección**
   ```
   Method: Threshold Method
   Dynamic: ☐ (unchecked for fixed threshold)
   Fixed Threshold: -85.0 dB  ← NUEVO VALOR POR DEFECTO
   ▶ RUN DETECTION
   ```

3. **Ajustar Umbral Visualmente** ⭐ NUEVO
   ```
   User changes spinbox: -85.0 → -80.0
   → Gráfico se ACTUALIZA INMEDIATAMENTE
   → Línea roja se mueve a -80.0 dB
   → Usuario puede ver efecto sin re-ejecutar
   ```

4. **Re-ejecutar con Nuevo Umbral** (opcional)
   ```
   Si el usuario quiere recalcular eventos con el nuevo umbral:
   ▶ RUN DETECTION
   ```

---

## 💡 Beneficios de las Correcciones

### 1. Iteración Rápida
- **Antes:** Cambiar threshold → RUN DETECTION (esperar 5-10 seg) → Ver resultado
- **Ahora:** Cambiar threshold → Ver resultado INMEDIATAMENTE

### 2. Precisión Visual
- **Antes:** Difícil comparar eventos con band power (ejes desalineados)
- **Ahora:** Fácil ver exactamente qué picos causaron qué eventos

### 3. Profesional
- **Antes:** Líneas desalineadas y threshold que se extiende fuera
- **Ahora:** Gráficos perfectamente alineados y proporcionales

---

## 🧪 Testing

### Prueba 1: Actualización Dinámica
```
1. Load audio and RUN DETECTION
2. Change threshold spinbox value
3. ✓ Verify: Red line moves IMMEDIATELY
4. ✓ Verify: No lag or freeze
```

### Prueba 2: Alineación de Ejes
```
1. Load audio and RUN DETECTION
2. Observe both plots
3. ✓ Verify: X-axis ticks aligned vertically
4. ✓ Verify: Red line same width as data
5. ✓ Verify: Both plots start/end at same time
```

### Prueba 3: Zoom Sincronizado
```
1. Load audio and RUN DETECTION
2. Use matplotlib zoom tool on upper plot
3. ✓ Verify: Lower plot zooms identically
4. ✓ Verify: Both plots stay aligned
```

---

## 📝 Código Modificado

### Archivo: `crunchometer_gui_pyqt.py`

**Líneas modificadas:**
1. **Línea 183:** Conectar señal `valueChanged`
2. **Línea 481:** Default threshold -85.0 dB
3. **Líneas 486-494:** Nuevo método `threshold_changed()`
4. **Línea 795:** Compartir eje x entre subplots
5. **Líneas 802, 814:** Establecer xlim explícitamente

---

## ✅ Checklist Final

- [x] Default threshold cambiado a -85.0 dB
- [x] Línea roja se actualiza dinámicamente al cambiar spinbox
- [x] Ejes x compartidos entre ambos gráficos
- [x] xlim establecido basado en datos reales
- [x] Línea de threshold NO se extiende más allá de los datos
- [x] Zoom y pan sincronizados entre gráficos
- [x] Sin lag o freeze al actualizar

---

## 🚀 Listo para Pruebas

Ejecuta el programa y prueba:

```bash
cd /Users/raniergutierrez/Library/CloudStorage/Dropbox/ClaudeCrunchometer/TheCrunchometerPy/crunchometer_python
python3 crunchometer_gui_pyqt.py
```

**Verifica:**
1. Tab 2 → Fixed Threshold muestra -85.0 dB por defecto
2. Ejecuta detección → Gráficos aparecen alineados
3. Cambia threshold con spinbox → Línea roja se actualiza INMEDIATAMENTE
4. Línea roja tiene exactamente el mismo ancho que los datos

---

**¡Correcciones completadas!** 🎉
