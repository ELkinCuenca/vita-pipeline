# Variantes con el mismo título: ¿significados distintos?

**Fecha:** 2026-09-27 · **Estado:** solo análisis. No se ha etiquetado nada y no cambian el corpus, el índice ni el PLN.

**Hipótesis:** una glosa con varios videos de título idéntico puede tener significados distintos. En PAPA, los tres videos parecen ser *papá*, *papa* (tubérculo) y *el Papa*.

## 1. Cómo se asignaron las variantes

**Solo por el título. Nadie comparó el contenido de los videos.**

- **Minero** (`minero_youtube.py`): lee la pestaña de videos del canal con `extract_flat` y guarda título, ID, URL y duración. El `GlosaID` sale del título (`generar_glosa_id`). Si dos títulos dan el mismo id, marca `DuplicadoGlosa = SI`; no hace nada más. El CSV se ordena por estado, confianza y título, así que se pierde el orden del canal.
- **Generador** (`generador_dataset_vita_v5_7_1_…_FULL.py`): numera `GLOSA`, `GLOSA_VAR02`, `GLOSA_VAR03`… en el orden del CSV. Cuenta todos los intentos del manifiesto, incluidos los fallidos. MediaPipe procesa cada video por separado.
- **Unity** (`SeleccionarMejorVariante`): elige entre variantes por calidad del tracking (calidad, cobertura, hueco, frames), nunca por significado.

## 2. Qué información hay sin descargar videos

Consultas de solo metadatos con `yt-dlp` 2026.08.19 (`skip_download`), el 2026-09-27.

| Fuente | Qué da | ¿Sirve para el significado? |
|---|---|---|
| CSV del minero | Título, ID, duración, categoría por palabras clave | No: el título es idéntico |
| Descripción y etiquetas | Vacías en los 27 videos de las 12 glosas; como mucho "LENGUA DE SEÑAS ECUATORIANA" | No |
| Fecha de subida | Casi todos del 9 al 11 de junio de 2014, subidos en lote; algunos de septiembre de 2014 | No |
| **Orden de subida** | Lista completa del canal (5.681 videos, del más nuevo al más antiguo): los 3 videos subidos antes y después | Poco: ver la fila siguiente |
| **Listas de reproducción** | 521 listas. **491 se llaman `ManoXPagY`** (9–10 videos cada una): páginas de un diccionario, "Mano 1, página 57". Una lista temática, "Lengua de señas básicas" (139 videos de atención al público y banca) | Poco. Las páginas son **alfabéticas**: el 71 % de los pares contiguos empieza por la misma letra (al azar, 7 %). PAPA está junto a PANDILLA o PESCADO, no junto a MAMÁ |
| **Keypoints del corpus** | Distancia entre las variantes de una glosa (trayectoria de la mano dominante y forma de la mano, con DTW) | Sí, como indicio (§5) |

Dos hallazgos más sobre las páginas del diccionario:
- **4.727 de los 5.026 videos aptos** están en alguna página `ManoXPagY`.
- De las 306 glosas con varios videos:
  - en **144** cada video está en una serie (`ManoN`) distinta, es decir, son grabaciones de sesiones distintas;
  - en **99** hay dos o más en la misma serie;
  - en **63** algún video no está en ninguna página.

## 3. Las 12 glosas de REVISION_videos_homografos

**Cómo leer la tabla:**
- **Distancia** es la que hay entre los keypoints de las dos variantes. Referencias:
  - el mismo video procesado dos veces: 0,01;
  - dos señas distintas cualesquiera: mediana 1,86, entre 1,29 (p10) y 2,71 (p90).
- **Señal del contexto:**
  - **fuerte:** los vecinos son del mismo campo semántico, no solo de la misma letra;
  - **débil:** algún vecino encaja, pero la página es alfabética;
  - **ninguna:** no hay pista.
- ✓ marca el video que Unity reproduce hoy.

### PAPA: papá / tubérculo / Papa

| Archivo | Video | Página y vecinos | Señal |
|---|---|---|---|
| `PAPA` | [sIEZUJABYs4](https://www.youtube.com/watch?v=sIEZUJABYs4) | Mano1Pag57: PACIENTE, PESCADO, PAÑAL, PECES, PARCHE ANTICONCEPTIVO, PASOS, PEINADORA, **PAPA**, PAPEL HIGIÉNICO | Ninguna (alfabética, P) |
| `PAPA_VAR02` ✓ | [cW3kV10N8oo](https://www.youtube.com/watch?v=cW3kV10N8oo) | Mano4Pag24: ORO, OTRO, **PADRASTRO**, **PAN**, **PAPA**, PARALELA, PARLAMENTARIO | Débil y contradictoria: PADRASTRO (familia) y PAN (comida) al lado |
| `PAPA_VAR03` | [H_AEHZ35piM](https://www.youtube.com/watch?v=H_AEHZ35piM) | Mano2Pag68: **PAPA**, PANDILLA, PANTERA, PALA MECÁNICA, PESADO, PERRO, PERA | Ninguna |

**Keypoints:**
- PAPA–VAR02: 1,65 (rango de señas distintas, no concluye).
- **VAR03 frente a las otras dos: 5,39 y 6,11**, por encima del 95 % de los pares de señas distintas. VAR03 es claramente otra seña.
- Es compatible con tu hipótesis: al menos dos significados, probablemente tres.

### BANCO: entidad / asiento

| Archivo | Video | Página y vecinos | Señal |
|---|---|---|---|
| `BANCO` | [D7fZZQjj9G8](https://www.youtube.com/watch?v=D7fZZQjj9G8) | "Lengua de señas básicas" #8: ABRIR CUENTA… **BANCO**, BANCO DE LA VIVIENDA, CAJERO AUTOMÁTICO, CHEQUE… | **Fuerte: entidad financiera** |
| `BANCO_VAR02` | [hRXVCGQTatk](https://www.youtube.com/watch?v=hRXVCGQTatk) | Mano7Pag30: CIENTÍFICO, APEAR, **BANCA**, **BANCO**, BIMODAL, BIOLOGÍA, BUEN PROVECHO | Débil: BANCA (¿asiento o banca financiera?) |
| `BANCO_VAR03` ✓ | [Gy661BRUNks](https://www.youtube.com/watch?v=Gy661BRUNks) | Mano1Pag50: bruto, bajar, **banco**, bar, bendecir, biblia | Ninguna |

**Keypoints:** 1,47 / 1,52 / 1,58, las tres por debajo de la mediana de señas distintas. Probablemente la misma seña: **entidad** en los tres.

### CAPITAL: ciudad / dinero

| Archivo | Video | Página y vecinos | Señal |
|---|---|---|---|
| `CAPITAL` | [HoNxaGt-Xik](https://www.youtube.com/watch?v=HoNxaGt-Xik) | Mano3Pag5: CELESTE, CÉDULA, **CAPITAL**, CANDIDATO, CADA, BENEFICIO | Débil: CANDIDATO (¿política → ciudad?) |
| `CAPITAL_VAR02` ✓ | [Opj7IWyU8nw](https://www.youtube.com/watch?v=Opj7IWyU8nw) | Sin página; lote de septiembre de 2014: Negro, Zapatería, Denunciar, Jamón, Húmedo | Ninguna |

**Keypoints:** 1,23, por debajo del p10 de señas distintas. **Probablemente la misma seña.** (`CAPITAL_VAR03` era el mismo video que VAR02 y se quitó en v5.7.7.)

### CARRERA: competencia / estudios

| Archivo | Video | Página y vecinos | Señal |
|---|---|---|---|
| `CARRERA` | [mPPT9SjuoLE](https://www.youtube.com/watch?v=mPPT9SjuoLE) | Mano1Pag12: **CARRETERA**, CARTÓN, CASA, CENTRO, **CARRERA**, CEMENTERIO | Ninguna (alfabética) |
| `CARRERA_VAR02` ✓ | [1G9OYBU1QMY](https://www.youtube.com/watch?v=1G9OYBU1QMY) | Mano2Pag7: **CARRERA**, CAMBIO RADICAL, CASCADA, CANSADA, **CARRERA DE MOTOS**, **CANSANCIO** | Débil: competencia (CARRERA DE MOTOS, CANSANCIO) |
| `CARRERA_VAR03` | [KebcNaauFNc](https://www.youtube.com/watch?v=KebcNaauFNc) | Mano1Pag51: burro, cabo, CAMBIAR, Capitán, **carrera**, castor | Ninguna |

**Keypoints:** 1,54 / 1,08 / 1,16. Parecidas: probablemente la misma seña.

### ESTRELLA: astro / celebridad

| Archivo | Video | Página y vecinos | Señal |
|---|---|---|---|
| `ESTRELLA` | [MGpY-aEbGSA](https://www.youtube.com/watch?v=MGpY-aEbGSA) | Mano4Pag38: **Estrella**, Lavadora de autos, Lengua, **Farándula**, Geometría | Débil: Farándula (¿celebridad?) |
| `ESTRELLA_VAR02` ✓ | [zJOyGonQ2xg](https://www.youtube.com/watch?v=zJOyGonQ2xg) | Mano4Pag89: Espía, Espiar, Espionaje, **Estrella**, Zancudo | Ninguna |

**Keypoints:** 0,93, por debajo del p10. **Probablemente la misma seña.**

### HOJA: árbol / papel

| Archivo | Video | Página y vecinos | Señal |
|---|---|---|---|
| `HOJA` | [kdvHtgJc4-g](https://www.youtube.com/watch?v=kdvHtgJc4-g) | Mano5Pag9: GRANADILLA, **GUÍA TELEFÓNICA**, HINDUISMO, **HOJA**, HONESTA | Débil: papel |
| `HOJA_VAR02` ✓ | [mthgmQat8-Y](https://www.youtube.com/watch?v=mthgmQat8-Y) | Mano4Pag54: Jean, Hobo, **Hoja**, Joya, Lápiz labial, Lunar, **Manuscrito** | Débil: papel |

**Keypoints:** 1,99, rango de señas distintas. No concluye.

### MUÑECA: juguete / muñeca de la mano

| Archivo | Video | Página y vecinos | Señal |
|---|---|---|---|
| `MUNECA` | [FwNupTSejfI](https://www.youtube.com/watch?v=FwNupTSejfI) | Mano3Pag73: MOSTAZA, MUNICIPIO, **MUÑECA**, **MÚSCULO**, NARANJA | Débil: cuerpo (MÚSCULO) |
| `MUNECA_VAR02` ✓ | [NZZEVf4bZsk](https://www.youtube.com/watch?v=NZZEVf4bZsk) | Mano2Pag25: MEZCLAR, NADA, MUY, **MUÑECA**, MUEBLE, MUCHO | Ninguna |

**Keypoints:** 2,71, el p90 de señas distintas. **Candidata a dos significados.**

### RED: pesca / internet

| Archivo | Video | Página y vecinos | Señal |
|---|---|---|---|
| `RED` ✓ | [QKVwB1E64kE](https://www.youtube.com/watch?v=QKVwB1E64kE) | Mano1Pag90: ORGANIGRAMA, REFORESTAR, REEMBOLZAR, **RED**, PRENDER | Ninguna |
| `RED_VAR02` | [rhzassTTaVQ](https://www.youtube.com/watch?v=rhzassTTaVQ) | Mano4Pag72: Reclamo, **Red**, Remolcar, Remolque, Rinoceronte | Ninguna |

**Keypoints:** 2,16. No concluye.

### COMETA: astro / juguete

| Archivo | Video | Página y vecinos | Señal |
|---|---|---|---|
| `COMETA` | [LqeFk6HCiYg](https://www.youtube.com/watch?v=LqeFk6HCiYg) | Mano2Pag47: ESCUDO DE ECUADOR, EDUCACIÓN, CÓNDOR, DIAMANTE, **COMETA** | Ninguna |
| `COMETA_VAR02` ✓ | [AUUYtZrM5rY](https://www.youtube.com/watch?v=AUUYtZrM5rY) | Mano4Pag94: Clavar, Clave, **Cometa**, Comprar, Contraloría | Ninguna |

**Keypoints:** 1,86. No concluye.

### BATERÍA: eléctrica / instrumento

| Archivo | Video | Página y vecinos | Señal |
|---|---|---|---|
| `BATERIA` ✓ | [McmaTrcJsVs](https://www.youtube.com/watch?v=McmaTrcJsVs) | Mano1pag8: BALDOSA, BACHILLERATO, BARRER, BASE, BASTA, **BATERÍA** | Ninguna |
| `BATERIA_VAR02` | [WxDn7RgJqBg](https://www.youtube.com/watch?v=WxDn7RgJqBg) | Mano4Pag92: Arquero, Baraja, **Bastonera**, **Batería**, **Bombo**, Bragueta, **Cachiporrera** | **Fuerte: instrumento musical** (bombo, bastonera y cachiporrera son de banda de desfile) |

**Keypoints:** 3,79, por encima del p95. **Muy probablemente dos significados:** VAR02 sería el instrumento y la base, la batería eléctrica. Hoy Unity reproduce la base.

### CAFÉ: bebida / color / lugar

| Archivo | Video | Página y vecinos | Señal |
|---|---|---|---|
| `CAFE` | [I0VQAOcuz7Q](https://www.youtube.com/watch?v=I0VQAOcuz7Q) | Mano3Pag66: BUSCAR, BUSO, BÚSQUEDA, **CAFÉ**, CALCULAR, CÁLCULO | Ninguna |
| `CAFE_VAR02` ✓ | [er4vompho-M](https://www.youtube.com/watch?v=er4vompho-M) | Mano3Pag24: BODEGA, BISABUELO, **BINGO**, **BILLAR**, **CAFÉ**, CABALLO | Débil: ocio (¿lugar?) |

**Keypoints:** 1,79. No concluye.

### SAL: condimento / verbo *salir*

| Archivo | Video | Página y vecinos | Señal |
|---|---|---|---|
| `SAL` ✓ | [8AYIurjZaPE](https://www.youtube.com/watch?v=8AYIurjZaPE) | Sin página; lote de septiembre de 2014: CAMBIAR, **INSÍPIDO**, PERFIL, **SAL**, TEMPERATURA | **Fuerte: condimento** (INSÍPIDO justo antes) |
| `SAL_VAR02` | [7QTZZnSCaNQ](https://www.youtube.com/watch?v=7QTZZnSCaNQ) | Mano4Pag30: **SABOR**, SERIO, SACAPUNTAS, **SABOREAR**, **SAL**, **SALADO**, **SALERO** | **Fuerte: condimento** |

**Keypoints:** 0,54, muy cerca. **La misma seña: condimento en los dos.** No hay video del verbo, lo que confirma que *sal de la casa* debe dar SALIR y no SAL.

### Resumen de las 12

| Sugerencia | Glosas |
|---|---|
| Probablemente **un solo significado** (keypoints parecidos) | BANCO (entidad), CAPITAL, CARRERA, ESTRELLA, SAL (condimento) |
| **Candidatas a varios significados** (keypoints muy distintos) | **PAPA** (VAR03 distinto), **BATERÍA** (VAR02 instrumento), **MUÑECA** |
| No concluye | HOJA, RED, COMETA, CAFÉ |

El contexto de YouTube solo aporta señal fuerte en 4 videos: BANCO, las dos SAL y BATERIA_VAR02. **Hay que confirmarlo todo viendo los videos.**

## 4. Propuesta: guardar el significado y elegirlo en el PLN

### Almacenamiento

- **Un id por significado:** `PAPA_PADRE`, `PAPA_TUBERCULO`, `PAPA_PONTIFICE`.
  - Solo para las glosas confirmadas viendo los videos.
  - Si hay dos videos del mismo significado, siguen siendo `_VARnn` de ese id (`PAPA_PADRE_VAR02`).
  - Las glosas con un solo significado no cambian.
- **La decisión humana se guarda como dato**, no en el código: `migraciones/sentidos.json` con `{VideoID: sentido}`, más la palabra española de cada sentido.
- **Se aplica con `migrar_corpus.py`**, igual que la migración Ñ→NY: renombra el archivo, reescribe `metadata.glosa` y actualiza los CSV. Luego se regeneran el índice y `vocabulario.json`.
- **Compatibilidad:** Unity registra cada archivo por `metadata.glosa`. Si `PAPA` pasa a ser `PAPA_PADRE`, una app vieja que pide `PAPA` no lo encuentra. Hay dos opciones:
  - **(a)** publicarlo el mismo día que la app nueva, como Ñ→NY;
  - **(b)** que el sentido predeterminado conserve el id `PAPA` y solo los otros lleven sufijo (`PAPA`, `PAPA_TUBERCULO`, `PAPA_PONTIFICE`). Así las apps viejas siguen viendo el sentido más común.

  **Recomiendo (b):** evita otra publicación coordinada.

### Elección en el PLN

Una tabla de sentidos en `vocabulario.json`, generada desde `sentidos.json`: el código no tiene nada por glosa.

```json
"sentidos": {
  "PAPA": {
    "predeterminado": "PAPA",
    "tilde": {"papá": "PAPA"},
    "mayuscula": "PAPA_PONTIFICE",
    "opciones": {"PAPA": "papá", "PAPA_TUBERCULO": "papa (tubérculo)", "PAPA_PONTIFICE": "el Papa"}
  }
}
```

Orden de decisión para un token que coincide con una glosa con sentidos:

1. **Tilde:** si la forma escrita lleva tilde y está en `tilde` (*papá*), se usa ese sentido. La tilde distingue *papá* de *papa*.
2. **Mayúscula:** si la palabra va en mayúscula y no es la primera de la frase (*vi al Papa*), se usa el sentido de `mayuscula`. spaCy suele etiquetarla `PROPN`; la regla usa la mayúscula, no la etiqueta.
3. **Predeterminado:** en los demás casos, el sentido más frecuente en el uso real. En *papa* sin tilde es *papá*, porque en el móvil casi nadie escribe la tilde.
4. **Contexto (opcional, después):** palabras del mismo campo semántico en la frase (*papa frita*, *puré de papa* → tubérculo). No es necesario para la primera versión y conviene medirlo aparte.

## 5. ¿Cuántas glosas pueden tener el problema?

**Glosas con varios videos:**
- En el CSV: **306** glosas aptas. En 239 los títulos son idénticos, quitando número, mayúsculas y tildes; en 195, literalmente idénticos.
- En el corpus v5.7.7: **298** glosas base con más de un archivo. Ese es el máximo posible.

**Estimación por keypoints** (298 glosas, 357 pares de variantes):

| Grupo | Glosas | Lectura |
|---|---:|---|
| Todas las variantes más parecidas que el 90 % de los pares de señas distintas | **81** (27 %) | Muy probablemente la misma seña, repetida |
| Alguna variante más distinta que el 90 % de los pares de señas distintas | **34** (11 %) | Candidatas: significado distinto, variante regional o fallo de tracking |
| … de ellas, más distinta que el 95 % | 18 | |
| Intermedias | 183 (61 %) | El movimiento solo no decide: dos grabaciones de la misma seña varían casi tanto como dos señas distintas (otro intérprete, encuadre, velocidad) |

Las 34 más distintas, de mayor a menor: CAZADOR, IGUAL, LLENO, CAZAR, **SEGURO**, **PAPA**, **TOMAR**, **PISO**, **BATERÍA**, MANOSEAR, TERMINAR, AGUA_POTABLE, **COMA**, BUENOS_DIAS, PENE, SÓLIDO, ARROZ, CARTÓN, **GOMA**, **JUICIO**, FALTAR, **MARCHA**, APRENDER, ATREVIDO, QUIÉN, PATINADOR, **CANAL**, HOSPITAL, VIRGEN, NIÑA, INSOMNIO, NIÑO, SALUDABLE, **MUÑECA**.

Las marcadas en negrita son palabras polisémicas conocidas: *seguro* (a salvo / póliza), *tomar* (beber / agarrar), *piso* (suelo / departamento), *coma* (signo / estado médico), *goma*, *juicio*, *marcha*, *canal*. Las demás son probablemente variantes regionales o de grabación.

**Estimación: entre 15 y 40 glosas** tienen variantes con significados distintos:
- el mínimo son las polisémicas conocidas entre las 34;
- el máximo incluye algunas intermedias polisémicas que el movimiento no separa.

Aparte está el problema del que no se ocupa este análisis: palabras polisémicas con **un solo** video. El corpus cubre un sentido y no se sabe cuál sin verlo; en `PLN/docs/ANALISIS_homografos.md` §3 son 33 de 45 palabras comunes.

**Orden sugerido para revisar:**
1. las 12 de este documento;
2. las 34 más distintas, en `REVISION_significados_34.md`, ordenadas por frecuencia de uso;
3. las intermedias cuya palabra sea polisémica.

## Datos

En `analisis/significados_variantes/`:

| Archivo | Contenido |
|---|---|
| `consultar_youtube.py` | Las consultas a YouTube (solo metadatos). Necesita `yt-dlp` |
| `datos/canal.json` | Los 5.681 videos del canal en orden de subida, con posición, id, título y duración |
| `datos/listas.json` | Las 521 listas con sus videos |
| `datos/metadatos_12.json` | Fecha, descripción y etiquetas de los 27 videos de las 12 glosas |
| `similitud.py` | Distancia entre dos videos por sus keypoints |
| `calcular_distancias.py` | Distancias entre las variantes de las 298 glosas, los 400 pares al azar y los 33 duplicados (mismo video) |
| `datos/distancias.json` | El resultado |
