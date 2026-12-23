"""
Genera vocabulario.json para vita-pln-api a partir de _indice.json.gz.

El PLN solo debe devolver glosas que Unity puede animar. Antes lo decidía un
manifiesto local de V5.7.1 que no existe en Render: en producción el filtro
quedaba vacío, se devolvían glosas sin animación y la regla R4 (marcador
temporal) nunca se aplicaba. Este archivo se versiona en el repo del PLN, así
que producción y local usan exactamente la misma lista.

Una glosa base entra si tiene al menos un archivo cuya calidad (campo "q" del
índice, que es metadata.calidad_unity) no sea RECHAZAR. Se trabaja por base y
no por archivo porque 214 glosas existen solo como variante (ABOGADO_VAR02 sin
ABOGADO): Unity resuelve las variantes por su cuenta.

    {
      "formato": 1,
      "generado": "…",
      "indice_generado": "…",       # fecha del índice del que sale
      "total": 4633,
      "excluidas": {"NO_SABER": "RECHAZAR"},
      "glosas": ["ABANICO", …]
    }

Uso:
    python generar_vocabulario_pln.py                      # índice publicado
    python generar_vocabulario_pln.py --indice ruta.gz     # índice local
    python generar_vocabulario_pln.py --salida otra/ruta/vocabulario.json
"""
from __future__ import annotations

import argparse
import gzip
import json
import os
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv

from generar_indice_corpus import NOMBRE_INDICE
from subir_corpus_supabase import BUCKET

BASE = Path(__file__).resolve().parent
SALIDA_DEFECTO = BASE.parent / "PLN" / "vocabulario.json"
FORMATO = 1
EXCLUIR = {"RECHAZAR"}


def leer_indice(ruta: Path | None) -> dict:
    if ruta is not None:
        crudo = ruta.read_bytes()
    else:
        load_dotenv(BASE / ".env")
        url_base = os.getenv("SUPABASE_URL", "").strip()
        if not url_base:
            sys.exit("Falta SUPABASE_URL en .env (o usa --indice).")
        if not BUCKET:
            sys.exit("Falta SUPABASE_BUCKET_CORPUS en .env (o usa --indice).")
        url = f"{url_base}/storage/v1/object/public/{BUCKET}/{NOMBRE_INDICE}"
        with urllib.request.urlopen(url, timeout=60) as r:
            crudo = r.read()
    return json.loads(gzip.decompress(crudo))


def construir_vocabulario(indice: dict) -> dict:
    sin_calidad = [e["f"] for v in indice["glosas"].values() for e in v if not e.get("q")]
    if sin_calidad:
        sys.exit(f"El índice no trae calidad (campo q) en {len(sin_calidad)} archivos, "
                 f"p. ej. {sin_calidad[:3]}. Regenera el índice con "
                 "generar_indice_corpus.py.")

    glosas, excluidas = [], {}
    for base, archivos in sorted(indice["glosas"].items()):
        if any(e["q"] not in EXCLUIR for e in archivos):
            glosas.append(base)
        else:
            excluidas[base] = "/".join(sorted({e["q"] for e in archivos}))

    return {
        "formato": FORMATO,
        "generado": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "indice_generado": indice.get("generado"),
        "total": len(glosas),
        "excluidas": excluidas,
        "glosas": glosas,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--indice", type=Path, help="_indice.json.gz local")
    ap.add_argument("--salida", type=Path, default=SALIDA_DEFECTO)
    args = ap.parse_args()

    indice = leer_indice(args.indice)
    vocab = construir_vocabulario(indice)

    # Una glosa por línea: los cambios de corpus se leen bien en git diff.
    texto = json.dumps(vocab, ensure_ascii=False, indent=1) + "\n"
    args.salida.parent.mkdir(parents=True, exist_ok=True)
    args.salida.write_text(texto, encoding="utf-8", newline="\n")

    print(f"Índice    : generado {indice.get('generado')} · "
          f"{len(indice['glosas'])} bases")
    print(f"Glosas    : {vocab['total']}")
    print(f"Excluidas : {vocab['excluidas'] or 'ninguna'}")
    print(f"Escrito   : {args.salida}  ({len(texto.encode()) / 1024:.0f} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
