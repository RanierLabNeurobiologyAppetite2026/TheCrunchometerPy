# FLUJO CORRECTO DEL PIPELINE - The Crunchometer

## PROBLEMA IDENTIFICADO

El código Python actual tiene **3 botones separados**:
- 📹 Create Snippets
- 👁️ Visual Validator
- ▶ Run Complete Analysis

**ESTO ESTÁ MAL ❌**

## FLUJO CORRECTO (MATLAB)

Debe haber **1 solo botón**: **"RUN FULL PIPELINE"** que ejecute:

```
BtnRunFullPipelinePushed():
  1. LOCK UI
  2. DATA CHECK (ActiveMatrix, ROIs, Video)
  3. CLEAN old snippet folder
  4. GENERATE SNIPPETS (SnippetMakerAudio_Optimized)
  5. SORT BY MOTION ENERGY (usando ROI masks)
  6. LAUNCH VALIDATION (TheCrunchometerMontage)
  7. WAIT for user to finish validation ⏸️
  8. SYNC changes (sorted_snippets)
  9. CALCULATE tables
  10. AUTO-SAVE .mat file
  11. SWITCH to Tab 4
  12. PLOT results
  13. UNLOCK UI
```

## CÓDIGO MATLAB (líneas 504-615)

```matlab
function BtnRunFullPipelinePushed(app, ~)
    % 0. LOCK
    app.BtnRunFullPipeline.Enable = 'off';
    app.UIFigure.Pointer = 'watch';

    % 1. Check data
    if isempty(app.ActiveMatrix), return; end
    if isempty(app.ROI_Chow) || ~isvalid(app.ROI_Chow), return; end

    % 2. Clean old folder
    folderName = [prefix name];
    snippetFolder = fullfile(pwd, folderName);
    if exist(snippetFolder, 'dir')
        rmdir(snippetFolder, 's');
    end

    % 3. Generate snippets
    SnippetMakerAudio_Optimized(videoFull, timeIntervals, ...);

    % 4. Sort by motion
    files = dir(fullfile(snippetFolder, '*.mp4'));
    parfor k = 1:nFiles
        [mov_bin, ~] = Mass_Center_From_MP4_Binary(fullPaths{k});
        avgC = mean(Motion_Energy(mov_bin, mask_Chow));
        avgH = mean(Motion_Energy(mov_bin, mask_HFD));
        if avgC > avgH, newLabels(k) = 1;
        else newLabels(k) = 2; end
    end

    % Move files to subfolders
    for k = 1:nFiles
        movefile(fullfile(snippetFolder, file), ...
                 fullfile(snippetFolder, subfolder, file));
    end

    % 5. Launch validation AND WAIT ⏸️
    hMontage = TheCrunchometerMontage(snippetFolder);
    uiwait(figToWait);  % ← KEY: WAIT for user!

    % 6. Sync changes
    app.ActiveMatrix = sorted_snippets(snippetFolder, app.ActiveMatrix, behaviors);

    % 7. Calculate & Save
    app.calculateTables();
    app.saveMatFile();

    % 8. Show results
    app.TabGroup.SelectedTab = app.TabResults;
    app.plotResults();

    % 9. UNLOCK
    app.BtnRunFullPipeline.Enable = 'on';
end
```

## KEY POINTS

### 1. **UN SOLO BOTÓN**
No separar en múltiples botones. El usuario solo hace click UNA VEZ.

### 2. **ESPERAR VALIDACIÓN**
```matlab
uiwait(figToWait);  % Bloquea hasta que el usuario cierre la ventana
```

En Python:
```python
validator.exec_()  # Si es QDialog
# O implementar señal de "validation_complete"
```

### 3. **SINCRONIZAR CAMBIOS**
Después de la validación, usar `sorted_snippets()` para actualizar la matriz con los cambios del usuario.

### 4. **CARPETA DE SNIPPETS**
La carpeta SE CREA automáticamente con el formato:
```
Snippets_Threshold_<VideoName>/
├── Artifact/
├── Chow/
├── HFD/
└── Gnawing/
```

### 5. **MOTION ENERGY CLASSIFICATION**
Usa `Mass_Center_From_MP4_Binary` y `Motion_Energy` para clasificar cada snippet según qué ROI tiene más movimiento.

## SOLUCIÓN PARA PYTHON

Crear una función `run_full_pipeline()` que replique EXACTAMENTE el flujo MATLAB:

```python
def run_full_pipeline(self):
    # 1. Lock UI
    self.btn_pipeline.setEnabled(False)
    self.setCursor(Qt.WaitCursor)

    # 2. Check data
    if self.results is None:
        QMessageBox.warning(self, "No Data", "Run detection first")
        return

    if self.roi_chow is None or self.roi_hfd is None:
        QMessageBox.warning(self, "No ROIs", "Draw ROIs first")
        return

    # 3. Clean old folder
    snippets_folder = Path(f"Snippets_{method}_{video_name}")
    if snippets_folder.exists():
        shutil.rmtree(snippets_folder)

    # 4. Generate snippets
    from snippet_maker import create_snippets_from_detection
    snippets_folder = create_snippets_from_detection(...)

    # 5. Sort by motion energy
    self._sort_snippets_by_motion(snippets_folder)

    # 6. Launch validator AND WAIT
    validator = VisualValidator(snippets_folder)
    validator.exec_()  # Block until user closes

    # 7. Sync changes
    self._sync_snippet_changes(snippets_folder)

    # 8. Calculate & save
    self._calculate_tables()
    self._save_mat_file()

    # 9. Show results
    self.tabs.setCurrentIndex(3)  # Switch to Tab 4
    self._plot_results()

    # 10. Unlock
    self.btn_pipeline.setEnabled(True)
    self.setCursor(Qt.ArrowCursor)
```

## CONCLUSIÓN

El error actual es que el código Python no sigue el flujo del MATLAB. Necesita:

1. ✅ Integrar todo en UN botón
2. ✅ Generar carpeta de snippets automáticamente
3. ✅ Clasificar por motion energy ANTES de validación
4. ✅ ESPERAR a que el usuario termine validación
5. ✅ Sincronizar cambios DESPUÉS de validación
6. ✅ Auto-save y mostrar resultados

**Sin estos pasos, el pipeline falla.**
