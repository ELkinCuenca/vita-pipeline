"""
Contexto: busca glosas en la zona de histéresis de mano-plana (0.55-0.68)
para probar sobre-corrección. Respaldó el fix del factor de mano-plana en
Unity, commit 38120fa (vitaanimacion, 2026-08-19; BUDISMO como borderline).

buscar_glosas_borderline.py
Encuentra glosas donde la mano-plana entra en zona de activación parcial
(histéresis: score 0.55-0.68) pero no alcanza señal completa (>0.68).
Estos son los mejores candidatos para testear sobre-corrección.
"""

from pathlib import Path
import json
import numpy as np

JSON_DIR    = Path(r"C:\Users\Elkin\vitaanimacion\Assets\Resources\JSON_VITA")
UMBRAL      = 0.68
UMBRAL_SAL  = 0.55
MIN_FRAMES  = 4      # mínimo de frames activos para reportar

def inv_lerp(a, b, t):
    return 0.0 if abs(b - a) < 1e-9 else (t - a) / (b - a)

def angulo_grados(v1, v2):
    n1, n2 = np.linalg.norm(v1), np.linalg.norm(v2)
    if n1 < 1e-9 or n2 < 1e-9:
        return 0.0
    cos = np.clip(np.dot(v1/n1, v2/n2), -1.0, 1.0)
    return float(np.degrees(np.arccos(cos)))

def score_mano_plana(pts):
    def valid(p): return p.get("v", 0) > 0.0
    def raw(p):   return np.array([p["x"], p["y"], p["z"]], dtype=float)
    if len(pts) < 21:
        return 0.0
    for idx in [0, 5, 9, 13, 17]:
        if not valid(pts[idx]):
            return 0.0
    mcps = [5,9,13,17]; pips = [6,10,14,18]; tips = [8,12,16,20]
    muneca = raw(pts[0])
    total = 0.0; n = 0
    for d in range(4):
        mi,pi,ti = mcps[d],pips[d],tips[d]
        if not valid(pts[mi]) or not valid(pts[pi]) or not valid(pts[ti]): continue
        mcp,pip,tip = raw(pts[mi]),raw(pts[pi]),raw(pts[ti])
        base_len = np.linalg.norm(mcp - muneca)
        if base_len < 1e-6: continue
        ratio_ext = np.linalg.norm(tip - muneca) / base_len
        sc_ext = np.clip(inv_lerp(1.35, 2.15, ratio_ext), 0.0, 1.0)
        ang_pip = angulo_grados(mcp - pip, tip - pip)
        sc_flex = np.clip(inv_lerp(135.0, 170.0, ang_pip), 0.0, 1.0)
        total += sc_ext * 0.45 + sc_flex * 0.55
        n += 1
    return float(np.clip(total/n, 0.0, 1.0)) if n > 0 else 0.0


def clasificar(scores_der, scores_izq):
    """
    Clasifica una glosa como BORDERLINE si la mano entra en la zona de
    histéresis frecuentemente pero NO llega a señal completa de manera estable.
    """
    todos = [s for s in scores_der + scores_izq if s > 0]
    if not todos:
        return None

    hist_der = [s for s in scores_der if UMBRAL_SAL <= s < UMBRAL]
    hist_izq = [s for s in scores_izq if UMBRAL_SAL <= s < UMBRAL]
    comp_der  = [s for s in scores_der if s >= UMBRAL]
    comp_izq  = [s for s in scores_izq if s >= UMBRAL]

    n_hist = len(hist_der) + len(hist_izq)
    n_comp = len(comp_der) + len(comp_izq)
    n_total = len(scores_der) + len(scores_izq)

    if n_hist < MIN_FRAMES:
        return None

    # Ratio histéresis vs total activo: queremos glosas donde la histéresis
    # sea relevante (>20% de frames activos) pero señal completa no domine
    n_activo = n_hist + n_comp
    if n_activo == 0:
        return None

    pct_hist = n_hist / n_activo
    pct_comp = n_comp / n_activo

    max_der = max(scores_der, default=0)
    max_izq = max(scores_izq, default=0)

    return {
        "n_hist": n_hist,
        "n_comp": n_comp,
        "n_activo": n_activo,
        "pct_hist": pct_hist,
        "pct_comp": pct_comp,
        "max_der": max_der,
        "max_izq": max_izq,
        "avg_activo": np.mean([s for s in todos if s >= UMBRAL_SAL]),
    }


results = []
files = sorted(JSON_DIR.glob("*.json"))
print(f"Escaneando {len(files)} archivos...", flush=True)

for i, fpath in enumerate(files):
    if fpath.suffix != ".json":
        continue
    try:
        with open(fpath, encoding="utf-8") as f:
            data = json.load(f)
        frames = data.get("frames", [])
        scores_der = [score_mano_plana(fr.get("mano_derecha_global_blended", []))
                      for fr in frames]
        scores_izq = [score_mano_plana(fr.get("mano_izquierda_global_blended", []))
                      for fr in frames]
        info = clasificar(scores_der, scores_izq)
        if info:
            info["archivo"] = fpath.stem
            info["total_frames"] = len(frames)
            results.append(info)
    except Exception:
        pass
    if (i+1) % 500 == 0:
        print(f"  {i+1}/{len(files)}...", flush=True)

# Ordenar por % histéresis descendente (más tiempo en zona borderline)
results.sort(key=lambda r: (r["pct_hist"], -r["pct_comp"]), reverse=True)

print(f"\nGlosas BORDERLINE encontradas: {len(results)}")
print(f"{'Glosa':<25}  {'Hist':<5}  {'Comp':<5}  {'%Hist':>6}  {'maxDER':>7}  {'maxIZQ':>7}  {'avgAct':>7}")
print("─" * 75)

borderline_puro   = []  # principalmente histéresis, poco señal completa
semi_completa     = []  # mezcla de histéresis y señal completa

for r in results[:40]:
    flag = ""
    if r["pct_hist"] > 0.5 and r["pct_comp"] < 0.3:
        flag = " ← PURO"
        borderline_puro.append(r["archivo"])
    elif r["pct_hist"] > 0.2 and r["pct_comp"] > 0.2:
        flag = " ← MIXTO"
        semi_completa.append(r["archivo"])

    print(f"{r['archivo']:<25}  {r['n_hist']:<5}  {r['n_comp']:<5}  {r['pct_hist']*100:>5.1f}%"
          f"  {r['max_der']:>7.3f}  {r['max_izq']:>7.3f}  {r['avg_activo']:>7.3f}{flag}")

print(f"\n── Mejores candidatos para test borderline ──")
if borderline_puro:
    print("PURO histéresis (semi-plana genuina):", borderline_puro[:5])
if semi_completa:
    print("MIXTO  (entra y sale de señal completa):", semi_completa[:5])
