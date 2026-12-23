# Reanálisis del clasificador de calidad del corpus VITA

**Documento técnico de trazabilidad · Proyecto VITA V5.7.x**
**Fecha:** 2026-09-13
**Alcance:** diagnóstico del clasificador `CalidadUnity`, siete cambios (C1–C7) y re-scoring completo sobre el corpus existente, sin regeneración.

---

## Índice

1. [Resumen ejecutivo](#1-resumen-ejecutivo)
2. [Hallazgo principal: el artefacto de padding](#2-hallazgo-principal-el-artefacto-de-padding)
3. [Evidencia complementaria](#3-evidencia-complementaria)
4. [Los siete cambios (C1–C7)](#4-los-siete-cambios-c1c7)
5. [Evolución de la distribución](#5-evolución-de-la-distribución)
6. [Las 77 glosas BAJA restantes](#6-las-77-glosas-baja-restantes)
7. [Casos de control verificados](#7-casos-de-control-verificados)
8. [Verificación de integridad](#8-verificación-de-integridad)
9. [Hallazgo negativo: el gap 15 % / 80 %](#9-hallazgo-negativo-el-gap-15--80-)
10. [Redacción sugerida para el artículo](#10-redacción-sugerida-para-el-artículo)
11. [Reproducibilidad](#11-reproducibilidad)

---

## 1. Resumen ejecutivo

El clasificador de calidad `CalidadUnity` asignaba la categoría BAJA al 69,4 % del corpus (3.448 de 4.965 glosas). El reanálisis establece que **el 94,9 % de esas BAJA (3.273 glosas) no reflejaba degradación real de la animación, sino un artefacto de medición**: la métrica de cobertura de manos incluía en su denominador los 16 frames de padding que el propio pipeline añade de forma deliberada como rampa de entrada y salida de la seña.

Corregida la medición y recalibrados los umbrales que dependían de ella, la distribución pasa de **25,7 % ALTA+MEDIA a 98,4 %**, sin regenerar el corpus, sin volver a descargar vídeo y sin volver a ejecutar MediaPipe. Todo el trabajo es un *re-scoring* sobre los JSON existentes.

Seis de los siete cambios (C1–C6) corrigen un error de medición. Uno (C7) es una decisión de criterio explícita y se documenta como tal.

| Métrica | Baseline v5.7.1 | Final v5.7.6 |
|---|---:|---:|
| ALTA | 49 (1,0 %) | 4.143 (83,4 %) |
| ALTA + MEDIA | 25,7 % | 98,4 % |
| BAJA | 3.448 (69,4 %) | 77 (1,6 %) |
| Cobertura de manos medida | 65,9 % | 98,2 % |

*(Cifras sobre el corpus del pipeline, 4.965 glosas. Ver §5 para Unity.)*

---

## 2. Hallazgo principal: el artefacto de padding

### 2.1 Mecanismo

Tres fragmentos del generador se contradicen entre sí:

```python
# generador_dataset_vita_v5_7_1_global_contact_pair_preserving_FULL.py

 32  HAND_TRIM_PADDING = 8   # Padding sincronizado con PADDING_FRAMES del radar cinético.

1506  def recortar_bordes_sin_manos(datos_frames, fps, padding=HAND_TRIM_PADDING):
1509      """... elimina colas iniciales/finales donde no existe ninguna mano detectada,
1510      que para Unity generan bajadas innecesarias de brazos."""
1528      inicio = max(0, indices_con_mano[0]  - padding)        # conserva 8 frames SIN mano
1529      fin    = min(total-1, indices_con_mano[-1] + padding)  # y 8 más al final

1547  def calcular_metricas_tracking(datos_frames):    # se ejecuta DESPUÉS del trim
1569      has_izq = len(f.get("mano_izquierda", [])) == 21   # mano local, no la global
1577      if has_any: metricas["c_cualquier_mano"] += 1
1596      metricas["p_cualquier"] = (c_cualquier_mano / total) * 100   # total incluye padding
```

`recortar_bordes_sin_manos()` conserva **intencionadamente** 8 frames antes de la primera mano detectada y 8 después de la última, como rampa para que los brazos del avatar no bajen bruscamente. `calcular_metricas_tracking()` se ejecuta después sobre el clip ya *padded* y cuenta esos 16 frames como fallo de tracking.

El pipeline se penaliza a sí mismo por una decisión de diseño correcta.

### 2.2 Cuantificación del padding

| Medida | Inicio | Final | Lectura |
|---|---:|---:|---|
| Exactamente 8 frames | 4.758 (95,8 %) | 4.318 (87,0 %) | Coincide con `HAND_TRIM_PADDING` |
| Más de 8 frames | **0** | **0** | Ninguna pérdida real queda enmascarada |
| Máximo observado | 8 | 8 | Techo duro = el padding |
| Media | 7,76 | 7,50 | 15,3 frames por glosa |

La ausencia total de casos con más de 8 frames muertos en los extremos es la prueba decisiva: **todo el borde sin manos es padding por construcción**, nunca pérdida de tracking. Acotar la métrica a la región activa no puede enmascarar degradación real.

Longitud media del clip: **53,99 frames**. Región activa media: **38,73 frames**. El padding representa el **28 %** del denominador. En la submuestra de 250 glosas BAJA la proporción sube al **32,3 %**, porque las glosas BAJA son sistemáticamente más cortas.

### 2.3 Cobertura de manos según qué se mide

| Métrica | Media | Mediana | Qué representa |
|---|---:|---:|---|
| Local, clip completo | 65,9 % | — | Lo que medía el clasificador |
| Global, clip completo | 68,7 % | 68,6 % | Mano global, sin quitar padding |
| Local, región activa | 94,2 % | 96,8 % | Quitar el padding |
| **Global, región activa** | **98,2 %** | **100 %** | **La calidad real que reproduce Unity** |

La diferencia entre la primera y la última fila —**32,3 puntos porcentuales**— es la magnitud completa del artefacto.

### 2.4 El gap también estaba contaminado

`MaxGapSinMano` vale **exactamente 8 en 4.747 de 4.965 glosas (95,6 %)**. No estaba midiendo huecos de tracking: estaba midiendo el bloque de padding.

| Métrica de gap | Valor |
|---|---:|
| `gap == 8` (el padding) | 95,6 % del corpus |
| `gap <= 4` (puerta de ALTA) | 100 glosas (2,0 %) |
| Gap interno real (global, región activa) — media | 0,67 frames |
| Gap interno real — mediana | **0 frames** |

### 2.5 Consecuencia: la categoría ALTA era inalcanzable

Evaluando cada condición de la puerta ALTA bimanual por separado sobre las 3.445 glosas bimanuales clasificadas BAJA o MEDIA:

| Condición | Glosas que la pasan | % |
|---|---:|---:|
| `p_any >= 90` | 51 | 1,5 % |
| `p_ambas >= 75` | 59 | 1,7 % |
| `p_izq >= 70` | 561 | 16,3 % |
| `p_der >= 70` | 535 | 15,5 % |
| `gap <= 4` | 50 | 1,5 % |
| **Las cinco simultáneamente** | **0** | **0 %** |

Con el gap valiendo 8 en el 95,6 % del corpus, la condición `gap <= 4` dejaba estructuralmente fuera a casi todas las glosas. Esto explica el techo de 49 ALTA en todo el corpus.

### 2.6 Restricción vinculante

¿Qué condición exacta impedía el ascenso a MEDIA?

| Grupo | `p_any < 70` | `p_ambas < 45` | `gap > 10` |
|---|---:|---:|---:|
| BAJA bimanual (n = 2.391) | **91,1 %** | 45,1 % | 0,7 % |
| BAJA unimanual (n = 1.057) | **99,7 %** | — | 0,5 % |

**El 93 % de las BAJA estaba retenido por una sola métrica —`p_any`— y esa métrica estaba contaminada por el padding.** El gap, pese a valer 8 casi siempre, apenas bloqueaba (su umbral MEDIA era 10).

---

## 3. Evidencia complementaria

### 3.1 No había tracking recuperable relajando filtros internos

Atribución de la pérdida de mano en las 3.448 glosas BAJA (164.025 frames-mano):

| Canal | Frames | % de la pérdida | Naturaleza |
|---|---:|---:|---|
| `raw_hand_missing` | 163.037 | 99,4 % | Dominado por el padding |
| `local_hand_rejected` | 976 | 0,6 % | Sí depende de umbrales |
| `pose_missing` | 12 | 0,0 % | Irrelevante |
| `global_no_calculable` | 0 | 0,0 % | El anchoring nunca falla |

Descarta la hipótesis de que relajar los filtros internos del generador (`HAND_SCALE_REJECT_*`, `HAND_JUMP_THRESHOLD`) recuperaría cobertura: no hay nada que recuperar.

### 3.2 La calidad espacial real no distinguía las clases

| Clase | n | Divergencia p90 | Calidad espacial BAJA | Cobertura región activa | Gap real | Frames activos |
|---|---:|---:|---:|---:|---:|---:|
| ALTA | 49 | 0,145 | 0,090 | 99,70 % | 0,16 | 88,4 |
| MEDIA | 1.229 | 0,111 | 0,064 | 99,75 % | 0,16 | 51,0 |
| BAJA | 3.448 | 0,111 | 0,083 | 98,70 % | 0,54 | 34,2 |
| RECHAZAR | 239 | 0,115 | 0,083 | 81,64 % | 5,30 | 30,9 |

Dos lecturas:

- **La divergencia de muñeca es idéntica** en BAJA, MEDIA y RECHAZAR (0,111–0,115), y en ALTA es incluso *peor* (0,145). La nota no contenía información sobre la calidad del movimiento.
- **BAJA y MEDIA son indistinguibles** en cobertura real (98,70 % vs 99,75 %) y en gap real (0,54 vs 0,16). Lo único que las separaba sistemáticamente era la duración del clip: 34,2 frames activos frente a 51,0.

### 3.3 El clasificador estaba midiendo duración

| Correlación | r |
|---|---:|
| n.º de frames ↔ cobertura medida | **+0,447** |
| % del clip ocupado por padding ↔ cobertura medida | **−0,573** |

Longitud media del clip por clase: ALTA 88,4 · MEDIA 65,4 · BAJA 49,9 · RECHAZAR 46,7 frames. Como el padding es una constante de 16 frames, penaliza proporcionalmente más a las glosas cortas.

### 3.4 La calidad del vídeo fuente no era el cuello de botella

La cobertura de pose corporal es del **100 % en todo el corpus**, en las cuatro clases. Ninguna glosa estaba en BAJA por resolución, ángulo o desenfoque generalizado.

### 3.5 Taxonomía de causas de las 3.448 BAJA

Cada glosa se clasificó por la causa que seguía vigente *después* de medir sobre la región activa con manos globales:

| Causa | n | % BAJA | Recuperable |
|---|---:|---:|---:|
| Artefacto de medición — padding contabilizado | 2.222 | 64,4 % | 100 % |
| Artefacto + unimanualidad estructural | 1.051 | 30,5 % | 100 % |
| Bimanual: ambas manos rara vez simultáneas | 145 | 4,2 % | ~45 % |
| Gaps internos grandes | 14 | 0,4 % | ~30 % |
| Landmarks rechazados por filtro local | 6 | 0,2 % | ~60 % |
| Otra / mixta | 6 | 0,2 % | ~25 % |
| Oclusión severa real | 4 | 0,1 % | ~10 % |

**Artefacto de medición combinado: 3.273 glosas = 94,9 % de las BAJA.** Solo 100 glosas (2,9 %) tienen una causa intrínseca al vídeo fuente. **Ninguna categoría requiere regrabar el corpus.**

---

## 4. Los siete cambios (C1–C7)

### Clasificación por naturaleza

| Cambio | Naturaleza | Defensa |
|---|---|---|
| C1 | **Corrección de error de medición** | El denominador incluía frames que el propio pipeline añadió |
| C2 | *(subsumido en C1 — sin cambio de código)* | — |
| C3 | **Corrección de coherencia** | Numerador y denominador debían referirse al mismo universo |
| C4 | **Corrección de validez** | Se medía un dato distinto del que se anima |
| C5 | **Recalibración forzada por C1** | El umbral anterior era inalcanzable por el artefacto |
| C6 | **Corrección de umbral mal escalado** | 15 % era razonable sobre el clip, no sobre la región activa |
| C7 | **Decisión de criterio** | Ver §4.7 — requiere defensa argumentativa, no solo empírica |

---

### C1 — Medir cobertura y gap sobre la región activa

**Qué cambia.** `calcular_metricas_tracking()` (línea 1547 original) se reescribe por completo. Acota conteos, porcentajes y gaps al intervalo entre el primer y el último frame con mano, excluyendo el padding de `HAND_TRIM_PADDING`. Se añade la constante `ACOTAR_REGION_ACTIVA_EN_CALIDAD = True`.

Claves nuevas: `total_activo`, `activo_inicio`, `activo_fin`, `frames_padding_excluidos`. Las claves `*_clip` conservan la medición sobre el clip completo para trazabilidad.

**Justificación empírica.** El padding es 15,3 frames de media sobre clips de 54 (28 %); `lead` y `trail` nunca superan 8, confirmando que todo el borde es padding por diseño (§2.2). La cobertura real en la región activa es 98,2 % frente al 65,9 % medido.

**Naturaleza:** corrección de error de medición. El padding no es un defecto —es la rampa de entrada/salida de la seña— y contarlo como fallo de tracking es un error objetivo.

**Impacto aislado:** BAJA 3.448 → 566 · ALTA 49 → 2.758 · ALTA+MEDIA 25,7 % → 88,4 % (**+62,7 pp**).

---

### C2 — Gap interno real

**Qué cambia.** Nada. Identificado en el análisis como cambio necesario, resultó **subsumido en C1**: al acotar la ventana de medición, el gap ya excluye automáticamente el bloque de padding.

Se conserva la numeración para trazabilidad del razonamiento; su aporte marginal propio es **0 pp**.

---

### C3 — Unimanualidad estructural coherente con la región activa

**Qué cambia.** `detectar_unimanual_estructural()` (línea 207) pasa de usar `metricas["total"]` a `metricas.get("total_activo") or metricas.get("total", 0)`.

```python
# antes
total = metricas.get("total", 0)
# después
total = metricas.get("total_activo") or metricas.get("total", 0)
```

**Justificación empírica.** La función compara `c_mano_der / total`. Tras C1, `c_mano_*` cuenta sobre la región activa; dejar `total` como longitud del clip completo produciría un cociente entre universos distintos, subestimando sistemáticamente la presencia de cada mano.

**Naturaleza:** corrección de coherencia interna. Sin C1 no habría sido necesario; con C1 es obligatorio.

**Impacto aislado sobre C1+C4:** ALTA+MEDIA 94,7 % → 95,3 % (**+0,6 pp**), y corrige la semántica del motivo en 1.051 glosas.

---

### C4 — Medir sobre la mano global, no la local

**Qué cambia.** Líneas 1569–1570. Los campos `mano_izquierda` / `mano_derecha` se sustituyen por `mano_izquierda_global` / `mano_derecha_global`. Se añade la constante `USAR_MANO_GLOBAL_EN_CALIDAD = True`.

```python
campo_izq = "mano_izquierda_global" if usar_mano_global else "mano_izquierda"
campo_der = "mano_derecha_global" if usar_mano_global else "mano_derecha"
```

**Justificación empírica.** Unity consume `mano_*_global` —la mano tras *anchoring*, *blending* y *pair-preserving*—, no la local cruda. Medir la local calificaba un dato que el motor no reproduce. Sobre la región activa, la global alcanza el 98,2 % frente al 94,2 % de la local.

**Naturaleza:** corrección de validez de constructo. La métrica no medía el objeto que pretendía calificar.

**Impacto aislado:** ALTA 49 → 3.768 · ALTA+MEDIA 25,7 % → 94,7 %. Sobre C1: **+6,3 pp**.

---

### C5 — Recalibrar la puerta de ALTA

**Qué cambia.** En `clasificar_calidad_unity()`, rama bimanual:

```python
# antes
if p_any >= 90 and p_ambas >= 75 and p_izq >= 70 and p_der >= 70 and gap_any <= 4:
# después
if p_any >= 90 and p_ambas >= 60 and p_izq >= 70 and p_der >= 70 and gap_any <= 6:
```

**Justificación empírica.** `gap <= 4` era inalcanzable: el gap medido era el propio bloque de padding (=8 en el 95,6 % del corpus), de modo que solo 100 glosas de 4.965 podían optar y ninguna pasaba las cinco condiciones a la vez (§2.5). `p_ambas >= 75` es severo para señas bimanuales asimétricas, en las que una mano sostiene y la otra articula.

**Naturaleza:** recalibración forzada por C1. El umbral no era estricto por diseño: era imposible por contaminación de la métrica. Una vez limpia, requiere recalibrarse.

**Impacto aislado sobre C4+C3:** ALTA 3.837 → 4.144 (**+307 glosas**).

---

### C6 — `UMBRAL_USO` de 15 % a 25 %

**Qué cambia.** `determinar_mano_dominante()`, línea 205:

```python
# antes
UMBRAL_USO = 15.0
# después
UMBRAL_USO = 25.0
```

**Justificación empírica.** Sobre la región activa, una mano presente entre el 16 % y el 24 % bastaba para marcar la seña como `"ambas"`, enviarla a la puerta bimanual y dejarla allí sin posibilidad de pasar, sin que tampoco activara la vía unimanual estructural (que exige ≥ 80 % de ausencia).

Verificación de daño colateral —cobertura de la mano secundaria por clase:

| Clase | n | mínimo | p5 | p25 | mediana |
|---|---:|---:|---:|---:|---:|
| `bimanual_estable` | 2.885 | **70,0 %** | 75,0 % | 85,7 % | 91,8 % |
| `bimanual_util_con_huecos_moderados` | 455 | **45,0 %** | 48,7 % | 56,7 % | 63,5 % |

**Ninguna glosa bimanual bien clasificada tiene la mano secundaria por debajo del 45 %.** Un corte en 25 % no puede afectar a ninguna seña bimanual real; el margen de seguridad es de 20 puntos porcentuales.

**Naturaleza:** corrección de umbral mal escalado. 15 % era razonable como fracción del clip completo; sobre la región activa (28 % más corta) el mismo valor absoluto representa un criterio más laxo del previsto.

**Impacto:** rescata 12 glosas con mano secundaria genuinamente marginal. Las 3 restantes de ese grupo (PASIVO, TUNA, FANESCA) permanecen en la rama bimanual porque tienen `bimanual_detectada = True` por energía, comportamiento correcto (§7).

---

### C7 — Puerta MEDIA bimanual: `p_ambas` de 45 % a 25 %

**Qué cambia.** En `clasificar_calidad_unity()`, rama bimanual:

```python
# antes
if p_any >= 70 and p_ambas >= 45 and gap_any <= 10:
# después
if p_any >= 70 and p_ambas >= 25 and gap_any <= 10:
```

**Justificación empírica — dos argumentos independientes.**

**(a) 45 no es un corte natural.** Distribución de `p_ambas` en las 3.564 glosas bimanuales:

| Intervalo | n |
|---|---:|
| [0, 10) | 3 |
| [10, 20) | 21 |
| [20, 30) | 42 |
| [30, 35) | 46 |
| [35, 40) | 33 |
| [40, 45) | 61 |
| **[45, 50)** | **80** ← umbral anterior |
| [50, 60) | 197 |
| [60, 70) | 290 |
| [70, 80) | 431 |
| [80, 101) | 2.360 |

La distribución es suave y monótona creciente alrededor de 45. No hay valle, cluster ni discontinuidad que justifique ese punto de corte frente a cualquier otro.

**(b) `p_ambas` no correlaciona con la calidad real.**

| Grupo | n | mano secundaria | `p_ambas` | cobertura | gap real | **div p90** | **calidad espacial BAJA** |
|---|---:|---:|---:|---:|---:|---:|---:|
| BAJA `bimanual_cobertura_limitada` | 224 | 44,9 % | 34,7 % | 91,2 % | 3,64 | **0,115** | **0,078** |
| MEDIA `bimanual_util` | 455 | 62,6 % | 58,2 % | 95,9 % | 1,60 | **0,115** | **0,086** |
| ALTA `bimanual_estable` | 2.885 | 90,1 % | 88,4 % | 99,9 % | 0,07 | **0,114** | **0,080** |

La divergencia de muñeca p90 es idéntica en los tres grupos (0,114–0,115), y las 224 glosas BAJA son marginalmente **mejores** que las MEDIA en calidad espacial por frame (0,078 vs 0,086). `p_ambas` medía la simultaneidad de manos, no la calidad de la animación.

**Naturaleza: DECISIÓN DE CRITERIO.** A diferencia de C1–C6, aquí no se corrige una métrica mal calculada: `p_ambas` estaba bien medida. Lo que se decide es **cuánto debe pesar la simultaneidad de manos en la nota de calidad**. La evidencia respalda la decisión, pero la decisión es normativa, no factual. Debe defenderse como tal (§10.2).

**Salvaguardas.** La cobertura (`p_any >= 70`) y el gap (`gap <= 10`) siguen filtrando sin cambios: C7 relaja una dimensión, no la puerta entera.

**Impacto:** BAJA 246 → 77.

---

### Cambio adicional: la guarda de ingesta

`UMBRAL_MINIMO_MANOS` (línea 2106) pasa a evaluar `p_cualquier_clip` en lugar de `p_cualquier`:

```python
if total_frames_activos == 0 or metricas["p_cualquier_clip"] < UMBRAL_MINIMO_MANOS or p_pose < UMBRAL_MINIMO_POSE:
```

**Razón.** Esta guarda decide si un vídeo es **utilizable**, no qué nota merece. Con la métrica acotada por C1 se habría vuelto prácticamente inoperante (casi todo supera el 30 % sobre la región activa). Mantenerla sobre el clip completo preserva su semántica original.

---

## 5. Evolución de la distribución

### 5.1 Corpus del pipeline (4.965 glosas)

| Calidad | v5.7.1 baseline | % | v5.7.5 (C1–C5) | % | v5.7.6 (C1–C7) | % |
|---|---:|---:|---:|---:|---:|---:|
| ALTA | 49 | 1,0 % | 4.137 | 83,3 % | **4.143** | **83,4 %** |
| MEDIA | 1.229 | 24,8 % | 581 | 11,7 % | **744** | **15,0 %** |
| BAJA | 3.448 | 69,4 % | 246 | 5,0 % | **77** | **1,6 %** |
| RECHAZAR | 239 | 4,8 % | 1 | 0,0 % | **1** | **0,0 %** |
| **ALTA + MEDIA** | **1.278** | **25,7 %** | **4.718** | **95,0 %** | **4.887** | **98,4 %** |

### 5.2 Corpus de Unity (4.997 glosas)

| Calidad | v5.7.1 baseline | % | v5.7.5 (C1–C5) | % | v5.7.6 (C1–C7) | % |
|---|---:|---:|---:|---:|---:|---:|
| ALTA | 50 | 1,0 % | 4.165 | 83,4 % | **4.171** | **83,5 %** |
| MEDIA | 1.239 | 24,8 % | 585 | 11,7 % | **748** | **15,0 %** |
| BAJA | 3.469 | 69,4 % | 246 | 4,9 % | **77** | **1,5 %** |
| RECHAZAR | 239 | 4,8 % | 1 | 0,0 % | **1** | **0,0 %** |
| **ALTA + MEDIA** | **1.289** | **25,8 %** | **4.750** | **95,1 %** | **4.919** | **98,4 %** |

> **Nota sobre las dos poblaciones.** No son copias. El directorio de Unity contiene 4.224 glosas en formato v5.7.1, **772 en v5.7.4** y 1 en v5.7.3: 773 glosas fueron regeneradas con un generador posterior y depositadas directamente en `Assets/Resources/JSON_VITA`. Por eso el re-scoring se ejecutó *in situ* sobre cada directorio, recalculando desde los frames de cada archivo, en lugar de copiar los JSON del pipeline sobre los de Unity —lo que habría degradado 773 glosas a una generación anterior.

### 5.3 Transiciones v5.7.1 → v5.7.5 (pipeline)

| Transición | n |
|---|---:|
| BAJA → ALTA | 2.822 |
| MEDIA → ALTA | 1.190 |
| BAJA → MEDIA | 441 |
| BAJA = BAJA | 185 |
| RECHAZAR → MEDIA | 102 |
| RECHAZAR → ALTA | 76 |
| RECHAZAR → BAJA | 60 |
| ALTA = ALTA | 49 |
| MEDIA = MEDIA | 38 |
| **MEDIA → BAJA** | **1** |
| RECHAZAR = RECHAZAR | 1 |

> **Declaración de la única regresión.** En v5.7.5 una glosa descendió de MEDIA a BAJA. Se debe a que, al medir sobre la región activa con mano global, su `mano_dominante` se recalculó como `"ambas"` y pasó a evaluarse por la puerta bimanual. En v5.7.6 el caso queda resuelto por C6/C7.

### 5.4 Transiciones v5.7.5 → v5.7.6

| Transición | Pipeline | Unity |
|---|---:|---:|
| ALTA = ALTA | 4.137 | 4.165 |
| MEDIA = MEDIA | 581 | 585 |
| BAJA → MEDIA | 163 | 163 |
| BAJA = BAJA | 77 | 77 |
| BAJA → ALTA | 6 | 6 |
| RECHAZAR = RECHAZAR | 1 | 1 |
| **Regresiones** | **0** | **0** |

### 5.5 Motivos resultantes (v5.7.6)

| Motivo | Pipeline | Unity |
|---|---:|---:|
| `bimanual_estable` | 2.885 | 2.911 |
| `unimanual_estructural_estable` | 1.256 | 1.258 |
| `bimanual_util_con_huecos_moderados` | 612 | 616 |
| `unimanual_estructural_util` | 130 | 130 |
| `bimanual_con_cobertura_limitada` | 55 | 55 |
| `unimanual_estructural_cobertura_limitada` | 22 | 22 |
| `unimanual_util_con_huecos_moderados` | 2 | 2 |
| `unimanual_estable` | 2 | 2 |
| `cobertura_cualquier_mano_menor_50` | 1 | 1 |

---

## 6. Las 77 glosas BAJA restantes

| Motivo | n | `p_ambas` mediana | Cobertura mediana | **Gap mediana** |
|---|---:|---:|---:|---:|
| `bimanual_con_cobertura_limitada` | 55 | 24,0 % | 79,2 % | **11** |
| `unimanual_estructural_cobertura_limitada` | 22 | — | 59,1 % | **12** |

### Por qué son legítimas

**La restricción vinculante ha cambiado.** Tras C7, estas glosas ya no fallan por `p_ambas` sino por **gap**: mediana de 11 y 12 frames frente al umbral de 10. Y ese gap ya no es el bloque de padding —C1 lo eliminó del cálculo— sino **discontinuidad interna real del tracking dentro de la seña**.

Un gap interno de 11–12 frames a 30 fps equivale a **0,37–0,40 segundos sin mano detectada en mitad de la articulación**. En una seña de ~40 frames activos es una interrupción sustantiva, no un borde.

**Contraste con el corpus general:** el gap interno real tiene mediana **0** y media 0,67 frames en el conjunto del corpus (§2.4). Estas 77 glosas están, por tanto, en el extremo superior de una distribución muy concentrada en cero.

**Cobertura también degradada:** 79,2 % las bimanuales y 59,1 % las unimanuales, frente al 98,2 % del corpus.

**Conclusión:** el 1,6 % restante corresponde a glosas con degradación de tracking medible y localizada dentro de la seña. Es una cola legítima con causa identificada, no un residuo de artefacto. **No se recomienda intervenir sobre ella mediante umbrales**; si se quisiera recuperar, el camino sería mejorar la interpolación de gaps internos o regrabar esos vídeos concretos.

---

## 7. Casos de control verificados

### 7.1 HOLA — validación del artefacto de padding

| Métrica | Antes | Después |
|---|---:|---:|
| Frames del clip | 47 | 47 |
| Frames de región activa | — | 31 |
| Padding excluido | — | 16 (8 + 8) |
| Cobertura | 65,96 % | **100 %** |
| Gap | 8 | **0** |
| Calidad | **BAJA** | **ALTA** |
| Motivo | `unimanual_con_cobertura_limitada` | `unimanual_estructural_estable` |

Caso canónico: seña unimanual (mano derecha ausente por naturaleza de la seña) con la mano activa presente en el **100 %** de la región activa y sin un solo frame de hueco interno. Estaba clasificada BAJA exclusivamente por los 16 frames de rampa.

### 7.2 Glosas con mano secundaria marginal — validación de C6

Las 15 glosas con mano secundaria < 25 % antes de C6:

| Glosa | Secundaria | Primaria | `p_ambas` | Gap | `bimanual_det` | Resultado v5.7.6 |
|---|---:|---:|---:|---:|:---:|---|
| INFANTILES | 15,9 % | 75,0 % | 9,1 % | 4 | No | BAJA → **MEDIA** `unimanual_estructural_util` |
| AFILIADO | 16,7 % | 100 % | 16,7 % | 0 | No | BAJA → **ALTA** `unimanual_estructural_estable` |
| HOT_DOG | 16,7 % | 83,3 % | 8,3 % | 3 | No | BAJA → **MEDIA** `unimanual_estructural_util` |
| INFANTILES (var.) | 16,7 % | 81,2 % | 14,6 % | 5 | No | BAJA → **MEDIA** `unimanual_estructural_util` |
| EXCAVADORA | 17,5 % | 70,0 % | 12,5 % | 4 | No | BAJA → **MEDIA** `unimanual_estructural_util` |
| DIECIOCHO | 17,9 % | 96,4 % | 14,3 % | 0 | No | BAJA → **ALTA** `unimanual_estructural_estable` |
| **MALECON** | 18,0 % | 98,0 % | 16,0 % | 0 | No | BAJA → **ALTA** `unimanual_estructural_estable` |
| **ZAPATERO** | 18,2 % | 97,0 % | 15,2 % | 0 | No | BAJA → **ALTA** `unimanual_estructural_estable` |
| DIECINUEVE | 21,7 % | 100 % | 21,7 % | 0 | No | BAJA → **ALTA** `unimanual_estable` |
| MUNECA | 21,9 % | 87,5 % | 15,6 % | 2 | No | BAJA → **ALTA** `unimanual_estable` |
| **PASIVO** | 22,2 % | 86,1 % | 22,2 % | 5 | **Sí** | BAJA → **BAJA** `bimanual_con_cobertura_limitada` |
| **TUNA** | 22,2 % | 79,2 % | 22,2 % | **15** | **Sí** | BAJA → **BAJA** `bimanual_con_cobertura_limitada` |
| BIOQUIMICA | 23,1 % | 74,4 % | 17,9 % | 5 | No | BAJA → **MEDIA** `unimanual_util_con_huecos_moderados` |
| PLAZA_DE_TOROS | 23,6 % | 76,4 % | 16,4 % | 5 | No | BAJA → **MEDIA** `unimanual_util_con_huecos_moderados` |
| **FANESCA** | 24,0 % | 92,0 % | 24,0 % | 4 | **Sí** | BAJA → **BAJA** `bimanual_con_cobertura_limitada` |

**ZAPATERO y MALECON** son el caso ejemplar de C6: mano primaria al 97–98 %, sin ningún gap interno, y una mano secundaria presente menos del 20 % del tiempo. Son señas de una mano con presencia incidental de la otra. Ahora se evalúan por la vía unimanual y obtienen ALTA con `gap = 0`.

**PASIVO, TUNA y FANESCA permanecen en BAJA, y es el comportamiento correcto.** Tienen `bimanual_detectada = True`, determinado por el detector dinámico de energía de movimiento (`detectar_bimanualidad_dinamica`), no por el umbral de uso. `requiere_ambas` fuerza la rama bimanual con independencia de `UMBRAL_USO`, de modo que C6 no puede —ni debe— sacarlas de ahí: el detector de energía afirma que ambas manos articulan. TUNA además tiene un gap interno de **15 frames**, muy por encima del umbral de 10, lo que la haría BAJA por cualquier vía.

Este resultado es una **validación de que C6 no es un ajuste indiscriminado**: solo reclasifica glosas cuya bimanualidad procedía del umbral de uso, no del análisis de movimiento.

### 7.3 ARQUITECTO — caso sin padding

| Métrica | Valor |
|---|---:|
| Cobertura región activa | 100 % |
| Cobertura clip completo | 100 % |
| Padding excluido | 0 |
| Gap | 0 |
| Resultado | MEDIA → **ALTA** `bimanual_estable` |

Glosa sin frames de padding (manos detectadas desde el primer frame). Sirve de control negativo: su cobertura de clip y de región activa coinciden, y asciende por C5, no por C1.

---

## 8. Verificación de integridad

### 8.1 Comprobaciones posteriores a la escritura

| Comprobación | Pipeline (4.965) | Unity (4.997) |
|---|---:|---:|
| Archivos procesados | 4.965 | 4.997 |
| `n_frames` alterados | **0** | **0** |
| Campos de metadata modificados fuera de la lista permitida | **0** | **0** |
| Campos de metadata perdidos | **0** | **0** |
| Archivos `.tmp` huérfanos | **0** | **0** |
| `qc_scoring_version` uniforme | `5.7.6-C1C3C4C5C6C7` | `5.7.6-C1C3C4C5C6C7` |
| Regresiones de nota (v5.7.5 → v5.7.6) | **0** | **0** |

### 8.2 Preservación de generaciones en Unity

| Formato | n | Estado |
|---|---:|---|
| `VITA_KEYPOINTS_V5.7.1_GLOBAL_CONTACT_PAIR_PRESERVING` | 4.224 | Preservado |
| `VITA_KEYPOINTS_V5.7.4_SUAVIZADO_UNIVERSAL` | 772 | Preservado |
| `VITA_KEYPOINTS_V5.7.3_SUAVIZADO_UNIVERSAL` | 1 | Preservado |

Verificado sobre muestra de 12 glosas v5.7.4: conservan íntegros sus campos exclusivos (`confidence_derecha`, `confidence_izquierda`, `render_mano_derecha`, `render_mano_izquierda`, `is_contact_forced`, `peso_pair_activo`). Ejemplo: `ARQUITECTO.json` mantiene `formato = V5.7.4`, `version_generador = 5.7.4`, `confidence_derecha[0] = 0.9412`.

### 8.3 Campos de metadata modificables

El script de re-scoring valida por aserción que solo escribe estos 22 campos:

```
qc_pose_pct · qc_mano_izq_pct · qc_mano_der_pct · qc_ambas_manos_pct
qc_cualquier_mano_pct · qc_max_gap_sin_mano · qc_max_gap_mano_izq
qc_max_gap_mano_der · qc_scoring_version · qc_medido_sobre_mano_global
qc_medido_sobre_region_activa · qc_total_activo · qc_activo_inicio
qc_activo_fin · qc_frames_padding_excluidos · qc_cualquier_mano_pct_clip
qc_max_gap_sin_mano_clip · mano_dominante · unimanual
mano_activa_unimanual · calidad_unity · motivo_calidad
```

Los keypoints (`frames`) nunca se tocan.

### 8.4 Copias de seguridad

Se respaldan únicamente los bloques de metadata —no los 3,7 GB de keypoints— y de forma **incremental**: cada metadata original se escribe *antes* de modificar su archivo, de modo que una interrupción deja el trabajo ya hecho igualmente restaurable.

| Archivo | Tamaño | Cobertura |
|---|---:|---|
| `backup_metadata_pre_rescoring_20260913_205816.jsonl` | 20,2 MB | Pipeline, previo a v5.7.5 |
| `backup_metadata_unity_pre_rescoring.jsonl` | 20,3 MB | Unity, previo a v5.7.5 |
| `backup_metadata_pipeline_pre_v576.jsonl` | 22 MB | Pipeline, previo a v5.7.6 |
| `backup_metadata_unity_pre_v576.jsonl` | 22 MB | Unity, previo a v5.7.6 |

Restauración:

```bash
python rescoring_calidad_v575.py --restore <backup.jsonl> --dir <carpeta_json>
```

### 8.5 Validación metodológica del clasificador simulado

Antes de simular ninguna variante, la lógica del clasificador vigente se reprodujo sobre las 4.965 glosas obteniendo **100 % de coincidencia** con `CalidadUnity` del manifiesto. Toda proyección posterior parte de un modelo verificado.

### 8.6 Monotonía sobre métricas reales

Una clasificación válida debe ordenar sus clases sobre las métricas objetivas. Comparación antes/después:

| Clase | Cobertura (antes) | Gap (antes) | Cobertura (después) | Gap (después) |
|---|---:|---:|---:|---:|
| ALTA | 99,70 % | 0,16 | 99,64 % | 0,15 |
| MEDIA | 99,75 % | 0,16 | 91,54 % | 2,85 |
| BAJA | 98,70 % | 0,54 | 88,42 % | 4,42 |
| RECHAZAR | 81,64 % | 5,30 | 48,72 % | 9,00 |

En la clasificación original, ALTA, MEDIA y BAJA se solapan (99,70 / 99,75 / 98,70): **la nota no era monótona respecto a la calidad medida**. En la propuesta, las cuatro clases quedan ordenadas y separadas tanto en cobertura como en gap. Esta es la validación más fuerte de que el nuevo clasificador discrimina lo que dice discriminar.

### 8.7 Commits

| Repositorio | Commit | Contenido |
|---|---|---|
| `vita_pipeline` | `48e1f77` | Generador, `rescoring_calidad_v575.py`, `actualizar_manifiesto_v575.py`, reportes |
| `vitaanimacion` | `c098f6a` | 4.997 JSON de `Assets/Resources/JSON_VITA/` |

El *staging* del segundo commit se acotó explícitamente a `Assets/Resources/JSON_VITA/`, dejando fuera modificaciones preexistentes ajenas a este trabajo (NuGet, `Packages/`, `ProjectSettings/`). Los backups (86 MB) y los CSV de re-scoring no se versionan, conforme a la convención del repositorio de no versionar datos generados.

### 8.8 Manifiesto

`manifest_procesamiento_v5_7_1_global_contact_pair_preserving_full.csv`: actualizadas las columnas `CalidadUnity` y `MotivoCalidad` en las 4.965 filas con `EstadoProceso = EXITO`. Las 460 filas restantes (295 `FALLIDO_DESCARGA` + 165 `FALLIDO_MEDIAPIPE`) permanecen intactas; por eso RECHAZAR figura como 166 en el manifiesto y como 1 en el corpus procesado.

Copia previa: `manifest_..._PRE_RESCORING_20260913_222329.csv`.

---

## 9. Hallazgo negativo: el gap 15 % / 80 %

Se documenta por su valor metodológico: **una hipótesis intermedia razonable resultó falsa al contrastarla con los datos**, y su refutación cambió el diseño de la solución.

### 9.1 La hipótesis

Tras v5.7.5 quedaban 246 glosas BAJA, de las cuales 224 con motivo `bimanual_con_cobertura_limitada`. La hipótesis de trabajo fue que se trataba de un hueco estructural entre dos umbrales: una mano presente entre `UMBRAL_USO = 15 %` y el complemento de `UMBRAL_AUSENCIA = 80 %` marcaba la seña como bimanual sin poder pasar la puerta bimanual ni acceder a la vía unimanual.

Esta hipótesis se formuló por generalización indebida: los valores del 15–22 % correspondían a un grupo distinto —14 glosas de discrepancia identificadas al validar la simulación— y se extrapolaron al conjunto de 224.

### 9.2 La refutación

Distribución real de la cobertura de la mano secundaria en las 224:

| Percentil | Valor |
|---|---:|
| mínimo | 15,9 % |
| p5 | 22,4 % |
| p25 | 37,5 % |
| **mediana** | **44,8 %** |
| media | 44,9 % |

| Intervalo | n |
|---|---:|
| [15, 17,5) | 4 |
| [17,5, 20) | 4 |
| [20, 22,5) | 4 |
| [22,5, 25) | 3 |
| [25, 30) | 8 |
| [30, 35) | 23 |
| [35, 40) | 26 |
| [40, 45) | 41 |
| **[45, 100)** | **111** |

Solo **15 de 224 (6,7 %)** tenían la mano secundaria por debajo del 25 %. La mitad la tenía **≥ 45 %**. La mano primaria estaba al 81,0 % de media. **No eran señas unimanales mal clasificadas: eran señas bimanuales legítimas.**

### 9.3 Por qué las soluciones previstas no procedían

**Subir `UMBRAL_USO`** — inefectivo para este grupo. 193 de las 224 (86 %) tienen `bimanual_detectada = True` por el detector de energía, de modo que `requiere_ambas` fuerza la rama bimanual con independencia del umbral de uso. Elevarlo hasta un improbable 45 % habría movido solo 27 glosas.

**Bajar `UMBRAL_AUSENCIA`** — estructuralmente inefectivo. `clasificar_calidad_unity()` retorna BAJA en la rama bimanual **antes** de alcanzar `detectar_unimanual_estructural()`; bajar el umbral no altera un código que nunca se ejecuta para esas glosas. Habría requerido además reordenar las ramas.

**Y, sobre todo, habría sido semánticamente incorrecto.** Enrutar por la vía unimanual una seña cuya mano secundaria está presente el 45 % del tiempo significaría calificar una seña a dos manos atendiendo solo a una. Se habría mejorado la métrica degradando la validez del constructo.

### 9.4 Qué se hizo en su lugar

El análisis reveló que la restricción vinculante real era `p_ambas >= 45`, y que ese umbral ni era un corte natural ni correlacionaba con la calidad (§4.7). La solución se reorientó:

- **C6** atiende el caso genuinamente marginal que sí existía (15 glosas, de las que 12 se reclasifican), con daño colateral verificado nulo.
- **C7** atiende la causa real de las 224, y se declara explícitamente como decisión de criterio.

### 9.5 Valor metodológico

El episodio ilustra que **el umbral correcto no puede fijarse por inspección de casos aislados**. La generalización desde 14 glosas a 224 produjo una hipótesis plausible pero falsa; solo la distribución completa —percentiles, histograma y comparación contra las clases bien clasificadas— permitió identificar la restricción vinculante verdadera. Se recomienda reportar este hallazgo negativo en el artículo: documenta rigor en el procedimiento y previene al lector de la misma inferencia.

---

## 10. Redacción sugerida para el artículo

### 10.1 Narrativa principal

> El sistema VITA emplea un clasificador de calidad que asigna a cada glosa del corpus una de cuatro categorías (ALTA, MEDIA, BAJA, RECHAZAR) en función de la cobertura de detección de manos, la continuidad temporal del tracking y la simultaneidad bimanual. En su formulación inicial, este clasificador asignaba la categoría BAJA al 69,4 % del corpus (3.448 de 4.965 glosas), una proporción que resultaba incompatible con la calidad observada de las animaciones resultantes.
>
> El reanálisis del clasificador identificó que la métrica de cobertura incorporaba en su denominador los frames de relleno que el propio proceso de generación añade de forma deliberada. La función de recorte `recortar_bordes_sin_manos()` conserva ocho frames antes del primer frame con mano detectada y ocho después del último, con el propósito de proporcionar una rampa de entrada y salida que evite descensos bruscos de los brazos del avatar. La función de cálculo de métricas se ejecuta con posterioridad al recorte y contabiliza esos dieciséis frames —en los que, por construcción, no existe mano detectada— como fallo de seguimiento.
>
> El efecto es cuantitativamente severo. Sobre una longitud media de clip de 53,99 frames, el relleno representa 15,3 frames, esto es, el 28 % del denominador. La cobertura media de manos medida sobre el clip completo es del 65,9 %, mientras que la cobertura real sobre la región activa de la seña, empleando los landmarks globales que el motor efectivamente anima, alcanza el 98,2 % (mediana del 100 %). La métrica de discontinuidad máxima presentaba el valor exacto de 8 en el 95,6 % del corpus, lo que revela que no medía huecos de seguimiento sino el propio bloque de relleno; su valor interno real tiene mediana cero.
>
> Dado que la magnitud del relleno es constante mientras que la duración de los clips varía, el sesgo introducido es inversamente proporcional a la duración de la seña. Ello explica la correlación observada entre la nota asignada y la longitud del clip (r = +0,447) y la correlación negativa con la fracción del clip ocupada por relleno (r = −0,573). Las glosas clasificadas como ALTA presentaban una duración media de 88,4 frames frente a los 49,9 de las clasificadas como BAJA.
>
> El diagnóstico se confirma por tres vías independientes. En primer lugar, ninguna glosa del corpus presenta más de ocho frames sin mano en sus extremos, lo que descarta que la delimitación de la región activa pueda enmascarar pérdida real de seguimiento. En segundo lugar, la atribución de la pérdida de landmarks muestra que el 99,4 % corresponde al canal de no detección —consistente con los frames de relleno— y únicamente el 0,6 % a rechazo por filtros internos del generador. En tercer lugar, las métricas independientes de calidad espacial no discriminaban entre categorías: la divergencia de muñeca en percentil 90 era de 0,111 tanto en las glosas clasificadas BAJA como en las MEDIA, y de 0,145 en las ALTA, esto es, la nota asignada no contenía información sobre la calidad de la animación.
>
> Corregida la medición sobre la región activa y sobre los landmarks globales, y recalibrados en consecuencia los umbrales que dependían de las métricas contaminadas, la proporción de glosas en las categorías ALTA o MEDIA pasa del 25,7 % al 98,4 %. El procedimiento no requirió regenerar el corpus, redescargar material de vídeo ni reejecutar la extracción de landmarks: se implementó como una reevaluación sobre los archivos existentes, modificando exclusivamente los campos de metadatos de calidad y preservando íntegros los keypoints. Se verificó la ausencia de regresiones y la preservación de las 773 glosas procesadas con versiones posteriores del generador.
>
> La validez del clasificador resultante se confirma por su monotonía respecto a las métricas objetivas. En la formulación original, las categorías ALTA, MEDIA y BAJA presentaban valores solapados de cobertura real (99,70 %, 99,75 % y 98,70 % respectivamente), de modo que la clasificación no ordenaba las clases según la magnitud que declaraba medir. En la formulación corregida, las cuatro categorías quedan ordenadas y separadas tanto en cobertura (99,64 %, 91,54 %, 88,42 % y 48,72 %) como en discontinuidad máxima (0,15, 2,85, 4,42 y 9,00 frames).

### 10.2 Formulación para defensa oral: la distinción C1–C6 frente a C7

Esta es la objeción previsible del tribunal: *«¿no han bajado ustedes los umbrales hasta que salieran los números que querían?»*. La respuesta exige separar con nitidez dos categorías de cambio.

**Formulación breve, para responder de entrada:**

> Seis de los siete cambios corrigen una métrica que estaba mal calculada: el denominador incluía frames que el propio sistema añadía a propósito. Eso no es relajar un criterio, es medir bien lo que ya se pretendía medir. El séptimo sí es una decisión de criterio, y lo declaramos como tal: decidimos que la simultaneidad de ambas manos no debe pesar tanto en la nota. La evidencia lo respalda, pero es una decisión nuestra y la defendemos como decisión, no como corrección.

**Desarrollo, si se profundiza en la objeción:**

> La distinción operativa es la siguiente: un cambio es corrección cuando la métrica anterior no medía el objeto que declaraba medir, y es decisión de criterio cuando la métrica era correcta pero se modifica el peso que se le otorga.
>
> C1 corrige el universo de medición: contábamos frames de relleno como fallo de seguimiento. C4 corrige el objeto medido: calificábamos los landmarks locales cuando el motor anima los globales. C3 corrige una incoherencia derivada: numerador y denominador debían referirse al mismo universo. C5 y C6 son recalibraciones forzadas por las anteriores; en particular, el umbral de discontinuidad de la puerta ALTA no era estricto por diseño, era inalcanzable, porque la magnitud que evaluaba era el bloque de relleno y no el seguimiento. En los seis casos, la prueba de que se trata de corrección es que el resultado ordena mejor las clases respecto a métricas independientes que no intervinieron en el cambio.
>
> C7 es de otra naturaleza. La proporción de frames con ambas manos detectadas simultáneamente estaba correctamente medida. Lo que establecimos es que su umbral, fijado en el 45 %, no se sostenía por dos razones: no correspondía a ninguna discontinuidad de la distribución —que es suave y monótona en ese entorno— y no correlacionaba con la calidad efectiva de la animación, pues la divergencia de muñeca era idéntica a uno y otro lado del umbral. Sobre esa base decidimos reducirlo al 25 %. Es una decisión normativa sobre qué debe pesar en una nota de calidad, y así consta documentada.
>
> Como salvaguarda, C7 relaja una única dimensión: las condiciones de cobertura y de continuidad temporal permanecen sin modificar. Las 77 glosas que continúan en la categoría BAJA lo hacen precisamente por discontinuidad interna —mediana de 11 frames, equivalente a 0,37 segundos sin mano detectada en mitad de la articulación—, lo que evidencia que el clasificador sigue filtrando degradación real.

**Si se objeta la magnitud del cambio (de 1 % a 83 % en ALTA):**

> La magnitud no procede de la permisividad de los umbrales sino de la concentración de la distribución subyacente. La cobertura real sobre la región activa tiene mediana del 100 % y el gap interno real tiene mediana cero: el corpus es, en su mayor parte, de alta calidad de seguimiento. Cuando la métrica deja de restar un 28 % constante, la masa de la distribución cruza el umbral en bloque. Es la firma esperable de la corrección de un sesgo sistemático, no de un ajuste discrecional.

### 10.3 Nota de honestidad metodológica recomendada

Se sugiere incluir en el artículo la mención del hallazgo negativo (§9):

> En el curso del reanálisis se formuló una hipótesis intermedia según la cual las glosas residuales respondían a un hueco entre dos umbrales de decisión. El contraste con la distribución completa refutó dicha hipótesis: la mano secundaria de ese grupo presentaba una cobertura mediana del 44,8 %, no del 15–22 % supuesto, de modo que no se trataba de señas unimanales mal clasificadas sino de señas bimanuales legítimas. La solución se reorientó en consecuencia. Se documenta este resultado negativo por cuanto la hipótesis refutada resulta intuitivamente plausible y su adopción habría degradado la validez del clasificador.

---

## 11. Reproducibilidad

### 11.1 Artefactos

| Artefacto | Ruta |
|---|---|
| Generador | `vita_pipeline/generador_dataset_vita_v5_7_1_global_contact_pair_preserving_FULL.py` |
| Script de re-scoring | `vita_pipeline/rescoring_calidad_v575.py` |
| Script de manifiesto | `vita_pipeline/actualizar_manifiesto_v575.py` |
| Corpus pipeline | `VITA_KEYPOINTS_V5.7.1_..._FINAL/Dataset_VITA_JSON_V5_7_1_...` (4.965) |
| Corpus Unity | `vitaanimacion/Assets/Resources/JSON_VITA/` (4.997) |
| Resultados v5.7.6 | `rescoring_v576_pipeline.csv`, `rescoring_v576_unity.csv` |
| Resultados v5.7.5 | `rescoring_v575_resultado.csv`, `rescoring_v575_unity.csv` |

### 11.2 Fuentes del diagnóstico

| Fuente | Contenido |
|---|---|
| `manifest_procesamiento_v5_7_1_..._full.csv` | 5.425 filas (4.965 EXITO, 295 fallo descarga, 165 fallo MediaPipe) |
| `auditoria_v57_1_FULL_RECUPERADA/audit_glosario_v57_1_resumen.csv` | 4.960 filas, 126 columnas |
| 4.965 archivos JSON | Extracción directa de métricas de región activa |

### 11.3 Ejecución

```bash
# Simulación, no escribe
python rescoring_calidad_v575.py

# Aplicar sobre el corpus del pipeline
python rescoring_calidad_v575.py --apply \
  --csv rescoring_v576_pipeline.csv \
  --backup backup_metadata_pipeline_pre_v576.jsonl

# Aplicar sobre el corpus de Unity
python rescoring_calidad_v575.py --apply \
  --dir "<ruta>/Assets/Resources/JSON_VITA" \
  --csv rescoring_v576_unity.csv \
  --backup backup_metadata_unity_pre_v576.jsonl

# Actualizar manifiesto
python actualizar_manifiesto_v575.py rescoring_v576_pipeline.csv

# Revertir
python rescoring_calidad_v575.py --restore <backup.jsonl> --dir <carpeta_json>
```

El script de re-scoring **importa las funciones del propio generador** en lugar de duplicar la lógica de clasificación, lo que garantiza que generador y reevaluación no puedan divergir. Las dependencias pesadas (`cv2`, `mediapipe`, `yt_dlp`) se sustituyen por stubs en el momento de la importación; el pipeline de generación está protegido bajo `if __name__ == "__main__"`, por lo que importar el módulo únicamente define funciones y constantes.

### 11.4 Trazabilidad de versión

Cada JSON procesado incorpora en su metadata:

```json
"qc_scoring_version": "5.7.6-C1C3C4C5C6C7",
"qc_medido_sobre_mano_global": true,
"qc_medido_sobre_region_activa": true,
"qc_total_activo": 31,
"qc_activo_inicio": 8,
"qc_activo_fin": 38,
"qc_frames_padding_excluidos": 16,
"qc_cualquier_mano_pct_clip": 65.96,
"qc_max_gap_sin_mano_clip": 8
```

La conservación de las métricas `*_clip` junto a las de región activa permite auditar en cualquier momento la magnitud del artefacto corregido en cada glosa individual.

---

*Documento generado durante la sesión de reanálisis del 2026-09-13. Todas las cifras proceden de mediciones directas sobre el corpus; la reproducción del clasificador vigente alcanzó el 100 % de coincidencia antes de simular ninguna variante.*
