#!/usr/bin/env python3
"""
generar_pausa_deletreo.py — V.I.T.A.

Genera la glosa PAUSA_DELETREO: la pausa que la app pone entre dos palabras
deletreadas. La app la trae como asset y la entrega a Unity con VITA_GLOSA_GZ;
al ser una glosa, Unity avisa VITA_GLOSA_START al empezarla y la app resalta el
chip de la palabra que sigue. No toca el motor ni Resources.

Cada frame es una copia de un frame de reposo de una grabación real (el pose
completo, para que el motor reciba los mismos campos que en una glosa normal)
con la mano vaciada: sin landmarks ni anclas de mano. Como ninguna mano aparece
en la glosa, el motor lleva los brazos hacia el reposo con un peso que sube 1/8
por frame (FidBrazoEnReposo): con 4 frames el brazo baja más o menos a la mitad.

Uso:
    python tools/generar_pausa_deletreo.py --fuente C.json --frame 0 --frames 4 --salida pausa_deletreo.json
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
from pathlib import Path

NOMBRE = "PAUSA_DELETREO"
CERO = {"x": 0.0, "y": 0.0, "z": 0.0, "v": 0.0}


def vaciar_manos(frame: dict) -> dict:
    """Copia del frame sin ningún dato de mano (landmarks, anclas, palma, contacto)."""
    f = copy.deepcopy(frame)
    for k, v in list(f.items()):
        es_mano = "mano_" in k or "_hand_" in k or "palma" in k or "palmas" in k
        if isinstance(v, list) and es_mano:
            f[k] = []
        elif isinstance(v, dict) and es_mano:
            f[k] = {c: (0.0 if isinstance(x, (int, float)) and not isinstance(x, bool) else x) for c, x in v.items()}
            if "v" in f[k]:
                f[k]["v"] = 0.0
        elif isinstance(v, bool) and ("contacto" in k or "interpolada" in k or "flip" in k or "estable" in k):
            f[k] = False
        elif isinstance(v, (int, float)) and not isinstance(v, bool) and (
                k.startswith(("confianza_", "confidence_", "peso_", "distancia_palmas", "divergencia_"))):
            f[k] = 0.0
    return f


def main() -> int:
    for flujo in (sys.stdout, sys.stderr):
        if hasattr(flujo, "reconfigure"):
            flujo.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="V.I.T.A.: genera la glosa PAUSA_DELETREO")
    ap.add_argument("--fuente", required=True, type=Path, help="JSON de una glosa o letra con un frame de reposo")
    ap.add_argument("--frame", type=int, default=0, help="índice del frame de reposo (manos abajo)")
    ap.add_argument("--frames", type=int, default=4, help="duración de la pausa en frames, a 15 fps")
    ap.add_argument("--salida", required=True, type=Path)
    a = ap.parse_args()
    if a.frames < 1:
        ap.error("--frames tiene que ser al menos 1")

    crudo = a.fuente.read_bytes()
    fuente = json.loads(crudo)
    base = vaciar_manos(fuente["frames"][a.frame])
    fps = float((fuente.get("metadata") or {}).get("fps") or 15.0)
    frames = []
    for i in range(a.frames):
        f = copy.deepcopy(base)
        f["frame"] = i
        f["tiempo_ms"] = round(i / fps * 1000, 2)
        frames.append(f)

    md = fuente.get("metadata") or {}
    metadata = {
        "glosa": NOMBRE,
        "video_id": NOMBRE,
        "origen": "VITA_SINTETICO",
        "calidad_unity": "ALTA",
        "unimanual": True,
        "fps": fps,
        "ancho": md.get("ancho", 0),
        "alto": md.get("alto", 0),
        "total_frames": a.frames,
        "descripcion": "Pausa entre palabras deletreadas: brazos hacia el reposo, sin datos de mano.",
        "pausa": {
            "frames": a.frames,
            "fuente": a.fuente.name,
            "fuente_glosa": md.get("glosa"),
            "fuente_sha256": hashlib.sha256(crudo).hexdigest(),
            "frame_reposo": a.frame,
        },
    }
    a.salida.write_text(json.dumps({"metadata": metadata, "frames": frames}, ensure_ascii=False,
                                   separators=(",", ":")), encoding="utf-8")
    print(f"{NOMBRE}: {a.frames} frames ({a.frames / fps:.2f} s a {fps:g} fps) desde {a.fuente.name}"
          f" frame {a.frame} → {a.salida} ({a.salida.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
