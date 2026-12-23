"""
Sube el corpus de glosas al bucket de Supabase Storage que indica
SUPABASE_BUCKET_CORPUS en .env,
comprimido con gzip al vuelo.

Los JSON de keypoints comprimen ~86%, así que los 3,6 GB del corpus quedan
en torno a 0,5 GB y caben en el plan gratuito. La compresión se hace en
memoria: no se escriben .gz en disco.

Cada objeto se guarda como NOMBRE.json.gz con content-type application/gzip.
El sufijo es deliberado: si se guardara como NOMBRE.json, cualquier cliente
que confiara en la extensión recibiría bytes gzip creyendo que son JSON.

Reanudable: antes de subir nada lista el bucket entero una vez y salta los
archivos que ya están arriba. Si se interrumpe, relanzarlo continúa donde
se quedó sin volver a subir lo hecho.

Credenciales en .env (ver .env.example). Usa la service_role key, que salta
RLS: este script corre en tu equipo, nunca en el cliente.

Uso:
    python subir_corpus_supabase.py --dry-run     # solo informa, no sube
    python subir_corpus_supabase.py               # sube lo que falte
    python subir_corpus_supabase.py --limite 5    # sube solo 5 (prueba)
"""
from __future__ import annotations

import argparse
import gzip
import os
import random
import sys
import time
from pathlib import Path

try:
    from dotenv import load_dotenv
    from supabase import create_client
    from storage3.exceptions import StorageApiError
except ImportError as e:
    sys.exit(f"Falta una dependencia: {e}\n"
             "Instala con:  pip install supabase python-dotenv")

BASE = Path(__file__).resolve().parent
load_dotenv(BASE / ".env")
# Bucket público del corpus: SUPABASE_BUCKET_CORPUS en .env (ver .env.example).
BUCKET = os.getenv("SUPABASE_BUCKET_CORPUS", "").strip()
DIR_JSON_DEFECTO = Path(
    r"C:\Users\Elkin\vitaanimacion\Assets\Resources\JSON_VITA")

# El listado de Storage pagina; 1000 es el máximo por petición.
PAGINA_LISTADO = 1000

# gzip nivel 9: el coste de CPU es irrelevante frente al tiempo de subida.
NIVEL_GZIP = 9
SUFIJO = ".gz"
TIPO_MIME = "application/gzip"

# Archivos que se comprimen para estimar el total en --dry-run.
MUESTRA_ESTIMACION = 50

# Reintentos por archivo ante fallos transitorios de red.
MAX_REINTENTOS = 3
ESPERA_REINTENTO = 2.0


def cargar_credenciales(obligatorio: bool = True) -> tuple[str, str]:
    """Devuelve ("", "") si faltan y no son obligatorias (--dry-run)."""
    load_dotenv(BASE / ".env")
    url = os.getenv("SUPABASE_URL", "").strip()
    key = os.getenv("SUPABASE_SERVICE_KEY", "").strip()
    if not url or not key:
        if not obligatorio:
            return "", ""
        sys.exit(
            "Faltan credenciales.\n\n"
            "Copia .env.example como .env y rellena SUPABASE_URL y\n"
            "SUPABASE_SERVICE_KEY (Project Settings > API > service_role).")
    return url, key


def listar_existentes(storage) -> set[str]:
    """Nombres ya presentes en la raíz del bucket.

    Se lista una sola vez en lugar de preguntar por cada archivo: con ~5.000
    glosas, una comprobación individual serían 5.000 peticiones de ida y
    vuelta antes de empezar a subir.
    """
    nombres: set[str] = set()
    offset = 0
    while True:
        lote = storage.list(
            path="",
            options={"limit": PAGINA_LISTADO, "offset": offset},
        )
        if not lote:
            break
        for obj in lote:
            nombre = obj.get("name") if isinstance(obj, dict) else None
            # Storage devuelve también marcadores de carpeta, sin id.
            if nombre and (obj.get("id") is not None):
                nombres.add(nombre)
        if len(lote) < PAGINA_LISTADO:
            break
        offset += PAGINA_LISTADO
    return nombres


def nombre_destino(ruta: Path) -> str:
    """HOLA.json -> HOLA.json.gz"""
    return ruta.name + SUFIJO


def comprimir(ruta: Path) -> bytes:
    """Comprime en memoria. mtime=0 hace la salida determinista, de modo que
    el mismo JSON produce siempre los mismos bytes."""
    return gzip.compress(ruta.read_bytes(), compresslevel=NIVEL_GZIP, mtime=0)


def subir_uno(storage, ruta: Path) -> int:
    """Comprime y sube. Devuelve los bytes subidos.
    Lanza la última excepción si agota los reintentos."""
    contenido = comprimir(ruta)
    destino = nombre_destino(ruta)

    ultimo: Exception | None = None
    for intento in range(1, MAX_REINTENTOS + 1):
        try:
            storage.upload(
                path=destino,
                file=contenido,
                file_options={"content-type": TIPO_MIME, "upsert": "false"},
            )
            return len(contenido)
        except StorageApiError as e:
            # Ya existe: lo tratamos como éxito, el objetivo es que esté.
            if "exists" in str(e).lower():
                return len(contenido)
            ultimo = e
            break  # error de la API, reintentar no va a cambiar nada
        except Exception as e:  # red, timeout, corte
            ultimo = e
            if intento < MAX_REINTENTOS:
                time.sleep(ESPERA_REINTENTO * intento)
    raise ultimo if ultimo else RuntimeError("fallo desconocido")


def informe_dry_run(pendientes: list[Path]) -> int:
    """Estima el tamaño comprimido extrapolando desde una muestra aleatoria.

    Comprimir los 5.000 archivos para saber cuánto ocupan tardaría minutos;
    con 50 basta, porque el ratio de estos JSON es muy estable.
    """
    if not pendientes:
        print("DRY-RUN: nada pendiente, el bucket ya está al día.")
        return 0

    pend_bytes = sum(f.stat().st_size for f in pendientes)
    n = min(MUESTRA_ESTIMACION, len(pendientes))
    random.seed(42)  # muestra reproducible entre ejecuciones
    muestra = random.sample(pendientes, n)

    print(f"Comprimiendo {n} archivos de muestra para estimar el total…",
          flush=True)
    orig = comp = 0
    ratios = []
    for f in muestra:
        b = f.stat().st_size
        c = len(comprimir(f))
        orig += b
        comp += c
        if b:
            ratios.append(c / b)

    ratio = comp / orig if orig else 0
    estimado = pend_bytes * ratio

    print()
    print("=" * 62)
    print("DRY-RUN — no se ha subido nada")
    print("=" * 62)
    print(f"  archivos pendientes : {len(pendientes)}")
    print(f"  tamaño original     : {pend_bytes / 1024**3:.2f} GB")
    print(f"  ratio de compresión : {ratio:.4f}  "
          f"({(1 - ratio) * 100:.1f}% de ahorro)")
    if ratios:
        print(f"  dispersión del ratio: {min(ratios):.3f} – {max(ratios):.3f}")
    print(f"  ESTIMADO COMPRIMIDO : {estimado / 1024**2:.0f} MB  "
          f"({estimado / 1024**3:.2f} GB)")
    print()
    limite = 1024 ** 3
    margen = limite - estimado
    print(f"  límite plan gratuito: 1.00 GB")
    print(f"  ¿cabe?              : {'SÍ' if margen > 0 else 'NO'}  "
          f"(margen {margen / 1024**2:+.0f} MB)")
    print()
    print("  Primeros destinos:")
    for f in pendientes[:5]:
        print(f"    {f.name}  ->  {nombre_destino(f)}")
    if len(pendientes) > 5:
        print(f"    … y {len(pendientes) - 5} más")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dir", type=Path, default=DIR_JSON_DEFECTO,
                    help="carpeta con los .json")
    ap.add_argument("--bucket", default=BUCKET)
    ap.add_argument("--dry-run", action="store_true",
                    help="informa qué haría, sin subir nada")
    ap.add_argument("--limite", type=int, default=0,
                    help="sube como mucho N archivos (0 = todos)")
    args = ap.parse_args()
    if not args.bucket:
        sys.exit("Falta SUPABASE_BUCKET_CORPUS en .env (o usa --bucket).")

    if not args.dir.is_dir():
        sys.exit(f"No existe la carpeta: {args.dir}")

    archivos = sorted(args.dir.glob("*.json"))
    if not archivos:
        sys.exit(f"No hay .json en {args.dir}")

    total_bytes = sum(f.stat().st_size for f in archivos)
    print(f"Carpeta : {args.dir}")
    print(f"Archivos: {len(archivos)}  ({total_bytes / 1024**3:.2f} GB)")
    print(f"Bucket  : {args.bucket}")
    print()

    url, key = cargar_credenciales(obligatorio=not args.dry_run)

    if not url:
        # Solo ocurre en --dry-run: se estima como si no hubiera nada arriba,
        # que es el caso peor y el que interesa antes de configurar el .env.
        print("Sin .env: se estima sobre el corpus completo.")
        print()
        existentes: set[str] = set()
        storage = None
    else:
        storage = create_client(url, key).storage.from_(args.bucket)
        print("Listando lo que ya está en el bucket…", flush=True)
        try:
            existentes = listar_existentes(storage)
        except Exception as e:
            sys.exit(f"No se pudo listar el bucket '{args.bucket}': {e}\n"
                     "Comprueba que el bucket existe y que la key es la "
                     "service_role.")
        print(f"  ya subidos: {len(existentes)}")

    # Se compara contra el nombre destino: el bucket guarda .json.gz
    pendientes = [f for f in archivos if nombre_destino(f) not in existentes]
    print(f"  pendientes: {len(pendientes)}")
    if args.limite:
        pendientes = pendientes[:args.limite]
        print(f"  (limitado a {len(pendientes)} por --limite)")
    print()

    if args.dry_run:
        return informe_dry_run(pendientes)

    if not pendientes:
        print("Nada que hacer: el bucket ya tiene todos los archivos.")
        return 0

    subidos = 0
    bytes_subidos = 0
    errores: list[tuple[str, str]] = []
    t0 = time.time()

    for i, ruta in enumerate(pendientes, 1):
        try:
            bytes_subidos += subir_uno(storage, ruta)
            subidos += 1
        except Exception as e:
            errores.append((ruta.name, str(e)[:160]))

        if i % 25 == 0 or i == len(pendientes):
            transcurrido = time.time() - t0
            ritmo = i / transcurrido if transcurrido else 0
            restante = (len(pendientes) - i) / ritmo if ritmo else 0
            print(f"  {i}/{len(pendientes)}  subidos={subidos} "
                  f"errores={len(errores)}  "
                  f"{ritmo:.1f}/s  faltan ~{restante / 60:.0f} min",
                  flush=True)

    print()
    print("=" * 62)
    print("RESUMEN")
    print("=" * 62)
    print(f"  archivos en carpeta : {len(archivos)}")
    print(f"  ya estaban (saltados): {len(existentes)}")
    print(f"  subidos ahora        : {subidos}  "
          f"({bytes_subidos / 1024**2:.1f} MB comprimidos)")
    print(f"  errores              : {len(errores)}")
    print(f"  tiempo               : {(time.time() - t0) / 60:.1f} min")

    if errores:
        print()
        print("ERRORES (relanzar el script reintenta solo estos):")
        for nombre, msg in errores[:25]:
            print(f"  {nombre}: {msg}")
        if len(errores) > 25:
            print(f"  … y {len(errores) - 25} más")
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
