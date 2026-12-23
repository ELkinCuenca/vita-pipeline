"""
Contexto: simula el peso neto de mano-plana en ABIERTO para 0.35/0.70/1.00.
Orientó el cambio 0.35 -> 0.50 de factorReduccionManoPlanaV1ConDedoCompletoV571,
commit 38120fa (vitaanimacion); el 0.50 final se validó en Play Mode, no aquí.

simular_factor_mano_plana.py
Compara el peso neto de mano-plana para tres valores de
factorReduccionManoPlanaV1ConDedoCompletoV571 en ABIERTO.json
(y ABIERTO_VAR02.json si existe).

Usa los mismos parámetros del Inspector que la escena en producción:
  umbral      = 0.68
  umbralSalir = 0.55
  pesoBase    = 0.40
"""

import sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")

from pathlib import Path
import json
import numpy as np

# -- parametros del Inspector
UMBRAL        = 0.68
UMBRAL_SALIR  = 0.55
PESO_BASE     = 0.40        # pesoManoPlanaV571 (dedos sin pulgar)
FACTORES_TEST = [0.35, 0.70, 1.00]

JSON_DIR = Path(r"C:\Users\Elkin\vitaanimacion\Assets\Resources\JSON_VITA")
GLOSAS   = ["ABIERTO", "ABIERTO_VAR02"]

# -- helpers matematicos
def inv_lerp(a, b, t):
    return 0.0 if abs(b - a) < 1e-9 else (t - a) / (b - a)

def angulo_grados(v1, v2):
    n1, n2 = np.linalg.norm(v1), np.linalg.norm(v2)
    if n1 < 1e-9 or n2 < 1e-9:
        return 0.0
    cos = np.clip(np.dot(v1 / n1, v2 / n2), -1.0, 1.0)
    return float(np.degrees(np.arccos(cos)))

# -- ScoreManoPlanaV571 en Python
def score_mano_plana(pts):
    """pts: lista de 21 dicts {x,y,z,v}. Devuelve score 0-1."""
    def valid(p): return p.get("v", 0) > 0.0
    def raw(p):   return np.array([p["x"], p["y"], p["z"]], dtype=float)

    if len(pts) < 21:
        return 0.0

    # validar palma: muñeca + 4 MCPs
    for idx in [0, 5, 9, 13, 17]:
        if not valid(pts[idx]):
            return 0.0

    mcps = [5, 9, 13, 17]
    pips = [6, 10, 14, 18]
    tips = [8, 12, 16, 20]

    muneca = raw(pts[0])
    total = 0.0
    n = 0

    for d in range(4):
        mi, pi, ti = mcps[d], pips[d], tips[d]
        if not valid(pts[mi]) or not valid(pts[pi]) or not valid(pts[ti]):
            continue

        mcp = raw(pts[mi])
        pip = raw(pts[pi])
        tip = raw(pts[ti])

        base_len = np.linalg.norm(mcp - muneca)
        if base_len < 1e-6:
            continue

        ratio_ext = np.linalg.norm(tip - muneca) / base_len
        sc_ext = np.clip(inv_lerp(1.35, 2.15, ratio_ext), 0.0, 1.0)

        ang_pip = angulo_grados(mcp - pip, tip - pip)
        sc_flex = np.clip(inv_lerp(135.0, 170.0, ang_pip), 0.0, 1.0)

        total += sc_ext * 0.45 + sc_flex * 0.55
        n += 1

    return float(np.clip(total / n, 0.0, 1.0)) if n > 0 else 0.0

# -- Activacion con histeresis
def activacion_histeresis(score):
    if score >= UMBRAL:
        return float(np.clip(inv_lerp(UMBRAL, 1.0, score), 0.0, 1.0))
    elif score >= UMBRAL_SALIR:
        raw_act = float(np.clip(inv_lerp(UMBRAL_SALIR, UMBRAL, score), 0.0, 1.0))
        return raw_act * 0.35   # 0.35 hardcodeado en la zona de histéresis
    return 0.0

# -- Peso final para cada factor
def peso_final(score, factor):
    act = activacion_histeresis(score)
    if act < 0.001:
        return 0.0
    return act * PESO_BASE * factor

# -- Analizar una glosa
def analizar_glosa(nombre):
    path = JSON_DIR / f"{nombre}.json"
    if not path.exists():
        print(f"  [SKIP] {nombre}.json no encontrado")
        return

    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    frames = data.get("frames", [])

    activos   = []   # (frame_idx, score, zona)
    inactivos = []

    for i, fr in enumerate(frames):
        pts = fr.get("mano_derecha_global_blended", [])
        sc  = score_mano_plana(pts)
        if sc >= UMBRAL_SALIR:
            zona = "COMPLETA" if sc >= UMBRAL else "HISTÉRESIS"
            activos.append((i, sc, zona))
        else:
            inactivos.append(i)

    total = len(frames)
    n_act = len(activos)

    print(f"\n{'-'*60}")
    print(f"  Glosa : {nombre}")
    print(f"  Frames: {total}  |  Mano-plana activa: {n_act}  ({100*n_act/total:.1f}%)")
    print(f"  Inactivos: {total - n_act}")

    if not activos:
        print("  (sin frames activos)")
        return

    # Tabla resumen por factor
    print(f"\n  {'Frame':>5}  {'Score':>6}  {'Zona':<10}  ", end="")
    for f in FACTORES_TEST:
        print(f"f={f:.2f}:{'':<2}", end="")
    print()

    print(f"  {'-'*5}  {'-'*6}  {'-'*10}  ", end="")
    for _ in FACTORES_TEST:
        print(f"{'-'*8}", end="")
    print()

    pesos_por_factor = {f: [] for f in FACTORES_TEST}

    for (idx, sc, zona) in activos:
        row = f"  {idx:>5}  {sc:.4f}  {zona:<10}  "
        for fv in FACTORES_TEST:
            p = peso_final(sc, fv)
            pesos_por_factor[fv].append(p)
            row += f"  {p*100:>5.1f}%"
        print(row)

    # Estadísticos
    print(f"\n  {'Métrica':<18}", end="")
    for f in FACTORES_TEST:
        print(f"  {'f='+str(f):>8}", end="")
    print()
    print(f"  {'-'*18}", end="")
    for _ in FACTORES_TEST:
        print(f"  {'-'*8}", end="")
    print()

    metrics = {
        "máx peso":    [f"{max(pesos_por_factor[f])*100:.1f}%" for f in FACTORES_TEST],
        "p50 peso":    [f"{np.percentile(pesos_por_factor[f],50)*100:.1f}%" for f in FACTORES_TEST],
        "p25 peso":    [f"{np.percentile(pesos_por_factor[f],25)*100:.1f}%" for f in FACTORES_TEST],
        "% en 12-40%": [f"{100*sum(1 for p in pesos_por_factor[f] if 0.12<=p<=0.40)/n_act:.0f}%" for f in FACTORES_TEST],
        "% bajo 12%":  [f"{100*sum(1 for p in pesos_por_factor[f] if p < 0.12)/n_act:.0f}%" for f in FACTORES_TEST],
    }
    for label, vals in metrics.items():
        print(f"  {label:<18}", end="")
        for v in vals:
            print(f"  {v:>8}", end="")
        print()

    # Zona histéresis vs completa
    n_hist = sum(1 for _, _, z in activos if z == "HISTÉRESIS")
    n_comp = sum(1 for _, _, z in activos if z == "COMPLETA")
    print(f"\n  Zona COMPLETA: {n_comp} frames  |  HISTERESIS: {n_hist} frames")


# -- main
if __name__ == "__main__":
    print("=" * 60)
    print("  Simulación factor mano-plana — VITA v5.7.1")
    print(f"  umbral={UMBRAL}  umbralSalir={UMBRAL_SALIR}  pesoBase={PESO_BASE}")
    print(f"  Factores test: {FACTORES_TEST}")
    print("=" * 60)

    for g in GLOSAS:
        analizar_glosa(g)

    print(f"\n{'='*60}")
    print("  Conclusión matemática:")
    print(f"  - factor=0.35: peso neto = 0–14% (por debajo del rango 12-40%)")
    print(f"  - factor=0.70: peso neto = 0–28% (centro del rango 12-40%)")
    print(f"  - factor=1.00: peso neto = 0–40% (límite superior del rango)")
    print(f"\n  La zona de histéresis tiene su propio ×0.35 hardcodeado —")
    print(f"  factor=1.00 neutraliza el doble-conteo en esa zona,")
    print(f"  pero elimina toda reducción en la zona de señal completa.")
    print(f"  factor=0.70 es el punto de equilibrio: reducción 30% en zona")
    print(f"  completa, sin doble-penalización desproporcionada en histéresis.")
    print("=" * 60)
