#!/usr/bin/env python3
"""
encolar_video.py — V.I.T.A. (procesador de video)

Encola videos locales para worker_local.py sin pasar por la app: hace lo mismo
que hará la pantalla de Flutter, pero con la service role key.

  1. Sube el video a usuarios/{uid}/videos/{uuid}.{ext} (sin sobrescribir).
  2. Inserta la fila en glosas_usuario con storage_video_path y storage_path
     ({uid}/glosas/{NOMBRE}.json, la ruta de GlosaUsuario.rutaPara() en la app).
     El trigger glosas_usuario_antes_insertar la deja en 'pendiente'.
  3. Si la fila no entra, borra el video subido.

El nombre se normaliza igual que en el wrapper (MAYÚSCULAS, Ñ -> NY, A-Z, 0-9 y _).
Antes de subir comprueba que el usuario no tenga ya una glosa con ese nombre,
incluidas las borradas (la restricción nombre_usuario_unique también las cuenta).

Uso:
    python encolar_video.py --uid UID --glosa LETRA_A video.mp4
    python encolar_video.py --uid UID LETRA_A.mp4 LETRA_CH.mp4 ...   (nombre = archivo)
    python encolar_video.py --uid UID --dry-run *.mp4
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.parse
import uuid
from pathlib import Path

from procesar_video_usuario import normalizar_glosa
from worker_local import BUCKET, TABLA, Supabase, cargar_env

BASE = Path(__file__).resolve().parent
TIPOS = {".mp4": "video/mp4", ".mov": "video/quicktime", ".webm": "video/webm"}
MAX_BYTES = 50 * 1024 * 1024   # tope por archivo del plan gratuito de Supabase


def nombre_ocupado(sb: Supabase, uid: str, nombre: str) -> dict | None:
    q = urllib.parse.urlencode([("select", "id,nombre,estado,eliminado_en"),
                                ("usuario_id", f"eq.{uid}"),
                                ("nombre_normalizado", f"eq.{nombre}")])
    filas = json.loads(sb._pedir("GET", f"/rest/v1/{TABLA}?{q}"))
    return filas[0] if filas else None


def encolar(sb: Supabase, uid: str, nombre: str, video: Path, dry_run: bool) -> str:
    tipo = TIPOS.get(video.suffix.lower())
    if not tipo:
        raise ValueError(f"extensión {video.suffix} no admitida ({', '.join(TIPOS)})")
    tamanio = video.stat().st_size
    if tamanio > MAX_BYTES:
        raise ValueError(f"pesa {tamanio / 1024**2:.1f} MB; el máximo es 50 MB")
    previa = nombre_ocupado(sb, uid, nombre)
    if previa:
        borrada = " (borrada)" if previa.get("eliminado_en") else ""
        raise ValueError(f"ya existe una glosa {previa['nombre']}{borrada} en estado "
                         f"{previa['estado']}; usa otro --glosa")
    ruta_video = f"{uid}/videos/{uuid.uuid4()}{video.suffix.lower()}"
    if dry_run:
        return f"subiría {tamanio / 1024**2:.1f} MB a {ruta_video}"

    sb.subir(ruta_video, video.read_bytes(), tipo)
    try:
        cuerpo = json.dumps({"usuario_id": uid, "nombre": nombre,
                             "storage_video_path": ruta_video,
                             "storage_path": f"{uid}/glosas/{nombre}.json"}).encode("utf-8")
        fila = json.loads(sb._pedir("POST", f"/rest/v1/{TABLA}", cuerpo,
                                    {"Content-Type": "application/json",
                                     "Prefer": "return=representation"}))[0]
    except Exception:
        try:
            sb.borrar(ruta_video)
        except Exception as e:
            print(f"    (no se pudo borrar el video subido {ruta_video}: {e})")
        raise
    return f"fila {fila['id']} en estado {fila['estado']} ({tamanio / 1024**2:.1f} MB)"


def main() -> int:
    for flujo in (sys.stdout, sys.stderr):  # la consola de Windows usa cp1252
        if hasattr(flujo, "reconfigure"):
            flujo.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="V.I.T.A.: encola videos locales para worker_local.py")
    ap.add_argument("videos", nargs="+", type=Path, help=".mp4, .mov o .webm")
    ap.add_argument("--uid", required=True, help="usuario dueño de las glosas")
    ap.add_argument("--glosa", help="nombre de la glosa (solo con un video; si no, el nombre del archivo)")
    ap.add_argument("--dry-run", action="store_true", help="comprueba sin subir ni insertar nada")
    a = ap.parse_args()

    try:
        uid = str(uuid.UUID(a.uid))
    except ValueError:
        ap.error(f"--uid no es un UUID: {a.uid}")
    if a.glosa and len(a.videos) > 1:
        ap.error("--glosa solo se usa con un video; en lote el nombre sale de cada archivo")
    faltan = [str(v) for v in a.videos if not v.is_file()]
    if faltan:
        ap.error(f"no existe: {', '.join(faltan)}")

    cargar_env(BASE / ".env")
    url = os.getenv("SUPABASE_URL", "").strip()
    clave = os.getenv("SUPABASE_SERVICE_KEY", "").strip()
    if not url or not clave:
        print("Faltan SUPABASE_URL o SUPABASE_SERVICE_KEY en .env")
        return 1
    sb = Supabase(url, clave)

    print(f"{'DRY-RUN — ' if a.dry_run else ''}bucket {BUCKET}, usuario {uid}\n")
    errores = 0
    for video in a.videos:
        nombre = normalizar_glosa(a.glosa or video.stem)
        try:
            print(f"  ✓ {video.name} → {nombre}: {encolar(sb, uid, nombre, video, a.dry_run)}")
        except Exception as e:
            errores += 1
            print(f"  ✗ {video.name} → {nombre}: {e}")

    if not a.dry_run and errores < len(a.videos):
        print("\nSiguiente: python worker_local.py --una-vez")
    return 0 if errores == 0 else 2


if __name__ == "__main__":
    sys.exit(main())
