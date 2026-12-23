# Evaluación del alfabeto — versión vertical

- **Fecha:** 14-oct-2026
- **Evaluador:** Elkin (revisión visual en el Game View)
- **Versión evaluada:** `Assets/Resources/JSON_ALFA` de vitaanimacion, commit `2515b95c`
  (rama `antigravity/diagnostico-v571`).
- **Origen de las letras:**
  - 27 grabadas en vertical (480×864) y procesadas con `worker_local.py` (wrapper 1.1.0, 15 fps),
    promovidas con `promover_glosa.py --alfabeto --permitir-bimanual` (todas salieron bimanuales
    salvo la CH, porque la mano libre entra al cuadro en vertical).
  - A, B y Ñ: las del piloto horizontal, recortadas con `--recortar-json`.
- **Recorte:** sostén 10 frames en las estáticas; J, Ñ, LL, RR, Z y CH con el tramo entero
  (bordes hasta elevación 0,8, salvo Z con 0,5). Ver `promover_glosa.py` (commit `cbb6dbd`).
- **Material revisado:** `1_alfabeto_completo.mp4`, `2_palabras.mp4`, `3_letras_de_puno.mp4` y
  `3_primeros_planos_puno.png` (a 1× de la app, recortados al torso).

Escala del evaluador: **entendible** / **con dudas** / **no entendible**. La comparación con la
versión horizontal (`LETRA_X_H`) se hará con esta misma tabla.

- **Nivel** y **motivo**: juicio del evaluador al ver los clips.
- **Observación técnica**: lo medido o visto en los datos y en los primeros planos; no cambia el
  nivel por sí sola.

| Letra | Origen | Nivel | Motivo del nivel (evaluador) | Observación técnica |
|---|---|---|---|---|
| A | piloto H | entendible |  | Nudillo (MCP) poco flexionado: los dedos no cierran del todo el puño (primeros planos, frame 11 del sostén). |
| B | piloto H | entendible |  |  |
| C | vertical | entendible |  |  |
| CH | vertical | entendible |  | Tratada como dinámica hasta confirmarlo con la intérprete. |
| D | vertical | entendible |  |  |
| E | vertical | entendible |  |  |
| F | vertical | por definir | Sin contacto entre el índice y el pulgar. |  |
| G | vertical | entendible |  |  |
| H | vertical | entendible |  |  |
| I | vertical | entendible |  |  |
| J | vertical | entendible |  |  |
| K | vertical | entendible |  |  |
| L | vertical | entendible |  | Nudillo (MCP) poco flexionado en medio, anular y meñique: landmarks 39–55° frente a ~90° en el video; avatar 58–70° tras la compensación del PIP. |
| LL | vertical | entendible |  |  |
| M | vertical | entendible |  | Casi igual a la N: muñeca doblada hacia abajo y dedos sobre el pulgar con la misma forma en las tres vistas (primeros planos). |
| N | vertical | entendible |  | Casi igual a la M (primeros planos). |
| Ñ | piloto H | entendible |  |  |
| O | vertical | entendible |  |  |
| P | vertical | entendible |  |  |
| Q | vertical | entendible |  |  |
| R | vertical | entendible |  |  |
| RR | vertical | entendible |  |  |
| S | vertical | por definir | El pulgar queda fuera del puño. |  |
| T | vertical | por definir | Debería ser como la F pero sin contacto. |  |
| U | vertical | entendible |  |  |
| V | vertical | entendible |  |  |
| W | vertical | entendible |  |  |
| X | vertical | entendible |  |  |
| Y | vertical | entendible |  |  |
| Z | vertical | entendible |  |  |

## Notas

- El nudillo poco flexionado (A, L) viene de MediaPipe: con la palma de frente a la cámara
  subestima la flexión del MCP (39–55° medidos frente a ~90° reales en la L). El motor compensa en
  parte llevando al MCP el exceso del PIP sobre 110°. Corregirlo del todo exige un cambio de motor
  (después del congelamiento del 15-oct, como regla general, no por letra).
- Pendiente de la intérprete: si la CH lleva movimiento, la forma de la T y la diferencia M/N.
