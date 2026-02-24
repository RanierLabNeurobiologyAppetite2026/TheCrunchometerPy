# Mejoras Tab 4: Toggle de Vista Ethogram

## Fecha: 2026-02-01

---

## 🎯 Nueva Funcionalidad Implementada

### ✨ Toggle de Vista: Colapsada vs Separada

**Problema anterior:**
- El ethogram siempre mostraba las conductas en filas separadas (CHOW, HFD, GNAWING)
- No había opción para ver todas las conductas en una sola línea temporal

**Nueva funcionalidad:**
```
Usuario puede alternar entre:
1. Vista Separada (default): Cada conducta en su propia fila
2. Vista Colapsada: Todas las conductas en una sola línea temporal
```

**Características:**
- ✅ **Checkbox Interactivo:** Toggle "Collapsed View" en Tab 4
- ✅ **Cambio Instantáneo:** Al hacer check/uncheck, se actualiza el gráfico automáticamente
- ✅ **Sin Popups:** Actualización silenciosa (no muestra dialog al cambiar vista)
- ✅ **Título Dinámico:** Indica qué vista está activa en el título del gráfico
- ✅ **Default Inteligente:** Por defecto muestra vista separada (más informativa)

---

## 📊 Comparación de Vistas

### Vista Separada (Default - Unchecked):
```
┌────────────────────────────────────────────┐
│ Ethogram - Feeding Behavior (Separated)   │
├────────────────────────────────────────────┤
│ CHOW    │ ████  ████  ████                │
│ HFD     │   ████    ████                  │
│ GNAWING │      ████                       │
└────────────────────────────────────────────┘
   0s     Time (s)                   7200s
```

**Ventajas:**
- ✅ Fácil identificar cada tipo de conducta
- ✅ Comparar duración entre conductas
- ✅ Ver distribución temporal de cada conducta
- ✅ Mejor para análisis científico detallado

---

### Vista Colapsada (Checked):
```
┌────────────────────────────────────────────┐
│ Ethogram - Feeding Behavior (Collapsed)   │
├────────────────────────────────────────────┤
│ All     │ ██████████████████████          │
│ Behaviors│                                 │
└────────────────────────────────────────────┘
   0s     Time (s)                   7200s
```

**Ventajas:**
- ✅ Vista compacta de toda la actividad
- ✅ Identificar períodos de actividad vs inactividad
- ✅ Ver densidad temporal de eventos
- ✅ Mejor para presentaciones/overview

---

## 🎨 Interfaz de Usuario

### Ubicación del Toggle:
```
Tab 4 → Controls Section:
┌──────────────────────────────────────────┐
│ [📊 Show Metrics Table]                  │
│ [📋 Show Matrix Data]                    │
│ [📁 Export to Excel]                     │
│ [📈 Export Figures]                      │
│ [☐ Collapsed View]  ← NUEVO              │
│ [📊 Plot Ethogram]                       │
└──────────────────────────────────────────┘
```

### Comportamiento:
```
User flow:
1. Run Full Pipeline (Tab 3) o Load results
2. Tab 4 → Plot Ethogram (muestra vista separada por default)
3. Check "Collapsed View" → Gráfico se actualiza instantáneamente a vista colapsada
4. Uncheck → Regresa a vista separada automáticamente
```

---

## 💡 Casos de Uso

### Caso 1: Análisis Científico Detallado
```
Científico quiere analizar diferencias entre CHOW y HFD:

✅ USAR: Vista Separada (default)
- Fácil comparar duración de bouts entre dietas
- Ver distribución temporal de cada conducta
- Identificar patrones específicos de CHOW vs HFD
```

### Caso 2: Presentación en Conferencia
```
Presentador quiere mostrar overview de actividad total:

✅ USAR: Vista Colapsada
- Slide más limpio y compacto
- Enfoca en períodos activos vs inactivos
- Menos clutter visual
- Audiencia ve el "big picture"
```

### Caso 3: Identificar Períodos de Inactividad
```
Investigador busca gaps largos sin alimentación:

✅ USAR: Vista Colapsada
- Gaps son más evidentes en línea única
- Fácil medir duración de períodos sin eventos
- Identificar posibles problemas en recording
```

### Caso 4: Comparación de Comportamientos
```
Análisis comparativo CHOW vs HFD vs GNAWING:

✅ USAR: Vista Separada
- Cada conducta claramente diferenciada
- Métricas visuales por conducta
- Facilita análisis estadístico posterior
```

---

## 🔧 Detalles Técnicos

### Implementación del Checkbox
```python
# Tab 4 Controls Section (Line ~348-351)
self.check_ethogram_collapsed = QCheckBox("Collapsed View")
self.check_ethogram_collapsed.setChecked(False)  # Default: separated view
self.check_ethogram_collapsed.setToolTip("Show all behaviors in single timeline (collapsed) or separated by behavior")
self.check_ethogram_collapsed.stateChanged.connect(self.on_ethogram_view_changed)
```

**Características:**
- Checkbox unchecked por defecto (vista separada)
- Tooltip explicativo
- Conectado a signal `stateChanged` para auto-actualización

---

### Event Handler
```python
# Line ~1872-1876
def on_ethogram_view_changed(self):
    """Handle ethogram view mode change (collapsed vs separated)."""
    # Only re-plot if we have data
    if self.results is not None:
        self.plot_ethogram(show_dialog=False)  # Silent re-plot
```

**Lógica:**
1. Detecta cambio en checkbox
2. Verifica que hay datos cargados
3. Re-plotea ethogram en modo silencioso (sin popup)
4. Usuario ve cambio instantáneo

---

### Modified plot_ethogram() Method
```python
# Line ~1878-2035 (approx)
def plot_ethogram(self, show_dialog=True):
    """Plot ethogram visualization in Tab 4.

    Args:
        show_dialog: Show success dialog (default True). Set False for silent updates.
    """
    # ... existing data loading ...

    # Check view mode: collapsed or separated
    collapsed_view = self.check_ethogram_collapsed.isChecked()

    if collapsed_view:
        # COLLAPSED VIEW: All behaviors on single timeline
        for bout in feeding_bouts:
            ax.barh(
                0.5,  # All on same y-level
                bout.duration,
                left=bout.start_time,
                height=0.8,
                color=colors.get(behavior, 'blue'),
                alpha=0.7,
                edgecolor='black',
                linewidth=0.5
            )

        # Formatting for collapsed view
        ax.set_yticks([0.5])
        ax.set_yticklabels(['All Behaviors'])
        ax.set_title('... (Collapsed View)', ...)
        ax.set_ylim([0, 1])

    else:
        # SEPARATED VIEW: Each behavior on own row
        y_positions = {'CHOW': 2, 'HFD': 1, 'GNAWING': 0}

        for bout in feeding_bouts:
            y_pos = y_positions.get(behavior, 0)
            ax.barh(y_pos, bout.duration, left=bout.start_time, ...)

        # Formatting for separated view
        ax.set_yticks(list(y_positions.values()))
        ax.set_yticklabels(list(y_positions.keys()))
        ax.set_title('... (Separated View)', ...)
```

**Key Changes:**
1. Added `show_dialog` parameter for silent updates
2. Check `collapsed_view` state from checkbox
3. Conditional plotting logic based on view mode
4. Different y-axis configuration per view
5. Dynamic title showing current view mode

---

### Silent Mode
```python
# When called from button: show dialog
self.plot_ethogram(show_dialog=True)

# When called from checkbox toggle: silent
self.plot_ethogram(show_dialog=False)
```

**Beneficio:**
- ✅ Manual plot → Muestra confirmación
- ✅ Auto-update (toggle) → Silencioso, fluido
- ✅ Mejor UX: No interrumpe workflow con popups

---

## 🧪 Testing

### Test 1: Toggle Functionality
```
1. Load results in Tab 4
2. Click "Plot Ethogram"
3. ✓ Verify: Separated view shown (default)
4. Check "Collapsed View" checkbox
5. ✓ Verify: Graph updates instantly to collapsed view
6. ✓ Verify: Title changes to "(Collapsed View)"
7. ✓ Verify: All bouts on single y-level (0.5)
8. ✓ Verify: Y-axis shows "All Behaviors"
9. Uncheck "Collapsed View"
10. ✓ Verify: Graph returns to separated view
11. ✓ Verify: Title changes to "(Separated View)"
12. ✓ Verify: Bouts separated by behavior (CHOW=2, HFD=1, GNAWING=0)
```

### Test 2: Silent Update (No Popup)
```
1. Plot ethogram (first time)
2. ✓ Verify: Success dialog appears
3. Toggle "Collapsed View" checkbox
4. ✓ Verify: Graph updates WITHOUT showing dialog
5. Toggle again
6. ✓ Verify: Still no dialog (silent update)
7. Click "Plot Ethogram" button again
8. ✓ Verify: Dialog appears (manual plot shows confirmation)
```

### Test 3: Legend Consistency
```
1. Plot ethogram in separated view
2. Note legend contents (CHOW, HFD, GNAWING with counts)
3. Switch to collapsed view
4. ✓ Verify: Legend shows same behaviors with same counts
5. ✓ Verify: Colors remain consistent (CHOW=gold, HFD=orangered, GNAWING=black)
6. Switch back to separated view
7. ✓ Verify: Legend unchanged
```

### Test 4: Edge Cases
```
Test A: Toggle before data loaded
1. Open app, go to Tab 4
2. Toggle "Collapsed View" checkbox
3. ✓ Verify: No error, no crash
4. ✓ Verify: Checkbox state changes correctly

Test B: Multiple rapid toggles
1. Load results and plot ethogram
2. Rapidly toggle checkbox on/off 5-10 times
3. ✓ Verify: Graph updates correctly each time
4. ✓ Verify: No performance issues or lag

Test C: Toggle with only one behavior type
1. Create dataset with only CHOW bouts
2. Plot ethogram
3. Toggle view
4. ✓ Verify: Both views work correctly
5. ✓ Verify: No errors with y_positions lookup
```

---

## ✅ Checklist Final

### Funcionalidades Implementadas:
- [x] Checkbox "Collapsed View" en Tab 4
- [x] Event handler `on_ethogram_view_changed()`
- [x] Parámetro `show_dialog` en `plot_ethogram()`
- [x] Vista colapsada (todos en y=0.5)
- [x] Vista separada (y_positions por conducta)
- [x] Actualización automática al cambiar checkbox
- [x] Actualización silenciosa (sin popup)
- [x] Título dinámico indicando vista activa
- [x] Tooltip explicativo en checkbox
- [x] Default a vista separada

### Características de UX:
- [x] Cambio instantáneo (no necesita re-plotear manualmente)
- [x] Feedback visual inmediato
- [x] Sin popups molestos durante toggle
- [x] Vista default más informativa (separada)
- [x] Consistencia de colores entre vistas
- [x] Legend consistente entre vistas

### Optimizaciones:
- [x] Silent mode para auto-updates
- [x] Verificación de datos antes de re-plotear
- [x] No re-dibuja si no hay datos cargados

---

## 🚀 Cómo Usar la Nueva Funcionalidad

### Método 1: Vista Default (Separada)
```
1. Tab 3 → Run Full Pipeline
2. Tab 4 → Plot Ethogram
3. Observa ethogram con conductas separadas (default)
```

### Método 2: Cambiar a Vista Colapsada
```
1. Tab 4 → Plot Ethogram (vista separada)
2. Check "Collapsed View" checkbox
3. ¡Gráfico se actualiza instantáneamente a vista colapsada!
```

### Método 3: Alternar Entre Vistas
```
1. Plot ethogram
2. Check/uncheck "Collapsed View" cuantas veces quieras
3. Cada cambio actualiza el gráfico automáticamente
4. Sin necesidad de presionar "Plot Ethogram" otra vez
```

---

## 📈 Beneficios Finales

### Para el Usuario:
- 🎯 **Flexibilidad:** Elige la vista que mejor se adapte a su análisis
- ⚡ **Instantáneo:** Cambio de vista sin esperas
- 🎨 **Visual:** Fácil comparar ambas vistas
- 😊 **Simple:** Solo un checkbox, intuitivo

### Para el Científico:
- 📊 **Análisis Detallado:** Vista separada para comparaciones
- 📈 **Overview Rápido:** Vista colapsada para big picture
- 🔬 **Presentaciones:** Vista colapsada para slides/papers
- 📉 **Publicaciones:** Vista separada para figuras científicas

### Para Presentaciones:
- 🎤 **Slides Limpios:** Vista colapsada es más compacta
- 👥 **Audiencia:** Más fácil de entender para no-expertos
- 📊 **Posters:** Ambas vistas útiles según contexto
- ✨ **Profesional:** Opciones flexibles demuestran sofisticación

---

## 📝 Archivos Modificados

### `crunchometer_gui_pyqt.py`

**Líneas modificadas/agregadas:**

1. **Lines 348-351:** Checkbox y conexión de signal
   ```python
   self.check_ethogram_collapsed = QCheckBox("Collapsed View")
   self.check_ethogram_collapsed.setChecked(False)
   self.check_ethogram_collapsed.setToolTip("...")
   self.check_ethogram_collapsed.stateChanged.connect(self.on_ethogram_view_changed)
   ```

2. **Lines 1872-1876:** Event handler method
   ```python
   def on_ethogram_view_changed(self):
       """Handle ethogram view mode change (collapsed vs separated)."""
       if self.results is not None:
           self.plot_ethogram(show_dialog=False)
   ```

3. **Lines 1878-2035:** Modified plot_ethogram() method
   - Added `show_dialog` parameter
   - Added `collapsed_view` check
   - Conditional plotting logic (if/else for two views)
   - Dynamic title
   - Sorted behaviors in legend

---

## 🎉 Conclusión

El toggle de vista para el ethogram está completamente implementado y funcional. Permite a los usuarios alternar fácilmente entre:

- **Vista Separada:** Análisis detallado, cada conducta en su fila
- **Vista Colapsada:** Overview compacto, todas las conductas en una línea

La funcionalidad es:
- ✅ Instantánea (auto-actualización)
- ✅ Silenciosa (sin popups molestos)
- ✅ Intuitiva (solo un checkbox)
- ✅ Flexible (cambia cuantas veces quieras)

**¡Mejora completada y lista para uso!** 🎊

El Tab 4 ahora ofrece dos vistas complementarias del ethogram, adaptándose a diferentes necesidades de análisis y presentación.
