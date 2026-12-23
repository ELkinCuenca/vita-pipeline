import argparse
import csv
import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path


def normalizar_glosa(glosa: str) -> str:
    if not glosa:
        return "SIN_GLOSA"

    glosa = glosa.strip().upper()
    glosa = glosa.replace("-", "_").replace(" ", "_")

    while "__" in glosa:
        glosa = glosa.replace("__", "_")

    glosa = re.sub(r"[^A-Z0-9_]", "", glosa)

    if not glosa:
        return "SIN_GLOSA"

    return glosa


def leer_enlaces(ruta_csv: Path):
    if not ruta_csv.exists():
        raise FileNotFoundError(f"No existe el archivo: {ruta_csv}")

    filas = []

    with ruta_csv.open("r", encoding="utf-8-sig", newline="") as f:
        lector = csv.DictReader(f)

        columnas = [c.strip().lower() for c in lector.fieldnames or []]
        if "glosa" not in columnas or "url" not in columnas:
            raise ValueError("El CSV debe tener columnas: glosa,url")

        for i, fila in enumerate(lector, start=2):
            glosa = (fila.get("glosa") or "").strip()
            url = (fila.get("url") or "").strip()

            if not glosa or not url:
                print(f"[WARN] Fila {i} ignorada por glosa/url vacío.")
                continue

            filas.append({
                "glosa": normalizar_glosa(glosa),
                "url": url,
                "fila_csv": i,
            })

    return filas


def ejecutar_yt_dlp(url: str, salida_template: Path, archivo_archive: Path):
    cmd = [
        sys.executable,
        "-m",
        "yt_dlp",
        "--no-playlist",
        "--ignore-errors",
        "--restrict-filenames",
        "--merge-output-format",
        "mp4",
        "-f",
        "bv*[ext=mp4]+ba[ext=m4a]/b[ext=mp4]/best",
        "--download-archive",
        str(archivo_archive),
        "--write-info-json",
        "-o",
        str(salida_template),
        url,
    ]

    print("[CMD]", " ".join(cmd))

    resultado = subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )

    return resultado.returncode, resultado.stdout


def buscar_archivos_descargados(carpeta_glosa: Path, prefijo: str):
    posibles = []

    for ext in ("*.mp4", "*.mkv", "*.webm", "*.mov"):
        posibles.extend(carpeta_glosa.glob(f"{prefijo}*{ext[1:]}"))

    posibles = sorted(posibles, key=lambda p: p.stat().st_mtime, reverse=True)
    return posibles


def main():
    parser = argparse.ArgumentParser(
        description="Descarga videos originales de referencia para Proyecto V.I.T.A."
    )

    parser.add_argument(
        "--csv",
        required=True,
        help="Ruta del CSV con columnas glosa,url"
    )

    parser.add_argument(
        "--salida",
        default="Videos_Referencia_VITA",
        help="Carpeta donde se guardarán los videos"
    )

    args = parser.parse_args()

    ruta_csv = Path(args.csv).resolve()
    carpeta_salida = Path(args.salida).resolve()
    carpeta_salida.mkdir(parents=True, exist_ok=True)

    archivo_archive = carpeta_salida / "download_archive.txt"
    manifest_path = carpeta_salida / "manifest_referencias_vita.jsonl"

    enlaces = leer_enlaces(ruta_csv)

    print(f"[V.I.T.A.] Enlaces encontrados: {len(enlaces)}")
    print(f"[V.I.T.A.] Carpeta salida: {carpeta_salida}")

    for idx, item in enumerate(enlaces, start=1):
        glosa = item["glosa"]
        url = item["url"]

        carpeta_glosa = carpeta_salida / glosa
        carpeta_glosa.mkdir(parents=True, exist_ok=True)

        prefijo = f"{glosa}_REF_{idx:03d}_"
        salida_template = carpeta_glosa / f"{prefijo}%(id)s.%(ext)s"

        print("\n" + "=" * 80)
        print(f"[V.I.T.A.] Descargando referencia")
        print(f"Glosa: {glosa}")
        print(f"URL: {url}")
        print("=" * 80)

        codigo, log = ejecutar_yt_dlp(url, salida_template, archivo_archive)

        archivos = buscar_archivos_descargados(carpeta_glosa, prefijo)
        archivo_local = str(archivos[0]) if archivos else ""

        estado = "OK" if codigo == 0 and archivo_local else "ERROR_O_YA_EXISTE"

        registro = {
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "glosa": glosa,
            "url": url,
            "estado": estado,
            "archivo_local": archivo_local,
            "fila_csv": item["fila_csv"],
            "returncode": codigo,
        }

        with manifest_path.open("a", encoding="utf-8") as mf:
            mf.write(json.dumps(registro, ensure_ascii=False) + "\n")

        if estado == "OK":
            print(f"[OK] Guardado: {archivo_local}")
        else:
            print("[WARN] No se detectó un archivo nuevo.")
            print("[WARN] Puede que ya exista en download_archive.txt o que el enlace haya fallado.")

        log_path = carpeta_glosa / f"{prefijo}yt_dlp.log"
        log_path.write_text(log, encoding="utf-8", errors="replace")

    print("\n[V.I.T.A.] Descarga finalizada.")
    print(f"[V.I.T.A.] Manifest: {manifest_path}")


if __name__ == "__main__":
    main()