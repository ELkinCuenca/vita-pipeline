# Por qué 3.448 glosas están en BAJA

**Auditoría del clasificador de calidad · VITA V5.7.1**

> El corpus no tiene un problema de tracking. Tiene un problema de medición: el
> clasificador penaliza las glosas por 16 frames de padding que el propio pipeline
> añade a propósito. La cobertura real en la región activa es del **98,2 %**, no del 65,9 %.

| | |
|---|---|
| **Corpus** | 4.965 glosas procesadas con éxito |
| **Fuentes** | manifest v5.7.1 FULL + auditoría FULL_RECUPERADA + 4.965 JSON |
| **Reproducción del clasificador** | 100 % exacta sobre las 4.965 glosas |
| **Fecha** | 2026-09-13 |

---

## 1. Hallazgo principal

### El 94,9 % de las BAJA es un artefacto de medición

**3.273 de las 3.448 glosas BAJA** se degradan únicamente porque los frames de padding
entran en el denominador de la métrica de cobertura. No hay pérdida real de calidad de
animación en ellas.

El clasificador mide la cobertura de manos sobre el clip completo. Pero
`recortar_bordes_sin_manos()` conserva deliberadamente 8 frames antes de la primera mano
y 8 después de la última, como rampa de entrada y salida para que los brazos del avatar
no bajen bruscamente. Esos 16 frames no tienen manos **por diseño** — y luego se cuentan
como fallo de tracking.

En un clip medio de 54 frames, el padding son 15,3 frames: **el 28 % del clip**. Cuanto
más corta la glosa, mayor la penalización. Por eso la calidad actual correlaciona con la
duración (`r = +0,45`) y no con la calidad del movimiento.

```
┌────────┬──────────────────────────────────────────────┬────────┐
│  8 f   │   34 frames · seña activa · cobertura 98,2%  │  8 f   │
└────────┴──────────────────────────────────────────────┴────────┘
 padding                región activa                    padding
 (intencional)                                           (intencional)
```

---

## 2. Mecanismo: tres líneas de código que se contradicen

El trim añade el padding a propósito. La métrica se calcula después, sobre el clip ya
padded. El resultado es que el pipeline se penaliza a sí mismo por una decisión de diseño
correcta.

```python
# generador_dataset_vita_v5_7_1_global_contact_pair_preserving_FULL.py

 32  HAND_TRIM_PADDING = 8   # Padding sincronizado con PADDING_FRAMES del radar cinético.

1506  def recortar_bordes_sin_manos(datos_frames, fps, padding=HAND_TRIM_PADDING):
1509      """... elimina colas iniciales/finales donde no existe ninguna mano detectada,
1510      que para Unity generan bajadas innecesarias de brazos."""
1528      inicio = max(0, indices_con_mano[0]  - padding)      # ← conserva 8 frames SIN mano
1529      fin    = min(total-1, indices_con_mano[-1] + padding) # ← y 8 más al final

1547  def calcular_metricas_tracking(datos_frames):   # ← corre DESPUÉS del trim
1569      has_izq = len(f.get("mano_izquierda", [])) == 21  # ← local, no la global de Unity
1577      if has_any: metricas["c_cualquier_mano"] += 1
1596      metricas["p_cualquier"] = (c_cualquier_mano / total) * 100  # ← total incluye padding
```

Hay un **segundo desajuste** en la línea 1569: el clasificador cuenta `mano_izquierda`
(local), pero Unity reproduce `mano_izquierda_global` — la mano tras anchoring, blending y
pair-preserving. Sobre la región activa, la global llega al 98,2 % frente al 94,2 % de la
local.

### La evidencia descarta que el recorte oculte pérdida real

Si el borde sin manos fuera fallo de tracking y no padding, habría glosas con más de 8
frames muertos en los extremos. **No hay ninguna.**

| Medida | Inicio | Final | Lectura |
|---|---:|---:|---|
| Exactamente 8 frames | 4.758 (95,8 %) | 4.318 (87,0 %) | Coincide con `HAND_TRIM_PADDING` |
| Más de 8 frames | 0 | 0 | Ninguna pérdida real queda enmascarada |
| Máximo observado | 8 | 8 | Techo duro = el padding |
| Media | 7,76 | 7,50 | 15,3 frames ≈ 28 % del clip |

### Cobertura de manos según qué se mide

| Métrica | Media | Mediana | Qué representa |
|---|---:|---:|---|
| Local, clip completo | 65,9 % | — | Lo que mide hoy el clasificador |
| Global, clip completo | 68,7 % | 68,6 % | Añadir la mano global, sin quitar padding |
| Local, región activa | 94,2 % | 96,8 % | Quitar el padding |
| **Global, región activa** | **98,2 %** | **100 %** | **La calidad real que reproduce Unity** |

La misma distorsión afecta al gap. La métrica `MaxGapSinMano` vale exactamente 8 en el
**95,6 %** del corpus: no está midiendo huecos de tracking, está midiendo el bloque de
padding. El gap interno real tiene mediana **0** y media 0,67 frames.

---

## 3. Hallazgo secundario: el nivel ALTA es inalcanzable por construcción

La puerta de ALTA exige `gap ≤ 4`. Como el gap vale 8 en casi todo el corpus por el
padding, solo 100 glosas de 4.965 (el 2,0 %) pueden siquiera optar. Eso explica el techo
de 49 ALTA.

**Puerta ALTA bimanual evaluada sobre 3.445 glosas BAJA + MEDIA:**

| Condición | Glosas que la pasan | % |
|---|---:|---:|
| `p_any ≥ 90` | 51 | 1,5 % |
| `p_ambas ≥ 75` | 59 | 1,7 % |
| `p_izq ≥ 70` | 561 | 16,3 % |
| `p_der ≥ 70` | 535 | 15,5 % |
| `gap ≤ 4` | 50 | 1,5 % |
| **Las cinco a la vez** | **0** | **0 %** |

Y la condición que bloquea el ascenso a MEDIA es casi siempre la misma: `p_any < 70`
afecta al **91,1 %** de las BAJA bimanuales y al **99,7 %** de las unimanuales. El gap, en
cambio, solo bloquea al 0,7 %.

> **El 93 % de las BAJA está retenido por una sola métrica, y esa métrica está
> contaminada por el padding.**

---

## 4. Qué NO es el problema

Tres hipótesis razonables quedan descartadas por los datos. Conviene registrarlas para no
invertir esfuerzo ahí.

### 4.1 No hay tracking recuperable relajando filtros internos

Atribución de pérdida — 164.025 frames-mano en glosas BAJA:

| Canal | Frames | % pérdida | Naturaleza |
|---|---:|---:|---|
| `raw_hand_missing` | 163.037 | 99,4 % | Dominado por el padding |
| `local_hand_rejected` | 976 | 0,6 % | Sí depende de umbrales |
| `pose_missing` | 12 | 0,0 % | Irrelevante |
| `global_no_calculable` | 0 | 0,0 % | El anchoring nunca falla |

### 4.2 La calidad espacial real no distingue las clases

La divergencia de muñeca es prácticamente idéntica en BAJA, MEDIA y RECHAZAR — y en ALTA
es incluso *peor*. La nota actual no contiene información sobre la calidad del movimiento.

| Clase | n | Divergencia p90 | Cobertura región activa | Gap real | Frames activos |
|---|---:|---:|---:|---:|---:|
| ALTA | 49 | 0,145 | 99,70 % | 0,16 | 88,4 |
| MEDIA | 1.229 | 0,111 | 99,75 % | 0,16 | 51,0 |
| BAJA | 3.448 | 0,111 | 98,70 % | 0,54 | 34,2 |
| RECHAZAR | 239 | 0,115 | 81,64 % | 5,30 | 30,9 |

**Lectura:** BAJA y MEDIA son indistinguibles en cobertura real (98,7 % vs 99,8 %) y en
gap real (0,54 vs 0,16). Lo único que las separa de forma sistemática es la duración del
clip — 34 frames activos frente a 51.

### 4.3 La calidad del vídeo fuente no es el cuello de botella

La cobertura de pose corporal es del **100 %** en todo el corpus, en las cuatro clases.
Ninguna glosa BAJA lo está por resolución, ángulo o desenfoque generalizado.

---

## 5. Tabla 1 · Causa primaria de las 3.448 BAJA

Cada glosa BAJA se clasificó por la causa que sigue vigente *después* de medir sobre la
región activa con manos globales. Si al corregir la métrica la glosa asciende, su causa
primaria era el artefacto.

| Causa | n | % BAJA | Recuperable |
|---|---:|---:|---:|
| Artefacto de medición — padding contabilizado | 2.222 | 64,4 % | 100 % |
| Artefacto + unimanualidad estructural | 1.051 | 30,5 % | 100 % |
| Bimanual: ambas manos rara vez simultáneas | 145 | 4,2 % | ~45 % |
| Gaps internos grandes | 14 | 0,4 % | ~30 % |
| Landmarks rechazados por filtro local | 6 | 0,2 % | ~60 % |
| Otra / mixta | 6 | 0,2 % | ~25 % |
| Oclusión severa real | 4 | 0,1 % | ~10 % |
| **Recuperable sin volver a grabar** | **3.348** | **97,1 %** | — |

Solo **100 glosas (2,9 %)** tienen una causa realmente intrínseca al vídeo fuente.
Ninguna categoría requiere regrabar el corpus.

### Evidencia por causa (medias sobre región activa)

| Causa | n | Frames clip | Frames activos | Cob. clip | Cob. activa | Gap clip | Gap real |
|---|---:|---:|---:|---:|---:|---:|---:|
| Artefacto padding | 2.222 | 50,2 | 34,4 | 64,7 % | 99,2 % | 8,0 | 0,3 |
| Artefacto + unimanual | 1.051 | 47,7 | 31,9 | 61,1 % | 98,5 % | 8,0 | 0,6 |
| Bimanual no simultánea | 145 | 57,8 | 42,9 | 64,3 % | 96,0 % | 7,8 | 1,6 |
| Gaps internos grandes | 14 | 86,0 | 80,7 | 72,4 % | 79,8 % | 14,5 | 14,5 |
| Landmarks rechazados | 6 | 51,3 | 35,8 | 60,0 % | 96,7 % | 7,8 | 0,8 |
| Otra / mixta | 6 | 54,3 | 39,0 | 60,0 % | 89,4 % | 8,0 | 3,2 |
| Oclusión severa real | 4 | 75,0 | 63,0 | 54,7 % | 67,4 % | 19,0 | 19,0 |

---

## 6. Cambios ordenados por retorno

Simulados sobre los 4.965 JSON existentes aplicando la nueva lógica a los datos ya
medidos. **Sin regenerar nada.**

### C1 — Medir cobertura y gap sobre la región activa

Excluir del denominador los frames de padding: acotar la métrica entre el primer y el
último frame con mano. Es la corrección de un error de medición, no un relajamiento de
criterio.

> BAJA 3.448 → 566 · ALTA 49 → 2.758 · **ALTA+MEDIA 25,7 % → 88,4 % (+62,7 pp)**

### C4 — Medir sobre la mano global, no la local

Contar `mano_*_global` —lo que Unity reproduce— en lugar de `mano_*`. Alinea la nota con
el dato que realmente se anima.

> Sobre C1: ALTA → 3.768 · **ALTA+MEDIA → 94,7 % (+6,3 pp)**

### C5 — Recalibrar la puerta de ALTA

Con el gap ya limpio, `gap ≤ 4` deja de ser imposible pero `p_ambas ≥ 75` sigue siendo
severo para señas bimanuales asimétricas. Propuesta: `p_ambas ≥ 60`, `gap ≤ 6`.

> ALTA 3.837 → **4.144 (+307 glosas)**

### C3 — Unimanualidad estructural

Ya implementado en el generador. Aporta poco al total, pero corrige la semántica del
motivo en 1.051 glosas y evita penalizar señas de una sola mano por la ausencia inherente
de la otra.

> ALTA+MEDIA 94,7 % → **95,3 % (+0,6 pp)** · motivo correcto en 1.051 glosas

### C2 — Gap interno real

Queda absorbido por C1: al acotar la ventana, el gap ya excluye el bloque de padding. No
requiere trabajo adicional.

> Aporte marginal propio: **0 pp** — subsumido en C1

### ⛔ NO — Relajar los umbrales de MEDIA sin corregir la métrica

Bajar el umbral a `p_any ≥ 60` / `p_ambas ≥ 35` sube ALTA+MEDIA al 71,4 %, pero deja la
nota midiendo duración de clip en vez de calidad. Tapa el síntoma y destruye el poder
discriminante que queda.

> ALTA+MEDIA → 71,4 % · **no recomendado**

---

### No hace falta regenerar el corpus

Todas las métricas de región activa se computan desde los JSON ya existentes — así se
produjo esta simulación, sobre los 4.965 archivos. Aplicar C1–C5 es un **re-scoring**:
recorrer los JSON, recalcular `qc_*` y `calidad_unity`, reescribir metadata. Sin volver a
descargar vídeo y sin volver a correr MediaPipe.

---

## 7. Tabla 2 · Distribución actual frente a proyectada

| Calidad | Actual | % | Proyectado | % | Δ |
|---|---:|---:|---:|---:|---:|
| ALTA | 49 | 1,0 % | 4.144 | 83,5 % | +4.095 |
| MEDIA | 1.229 | 24,8 % | 588 | 11,8 % | −641 |
| BAJA | 3.448 | 69,4 % | 232 | 4,7 % | −3.216 |
| RECHAZAR | 239 | 4,8 % | 1 | 0,0 % | −238 |
| **ALTA + MEDIA** | **1.278** | **25,7 %** | **4.732** | **95,3 %** | **+69,6 pp** |

Destino de las 3.448 BAJA actuales: **2.828 pasan a ALTA** (82,0 %), 445 a MEDIA (12,9 %)
y 175 permanecen en BAJA (5,1 %).

## Tabla 3 · Simulación acumulativa por escenario

| Escenario | ALTA | MEDIA | BAJA | RECH. | ALTA+MEDIA |
|---|---:|---:|---:|---:|---:|
| Baseline actual | 49 | 1.229 | 3.448 | 239 | 25,7 % |
| C1 región activa (local) | 2.758 | 1.629 | 566 | 12 | 88,4 % |
| C1 + C2 gap interno | 2.758 | 1.629 | 566 | 12 | 88,4 % |
| C1 + C2 + C3 unimanual | 2.907 | 1.555 | 491 | 12 | 89,9 % |
| C4 región activa global | 3.768 | 932 | 264 | 1 | 94,7 % |
| C4 + C3 | 3.837 | 895 | 232 | 1 | 95,3 % |
| **C4 + C3 + C5 recalibrado** | **4.144** | **588** | **232** | **1** | **95,3 %** |

---

## 8. Validación: por qué la nueva nota sí mide calidad

Una clasificación correcta debe ordenar las clases sobre las métricas reales. La actual no
lo hace; la propuesta sí.

| Clase | Cobertura actual | Gap actual | Cobertura propuesta | Gap propuesto |
|---|---:|---:|---:|---:|
| ALTA | 99,70 % | 0,16 | 99,64 % | 0,15 |
| MEDIA | 99,75 % | 0,16 | 91,54 % | 2,85 |
| BAJA | 98,70 % | 0,54 | 88,42 % | 4,42 |
| RECHAZAR | 81,64 % | 5,30 | 48,72 % | 9,00 |

En la columna actual, ALTA y MEDIA y BAJA se solapan (99,70 / 99,75 / 98,70). En la
propuesta las cuatro clases quedan ordenadas y separadas en cobertura y en gap.

### Caso de control: HOLA

47 frames, de los cuales 8 + 8 son padding y 31 son seña activa. Mano derecha ausente por
ser seña unimanual. Cobertura medida hoy: 66,0 %. Cobertura real de la mano activa: 100 %,
con gap interno 0. Pasa de **BAJA** a **ALTA** por la vía de unimanualidad estructural.

### Las 232 que siguen en BAJA

193 de ellas están marcadas como bimanuales y tienen una media de solo 32,6 % de frames
con ambas manos simultáneas. Son el residuo legítimo: señas donde una mano ocluye a la
otra de forma persistente. Convendría revisar si la marca `Bimanual` del CSV es correcta
en ese subconjunto antes de darlas por perdidas.

### Matiz honesto sobre el padding

En los frames de padding no hay manos ni locales ni globales: `ObtenerManoParaIK` devuelve
`null` y el brazo cae a la pose de reposo. Eso es el comportamiento buscado — son la rampa
de entrada y salida de la seña, y con `timeoutReposoFrames = 30` ocho frames ni siquiera
disparan el timeout. Excluirlos de la *nota de calidad* es correcto; no significa que sean
invisibles, sino que no son un defecto.

---

## Fuentes y método

- `manifest_procesamiento_v5_7_1_global_contact_pair_preserving_full.csv` — 5.425 filas,
  4.965 EXITO
- `auditoria_v57_1_FULL_RECUPERADA/audit_glosario_v57_1_resumen.csv` — 4.960 filas,
  126 columnas
- 4.965 JSON de `Dataset_VITA_JSON_V5_7_1_GLOBAL_CONTACT_PAIR_PRESERVING_FULL`

**Método:** el clasificador actual se reprodujo con 100 % de coincidencia sobre las 4.965
glosas antes de simular ninguna variante.

**Nota:** las 404 RECHAZAR del manifest incluyen 165 filas `FALLIDO_MEDIAPIPE` sin JSON;
entre las 4.965 procesadas con éxito son 239.

**Versión interactiva:** https://claude.ai/code/artifact/451f651f-6e4b-40ed-ac1f-b4923efc494f
