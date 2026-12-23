"""
audit_finger_stability_v573.py

Auditoría de CALIDAD de landmarks de dedos en corpus V5.7.3.
Métrica: estabilidad frame-a-frame de longitudes normalizadas de huesos
de dedo (MCP→PIP, PIP→DIP, DIP→TIP) cuando la mano SÍ está detectada.

Distinción clave:
  - La auditoría v57_1_FULL_FINAL ya mide PRESENCIA (cobertura global).
  - Este script mide CALIDAD dentro de los frames donde la mano está presente.
  - Alta varianza de longitudes normalizadas = ruido en tracking MediaPipe
    (no un problema de Unity).

Landmarks MediaPipe (por índice):
  0=WRIST
  1-4=THUMB (CMC, MCP, IP, TIP)
  5-8=INDEX (MCP, PIP, DIP, TIP)
  9-12=MIDDLE (MCP, PIP, DIP, TIP)
  13-16=RING (MCP, PIP, DIP, TIP)
  17-20=PINKY (MCP, PIP, DIP, TIP)

Huesos analizados:
  Palm reference: WRIST(0) → MIDDLE_MCP(9)  ← normalización
  Per finger: MCP→PIP, PIP→DIP, DIP→TIP  (4 dedos × 3 = 12 bones/hand)

Salida: CSV con por-glosa métricas de estabilidad de dedos.
"""
import json, os, math, csv
from pathlib import Path

JSON_DIR = Path(r"C:\Users\Elkin\vitaanimacion\Assets\Resources\JSON_VITA")
SALIDA   = Path(r"C:\Users\Elkin\OneDrive\Documentos\titulacion\vita_pipeline\audit_finger_stability_v573.csv")

MIN_FRAMES_CONSECUTIVOS = 4   # Necesitamos al menos N frames para calcular delta
UMBRAL_RUIDO_BONE = 0.25       # Varianza normalizada > 0.25 = sospechoso
UMBRAL_RUIDO_ALTO = 0.40       # > 0.40 = tracking probablemente malo

# Índices de huesos de dedo: (MCP, PIP, DIP, TIP) por dedo
FINGER_BONES = {
    "index":  [(5, 6), (6, 7), (7, 8)],
    "middle": [(9,10), (10,11),(11,12)],
    "ring":   [(13,14),(14,15),(15,16)],
    "pinky":  [(17,18),(18,19),(19,20)],
}
PALM_REF = (0, 9)   # WRIST → MIDDLE_MCP


def dist3(a, b):
    return math.sqrt((a['x']-b['x'])**2 + (a['y']-b['y'])**2 + (a['z']-b['z'])**2)


def mano_completa(lms):
    """True si los 21 landmarks tienen v > 0.3 (aceptable para análisis)."""
    if not lms or len(lms) < 21:
        return False
    return all(lm.get('v', 0.0) > 0.3 for lm in lms)


def analizar_glosa(path: Path):
    with open(path, encoding='utf-8') as f:
        data = json.load(f)

    frames = data.get('frames', [])
    if not frames:
        return None

    resultados = {
        'archivo': path.name,
        'glosa': data.get('glosa', path.stem),
        'total_frames': len(frames),
    }

    for lado, key in [('der', 'mano_derecha_global_blended'), ('izq', 'mano_izquierda_global_blended')]:
        # Recolectar secuencias de frames con mano completa
        secuencias = []
        seq_actual = []
        for fr in frames:
            lms = fr.get(key)
            if lms and mano_completa(lms):
                seq_actual.append(lms)
            else:
                if len(seq_actual) >= MIN_FRAMES_CONSECUTIVOS:
                    secuencias.append(seq_actual)
                seq_actual = []
        if len(seq_actual) >= MIN_FRAMES_CONSECUTIVOS:
            secuencias.append(seq_actual)

        frames_utiles = sum(len(s) for s in secuencias)
        resultados[f'frames_utiles_{lado}'] = frames_utiles

        if not secuencias:
            for bone_key in ['delta_p50', 'delta_p75', 'delta_p90', 'delta_max', 'ruido_score']:
                resultados[f'{lado}_{bone_key}'] = None
            resultados[f'{lado}_flag'] = 'sin_datos'
            continue

        # Por cada secuencia: frame-a-frame delta de longitudes normalizadas
        all_deltas = []
        bone_deltas = {finger: {b: [] for b in range(3)} for finger in FINGER_BONES}

        for seq in secuencias:
            # Calcular longitudes normalizadas para cada frame
            seq_normed = []
            for lms in seq:
                palm_len = dist3(lms[PALM_REF[0]], lms[PALM_REF[1]])
                if palm_len < 0.001:
                    seq_normed.append(None)
                    continue
                normed = {}
                for finger, bones in FINGER_BONES.items():
                    normed[finger] = []
                    for (a, b) in bones:
                        normed[finger].append(dist3(lms[a], lms[b]) / palm_len)
                seq_normed.append(normed)

            # Delta frame-a-frame
            for i in range(1, len(seq_normed)):
                if seq_normed[i] is None or seq_normed[i-1] is None:
                    continue
                for finger, bones in FINGER_BONES.items():
                    for j in range(3):
                        prev = seq_normed[i-1][finger][j]
                        curr = seq_normed[i][finger][j]
                        delta = abs(curr - prev)
                        all_deltas.append(delta)
                        bone_deltas[finger][j].append(delta)

        if not all_deltas:
            for bone_key in ['delta_p50', 'delta_p75', 'delta_p90', 'delta_max', 'ruido_score']:
                resultados[f'{lado}_{bone_key}'] = None
            resultados[f'{lado}_flag'] = 'sin_datos'
            continue

        all_deltas.sort()
        n = len(all_deltas)
        p50 = all_deltas[int(n * 0.50)]
        p75 = all_deltas[int(n * 0.75)]
        p90 = all_deltas[int(n * 0.90)]
        p_max = all_deltas[-1]

        # Ruido score: p90 (representativo del cola alta sin outliers extremos)
        ruido = p90

        if ruido >= UMBRAL_RUIDO_ALTO:
            flag = 'RUIDO_ALTO'
        elif ruido >= UMBRAL_RUIDO_BONE:
            flag = 'RUIDO_MEDIO'
        else:
            flag = 'OK'

        # Qué hueso es el más ruidoso
        max_bone_avg = 0
        max_bone_id = 'N/A'
        for finger, bones in bone_deltas.items():
            for j, deltas in bones.items():
                if deltas:
                    avg = sum(deltas) / len(deltas)
                    if avg > max_bone_avg:
                        max_bone_avg = avg
                        max_bone_id = f"{finger}_bone{j}"

        resultados[f'{lado}_delta_p50']   = round(p50, 4)
        resultados[f'{lado}_delta_p75']   = round(p75, 4)
        resultados[f'{lado}_delta_p90']   = round(p90, 4)
        resultados[f'{lado}_delta_max']   = round(p_max, 4)
        resultados[f'{lado}_ruido_score'] = round(ruido, 4)
        resultados[f'{lado}_flag']        = flag
        resultados[f'{lado}_peor_hueso']  = max_bone_id
        resultados[f'{lado}_peor_hueso_avg_delta'] = round(max_bone_avg, 4)

    # Flag global
    flags = [resultados.get('der_flag'), resultados.get('izq_flag')]
    if 'RUIDO_ALTO' in flags:
        resultados['flag_global'] = 'RUIDO_ALTO'
    elif 'RUIDO_MEDIO' in flags:
        resultados['flag_global'] = 'RUIDO_MEDIO'
    elif all(f == 'sin_datos' for f in flags if f):
        resultados['flag_global'] = 'sin_datos'
    else:
        resultados['flag_global'] = 'OK'

    return resultados


def main():
    json_files = sorted(JSON_DIR.glob('*.json'))
    print(f"Analizando {len(json_files)} JSON en {JSON_DIR}...")

    resultados = []
    for i, path in enumerate(json_files):
        if i % 100 == 0:
            print(f"  {i}/{len(json_files)}...")
        r = analizar_glosa(path)
        if r:
            resultados.append(r)

    if not resultados:
        print("Sin resultados.")
        return

    # Escribir CSV
    campos = list(resultados[0].keys())
    with open(SALIDA, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=campos, extrasaction='ignore')
        w.writeheader()
        w.writerows(resultados)

    print(f"\nCSV escrito: {SALIDA}")
    print(f"Total glosas analizadas: {len(resultados)}")

    # Resumen
    from collections import Counter
    dist = Counter(r['flag_global'] for r in resultados)
    print("\nDistribución flag_global:")
    for k, v in sorted(dist.items()):
        print(f"  {k:20s}: {v:4d} ({v/len(resultados)*100:.1f}%)")

    ruido_alto = [r for r in resultados if r['flag_global'] == 'RUIDO_ALTO']
    if ruido_alto:
        print(f"\nTop 20 glosas RUIDO_ALTO (por der_delta_p90 o izq_delta_p90):")
        clave = lambda r: max(
            r.get('der_delta_p90') or 0,
            r.get('izq_delta_p90') or 0
        )
        for r in sorted(ruido_alto, key=clave, reverse=True)[:20]:
            print(f"  {r['glosa']:30s} der_p90={r.get('der_delta_p90')!s:6s}  izq_p90={r.get('izq_delta_p90')!s:6s}  der_peor={r.get('der_peor_hueso')}  izq_peor={r.get('izq_peor_hueso')}")


if __name__ == "__main__":
    main()
