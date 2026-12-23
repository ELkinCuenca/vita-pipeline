"""
Comparación V5.7.1 vs V5.7.2 para glosas de prueba.

Uso:
    cd vita_pipeline
    python comparar_v571_vs_v572.py

Requiere que los JSON V5.7.1 estén en:
    Dataset_VITA_JSON_V5_7_1_GLOBAL_CONTACT_PAIR_PRESERVING_MUESTRA300/

Y los JSON V5.7.2 (test) en:
    Dataset_VITA_JSON_V5_7_2_TEST_3GLOSAS/
"""

import json
import os

DIR_V571 = "Dataset_VITA_JSON_V5_7_1_GLOBAL_CONTACT_PAIR_PRESERVING_MUESTRA300"
DIR_V572 = "Dataset_VITA_JSON_V5_7_2_TEST_3GLOSAS"
GLOSAS = ["CORTADO_EL_SERVICIO", "BUENOS_DIAS", "TIEMPO_DE_SERVICIO"]


def cargar_json(directorio, glosa):
    ruta = os.path.join(directorio, f"{glosa}.json")
    if not os.path.exists(ruta):
        return None
    with open(ruta, encoding="utf-8") as f:
        return json.load(f)


def analizar_frames(frames, glosa, version):
    if not frames:
        return

    n = len(frames)
    pesos_izq = [f.get("peso_anchoring_izquierda", -1) for f in frames]
    pesos_der = [f.get("peso_anchoring_derecha", -1) for f in frames]
    pesos_pair_activo = [f.get("peso_pair_activo", 0.0) for f in frames]

    # Saltos bruscos en peso_anchoring (delta > 0.18 = superaría el tope)
    saltos_izq = [
        abs(pesos_izq[i] - pesos_izq[i-1])
        for i in range(1, n)
        if pesos_izq[i] >= 0 and pesos_izq[i-1] >= 0
    ]
    saltos_der = [
        abs(pesos_der[i] - pesos_der[i-1])
        for i in range(1, n)
        if pesos_der[i] >= 0 and pesos_der[i-1] >= 0
    ]

    # Frames con peso_anchoring exactamente 0.0 (señal del override binario en v5.7.1)
    ceros_exactos_izq = sum(1 for p in pesos_izq if p == 0.0)
    ceros_exactos_der = sum(1 for p in pesos_der if p == 0.0)

    # Frames con pair_activo > 0 (solo existe en v5.7.2)
    frames_pair = sum(1 for p in pesos_pair_activo if p > 0.001)
    max_pair = max(pesos_pair_activo) if pesos_pair_activo else 0.0

    # Pesos extremos (<=0.10 o >=0.90, métrica de la auditoría)
    extremos_izq = sum(1 for p in pesos_izq if p >= 0 and (p <= 0.10 or p >= 0.90))
    extremos_der = sum(1 for p in pesos_der if p >= 0 and (p <= 0.10 or p >= 0.90))

    # Nuevos flags V5.7.2
    flags_nuevos = {}
    if "confidence_izquierda" in frames[0]:
        conf_izq = [f.get("confidence_izquierda", 0) for f in frames]
        conf_der = [f.get("confidence_derecha", 0) for f in frames]
        holds_izq = sum(1 for f in frames if f.get("render_mano_izquierda") == "hold")
        holds_der = sum(1 for f in frames if f.get("render_mano_derecha") == "hold")
        contact_forced = sum(1 for f in frames if f.get("is_contact_forced", False))
        flags_nuevos = {
            "conf_izq_prom": round(sum(conf_izq)/len(conf_izq), 4),
            "conf_der_prom": round(sum(conf_der)/len(conf_der), 4),
            "hold_izq_frames": holds_izq,
            "hold_der_frames": holds_der,
            "is_contact_forced_frames": contact_forced,
        }

    print(f"\n  [{version}] {glosa} — {n} frames")
    print(f"    peso_anchoring 0.0 exacto: izq={ceros_exactos_izq}  der={ceros_exactos_der}")
    print(f"    peso_anchoring extremos (≤0.10 o ≥0.90): izq={extremos_izq}  der={extremos_der}")
    if saltos_izq:
        print(f"    mayor salto peso_anchoring izq: {max(saltos_izq):.4f}  (>0.18 = rebasa tope)")
    if saltos_der:
        print(f"    mayor salto peso_anchoring der: {max(saltos_der):.4f}")
    print(f"    frames pair_activo>0: {frames_pair}  max_pair_activo={max_pair:.4f}")
    if flags_nuevos:
        for k, v in flags_nuevos.items():
            print(f"    {k}: {v}")

    return {
        "ceros_izq": ceros_exactos_izq, "ceros_der": ceros_exactos_der,
        "extremos_izq": extremos_izq, "extremos_der": extremos_der,
        "max_salto_izq": max(saltos_izq) if saltos_izq else 0,
        "max_salto_der": max(saltos_der) if saltos_der else 0,
        "frames_pair": frames_pair, "max_pair": max_pair,
    }


def main():
    print("=" * 60)
    print("COMPARACIÓN V5.7.1 vs V5.7.2")
    print("=" * 60)

    for glosa in GLOSAS:
        print(f"\n{'─'*60}")
        print(f"  GLOSA: {glosa}")

        d571 = cargar_json(DIR_V571, glosa)
        d572 = cargar_json(DIR_V572, glosa)

        if d571 is None:
            print(f"  ⚠ No encontrado en {DIR_V571}")
        if d572 is None:
            print(f"  ⚠ No encontrado en {DIR_V572} — ¿ejecutaste el generador v5.7.2?")

        r571 = analizar_frames(d571.get("frames") if d571 else None, glosa, "V5.7.1") if d571 else None
        r572 = analizar_frames(d572.get("frames") if d572 else None, glosa, "V5.7.2") if d572 else None

        if r571 and r572:
            print(f"\n  DELTA (V5.7.2 - V5.7.1):")
            print(f"    ceros_exactos_izq:  {r571['ceros_izq']} → {r572['ceros_izq']}  (Δ={r572['ceros_izq']-r571['ceros_izq']:+d})")
            print(f"    ceros_exactos_der:  {r571['ceros_der']} → {r572['ceros_der']}  (Δ={r572['ceros_der']-r571['ceros_der']:+d})")
            print(f"    extremos_izq:       {r571['extremos_izq']} → {r572['extremos_izq']}  (Δ={r572['extremos_izq']-r571['extremos_izq']:+d})")
            print(f"    extremos_der:       {r571['extremos_der']} → {r572['extremos_der']}  (Δ={r572['extremos_der']-r571['extremos_der']:+d})")
            print(f"    max_salto_izq:      {r571['max_salto_izq']:.4f} → {r572['max_salto_izq']:.4f}")
            print(f"    max_salto_der:      {r571['max_salto_der']:.4f} → {r572['max_salto_der']:.4f}")

    print(f"\n{'='*60}")
    print("Fin de comparación.")


if __name__ == "__main__":
    main()
