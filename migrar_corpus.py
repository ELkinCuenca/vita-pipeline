"""
Migración del corpus: un archivo por video y Ñ -> NY en los ids.

Dos etapas, en este orden:

1. DEDUP. 33 glosas tienen el mismo video procesado dos veces como variantes
   distintas (CAPITAL_VAR02 y CAPITAL_VAR03 vienen de Opj7IWyU8nw). Se conserva
   uno por video con el mismo criterio con el que Unity elige variante
   (SeleccionarMejorVariante): calidad, cobertura de cualquier mano, de ambas
   manos, hueco más corto y más frames. Los demás salen del índice; sus
   objetos pueden seguir en el bucket.

2. ENIE. Las glosas cuyo texto lleva Ñ pasan al id con NY
   (ids_glosa.generar_glosa_id). Se decide video por video con la glosa de
   ese video en el CSV del canal, así que las fusiones se separan solas:
   ANO_VAR02 (video "AÑO") pasa a ANYO y ANO (video "ANO") se queda. Además se
   reescribe metadata.glosa, porque Unity registra cada archivo por ese campo
   y no por el nombre (ANO_VAR02 lleva "glosa":"ANO").

Modo prueba (por defecto): lee, calcula, verifica y escribe solo el reporte.
--aplicar: escribe el corpus migrado en --salida (enlaces duros para lo que no
cambia, archivos nuevos para lo reescrito), los CSV actualizados y un mapa de
cambios. No sube nada al bucket ni publica el índice: eso va aparte.

Uso:
    python migrar_corpus.py                       # prueba + reporte
    python migrar_corpus.py --aplicar --salida C:/Users/Elkin/vita_corpus/v5_7_7
"""
from __future__ import annotations

import argparse
import csv
import gzip
import hashlib
import json
import os
import re
import shutil
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from generar_indice_corpus import clave_base
from ids_glosa import generar_glosa_id
from subir_corpus_supabase import DIR_JSON_DEFECTO, NIVEL_GZIP

BASE = Path(__file__).resolve().parent
CSV_CANAL = BASE / "corpus_conadis_clasificado.csv"
CSVS_A_MIGRAR = ["corpus_conadis_clasificado.csv", "corpus_conadis_unity_relevantes.csv",
                 "corpus_pair_mode_only.csv"]
REPORTE_DEFECTO = BASE / "docs" / "MIGRACION_corpus_prueba.md"

# Cifras del documento de reanálisis, para comparar.
DOC = {"archivos": 4997, "bases": 4634, "alta_pct": 83.5}

_CAMPOS_NUM = ("qc_cualquier_mano_pct", "qc_ambas_manos_pct", "qc_max_gap_sin_mano", "total_frames")
_RE_TEXTO = {k: re.compile(rb'"%s"\s*:\s*"([^"]*)"' % k.encode()) for k in ("video_id", "calidad_unity")}
_RE_NUM = {k: re.compile(rb'"%s"\s*:\s*(-?[0-9.eE+]+)' % k.encode()) for k in _CAMPOS_NUM}
_RE_GLOSA = re.compile(rb'"glosa"\s*:\s*"([^"]*)"')
_PUNTOS = {"ALTA": 2, "MEDIA": 1}


def leer_archivo(ruta: Path) -> dict:
    b = ruta.read_bytes()
    glosas = _RE_GLOSA.findall(b)
    d = {"tallo": ruta.stem, "ruta": ruta, "n_glosa": len(glosas),
         "glosa": glosas[0].decode() if glosas else None}
    for k, rx in _RE_TEXTO.items():
        m = rx.search(b)
        d[k] = m.group(1).decode() if m else None
    for k, rx in _RE_NUM.items():
        m = rx.search(b)
        d[k] = float(m.group(1)) if m else None
    return d


def orden_unity(a: dict):
    """Clave de SeleccionarMejorVariante: el primero es el que Unity elige."""
    return (-_PUNTOS.get(a["calidad_unity"], 0), -a["qc_cualquier_mano_pct"],
            -a["qc_ambas_manos_pct"], a["qc_max_gap_sin_mano"], -a["total_frames"], a["tallo"])


def gz(datos: bytes) -> bytes:
    return gzip.compress(datos, compresslevel=NIVEL_GZIP, mtime=0)


def estadisticas(archivos: list[dict], videos_canal: int) -> dict:
    cal = Counter(a["calidad_unity"] for a in archivos)
    n = len(archivos)
    bases = Counter(clave_base(a["tallo"]) for a in archivos)
    return {"videos_canal": videos_canal, "archivos": n, "bases": len(bases),
            "bases_con_variantes": sum(1 for c in bases.values() if c > 1),
            "videos_distintos": len({a["video_id"] for a in archivos}),
            "calidad": {k: cal.get(k, 0) for k in ("ALTA", "MEDIA", "BAJA", "RECHAZAR")},
            "calidad_pct": {k: round(100 * cal.get(k, 0) / n, 1) for k in ("ALTA", "MEDIA", "BAJA", "RECHAZAR")}}


def migrar(dir_corpus: Path) -> dict:
    canal = {r["VideoID"]: r for r in csv.DictReader(
        open(CSV_CANAL, encoding="utf-8-sig", errors="replace"), delimiter=";")}

    print(f"Leyendo {dir_corpus} …", flush=True)
    archivos = [leer_archivo(p) for p in sorted(dir_corpus.glob("*.json"))]
    problemas = [a["tallo"] for a in archivos
                 if a["n_glosa"] != 1 or not a["video_id"] or a["calidad_unity"] is None
                 or any(a[k] is None for k in _CAMPOS_NUM)]
    if problemas:
        sys.exit(f"Archivos con metadata incompleta o ambigua: {problemas[:10]}")
    sin_fila = [a["tallo"] for a in archivos if a["video_id"] not in canal]
    print(f"  {len(archivos)} archivos · sin fila en el CSV del canal: {len(sin_fila)}")

    # ── Etapa 1: un archivo por video ─────────────────────────────────
    por_video = defaultdict(list)
    for a in archivos:
        por_video[a["video_id"]].append(a)
    dedup, cruzados, quitar = [], [], set()
    for vid, grupo in por_video.items():
        if len(grupo) < 2:
            continue
        bases = {clave_base(a["tallo"]) for a in grupo}
        if len(bases) > 1:                       # mismo video en glosas distintas: no se toca
            cruzados.append({"video": vid, "archivos": [a["tallo"] for a in grupo]})
            continue
        orden = sorted(grupo, key=orden_unity)
        dedup.append({"base": bases.pop(), "video": vid, "conserva": orden[0], "quita": orden[1:]})
        quitar.update(a["tallo"] for a in orden[1:])
    tras_dedup = [a for a in archivos if a["tallo"] not in quitar]

    # ── Etapa 2: Ñ -> NY ─────────────────────────────────────────────
    grupos = defaultdict(list)
    for a in tras_dedup:
        texto = (canal.get(a["video_id"], {}).get("Glosa") or "").strip()
        if "Ñ" in texto.upper():
            grupos[generar_glosa_id(texto)].append((a, texto))
    renombres = []
    for nuevo_base, lista in grupos.items():
        for n, (a, texto) in enumerate(sorted(lista, key=lambda x: x[0]["tallo"]), 1):
            renombres.append({"archivo": a, "texto": texto, "base_vieja": clave_base(a["tallo"]),
                              "nuevo": nuevo_base if n == 1 else f"{nuevo_base}_VAR{n:02d}",
                              "titulo": canal[a["video_id"]].get("TituloOriginal")})
    renombrados = {r["archivo"]["tallo"] for r in renombres}
    quedan = {a["tallo"] for a in tras_dedup} - renombrados
    nuevos = [r["nuevo"] for r in renombres]
    choques = sorted((set(nuevos) & quedan) | {n for n, c in Counter(nuevos).items() if c > 1})
    if choques:
        sys.exit(f"Colisión de nombres tras la migración: {choques}")

    # Reescritura de metadata.glosa: reemplazo exacto del único campo, y
    # comprobación de que el JSON sigue siendo válido y dice lo nuevo.
    for r in renombres:
        viejo = r["archivo"]["ruta"].read_bytes()
        m = _RE_GLOSA.search(viejo)
        nuevo = viejo[:m.start(1)] + r["nuevo"].encode() + viejo[m.end(1):]
        meta = json.loads(nuevo)["metadata"]
        if meta["glosa"] != r["nuevo"] or len(_RE_GLOSA.findall(nuevo)) != 1:
            sys.exit(f"Reescritura incorrecta en {r['archivo']['tallo']}")
        comprimido = gz(nuevo)
        r.update(bytes_json=nuevo, gz_bytes=len(comprimido),
                 gz_hash=hashlib.sha256(comprimido).hexdigest()[:16])

    finales = [a for a in tras_dedup if a["tallo"] in quedan] + \
              [dict(r["archivo"], tallo=r["nuevo"]) for r in renombres]

    # ── CSV: filas cuyo GlosaID cambia ───────────────────────────────
    csv_cambios = {}
    for nombre in CSVS_A_MIGRAR:
        filas = list(csv.DictReader(open(BASE / nombre, encoding="utf-8-sig", errors="replace"), delimiter=";"))
        cambian = [(r["GlosaID"], generar_glosa_id(r["Glosa"])) for r in filas
                   if "Ñ" in (r.get("Glosa") or "").upper() and r["GlosaID"] != generar_glosa_id(r["Glosa"])]
        csv_cambios[nombre] = {"filas": len(filas), "cambian": cambian}

    return {"archivos": archivos, "sin_fila": sin_fila, "dedup": dedup, "cruzados": cruzados,
            "quitar": sorted(quitar), "renombres": renombres, "finales": finales,
            "csv": csv_cambios, "videos_canal": len(canal),
            "antes": estadisticas(archivos, len(canal)), "despues": estadisticas(finales, len(canal))}


def escribir_reporte(r: dict, ruta: Path, aplicado: bool) -> None:
    a, d = r["antes"], r["despues"]
    fusion = sorted({x["base_vieja"] for x in r["renombres"]} &
                    {clave_base(f["tallo"]) for f in r["finales"]})
    L = [f"# Migración del corpus: {'resultado' if aplicado else 'PRUEBA'}", "",
         f"**Generado:** {datetime.now(timezone.utc).isoformat(timespec='seconds')} · "
         f"**Script:** `vita_pipeline/migrar_corpus.py`{'' if aplicado else ' (modo prueba: no se ha escrito ni subido nada)'}", "",
         "## Resumen", "",
         "| | Antes | Después | Documento actual |", "|---|---:|---:|---:|",
         f"| Videos del canal (CSV) | {a['videos_canal']:,} | {d['videos_canal']:,} | — |",
         f"| Videos distintos en el corpus | {a['videos_distintos']:,} | {d['videos_distintos']:,} | — |",
         f"| Archivos | {a['archivos']:,} | {d['archivos']:,} | {DOC['archivos']:,} |",
         f"| Glosas base | {a['bases']:,} | {d['bases']:,} | {DOC['bases']:,} |",
         f"| Glosas base con variantes | {a['bases_con_variantes']} | {d['bases_con_variantes']} | — |"]
    for k in ("ALTA", "MEDIA", "BAJA", "RECHAZAR"):
        extra = f"{DOC['alta_pct']} %" if k == "ALTA" else "—"
        L.append(f"| {k} | {a['calidad'][k]:,} ({a['calidad_pct'][k]} %) | {d['calidad'][k]:,} ({d['calidad_pct'][k]} %) | {extra} |")
    L += ["", f"- Etapa 1 (un archivo por video): **{len(r['quitar'])} archivos salen del índice** en {len(r['dedup'])} glosas.",
          f"- Etapa 2 (Ñ -> NY): **{len(r['renombres'])} archivos** cambian de nombre y de `metadata.glosa`; "
          f"se separan {len(fusion)} glosas fusionadas: {', '.join(fusion)}.",
          f"- Mismo video en glosas **distintas** (no se toca, para revisar): {len(r['cruzados'])}.",
          f"- Archivos sin fila en el CSV del canal: {len(r['sin_fila'])}.",
          f"- Objetos nuevos a subir: {len(r['renombres'])} ({sum(x['gz_bytes'] for x in r['renombres']) / 1024**2:.1f} MB comprimidos). "
          f"Nombres que dejan de estar en el índice: {len(r['quitar']) + len(r['renombres'])} (sus objetos pueden quedarse en el bucket).", "",
          "## Etapa 1: un archivo por video", "",
          "Se conserva el que Unity elegiría (calidad, cobertura de cualquier mano, de ambas, hueco, frames). "
          "Si todo empata, como en dos procesamientos idénticos del mismo video, el de nombre menor.", "",
          "| Glosa | Video | Se conserva | Se quita |", "|---|---|---|---|"]
    for x in sorted(r["dedup"], key=lambda x: x["base"]):
        c = x["conserva"]
        fmt = lambda f: f"`{f['tallo']}` ({f['calidad_unity']}, manos {f['qc_cualquier_mano_pct']:.0f} %, ambas {f['qc_ambas_manos_pct']:.0f} %)"
        L.append(f"| `{x['base']}` | [{x['video']}](https://www.youtube.com/watch?v={x['video']}) | {fmt(c)} | {', '.join(fmt(q) for q in x['quita'])} |")
    if r["cruzados"]:
        L += ["", "### Mismo video en glosas distintas (no se toca)", ""] + \
             [f"- {x['video']}: {', '.join(x['archivos'])}" for x in r["cruzados"]]
    L += ["", "## Etapa 2: Ñ -> NY", "",
          "| Archivo actual | Archivo nuevo | Glosa del video | Título | `metadata.glosa` | sha256 nuevo |", "|---|---|---|---|---|---|"]
    for x in sorted(r["renombres"], key=lambda x: x["archivo"]["tallo"]):
        L.append(f"| `{x['archivo']['tallo']}` | `{x['nuevo']}` | {x['texto']} | {x['titulo']} | "
                 f"`{x['archivo']['glosa']}` -> `{x['nuevo']}` | `{x['gz_hash']}` |")
    L += ["", "## CSV", "", "| CSV | Filas | Filas cuyo GlosaID cambia |", "|---|---:|---:|"]
    for nombre, c in r["csv"].items():
        L.append(f"| `{nombre}` | {c['filas']:,} | {len(c['cambian'])} |")
    ejemplos = sorted(set(r["csv"]["corpus_conadis_unity_relevantes.csv"]["cambian"]))[:12]
    L += ["", "Ejemplos: " + ", ".join(f"`{v}` -> `{n}`" for v, n in ejemplos), "",
          "## Verificaciones hechas", "",
          "- Cada archivo tiene exactamente un campo `glosa`, `video_id`, `calidad_unity` y las métricas de calidad.",
          "- Ningún nombre nuevo choca con uno que se queda ni con otro nuevo.",
          "- Cada JSON reescrito sigue siendo JSON válido y su `metadata.glosa` es el nombre nuevo; el resto del archivo no cambia.",
          "- El `.gz` de cada archivo reescrito se comprime igual que en `subir_corpus_supabase.py` (nivel 9, mtime 0)."]
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text("\n".join(L) + "\n", encoding="utf-8", newline="\n")


def aplicar(r: dict, salida: Path) -> None:
    """Escribe el corpus migrado en salida/JSON_VITA, los CSV en salida/csv y
    el mapa de cambios. Nunca escribe sobre un archivo enlazado: lo reescrito
    se crea como archivo nuevo."""
    destino = salida / "JSON_VITA"
    if destino.exists() and any(destino.iterdir()):
        sys.exit(f"{destino} no está vacío.")
    destino.mkdir(parents=True, exist_ok=True)
    reescritos = {x["archivo"]["tallo"]: x for x in r["renombres"]}
    for f in r["finales"]:
        if f["tallo"] in {x["nuevo"] for x in r["renombres"]}:
            continue
        dst = destino / f"{f['tallo']}.json"
        try:
            os.link(f["ruta"], dst)
        except OSError:
            shutil.copy2(f["ruta"], dst)
    for x in reescritos.values():
        (destino / f"{x['nuevo']}.json").write_bytes(x["bytes_json"])
    (salida / "csv").mkdir(exist_ok=True)
    for nombre in CSVS_A_MIGRAR:
        # Se respeta el formato de cada original (BOM o no; CRLF, que es lo que
        # escribe csv por defecto) para que el diff muestre solo las filas con Ñ.
        con_bom = (BASE / nombre).read_bytes().startswith(b"\xef\xbb\xbf")
        with open(BASE / nombre, encoding="utf-8-sig", errors="replace") as fe:
            lector = csv.DictReader(fe, delimiter=";")
            filas, campos = list(lector), lector.fieldnames
        for fila in filas:
            if "Ñ" in (fila.get("Glosa") or "").upper():
                nuevo = generar_glosa_id(fila["Glosa"])
                fila["GlosaID"] = nuevo
                if fila.get("ArchivoJSON"):
                    fila["ArchivoJSON"] = f"{nuevo}.json"
        with open(salida / "csv" / nombre, "w", encoding="utf-8-sig" if con_bom else "utf-8",
                  newline="") as fs:
            w = csv.DictWriter(fs, fieldnames=campos, delimiter=";")
            w.writeheader(); w.writerows(filas)
    mapa = {"quitados": r["quitar"],
            "renombrados": {x["archivo"]["tallo"]: x["nuevo"] for x in r["renombres"]}}
    (salida / "mapa_migracion.json").write_text(json.dumps(mapa, ensure_ascii=False, indent=1), encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--dir", type=Path, default=DIR_JSON_DEFECTO, help="corpus de origen (solo lectura)")
    ap.add_argument("--reporte", type=Path, default=REPORTE_DEFECTO)
    ap.add_argument("--aplicar", action="store_true", help="escribe el corpus migrado en --salida")
    ap.add_argument("--salida", type=Path, help="carpeta de trabajo para --aplicar (fuera de OneDrive)")
    args = ap.parse_args()
    if args.aplicar and not args.salida:
        sys.exit("--aplicar necesita --salida.")

    r = migrar(args.dir)
    escribir_reporte(r, args.reporte, aplicado=args.aplicar)
    if args.aplicar:
        aplicar(r, args.salida)
        print(f"Corpus migrado en {args.salida}")
    a, d = r["antes"], r["despues"]
    print(f"\nArchivos {a['archivos']} -> {d['archivos']} · bases {a['bases']} -> {d['bases']} · "
          f"ALTA {a['calidad_pct']['ALTA']} % -> {d['calidad_pct']['ALTA']} %")
    print(f"Dedup: {len(r['quitar'])} quitados · Ñ: {len(r['renombres'])} renombrados · "
          f"cruzados: {len(r['cruzados'])} · sin fila: {len(r['sin_fila'])}")
    print(f"Reporte: {args.reporte}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
