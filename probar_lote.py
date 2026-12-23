#!/usr/bin/env python3
"""
probar_lote.py — corre procesar_video_usuario sobre una o varias listas de videos
y deja una tabla para revisar veredictos y calibrar umbrales.

Acepta CSV con columna 'url' (o 'URL') y, opcionalmente, 'id', 'glosa' y 'angulo'.
Sirven tal cual videos.csv, videos_angulo.csv, videos_prueba_oculta.csv y top40.csv.

Los videos se descargan una sola vez a --cache, así puedes repetir con otros
umbrales sin volver a bajar nada.

Uso:
  python probar_lote.py videos.csv videos_angulo.csv --solo-prechequeo      (rápido: calibrar ángulo)
  python probar_lote.py videos.csv videos_prueba_oculta.csv                 (completo, con generador)
  python probar_lote.py top40.csv --solo-prechequeo --salida calib_angulo.csv
"""

import argparse
import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path

import procesar_video_usuario as pvu


def leer_listas(rutas):
    filas = []
    for ruta in rutas:
        with open(ruta, encoding="utf-8-sig", newline="") as f:
            muestra = f.read(2048)
            f.seek(0)
            delim = ";" if muestra.count(";") > muestra.count(",") else ","
            for r in csv.DictReader(f, delimiter=delim):
                url = r.get("url") or r.get("URL")
                if not url:
                    continue
                vid = r.get("id") or (r.get("archivo") or "").replace(".json", "") or r.get("video_id") or r.get("VideoID")
                filas.append({
                    "lista": Path(ruta).name,
                    "id": vid or url.rsplit("=", 1)[-1],
                    "glosa": r.get("glosa") or r.get("Glosa") or vid or "GLOSA",
                    "grupo": r.get("angulo") or r.get("grupo") or "frontal",
                    "url": url,
                    "yaw_referencia": r.get("abs_yaw_cara") or r.get("yaw_cara_mediana") or "",
                })
    return filas


def asegurar_video(fila, cache):
    destino = cache / f"{pvu.normalizar_glosa(fila['id'])}.mp4"
    if not destino.exists():
        pvu.descargar_url(fila["url"], destino)
    return destino


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("listas", nargs="+")
    ap.add_argument("--cache", default="videos_cache")
    ap.add_argument("--salida", default="resultados_lote.csv")
    ap.add_argument("--json-dir", help="si se indica, guarda ahí los JSON aceptados")
    ap.add_argument("--solo-prechequeo", action="store_true")
    ap.add_argument("--generador")
    a = ap.parse_args()

    cache = Path(a.cache)
    cache.mkdir(parents=True, exist_ok=True)
    filas = leer_listas(a.listas)
    print(f"{len(filas)} videos en {len(a.listas)} lista(s)\n")

    resultados = []
    for i, fila in enumerate(filas, 1):
        print(f"[{i}/{len(filas)}] {fila['id']} ({fila['grupo']})... ", end="", flush=True)
        try:
            video = asegurar_video(fila, cache)
        except Exception as e:
            print(f"no se pudo descargar: {e}")
            resultados.append({**fila, "veredicto": "SIN_VIDEO", "error": str(e)})
            continue
        salida = str(Path(a.json_dir) / f"{pvu.normalizar_glosa(fila['id'])}.json") if a.json_dir else None
        r = pvu.procesar(video, fila["glosa"], salida=salida, solo_prechequeo=a.solo_prechequeo,
                         generador=a.generador)
        p, g = r.get("prechequeo") or {}, r.get("generador") or {}
        fila_out = {
            **fila,
            "veredicto": r["veredicto"],
            "aceptada": r["aceptada"],
            "codigos": "|".join(m["codigo"] for m in r["mensajes"]),
            "duracion_seg": p.get("duracion_seg"),
            "fps": p.get("fps"),
            "resolucion": f"{p.get('ancho')}x{p.get('alto')}" if p else "",
            "brillo": p.get("brillo_mediana"),
            "pct_persona": p.get("pct_persona"),
            "pct_varios_rostros": p.get("pct_varios_rostros"),
            "yaw_cara": p.get("yaw_cara_mediana"),
            "yaw_hombros": p.get("yaw_hombros_mediana"),
            "yaw_usado": p.get("yaw_usado"),
            "calidad_unity": g.get("calidad_unity"),
            "motivo_calidad": g.get("motivo_calidad"),
            "pct_cualquier_mano": g.get("pct_cualquier_mano"),
            "max_gap": g.get("max_gap_sin_mano"),
            "segundos": r.get("segundos"),
            "error": r.get("error_tecnico", ""),
        }
        resultados.append(fila_out)
        print(f"{r['veredicto']}  yaw={p.get('yaw_usado')}  {fila_out['codigos']}")

    columnas = list(dict.fromkeys(k for r in resultados for k in r.keys()))
    with open(a.salida, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=columnas, delimiter=";")
        w.writeheader()
        w.writerows(resultados)

    print(f"\nResultados en {a.salida}\n")
    por_grupo = defaultdict(Counter)
    for r in resultados:
        por_grupo[r["grupo"]][r["veredicto"]] += 1
    print(f"{'grupo':<18}" + "".join(f"{v:>10}" for v in ("ALTA", "MEDIA", "BAJA", "RECHAZAR", "ERROR", "SIN_VIDEO")))
    for grupo, c in sorted(por_grupo.items()):
        print(f"{grupo:<18}" + "".join(f"{c.get(v, 0):>10}" for v in ("ALTA", "MEDIA", "BAJA", "RECHAZAR", "ERROR", "SIN_VIDEO")))

    codigos = Counter(c for r in resultados for c in str(r.get("codigos", "")).split("|") if c)
    if codigos:
        print("\nMotivos más frecuentes:")
        for c, n in codigos.most_common(10):
            print(f"  {n:>3}  {c}")


if __name__ == "__main__":
    sys.exit(main())
