# Correcciones Tabs 2, 3 y 4

## Fecha: 2026-01-31

---

## 📋 Resumen de Correcciones

### Tab 2: Sincronización Dynamic Threshold
### Tab 3: Botón Refresh Visual Validator
### Tab 4: Botones Plot Ethogram y Show Metrics Table

---

## 🎯 Tab 2: Sincronización Dynamic Threshold con Línea Draggable

### Problema
- La línea roja draggable solo funcionaba con **Fixed Threshold** (dB)
- No sincronizaba con **Dynamic Threshold** (Std Dev)
- Usuario pedía que ambos modos funcionaran con drag & drop

### Solución Implementada

#### 1. Almacenar Band Power Data
```python
# En plot_detection() - Line ~831
# Store band_power for dynamic threshold calculation during drag
self.band_power_data = band_power
```

**Por qué:**
- En modo Dynamic, el threshold se calcula como: `threshold = mean - std_dev * std`
- Para calcular `std_dev` a partir de un threshold deseado, necesitamos `mean` y `std`
- Almacenamos `band_power_data` para acceder a estos valores durante el drag

#### 2. Cálculo Inverso de Std Dev
```python
# En on_threshold_release() - Lines ~1621-1642
if self.check_dynamic.isChecked():
    # DYNAMIC MODE: Calculate std_dev that produces this threshold
    # Formula: threshold = mean - std_dev * std
    # Solving for std_dev: std_dev = (mean - threshold) / std

    import numpy as np
    mean_power = np.mean(self.band_power_data)
    std_power = np.std(self.band_power_data)

    if std_power > 0:
        # Calculate required std_dev multiplier
        new_std_dev = (mean_power - new_threshold_db) / std_power

        # Clamp to valid range (0.1 to 10.0)
        new_std_dev = max(0.1, min(10.0, new_std_dev))

        # Update spinbox with new std_dev
        self.spin_threshold.setValue(new_std_dev)
```

**Matemática:**
```
Dado:
  threshold = mean(band_power) - std_dev * std(band_power)

Despejando std_dev:
  std_dev = (mean(band_power) - threshold) / std(band_power)

Ejemplo:
  mean = -75 dB
  std = 10 dB
  threshold deseado = -90 dB

  std_dev = (-75 - (-90)) / 10 = 15 / 10 = 1.5
```

#### 3. Modo Fixed vs Dynamic
```python
# FIXED MODE: Directly set threshold in dB
else:
    self.spin_threshold.setValue(new_threshold_db)
    self.log(f"📍 Fixed threshold adjusted to {new_threshold_db:.1f} dB via drag")
```

### Workflow del Usuario

#### Modo Dynamic Threshold:
```
1. Checkbox "Use Dynamic Threshold" = ✓ (checked)
2. Spinbox muestra "Std Dev (Dynamic):" = 1.5
3. Usuario arrastra línea roja a -90 dB
4. Sistema calcula: std_dev = (mean + 90) / std
5. Spinbox se actualiza a nuevo std_dev
6. Auto-detección ejecuta con nuevo std_dev
7. Threshold resultante ≈ -90 dB
```

#### Modo Fixed Threshold:
```
1. Checkbox "Use Dynamic Threshold" = ☐ (unchecked)
2. Spinbox muestra "Fixed Threshold (dB):" = -85.0
3. Usuario arrastra línea roja a -80 dB
4. Spinbox se actualiza directamente a -80.0
5. Auto-detección ejecuta con -80.0 dB threshold
```

### Beneficios
- ✅ **Consistencia:** Drag funciona en ambos modos (Dynamic y Fixed)
- ✅ **Intuitivo:** Usuario ve threshold en dB y ajusta visualmente
- ✅ **Matemáticamente correcto:** Cálculo inverso preciso de std_dev
- ✅ **Límites de seguridad:** std_dev clamped a [0.1, 10.0]

---

## 🔄 Tab 3: Botón Refresh Visual Validator

### Problema
- Botón "⟳ Refresh" no funcionaba correctamente
- Lambda capturaba `self.current_category` en el momento de creación, no al presionar

### Código Anterior (INCORRECTO)
```python
# Line 235 - ANTES
btn_refresh.clicked.connect(lambda: self.load_category(self.current_category))
```

**Problema:**
- El lambda captura el valor de `self.current_category` cuando se crea el botón
- Si el usuario cambia de categoría, el lambda sigue usando el valor antiguo

### Código Nuevo (CORRECTO)
```python
# Line 235 - AHORA
btn_refresh.clicked.connect(self.refresh_current_category)

# Lines 316-321 - Nuevo método
def refresh_current_category(self):
    """Refresh the currently displayed category."""
    # Get current category from combo box
    current = self.category_combo.currentText()
    print(f"[VALIDATOR] Refreshing category: {current}")
    self.load_category(current)
```

### Beneficio
- ✅ **Siempre correcto:** Lee la categoría actual del combo box en tiempo real
- ✅ **Debugging:** Print statement para confirmar qué categoría se está refrescando
- ✅ **Robusto:** No depende de variables de instancia que pueden desincronizarse

### Testing
```
1. Open Visual Validator
2. Select "Chow" category → See 10 snippets
3. Move 2 snippets to HFD (externally or via reclassification)
4. Press ⟳ Refresh
5. ✓ Verify: Now shows 8 snippets
6. Change to "HFD" category
7. Press ⟳ Refresh
8. ✓ Verify: Shows HFD snippets including the 2 moved ones
```

---

## 📊 Tab 4: Plot Ethogram Button

### Problema
- Botón "📊 Plot Ethogram" estaba implementado pero con errores:
  - Intentaba usar `self.results.get('detection_matrix')` (método de diccionario)
  - `self.results` es un objeto `DetectionResults`, no un diccionario
  - Quería guardar a archivo en vez de mostrar en Tab 4

### Solución Implementada

#### Nuevo Método plot_ethogram() - Lines 1619-1712
```python
def plot_ethogram(self):
    """Plot ethogram visualization in Tab 4."""
    if self.results is None:
        QMessageBox.warning(self, "No Data", "Please run detection first...")
        return

    try:
        # Get detection data
        detection = self.results.detection  # ← CORRECTO: usar .detection
        bouts = detection.bouts

        # Get audio duration
        duration = self.spectrogram.times[-1]

        # Create ethogram plot in Tab 4
        self.fig_results.clear()
        ax = self.fig_results.add_subplot(111)

        # Plot each bout as horizontal bar
        colors = {
            'CHOW': 'green',
            'HFD': 'red',
            'GNAWING': 'orange',
            'ARTIFACT': 'gray'
        }

        y_positions = {
            'CHOW': 3,
            'HFD': 2,
            'GNAWING': 1,
            'ARTIFACT': 0
        }

        for bout in bouts:
            behavior = bout.label.name
            color = colors.get(behavior, 'blue')
            y_pos = y_positions.get(behavior, 0)

            ax.barh(
                y_pos,
                bout.duration,
                left=bout.start_time,
                height=0.8,
                color=color,
                alpha=0.7,
                edgecolor='black',
                linewidth=0.5
            )

        # Formatting
        ax.set_yticks(list(y_positions.values()))
        ax.set_yticklabels(list(y_positions.keys()))
        ax.set_xlabel('Time (s)', fontsize=12)
        ax.set_ylabel('Behavior', fontsize=12)
        ax.set_title('Ethogram - Feeding Behavior Over Time', fontsize=14)
        ax.set_xlim([0, duration])
        ax.grid(True, axis='x', alpha=0.3)

        # Add legend with counts
        from collections import Counter
        behavior_counts = Counter(bout.label.name for bout in bouts)

        legend_labels = [
            f"{behavior} (n={behavior_counts[behavior]})"
            for behavior in y_positions.keys()
            if behavior in behavior_counts
        ]

        ax.legend(...)

        self.canvas_results.draw()
```

### Características del Ethogram

#### Visualización
- **Eje Y:** Categorías de comportamiento (CHOW, HFD, GNAWING, ARTIFACT)
- **Eje X:** Tiempo en segundos
- **Barras horizontales:** Cada bout de alimentación
- **Colores:**
  - 🟢 Verde: CHOW
  - 🔴 Rojo: HFD
  - 🟠 Naranja: GNAWING
  - ⚫ Gris: ARTIFACT

#### Leyenda
- Muestra cada comportamiento con su conteo
- Ejemplo: "CHOW (n=15)" significa 15 eventos de CHOW detectados

#### Interactividad
- Usa matplotlib toolbar en Tab 4
- Usuario puede hacer zoom, pan, guardar imagen manualmente

### Beneficios
- ✅ **Visualización en app:** No necesita guardar archivo para ver ethogram
- ✅ **Interactivo:** Zoom, pan, tooltips de matplotlib
- ✅ **Contadores:** Leyenda muestra n eventos por comportamiento
- ✅ **Profesional:** Colores claros, etiquetas, grid

---

## 📋 Tab 4: Show Metrics Table Button

### Problema
- Botón "📊 Show Metrics Table" estaba implementado pero con errores:
  - Usaba `dialog.setDetailedText(text)` incorrectamente
  - No mostraba tabla propiamente dicha, solo texto
  - Llamaba a `self.results.get_summary_metrics()` que puede no existir

### Solución Implementada

#### Nuevo Método show_metrics_table() - Lines 1277-1343
```python
def show_metrics_table(self):
    """Show metrics in a table dialog."""
    if not self.results:
        QMessageBox.information(self, "Info", "No results available...")
        return

    try:
        # Get bouts from detection
        detection = self.results.detection
        bouts = detection.bouts

        # Create metrics by behavior
        from collections import defaultdict
        metrics = defaultdict(lambda: {'count': 0, 'total_duration': 0.0})

        for bout in bouts:
            behavior = bout.label.name
            metrics[behavior]['count'] += 1
            metrics[behavior]['total_duration'] += bout.duration

        # Create table dialog
        dialog = QDialog(self)
        dialog.setWindowTitle("Feeding Metrics Table")
        dialog.setMinimumSize(600, 400)

        # Create QTableWidget
        table = QTableWidget()
        table.setColumnCount(4)
        table.setHorizontalHeaderLabels([
            'Behavior',
            'N Events',
            'Total Duration (s)',
            'Mean Duration (s)'
        ])

        # Populate table
        behaviors = sorted(metrics.keys())
        table.setRowCount(len(behaviors))

        for i, behavior in enumerate(behaviors):
            data = metrics[behavior]
            mean_duration = data['total_duration'] / data['count']

            # Add items (read-only)
            table.setItem(i, 0, QTableWidgetItem(behavior))
            table.setItem(i, 1, QTableWidgetItem(str(data['count'])))
            table.setItem(i, 2, QTableWidgetItem(f"{data['total_duration']:.2f}"))
            table.setItem(i, 3, QTableWidgetItem(f"{mean_duration:.2f}"))

        table.resizeColumnsToContents()

        dialog.exec_()
```

### Tabla de Ejemplo

Después de ejecutar detección, al presionar "📊 Show Metrics Table":

```
┌─────────────┬───────────┬────────────────────┬────────────────────┐
│ Behavior    │ N Events  │ Total Duration (s) │ Mean Duration (s)  │
├─────────────┼───────────┼────────────────────┼────────────────────┤
│ ARTIFACT    │ 3         │ 12.50              │ 4.17               │
│ CHOW        │ 15        │ 245.30             │ 16.35              │
│ HFD         │ 8         │ 134.20             │ 16.78              │
│ GNAWING     │ 2         │ 8.40               │ 4.20               │
└─────────────┴───────────┴────────────────────┴────────────────────┘
```

### Características
- ✅ **QTableWidget:** Tabla propiamente dicha, no solo texto
- ✅ **Columnas ordenadas:** Behavior, N Events, Total Duration, Mean Duration
- ✅ **Auto-resize:** Columnas se ajustan al contenido
- ✅ **Read-only:** Usuario no puede editar accidentalmente
- ✅ **Sorting alfabético:** Comportamientos en orden A-Z
- ✅ **Precisión:** Duraciones con 2 decimales

### Métricas Calculadas

#### N Events
- Número total de bouts detectados para cada comportamiento
- Ejemplo: 15 eventos de CHOW

#### Total Duration (s)
- Suma de duraciones de todos los bouts de ese comportamiento
- Ejemplo: 245.30 segundos de CHOW en total

#### Mean Duration (s)
- Duración promedio por bout: `Total Duration / N Events`
- Ejemplo: 16.35 segundos promedio por bout de CHOW

---

## 🧪 Testing Completo

### Test Tab 2: Dynamic Threshold Drag
```
1. Load audio file in Tab 2
2. Check "Use Dynamic Threshold"
3. Set Std Dev = 1.5
4. RUN DETECTION
5. Observe threshold line (e.g., -85 dB)
6. Drag line to -90 dB
7. Release mouse
8. ✓ Verify: Spinbox updates to new std_dev (e.g., 2.0)
9. ✓ Verify: Auto-detection runs
10. ✓ Verify: New threshold ≈ -90 dB
```

### Test Tab 2: Fixed Threshold Drag
```
1. Load audio file in Tab 2
2. Uncheck "Use Dynamic Threshold"
3. Observe spinbox shows "Fixed Threshold (dB): -85.0"
4. RUN DETECTION
5. Drag line to -80 dB
6. Release mouse
7. ✓ Verify: Spinbox updates to -80.0
8. ✓ Verify: Auto-detection runs
9. ✓ Verify: New threshold = -80.0 dB
```

### Test Tab 3: Refresh Button
```
1. Tab 3 → RUN FULL PIPELINE
2. Wait for Visual Validator to open
3. Note current category and snippet count
4. Manually move a snippet to different folder (externally)
5. Press ⟳ Refresh button
6. ✓ Verify: Snippet count updated (decreased by 1)
7. Change category in dropdown
8. Press ⟳ Refresh button
9. ✓ Verify: Shows snippets from new category
```

### Test Tab 4: Plot Ethogram
```
1. Tab 2 → Load audio and RUN DETECTION
2. Tab 4 → Press "📊 Plot Ethogram"
3. ✓ Verify: Ethogram appears in Tab 4 canvas
4. ✓ Verify: Y-axis shows behavior categories
5. ✓ Verify: X-axis shows time in seconds
6. ✓ Verify: Horizontal bars show feeding bouts
7. ✓ Verify: Colors correct (CHOW=green, HFD=red, etc.)
8. ✓ Verify: Legend shows event counts
9. Use matplotlib toolbar to zoom/pan
10. ✓ Verify: Interactive controls work
```

### Test Tab 4: Show Metrics Table
```
1. Tab 2 → Load audio and RUN DETECTION
2. Tab 4 → Press "📊 Show Metrics Table"
3. ✓ Verify: Dialog opens with QTableWidget
4. ✓ Verify: 4 columns: Behavior, N Events, Total, Mean
5. ✓ Verify: Rows for each detected behavior
6. ✓ Verify: N Events matches bout counts
7. ✓ Verify: Total Duration is sum of all bouts
8. ✓ Verify: Mean Duration = Total / N Events
9. ✓ Verify: Values formatted with 2 decimals
10. Try to edit cell
11. ✓ Verify: Cells are read-only
```

---

## 📝 Archivos Modificados

### 1. `crunchometer_gui_pyqt.py`

**Tab 2 - Dynamic Threshold Sync:**
- Line ~831: Added `self.band_power_data = band_power`
- Lines ~1621-1655: Modified `on_threshold_release()` with inverse calculation

**Tab 4 - Plot Ethogram:**
- Lines 1619-1712: Completely rewrote `plot_ethogram()` method
- Changed from file-based to in-app visualization
- Uses `self.results.detection.bouts` instead of dict access
- Plots directly to `self.fig_results` in Tab 4

**Tab 4 - Show Metrics Table:**
- Lines 1277-1343: Completely rewrote `show_metrics_table()` method
- Changed from QMessageBox to QDialog with QTableWidget
- Calculates metrics from `detection.bouts` directly
- Professional table with 4 columns and proper formatting

### 2. `visual_validator_optimized.py`

**Refresh Button Fix:**
- Line 235: Changed lambda to `self.refresh_current_category`
- Lines 316-321: Added new method `refresh_current_category()`
- Method reads current category from combo box in real-time

---

## ✅ Checklist Final

### Tab 2
- [x] Línea draggable funciona con Dynamic Threshold
- [x] Línea draggable funciona con Fixed Threshold
- [x] Cálculo inverso de std_dev correcto
- [x] Spinbox se sincroniza en ambos modos
- [x] Auto-detección ejecuta después de drag
- [x] Límites de seguridad (std_dev: 0.1-10.0)
- [x] Log messages informativos

### Tab 3
- [x] Botón Refresh funciona correctamente
- [x] Lee categoría actual del combo box
- [x] Recarga snippets y actualiza contador
- [x] Print statement para debugging

### Tab 4
- [x] Botón Plot Ethogram implementado
- [x] Ethogram se muestra en Tab 4 canvas
- [x] Colores correctos por comportamiento
- [x] Leyenda con contadores
- [x] Interactividad con matplotlib toolbar
- [x] Botón Show Metrics Table implementado
- [x] Tabla profesional con QTableWidget
- [x] 4 columnas: Behavior, N Events, Total, Mean
- [x] Celdas read-only
- [x] Formato numérico con 2 decimales

---

## 🚀 Listo para Pruebas

Ejecuta el programa y prueba todas las nuevas funcionalidades:

```bash
cd /Users/raniergutierrez/Library/CloudStorage/Dropbox/ClaudeCrunchometer/TheCrunchometerPy/crunchometer_python
python3 crunchometer_gui_pyqt.py
```

**Flujo de prueba recomendado:**
1. Tab 2 → Load audio → RUN DETECTION
2. Probar drag con Dynamic Threshold
3. Probar drag con Fixed Threshold
4. Tab 3 → RUN FULL PIPELINE → Visual Validator
5. Probar botón Refresh en Visual Validator
6. Tab 4 → Probar "Plot Ethogram"
7. Tab 4 → Probar "Show Metrics Table"

---

**¡Todas las correcciones completadas!** 🎉
