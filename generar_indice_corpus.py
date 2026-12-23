"""
Genera el índice del corpus y lo sube al bucket SUPABASE_BUCKET_CORPUS (.env).

La app no puede descargar solo `{glosa}.json.gz`: el 7 % de las glosas tiene
variantes `_VARnn` que Unity compara para quedarse con la mejor, y 9 existen
únicamente como variante (APODO_VAR02, sin APODO). El índice le dice a la app
qué archivos tiene cada glosa base, para bajar exactamente esos.

    {
      "formato": 1,
      "generado": "2026-09-23T18:00:00+00:00",
      "archivos": 4997,
      "glosas": {
        "MAS": [{"f": "MAS.json.gz", "h": "3f2a…", "b": 81234}, …],
        …
      }
    }

  f  nombre del objeto en el bucket
  h  sha256 del .json.gz tal como está en el bucket (16 hex); la app lo usa
     como clave de caché, así que una glosa re-puntuada se vuelve a descargar
  b  tamaño comprimido en bytes
  q  metadata.calidad_unity del JSON (ALTA, MEDIA, BAJA, RECHAZAR): la misma
     calidad con la que Unity elige variante. La usa generar_vocabulario_pln.py
     para excluir RECHAZAR. Campo añadido sin cambiar "formato": los lectores
     del formato 1 ignoran claves desconocidas.

El hash tiene que ser el del objeto subido, no el de una compresión nueva.
Como la compresión es determinista (gzip nivel 9, mtime=0), se regenera en
local y antes de hashear se comprueba contra el eTag de cada objeto, que en
Supabase Storage es el MD5 del contenido. Si un solo archivo no coincide, el
índice no se sube: significaría que el corpus local y el bucket divergen.

Se sube con Cache-Control de 60 s: la app lo revalida al abrirse y el CDN no
debe servir una copia vieja más de un minuto.

Uso:
    python generar_indice_corpus.py --dry-run   # verifica y describe, no sube
    python generar_indice_corpus.py             # verifica y sube
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from subir_corpus_supabase import (
    BUCKET,
    DIR_JSON_DEFECTO,
    NIVEL_GZIP,
    PAGINA_LISTADO,
    TIPO_MIME,
    cargar_credenciales,
    comprimir,
    nombre_destino,
)
from supabase import create_client

# El guion bajo inicial no puede colisionar con ninguna glosa: la
# normalización de Unity elimina los "_" del principio.
NOMBRE_INDICE = "_indice.json.gz"
FORMATO = 1
LARGO_HASH = 16
CACHE_INDICE_S = "60"

_RE_VARIANTE = re.compile(r"_VAR\d+$")
_RE_CALIDAD = re.compile(rb'"calidad_unity"\s*:\s*"([^"]*)"')


def leer_calidad(ruta: Path) -> str | None:
    """metadata.calidad_unity del JSON, o None si no la tiene.

    Se busca con regex en los bytes en vez de parsear el JSON entero: son
    3,6 GB y solo hace falta un campo. "calidad_unity" solo aparece en el
    bloque metadata, nunca en los frames.
    """
    m = _RE_CALIDAD.search(ruta.read_bytes())
    return m.group(1).decode("utf-8") if m else None


def clave_base(nombre: str) -> str:
    """Réplica de NormalizarClaveGlosa + ObtenerGlosaBase de LectorMediaPipe.

    Tiene que dar exactamente la misma clave que Unity, porque la app
    resuelve con ella los tokens que devuelve el PLN.
    """
    norm = nombre.strip().upper().replace("-", "_").replace(" ", "_")
    while "__" in norm:
        norm = norm.replace("__", "_")
    norm = norm.strip("_")
    return _RE_VARIANTE.sub("", norm)


def listar_etags(storage) -> dict[str, str]:
    """nombre del objeto -> MD5 (eTag sin comillas)."""
    etags: dict[str, str] = {}
    offset = 0
    while True:
        lote = storage.list(
            path="", options={"limit": PAGINA_LISTADO, "offset": offset})
        if not lote:
            break
        for obj in lote:
            if obj.get("id") is None:
                continue
            meta = obj.get("metadata") or {}
            etags[obj["name"]] = str(meta.get("eTag", "")).strip('"')
        if len(lote) < PAGINA_LISTADO:
            break
        offset += PAGINA_LISTADO
    return etags


def construir_indice(archivos: list[Path], etags: dict[str, str]) -> dict:
    """Regenera cada .gz, lo verifica contra el eTag y devuelve el índice.

    Aborta si falta algún objeto en el bucket o si su contenido difiere.
    """
    glosas: dict[str, list[dict]] = defaultdict(list)
    faltan: list[str] = []
    distintos: list[str] = []
    sin_calidad: list[str] = []

    for i, ruta in enumerate(archivos, 1):
        destino = nombre_destino(ruta)
        contenido = comprimir(ruta)
        calidad = leer_calidad(ruta)

        etag = etags.get(destino)
        if etag is None:
            faltan.append(destino)
        elif hashlib.md5(contenido).hexdigest() != etag:
            distintos.append(destino)
        elif not calidad:
            sin_calidad.append(ruta.name)
        else:
            glosas[clave_base(ruta.stem)].append({
                "f": destino,
                "h": hashlib.sha256(contenido).hexdigest()[:LARGO_HASH],
                "b": len(contenido),
                "q": calidad,
            })

        if i % 500 == 0 or i == len(archivos):
            print(f"  verificados {i}/{len(archivos)}", flush=True)

    if faltan or distintos or sin_calidad:
        print()
        print("No se genera índice:")
        for titulo, lista in (("Faltan en el bucket", faltan),
                              ("Contenido distinto", distintos),
                              ("Sin metadata.calidad_unity", sin_calidad)):
            if lista:
                print(f"  {titulo}: {len(lista)}")
                for n in lista[:10]:
                    print(f"    {n}")
        if faltan or distintos:
            print("Relanza subir_corpus_supabase.py y vuelve a intentarlo.")
        if sin_calidad:
            print("Esos JSON no tienen metadata.calidad_unity: re-puntúalos.")
        sys.exit(1)

    # Orden estable: base alfabética, y dentro de cada base el archivo base
    # antes que sus _VARnn. Así dos generaciones del mismo corpus producen
    # exactamente el mismo JSON salvo por la fecha.
    return {
        "formato": FORMATO,
        "generado": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "archivos": sum(len(v) for v in glosas.values()),
        "glosas": {
            base: sorted(glosas[base], key=lambda e: (len(e["f"]), e["f"]))
            for base in sorted(glosas)
        },
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--dir", type=Path, default=DIR_JSON_DEFECTO)
    ap.add_argument("--bucket", default=BUCKET)
    ap.add_argument("--dry-run", action="store_true",
                    help="verifica y describe el índice, sin subirlo")
    ap.add_argument("--solo-local", type=Path, metavar="RUTA",
                    help="escribe el índice en RUTA y NO lo publica. Para "
                         "preparar un corpus nuevo (p. ej. la migración Ñ -> NY) "
                         "sin cambiar lo que ven las apps: se publica después, "
                         "el día del lanzamiento")
    args = ap.parse_args()
    if not args.bucket:
        sys.exit("Falta SUPABASE_BUCKET_CORPUS en .env (o usa --bucket).")
    if args.dry_run and args.solo_local:
        sys.exit("--dry-run y --solo-local son excluyentes.")

    archivos = sorted(args.dir.glob("*.json"))
    if not archivos:
        sys.exit(f"No hay .json en {args.dir}")

    url, key = cargar_credenciales()
    storage = create_client(url, key).storage.from_(args.bucket)

    print(f"Carpeta : {args.dir}  ({len(archivos)} archivos)")
    print(f"Bucket  : {args.bucket}")
    print("Leyendo eTags del bucket…", flush=True)
    etags = listar_etags(storage)
    etags.pop(NOMBRE_INDICE, None)
    print(f"  objetos: {len(etags)}")
    print("Regenerando .gz y comparando con el bucket…", flush=True)
    indice = construir_indice(archivos, etags)

    cuerpo = json.dumps(indice, ensure_ascii=False,
                        separators=(",", ":")).encode("utf-8")
    comprimido = gzip.compress(cuerpo, compresslevel=NIVEL_GZIP, mtime=0)

    bases = indice["glosas"]
    con_var = sum(1 for v in bases.values() if len(v) > 1)
    solo_var = [b for b, v in bases.items()
                if not any(e["f"] == f"{b}.json.gz" for e in v)]

    print()
    print("=" * 62)
    print("ÍNDICE")
    print("=" * 62)
    print(f"  archivos verificados : {indice['archivos']}  (todos = eTag)")
    print(f"  glosas base          : {len(bases)}")
    print(f"  bases con variantes  : {con_var}")
    print(f"  bases solo _VARnn    : {len(solo_var)}  {solo_var[:5]}")
    calidades = Counter(e["q"] for v in bases.values() for e in v)
    print(f"  calidad (archivos)   : {dict(sorted(calidades.items()))}")
    print(f"  tamaño               : {len(cuerpo) / 1024:.0f} KB  →  "
          f"{len(comprimido) / 1024:.0f} KB gzip")

    if args.dry_run:
        print("\nDRY-RUN: no se ha subido nada.")
        return 0

    if args.solo_local:
        args.solo_local.parent.mkdir(parents=True, exist_ok=True)
        args.solo_local.write_bytes(comprimido)
        print(f"\nSOLO LOCAL: índice escrito en {args.solo_local}. "
              f"NO se ha publicado; el bucket sigue sirviendo el anterior.")
        return 0

    storage.upload(
        path=NOMBRE_INDICE,
        file=comprimido,
        file_options={
            "content-type": TIPO_MIME,
            "cache-control": CACHE_INDICE_S,
            "upsert": "true",
        },
    )
    print(f"\nSubido: {args.bucket}/{NOMBRE_INDICE}  "
          f"(Cache-Control max-age={CACHE_INDICE_S})")
    print(f"{url}/storage/v1/object/public/{args.bucket}/{NOMBRE_INDICE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
