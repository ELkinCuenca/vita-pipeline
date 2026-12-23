#!/usr/bin/env python3
"""
tabla_alfabeto_vh.py — V.I.T.A. (procesador de video)

Compara el alfabeto grabado en vertical (LETRA_X, 13/14-oct-2026) con el
regrabado en horizontal con la app (LETRA_X_H). Solo lectura en Supabase.

Por letra y orientación: estado, calidad, unimanual, frames (15 fps), mano
dominante, % de frames con la mano libre observada y energía relativa de la
mano libre (energía de la mano que menos se mueve / la de la otra; 0 = quieta
o fuera de cuadro). Los valores salen de la fila y de la metadata del JSON
que subió el worker, verificado contra json_sha256.

La Ñ se busca como LETRA_ENIE / LETRA_ENIE_H (el nombre no admite Ñ).

Salida: alfabeto_vertical_vs_horizontal.csv y .md en --salida, con un
resumen de cuántas letras salen unimanuales en cada orientación.

Uso:
    python tools/tabla_alfabeto_vh.py
    python tools/tabla_alfabeto_vh.py --sufijo-h _H --salida analisis/alfabeto
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import sys
import urllib.parse
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
from worker_local import TABLA, Supabase, cargar_env  # noqa: E402

LETRAS = "A B C CH D E F G H I J K L LL M N Ñ O P Q R RR S T U V W X Y Z".split()
CAMPOS = ["estado", "calidad", "unimanual", "frames", "dominante", "libre_pct", "energia_rel"]


def nombre_glosa(letra: str) -> str:
    return "LETRA_" + ("ENIE" if letra == "Ñ" else letra)


def leer_filas(sb: Supabase) -> dict[str, dict]:
    q = urllib.parse.urlencode([
        ("select", "nombre,estado,calidad,unimanual,n_frames,storage_path,json_sha256"),
        ("nombre", "like.LETRA_*"),
        ("eliminado_en", "is.null"),
    ])
    return {f["nombre"]: f for f in json.loads(sb._pedir("GET", f"/rest/v1/{TABLA}?{q}"))}


def medir(sb: Supabase, fila: dict | None) -> dict:
    if not fila:
        return {}
    r = {"estado": fila["estado"], "calidad": fila["calidad"] or "",
         "unimanual": fila["unimanual"], "frames": fila["n_frames"]}
    if fila["estado"] != "listo" or not fila.get("storage_path"):
        return r
    crudo = sb.descargar(fila["storage_path"])
    if fila.get("json_sha256") and hashlib.sha256(crudo).hexdigest() != fila["json_sha256"]:
        r["estado"] = "sha_distinto"
        return r
    md = json.loads(crudo).get("metadata", {})
    ed = md.get("energia_mano_derecha_global") or 0.0
    ei = md.get("energia_mano_izquierda_global") or 0.0
    # La mano libre es la que menos se mueve.
    if ed >= ei:
        libre_pct, rel = md.get("pct_mano_izq_global_observada"), (ei / ed if ed else 0.0)
    else:
        libre_pct, rel = md.get("pct_mano_der_global_observada"), (ed / ei if ei else 0.0)
    r.update({"dominante": md.get("mano_dominante", ""),
              "libre_pct": libre_pct, "energia_rel": round(rel, 2)})
    return r


def main() -> int:
    ap = argparse.ArgumentParser(description="V.I.T.A.: alfabeto vertical vs horizontal (solo lectura)")
    ap.add_argument("--sufijo-h", default="_H", help="sufijo de las regrabadas en horizontal")
    ap.add_argument("--salida", type=Path, default=BASE / "analisis" / "alfabeto")
    a = ap.parse_args()

    cargar_env(BASE / ".env")
    sb = Supabase(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_KEY"])
    filas = leer_filas(sb)

    tabla = []
    for letra in LETRAS:
        v = medir(sb, filas.get(nombre_glosa(letra)))
        h = medir(sb, filas.get(nombre_glosa(letra) + a.sufijo_h))
        fila = {"letra": letra}
        fila.update({f"v_{c}": v.get(c, "") for c in CAMPOS})
        fila.update({f"h_{c}": h.get(c, "") for c in CAMPOS})
        tabla.append(fila)

    a.salida.mkdir(parents=True, exist_ok=True)
    columnas = ["letra"] + [f"v_{c}" for c in CAMPOS] + [f"h_{c}" for c in CAMPOS]
    with open(a.salida / "alfabeto_vertical_vs_horizontal.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=columnas)
        w.writeheader()
        w.writerows(tabla)

    def resumen(p: str) -> str:
        con = [t for t in tabla if t[f"{p}_estado"]]
        uni = sum(1 for t in con if t[f"{p}_unimanual"] is True)
        alta = sum(1 for t in con if t[f"{p}_calidad"] == "ALTA")
        return f"{len(con)} procesadas, {uni} unimanuales, {alta} ALTA"

    md = ["| Letra | V calidad | V unimanual | V frames | V mano libre % | V energía rel. "
          "| H calidad | H unimanual | H frames | H mano libre % | H energía rel. |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for t in tabla:
        md.append("| " + " | ".join(str(x) for x in [
            t["letra"], t["v_calidad"], t["v_unimanual"], t["v_frames"], t["v_libre_pct"], t["v_energia_rel"],
            t["h_calidad"], t["h_unimanual"], t["h_frames"], t["h_libre_pct"], t["h_energia_rel"]]) + " |")
    md += ["", f"Vertical: {resumen('v')}.", f"Horizontal: {resumen('h')}."]
    (a.salida / "alfabeto_vertical_vs_horizontal.md").write_text("\n".join(md) + "\n", encoding="utf-8")

    print("\n".join(md))
    print(f"\nCSV y Markdown en {a.salida}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
