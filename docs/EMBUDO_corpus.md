# Embudo del corpus: del canal a las animaciones

**Fecha:** 2026-09-24 · **Estado del corpus:** v5.7.7 (tras la migración: un archivo por video y Ñ → NY)

**Fuentes:**
- `corpus_conadis_clasificado.csv`: todos los videos del canal y su clasificación (`minero_youtube.py`).
- `manifest_procesamiento_v5_7_1_…_full.csv`: corrida completa del generador.
- `manifest_procesamiento_v5_7_4_…_full.csv`: reprocesamiento en modo pares de 776 videos.
- `C:\Users\Elkin\vita_corpus\v5_7_7`: corpus migrado y su índice local, verificado contra el bucket.

Este documento reconstruye, con cifras verificables, cuántos videos del canal de CONADIS llegan a ser animaciones y por qué se pierde cada uno. Las cifras son de **videos**; las glosas van al final.

## Resumen

| Etapa | Videos | Se pierden | Motivo |
|---|---:|---:|---|
| 1. Videos del canal | **5.679** | — | — |
| 2. Aptos (seña aislada de ≤ 10 s) | **5.026** | 653 | Secuencias largas, contenido legal o institucional, títulos sin glosa clara (§2) |
| 3. Descargados | **5.023** | 3 | YouTube bloqueó la descarga en todos los intentos (§3) |
| 4. Procesados por MediaPipe | **4.965** | 58 | Manos detectadas en menos del 50 % de los frames (57); muy pocos frames (1) (§4) |
| 5. En el corpus | **4.964** | 1 | `CON.json` no puede existir en Windows (§5) |
| 6. Videos distintos en el corpus | **4.964** | 0 | 33 archivos eran el mismo video procesado dos veces; se quitaron del índice (§6) |

**Del canal a las animaciones:** 4.964 de 5.679 videos (87,4 %). De los aptos, 4.964 de 5.026 (98,8 %).

## 1. Videos del canal: 5.679

`minero_youtube.py` extrajo los metadatos de todos los videos del canal de CONADIS: 5.679, todos con `VideoID` distinto.

## 2. Aptos: 5.026 (se pierden 653)

El minero clasifica cada video por su título y su duración. Solo pasa lo que parece **una seña aislada de 10 segundos o menos** (`MAX_DURACION_MODULAR = 10`): `Estado = RELEVANTE`, `TipoCorpus = GLOSA_MODULAR`, `AptoUnity = SI`.

| Excluidos | Videos | Motivo principal (columna `Razon`) |
|---|---:|---|
| `NO_MODULAR` (`SECUENCIA_NO_MODULAR`) | 436 | **Dura más de 10 s** (los 436; mediana 116,5 s, máximo 9.316 s). Suelen ser frases, explicaciones o secuencias: "Pensión por discapacidad", "Porcentajes de discapacidad", "GLOSARIO" |
| `DESCARTAR` — `DESCARTE_LEGAL` | 127 | Artículos legales o constitucionales (113 por el patrón "artículo N") |
| `DESCARTAR` — `DESCARTE_INSTITUCIONAL` | 43 | Campañas, acuerdos, trámites de atención ("Horario de atención al público") |
| `DESCARTAR` — `NO_UTIL` | 11 | Títulos largos sin una glosa utilizable |
| `REVISAR` (`POSIBLE_GLOSA`) | 36 | Duran ≤ 10 s, pero el título no da una glosa válida: genéricos ("DICCIONARIO", "SEÑAS", "VOCABULARIO"), frases de atención al público ("¿A qué plazo quiere el crédito?", "Un momento por favor") o nombres propios largos ("Santo Domingo de los Tsáchilas"). Quedaron fuera sin revisión humana |
| **Total** | **653** | |

Como referencia, los aptos duran una mediana de 5 s.

## 3. Descargados: 5.023 (se pierden 3)

La corrida V5.7.1 intentó descargar y procesar los 5.026 aptos. **Aquí entra la cifra de 5.425** (ver §7): el manifiesto registra una fila por **intento**, y hubo reintentos.

Un video cuenta como "no descargado" solo si **ningún** intento lo descargó:

| Glosa | Intentos | Error |
|---|---:|---|
| HIJO_A_DE_PUTA | 4 | Restricción de edad ("Sign in to confirm your age") |
| DISCULPA | 3 | "Did not get any data blocks" (YouTube no entregó datos) |
| VIOLACION | 3 | HTTP 403 dos veces; en el último, verificación anti-bot ("Sign in to confirm you're not a bot") |

DISCULPA y VIOLACION son dos de las 54 glosas sin animación (§8). HIJO_A_DE_PUTA conserva animación con otro video.

## 4. Procesados por MediaPipe: 4.965 (se pierden 58)

De los 5.023 descargados, 58 no produjeron un JSON válido en ningún intento:

| Motivo (`MotivoCalidad`) | Videos |
|---|---:|
| `cobertura_cualquier_mano_menor_50`: MediaPipe detectó manos en menos del 50 % de los frames | 57 |
| `muy_pocos_frames`: el video dio muy pocos frames útiles | 1 |

Trece de estos 58 tienen como **último** estado un fallo de descarga: se descargaron, MediaPipe falló y un reintento posterior ya no pudo descargarlos. Contarlos por el último estado los clasificaría mal como fallos de descarga, y eso daría 16 y 45 en lugar de 3 y 58.

## 5. En el corpus: 4.964 (se pierde 1)

Cada video procesado con éxito escribe un JSON con el nombre de su glosa (`GLOSA.json`, `GLOSA_VAR02.json`…). De los 4.965, **uno no puede existir en Windows**: `CON.json`. `CON` es un nombre de dispositivo reservado del sistema, así que ese archivo no se puede crear con ninguna extensión. La glosa `CON` sobrevive gracias a su otro video (`CON_VAR02`).

## 6. Videos distintos: 4.964 (0 videos, 33 archivos)

Antes de la migración, el corpus de Unity tenía **4.997 archivos** para 4.964 videos distintos. Los 33 de diferencia vienen del **reprocesamiento V5.7.3/V5.7.4** en modo pares (776 videos, commit `3721050` de `vitaanimacion`): en 33 de ellos el archivo nuevo recibió un nombre distinto al de la corrida V5.7.1, el viejo no se sobrescribió y el mismo video quedó dos veces.

La migración v5.7.7 conserva un archivo por video: el que Unity elegiría entre los dos (calidad, cobertura, hueco máximo, frames; en empate, el nombre menor). **En los 33 casos resultó ser el de la V5.7.4** (`version_generador = 5.7.4`). Los quitados eran 29 ALTA y 4 MEDIA. Detalle en `migraciones/v5_7_7/duplicados_quitados.json`.

Composición final por versión del generador: **4.191** archivos de la V5.7.1 y **773** de la V5.7.3/V5.7.4.

## 7. De dónde sale el 5.425

**5.425 es el número de filas del manifiesto de la corrida V5.7.1, no un número de videos.** El generador añade una fila por cada intento de procesar un video, así que los reintentos suman filas:

| | |
|---|---:|
| Filas del manifiesto | **5.425** |
| Videos distintos | 5.026 (exactamente los aptos de §2) |
| Filas de reintento (5.425 − 5.026) | 399 |
| Videos con más de un intento | 319 |
| … recuperados en un reintento | 258: todos fallaron la descarga al principio (252 una vez, 6 dos veces) |
| … que fallaron en todos los intentos | 61 (3 en la descarga, 58 en MediaPipe; §3 y §4) |

En el embudo, el 5.425 **no es una etapa**: son los intentos que llevaron de los 5.026 aptos a los 4.965 procesados con éxito.

Las cifras por fila que acompañan al 5.425 en los documentos anteriores (**4.965 EXITO, 295 fallos de descarga, 165 fallos de MediaPipe**) también cuentan intentos. Por video, son 4.965 éxitos, 3 videos nunca descargados y 58 fallos de MediaPipe.

**Sugerencia de redacción para el artículo:** *"De los 5.679 videos del canal, 5.026 correspondían a señas aisladas de 10 s o menos. Tras 5.425 intentos de procesamiento (399 reintentos), 4.965 produjeron una animación válida; el corpus final contiene 4.964 videos distintos."*

Otra precisión: los documentos anteriores hablan de "4.965 glosas" cuando son **videos procesados** con éxito. Las glosas distintas son menos, porque una glosa puede tener varios videos (§8).

## 8. Glosas

| | Glosas |
|---|---:|
| `GlosaID` distintos entre los videos aptos | 4.691 |
| Sin ningún video en el corpus (todos sus videos se perdieron en §3-§5) | −54 |
| **Glosas base en el corpus** | **4.637** |
| … con más de un video (variantes) | 298 |
| Excluida del vocabulario del PLN por calidad `RECHAZAR` (`NO_SABER`) | −1 |
| **Glosas que el PLN puede devolver** | **4.636** |

Las 4.691 incluyen las 3 separaciones de la migración Ñ → NY (AÑO, CAÑA y SOÑAR dejaron de compartir glosa con ANO, CANA y SONAR). Antes eran 4.688, y 4.688 − 54 = 4.634, la cifra del documento anterior.

De las 54 glosas sin video, 52 se pierden en MediaPipe y 2 en la descarga (`GLOSAS_SIN_ANIMACION.md`).

## 9. Calidad final

Calidad de los 4.964 archivos tras el re-scoring v5.7.6 (`metadata.calidad_unity`):

| Calidad | Archivos | % |
|---|---:|---:|
| ALTA | 4.142 | 83,4 % |
| MEDIA | 744 | 15,0 % |
| BAJA | 77 | 1,6 % |
| RECHAZAR | 1 | 0,0 % |
| **Total** | **4.964** | |

## 10. Comparación con el documento anterior

| | Documento anterior | Ahora | Por qué cambia |
|---|---:|---:|---|
| Archivos | 4.997 | **4.964** | 33 duplicados del mismo video (§6) |
| Glosas base | 4.634 | **4.637** | +3 al separar las fusiones por la Ñ |
| ALTA | 83,5 % (4.171) | **83,4 %** (4.142) | Salen 29 duplicados ALTA y 4 MEDIA |
| Videos distintos | — | **4.964** | Nueva cifra; es la que corresponde citar como tamaño del corpus |
