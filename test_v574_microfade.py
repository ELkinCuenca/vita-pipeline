"""
test_v574_microfade.py — Validación analítica del fix V5.7.4 (tail-jump → micro-fade)

Compara la ventana de salida de pair mode entre:
  - V5.7.3: salto brusco cuando activo cruza 0.001
  - V5.7.4 simulado: micro-fade de 4 frames hacia 1.0

No regenera datos. Lee los JSON V5.7.3 existentes y simula lo que haría V5.7.4.
"""
import json, os, math

V573_DIR = r"C:\Users\Elkin\OneDrive\Documentos\titulacion\vita_pipeline\Dataset_VITA_JSON_V5_7_3_GLOBAL_CONTACT_PAIR_PRESERVING_FULL"
MICRO_FADE_FRAMES_EXIT = 5
THRESHOLD = 0.001

GLOSAS = ["ARQUITECTO", "BANCO", "BRAILLE", "CARRUSEL", "COMENTAR"]

def simular_v574_exit(pair_vals, anchoring_v573):
    """
    A partir de la secuencia pair_activo (V5.7.3) y los pesos anchoring_izq (V5.7.3),
    simula qué valores escribiría V5.7.4 con micro-fade.
    Retorna la secuencia corregida (solo ventana de salida modificada).
    """
    n = len(pair_vals)
    result = list(anchoring_v573)  # copia

    # Encontrar el frame donde activo cruza por debajo de THRESHOLD
    # (la transición V5.7.3→0 que causa el tail-jump)
    last_above = None
    first_below = None
    for i, v in enumerate(pair_vals):
        if v > THRESHOLD:
            last_above = i
    if last_above is not None and last_above + 1 < n:
        first_below = last_above + 1

    if first_below is None:
        return result, None, None

    # El valor en last_above es el último valor pair-mode (antes del salto en V5.7.3)
    fade_start = anchoring_v573[last_above] if last_above < len(anchoring_v573) else None
    if fade_start is None:
        return result, None, None

    # Aplicar micro-fade en los 4 frames siguientes
    for k in range(MICRO_FADE_FRAMES_EXIT):
        idx = first_below + k
        if idx >= n:
            break
        alpha = (k + 1) / MICRO_FADE_FRAMES_EXIT
        v574_val = round(max(0.0, min(1.0, fade_start + alpha * (1.0 - fade_start))), 4)
        result[idx] = v574_val

    return result, last_above, first_below


def analizar_glosa(glosa):
    path = os.path.join(V573_DIR, glosa + ".json")
    if not os.path.exists(path):
        print(f"  [{glosa}] NO ENCONTRADO")
        return

    with open(path, encoding="utf-8") as f:
        data = json.load(f)

    frames = data.get("frames", [])
    if not frames:
        print(f"  [{glosa}] sin frames")
        return

    pair_vals   = [fr.get("peso_pair_activo", 0.0) for fr in frames]
    anch_izq    = [fr.get("peso_anchoring_izquierda") for fr in frames]

    # Filtrar solo frames con datos de anchoring
    if all(v is None for v in anch_izq):
        print(f"  [{glosa}] sin peso_anchoring_izquierda — no es glosa pair-mode")
        return

    # Reemplazar None por 1.0 para análisis
    anch_izq_clean = [v if v is not None else 1.0 for v in anch_izq]

    # Encontrar segmentos pair-mode activos
    pair_segs = []
    in_seg = False
    for i, v in enumerate(pair_vals):
        if v > THRESHOLD and not in_seg:
            seg_start = i
            in_seg = True
        elif v <= THRESHOLD and in_seg:
            pair_segs.append((seg_start, i - 1))
            in_seg = False
    if in_seg:
        pair_segs.append((seg_start, len(pair_vals) - 1))

    if not pair_segs:
        print(f"  [{glosa}] sin segmentos pair-mode (todos pair_activo <= {THRESHOLD})")
        return

    print(f"\n{'='*65}")
    print(f"  GLOSA: {glosa}  |  {len(frames)} frames  |  {len(pair_segs)} seg(s) pair")
    print(f"{'='*65}")

    for seg_idx, (seg_start, seg_end) in enumerate(pair_segs):
        last_above = seg_end
        first_below = seg_end + 1 if seg_end + 1 < len(frames) else None

        if first_below is None:
            print(f"  Seg {seg_idx+1}: pair hasta frame {seg_end} (último frame — sin exit)")
            continue

        # Calcular salto V5.7.3 (raw)
        val_last_pair = anch_izq_clean[last_above]
        val_first_post = anch_izq_clean[first_below] if first_below < len(anch_izq_clean) else 1.0
        jump_v573 = abs(val_first_post - val_last_pair)

        # Simular V5.7.4
        v574_seq, _, _ = simular_v574_exit(pair_vals, anch_izq_clean)

        print(f"\n  Seg {seg_idx+1}: pair frames {seg_start}–{seg_end}  (exit en frame {first_below})")
        print(f"  {'Fr':>4}  {'pair_activo':>11}  {'anchIzq V5.7.3':>14}  {'anchIzq V5.7.4':>14}  {'Δ V5.7.3':>9}  {'Δ V5.7.4':>9}")

        win_start = max(0, last_above - 2)
        win_end   = min(len(frames), first_below + MICRO_FADE_FRAMES_EXIT + 2)

        prev_573 = anch_izq_clean[win_start - 1] if win_start > 0 else None
        prev_574 = v574_seq[win_start - 1] if win_start > 0 else None

        max_jump_573 = 0.0
        max_jump_574 = 0.0

        for i in range(win_start, win_end):
            p = pair_vals[i]
            a573 = anch_izq_clean[i]
            a574 = v574_seq[i]
            d573 = round(abs(a573 - prev_573), 4) if prev_573 is not None else None
            d574 = round(abs(a574 - prev_574), 4) if prev_574 is not None else None

            marker = ""
            if i == last_above:  marker = " ← LAST PAIR"
            if i == first_below: marker = " ← FIRST POST"
            if i in range(first_below, first_below + MICRO_FADE_FRAMES_EXIT):
                marker += " [FADE]"

            flag573 = f" *** JUMP ({d573:.3f})" if d573 is not None and d573 >= 0.15 else ""
            flag574 = f" *** JUMP ({d574:.3f})" if d574 is not None and d574 >= 0.15 else ""

            print(f"  {i:>4}  {p:>11.4f}  {a573:>14.4f}  {a574:>14.4f}  "
                  f"{str(round(d573,4)) if d573 is not None else 'n/a':>9}  "
                  f"{str(round(d574,4)) if d574 is not None else 'n/a':>9}"
                  f"{marker}{flag573}{flag574}")

            if d573 is not None: max_jump_573 = max(max_jump_573, d573)
            if d574 is not None: max_jump_574 = max(max_jump_574, d574)
            prev_573, prev_574 = a573, a574

        print(f"\n  RESUMEN seg {seg_idx+1}:")
        print(f"    max_salto V5.7.3 = {max_jump_573:.4f}  {'⚠ JUMP' if max_jump_573 >= 0.15 else '✓ ok'}")
        print(f"    max_salto V5.7.4 = {max_jump_574:.4f}  {'⚠ JUMP' if max_jump_574 >= 0.15 else '✓ ok'}")
        reduccion = max_jump_573 - max_jump_574
        print(f"    Reducción:         {reduccion:+.4f}  {'✓ MEJORADO' if reduccion > 0 else '— sin cambio'}")


if __name__ == "__main__":
    print("=== V5.7.4 micro-fade validation — simulación sobre datos V5.7.3 ===\n")
    for g in GLOSAS:
        analizar_glosa(g)
    print(f"\n{'='*65}")
    print("FIN. Si max_salto V5.7.4 < 0.15 en todos los segmentos → fix efectivo.")
