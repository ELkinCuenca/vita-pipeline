# Fidelidad de la réplica: alfabeto v1.0.1

- **Fecha:** 16-oct-2026. Solo lectura: no se cambiaron el motor ni los datos.
- **Versión medida:** oficial `9ff54741` (`v1.0.1-motor-oficial`), `LectorMediaPipe.cs` `B7E85DFE…4E27`, igual antes y después.
- **Datos:** las 30 letras de `JSON_ALFA`: 29 horizontales y la S vertical. Cada una con su tramo de sostén ya recortado, 559 frames en total. Se mide la mano derecha (dominante).
- **Datos por fila:** `a_json_avatar.csv` y `b_mediapipe_canonica.csv`.

## a) JSON → avatar

Protocolo de `docs/herramientas`:
- **Registro:** `VitaRecLab.cs`, cargado con `CargadorVita`, una pasada en Play Mode con la configuración de la escena, sin guardar la escena.
- **Dedos:** |flexión del avatar (calibrada a la T-pose) − flexión de los landmarks del JSON|, como en `fidelidad.py`, ahora también con el pulgar.
- **Muñeca:** ángulo entre la orientación de la palma del avatar y la de los datos, como en `latencia.py`, con desfase 0.
- **Estadísticos:** mediana y P90 por letra, sobre todos los frames.
- **"Sin transición":** excluye los 8 primeros frames de cada letra, la zona de mezcla con la letra anterior.

Error en grados:

| Letra | Origen | Frames | MCP+PIP med | MCP+PIP P90 | P90 sin transición | DIP med (por diseño) | Pulgar med | Pulgar P90 | Muñeca med | Muñeca P90 | P90 sin transición |
|---|---|---|---|---|---|---|---|---|---|---|---|
| A | H | 14 | 50 | 100 | 69 | 78 | 13 | 38 | 4 | 130 | 0 |
| B | H | 14 | 2 | 56 | 3 | 0 | 43 | 60 | 0 | 0 | 0 |
| C | H | 14 | 2 | 11 | 3 | 23 | 8 | 39 | 1 | 49 | 0 |
| CH | H | 40 | 9 | 50 | 49 | 45 | 3 | 22 | 16 | 21 | 20 |
| D | H | 14 | 2 | 6 | 4 | 59 | 18 | 83 | 2 | 83 | 1 |
| E | H | 14 | 2 | 5 | 5 | 6 | 19 | 43 | 0 | 15 | 0 |
| F | H | 14 | 1 | 4 | 2 | 4 | 9 | 69 | 0 | 2 | 0 |
| G | H | 14 | 12 | 46 | 38 | 40 | 9 | 22 | 13 | 63 | 15 |
| H | H | 14 | 22 | 47 | 47 | 41 | 23 | 33 | 14 | 16 | 16 |
| I | H | 14 | 31 | 65 | 34 | 83 | 41 | 45 | 22 | 104 | 1 |
| J | H | 35 | 24 | 43 | 51 | 80 | 29 | 40 | 2 | 49 | 55 |
| K | H | 14 | 8 | 41 | 35 | 33 | 6 | 36 | 0 | 1 | 0 |
| L | H | 14 | 44 | 59 | 59 | 87 | 15 | 35 | 12 | 95 | 0 |
| LL | H | 42 | 35 | 56 | 56 | 87 | 15 | 32 | 1 | 2 | 2 |
| M | H | 14 | 31 | 83 | 73 | 25 | 16 | 18 | 0 | 2 | 0 |
| N | H | 14 | 27 | 58 | 53 | 20 | 20 | 34 | 1 | 8 | 1 |
| Ñ | H | 34 | 25 | 71 | 75 | 19 | 22 | 57 | 2 | 18 | 18 |
| O | H | 14 | 3 | 41 | 5 | 58 | 9 | 84 | 0 | 7 | 0 |
| P | H | 14 | 18 | 62 | 30 | 39 | 11 | 30 | 3 | 16 | 1 |
| Q | H | 14 | 1 | 20 | 2 | 126 | 23 | 27 | 1 | 32 | 0 |
| R | H | 14 | 15 | 27 | 26 | 67 | 40 | 50 | 0 | 42 | 0 |
| RR | H | 36 | 4 | 25 | 26 | 30 | 44 | 59 | 1 | 3 | 3 |
| S | V | 14 | 21 | 55 | 24 | 97 | 39 | 57 | 0 | 3 | 0 |
| T | H | 14 | 2 | 51 | 3 | 4 | 35 | 63 | 0 | 0 | 0 |
| U | H | 14 | 13 | 48 | 38 | 32 | 53 | 56 | 0 | 1 | 0 |
| V | H | 14 | 3 | 13 | 12 | 46 | 47 | 55 | 0 | 1 | 0 |
| W | H | 14 | 1 | 26 | 26 | 1 | 49 | 69 | 0 | 1 | 0 |
| X | H | 14 | 5 | 97 | 88 | 86 | 28 | 53 | 1 | 15 | 1 |
| Y | H | 14 | 5 | 24 | 7 | 54 | 15 | 30 | 0 | 23 | 0 |
| Z | H | 36 | 22 | 83 | 81 | 53 | 25 | 56 | 2 | 43 | 30 |
| **Mediana de las 30** | | | **10** | **48** | **32** | **43** | **21** | **44** | **0,6** | **16** | **0,4** |

**Cómo leer la tabla:**
- **DIP:** el motor no copia la DIP del dato: la fija por sinergia con la PIP (commit `783de8a9`). En los dedos recogidos, MediaPipe da la PIP en 126–165° (por encima del rango anatómico) y la DIP extendida (≈ −17°). El motor topa la PIP en 110° y dobla la DIP. Por eso la DIP no coincide por diseño, y se da aparte.
- **MCP+PIP:** la mediana es baja (10°). El P90 sin transición (32°) viene sobre todo del tope de la PIP en 110° y del MCP de los dedos recogidos en A, L, LL, M, N, Ñ y X.
- **Muñeca:** coincide en el sostén (mediana 0,6°, P90 sin transición 0,4°). El P90 con todos los frames (16°) es la transición desde la letra anterior. Las dinámicas (CH, J, Ñ, Z) conservan 18–55° de P90 sin transición.
- **Pulgar:** la correspondencia entre los músculos del pulgar del avatar y los landmarks es aproximada, porque el pulgar tiene más grados de libertad. Tómalo como indicativo.

## b) Video → MediaPipe: desviación del dato respecto de la configuración canónica

Incluye el error de grabación y el de captura. La configuración canónica es la de la intérprete (`analisis/alfabeto/respuestas_de_alfabeto.docx`), con estos umbrales:
- **Recogido:** MCP y PIP de al menos 70° (en el pulgar, MCP e IP).
- **Estirado:** 20° o menos.
- **Algo doblado** (índice de la X): entre 20° y 60°.
- **Juntos:** 10° o menos entre las direcciones de los dedos, en el plano de la palma.
- **Contacto con el pulgar:** distancia de punta a punta de 0,3 anchos de palma o menos.

El error es lo que falta para entrar en el rango, en grados, o en anchos de palma en la O. Los frames son los del sostén recortado de `JSON_ALFA`. No se evalúa el movimiento: la intérprete describe la S como un "puño meneándose".

| Letra | Origen | Configuración canónica | Desviación mediana | P90 | Frames dentro | Criterio que más se aleja (mediana) |
|---|---|---|---|---|---|---|
| A | H | puño: 4 dedos recogidos | 21° | 29° | 0 % | meñique sin recoger (29°); los otros tres, 19–23° |
| S | V | puño: 4 dedos recogidos | 14° | 18° | 0 % | índice sin recoger (15°) |
| L | H | índice arriba, pulgar afuera, resto recogido | 21° | 25° | 0 % | medio, anular y meñique sin recoger (22–25°); índice y pulgar, 0° |
| M | H | índice, medio y anular juntos; pulgar y meñique recogidos | 26° | 52° | 0 % | pulgar y meñique sin recoger (50° cada uno); los tres dedos sí están juntos (0–2°) |
| N | H | índice y medio juntos; pulgar, anular y meñique recogidos | 41° | 48° | 0 % | anular (45°), meñique (42°) y pulgar (38°) sin recoger; índice y medio juntos (5°) |
| O | H | puntas en contacto con el pulgar | 0,16 palmas | 0,42 palmas | 0 % | meñique lejos del pulgar (0,40); índice 0,07 y medio 0,11 |
| X | H | puño con el índice estirado y algo doblado | 11° | 57° | 0 % | meñique sin recoger (55°); índice 11° fuera de 20–60° |

**Cómo leer la tabla:**
- **Ninguna letra entra del todo en su configuración en ningún frame.** Parte del error es de MediaPipe: con la palma de frente, subestima la flexión del MCP. Eso explica los ≈ 20° de A, S y L.
- **M y N:** el dato tiene los dedos que deben ir juntos bien juntos, pero el pulgar, el meñique y, en la N, el anular sin recoger, con 38–50° de desviación. Coincide con el "no se entiende" de la intérprete.
- **O:** el índice y el medio casi tocan el pulgar, pero el anular y el meñique quedan lejos. Coincide con su "tiene que cerrar contacto".
