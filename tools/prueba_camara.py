#!/usr/bin/env python3
"""
prueba_camara.py — V.I.T.A. (procesador de video)

Prueba de cámara de la app ANTES de que el worker procese los videos. Solo
lectura en Supabase: no cambia filas ni borra objetos.

Para cada fila pendiente cuyo nombre empieza por --prefijo (por defecto
PRUEBA_CAM_):
  1. Descarga el video original de usuarios/{uid}/videos/… a --salida.
  2. Mide lo que dice el contenedor (ffmpeg): ancho×alto almacenado,
     metadato de rotación, fps, duración, códec y tamaño.
  3. Mide lo que ve el wrapper (OpenCV, que aplica la rotación al leer):
     ancho×alto efectivo, fps y número de frames.
  4. Guarda el frame del medio tal como lo ve el wrapper, para revisar el
     espejo a ojo (texto legible = sin espejo).
Escribe prueba_camara.csv en --salida e imprime la tabla.

El worker tiene que estar apagado: al procesar borra el video del bucket.

Uso:
    python tools/prueba_camara.py
    python tools/prueba_camara.py --prefijo PRUEBA_CAM_ --salida C:/ruta/fuera/del/repo
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.parse
from pathlib import Path

import cv2

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
from worker_local import TABLA, Supabase, cargar_env  # noqa: E402

COLUMNAS = ["nombre", "estado", "archivo", "bytes", "codec", "ancho_x_alto_contenedor",
            "rotacion_meta", "fps_contenedor", "duracion_s", "ancho_x_alto_opencv",
            "orientacion_opencv", "fps_opencv", "frames_opencv", "frame_medio"]


def filas_pendientes(sb: Supabase, prefijo: str) -> list[dict]:
    q = urllib.parse.urlencode([
        ("select", "nombre,estado,storage_video_path,creado_en"),
        ("nombre", f"like.{prefijo}*"),
        ("eliminado_en", "is.null"),
        ("order", "nombre.asc"),
    ])
    return json.loads(sb._pedir("GET", f"/rest/v1/{TABLA}?{q}"))


def medir_contenedor(video: Path) -> dict:
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        return {}
    info = subprocess.run([ffmpeg, "-hide_banner", "-i", str(video)],
                          capture_output=True, text=True, errors="replace").stderr
    linea = next((l for l in info.splitlines() if "Video:" in l), "")
    dims = re.search(r"\b(\d{2,5})x(\d{2,5})\b", linea)
    fps = re.search(r"([\d.]+) fps", linea)
    rot = re.search(r"rotation of (-?[\d.]+)", info) or re.search(r"rotate\s*:\s*(-?\d+)", info)
    dur = re.search(r"Duration: (\d+):(\d+):([\d.]+)", info)
    codec = re.search(r"Video: (\w+)", linea)
    return {
        "codec": codec.group(1) if codec else "",
        "ancho_x_alto_contenedor": f"{dims.group(1)}x{dims.group(2)}" if dims else "",
        "rotacion_meta": rot.group(1) if rot else "0",
        "fps_contenedor": fps.group(1) if fps else "",
        "duracion_s": f"{int(dur.group(1)) * 3600 + int(dur.group(2)) * 60 + float(dur.group(3)):.2f}" if dur else "",
    }


def medir_opencv(video: Path, png: Path) -> dict:
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        return {}
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    fps = cap.get(cv2.CAP_PROP_FPS)
    cap.set(cv2.CAP_PROP_POS_FRAMES, max(n // 2, 0))
    ok, frame = cap.read()
    cap.release()
    if not ok:
        return {"fps_opencv": f"{fps:.2f}", "frames_opencv": n}
    alto, ancho = frame.shape[:2]
    cv2.imwrite(str(png), frame)
    return {
        "ancho_x_alto_opencv": f"{ancho}x{alto}",
        "orientacion_opencv": "horizontal" if ancho > alto else "vertical",
        "fps_opencv": f"{fps:.2f}",
        "frames_opencv": n,
        "frame_medio": png.name,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description="V.I.T.A.: prueba de cámara (solo lectura)")
    ap.add_argument("--prefijo", default="PRUEBA_CAM_", help="prefijo del nombre de las glosas de prueba")
    # Fuera del repo: son videos de una persona, no van a git.
    ap.add_argument("--salida", type=Path, default=Path.home() / "Downloads" / "prueba_camara")
    a = ap.parse_args()

    cargar_env(BASE / ".env")
    sb = Supabase(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SERVICE_KEY"])
    filas = filas_pendientes(sb, a.prefijo)
    if not filas:
        print(f"No hay filas que empiecen por {a.prefijo}.")
        return 1

    a.salida.mkdir(parents=True, exist_ok=True)
    resultados = []
    for f in filas:
        r = {"nombre": f["nombre"], "estado": f["estado"]}
        ruta = f.get("storage_video_path")
        if not ruta:
            print(f"  ✗ {f['nombre']}: sin video en el bucket (estado {f['estado']}; ¿ya lo procesó el worker?)")
            resultados.append(r)
            continue
        video = a.salida / f"{f['nombre']}{Path(ruta).suffix or '.mp4'}"
        if not video.exists():
            video.write_bytes(sb.descargar(ruta))
        r.update({"archivo": video.name, "bytes": video.stat().st_size})
        r.update(medir_contenedor(video))
        r.update(medir_opencv(video, a.salida / f"{f['nombre']}_medio.png"))
        resultados.append(r)
        print(f"  ✓ {f['nombre']}")

    with open(a.salida / "prueba_camara.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=COLUMNAS)
        w.writeheader()
        w.writerows(resultados)

    print()
    print("| " + " | ".join(COLUMNAS[:-1]) + " |")
    print("|" + "---|" * (len(COLUMNAS) - 1))
    for r in resultados:
        print("| " + " | ".join(str(r.get(c, "")) for c in COLUMNAS[:-1]) + " |")
    print(f"\nCSV y frames en {a.salida}. Revisa el espejo en los *_medio.png.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
