"""
Re-scoring de calidad V5.7.5 (cambios C1 + C3 + C4 + C5) sobre los JSON ya generados.

No regenera nada: recorre los JSON existentes, recalcula las metricas qc_* y
calidad_unity con la logica nueva y reescribe SOLO esos campos de metadata.
Los keypoints y el resto del paquete quedan intactos.

La logica de scoring NO se duplica aqui: se importa del propio generador FULL,
de modo que generador y re-scoring no puedan divergir.

Uso:
    python rescoring_calidad_v575.py                 # simulacion, no escribe
    python rescoring_calidad_v575.py --apply         # escribe (hace backup antes)
"""
import argparse
import csv
import importlib.util
import json
import os
import shutil
import sys
import types
from collections import Counter
from datetime import datetime

BASE = os.path.dirname(os.path.abspath(__file__))
GENERADOR = os.path.join(BASE, "generador_dataset_vita_v5_7_1_global_contact_pair_preserving_FULL.py")
DIR_JSON_DEFAULT = os.path.join(
    BASE, "VITA_KEYPOINTS_V5.7.1_GLOBAL_CONTACT_PAIR_PRESERVING_FULL_FINAL",
    "Dataset_VITA_JSON_V5_7_1_GLOBAL_CONTACT_PAIR_PRESERVING_FULL")

# --- campos de metadata que este script puede tocar. Nada mas se modifica. ---
CAMPOS_ESCRIBIBLES = {
    "qc_pose_pct", "qc_mano_izq_pct", "qc_mano_der_pct", "qc_ambas_manos_pct",
    "qc_cualquier_mano_pct", "qc_max_gap_sin_mano", "qc_max_gap_mano_izq",
    "qc_max_gap_mano_der", "qc_scoring_version", "qc_medido_sobre_mano_global",
    "qc_medido_sobre_region_activa", "qc_total_activo", "qc_activo_inicio",
    "qc_activo_fin", "qc_frames_padding_excluidos", "qc_cualquier_mano_pct_clip",
    "qc_max_gap_sin_mano_clip", "mano_dominante", "unimanual",
    "mano_activa_unimanual", "calidad_unity", "motivo_calidad",
}


def cargar_generador():
    """Importa el generador con las dependencias pesadas stubbeadas.
    El pipeline esta bajo `if __name__ == '__main__'`, asi que importar solo define
    funciones y constantes -- no descarga ni procesa nada."""
    class _Any:
        def __getattr__(self, _): return _Any()
        def __call__(self, *a, **k): return _Any()

    class _StubModule(types.ModuleType):
        def __getattr__(self, _): return _Any()

    for nombre in ("cv2", "mediapipe", "yt_dlp"):
        if nombre not in sys.modules:
            sys.modules[nombre] = _StubModule(nombre)

    spec = importlib.util.spec_from_file_location("generador_vita_full", GENERADOR)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def rescore_uno(gen, paquete):
    """Devuelve (metadata_nueva_parcial, calidad, motivo) para un paquete JSON."""
    frames = paquete.get("frames", [])
    meta = paquete.get("metadata", {})

    metricas = gen.calcular_metricas_tracking(frames)
    mano_dominante = gen.determinar_mano_dominante(metricas["p_izq"], metricas["p_der"])
    es_uni, mano_activa = gen.detectar_unimanual_estructural(metricas)

    # El corpus no trae columna Bimanual; el generador lee "" y cae en
    # requiere_ambas = bimanual_detectada. Se replica exactamente.
    fila_csv = {"GlosaID": meta.get("glosa", ""), "Bimanual": ""}
    calidad, motivo = gen.clasificar_calidad_unity(fila_csv, metricas, mano_dominante)

    nueva = {
        "qc_pose_pct": round(metricas["p_pose"], 2),
        "qc_mano_izq_pct": round(metricas["p_izq"], 2),
        "qc_mano_der_pct": round(metricas["p_der"], 2),
        "qc_ambas_manos_pct": round(metricas["p_ambas"], 2),
        "qc_cualquier_mano_pct": round(metricas["p_cualquier"], 2),
        "qc_max_gap_sin_mano": metricas["max_gap_sin_mano"],
        "qc_max_gap_mano_izq": metricas["max_gap_mano_izq"],
        "qc_max_gap_mano_der": metricas["max_gap_mano_der"],
        "qc_scoring_version": gen.QC_SCORING_VERSION,
        "qc_medido_sobre_mano_global": metricas["medido_sobre_mano_global"],
        "qc_medido_sobre_region_activa": metricas["medido_sobre_region_activa"],
        "qc_total_activo": metricas["total_activo"],
        "qc_activo_inicio": metricas["activo_inicio"],
        "qc_activo_fin": metricas["activo_fin"],
        "qc_frames_padding_excluidos": metricas["frames_padding_excluidos"],
        "qc_cualquier_mano_pct_clip": round(metricas["p_cualquier_clip"], 2),
        "qc_max_gap_sin_mano_clip": metricas["max_gap_sin_mano_clip"],
        "mano_dominante": mano_dominante,
        "unimanual": es_uni,
        "mano_activa_unimanual": mano_activa,
        "calidad_unity": calidad,
        "motivo_calidad": motivo,
    }
    assert set(nueva).issubset(CAMPOS_ESCRIBIBLES), "campo fuera de la lista permitida"
    return nueva, calidad, motivo, metricas


def restaurar(backup_path, dir_json):
    """Devuelve cada JSON a la metadata que tenia antes del re-scoring."""
    if not os.path.exists(backup_path):
        print(f"No existe el backup: {backup_path}")
        return 1
    n = fallos = 0
    with open(backup_path, encoding="utf-8") as bf:
        for linea in bf:
            linea = linea.strip()
            if not linea:
                continue
            reg = json.loads(linea)
            ruta = os.path.join(dir_json, reg["archivo"])
            if not os.path.exists(ruta):
                fallos += 1
                continue
            with open(ruta, encoding="utf-8") as f:
                paquete = json.load(f)
            paquete["metadata"] = reg["metadata"]
            tmp = ruta + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(paquete, f, separators=(",", ":"))
            os.replace(tmp, ruta)
            n += 1
            if n % 500 == 0:
                print(f"  restaurados {n}", flush=True)
    print(f"Restaurados {n} JSON. No encontrados: {fallos}")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="escribir los JSON (por defecto solo simula)")
    ap.add_argument("--dir", default=DIR_JSON_DEFAULT)
    ap.add_argument("--backup", default=None, help="archivo de backup de metadata (solo con --apply)")
    ap.add_argument("--restore", default=None, help="restaurar metadata desde un backup y salir")
    ap.add_argument("--csv", default=os.path.join(BASE, "rescoring_v575_resultado.csv"))
    args = ap.parse_args()

    if args.restore:
        return restaurar(args.restore, args.dir)

    gen = cargar_generador()
    print(f"Generador cargado. QC_SCORING_VERSION = {gen.QC_SCORING_VERSION}")
    print(f"  mano global = {gen.USAR_MANO_GLOBAL_EN_CALIDAD} | "
          f"region activa = {gen.ACOTAR_REGION_ACTIVA_EN_CALIDAD}")

    archivos = sorted(f for f in os.listdir(args.dir) if f.endswith(".json"))
    print(f"JSON a procesar: {len(archivos)}  en {args.dir}")
    print(f"MODO: {'ESCRITURA' if args.apply else 'SIMULACION (no escribe)'}\n")

    backup_path = None
    backup_fh = None
    if args.apply:
        backup_path = args.backup or os.path.join(
            BASE, f"backup_metadata_pre_rescoring_{datetime.now():%Y%m%d_%H%M%S}.jsonl")
        if os.path.exists(backup_path):
            print(f"ABORTADO: el backup ya existe: {backup_path}")
            return 1
        # Solo se modifica metadata, asi que basta con respaldar metadata: unos pocos MB
        # en vez de duplicar 3.7 GB de keypoints (y su sincronizacion a OneDrive).
        # Se escribe incrementalmente ANTES de tocar cada archivo: si el proceso se
        # interrumpe, lo ya modificado sigue siendo restaurable.
        backup_fh = open(backup_path, "w", encoding="utf-8")
        print(f"Backup incremental de metadata -> {backup_path}")

    antes, despues, motivos = Counter(), Counter(), Counter()
    transiciones = Counter()
    filas = []
    errores = []

    for i, fn in enumerate(archivos, 1):
        if i % 500 == 0:
            print(f"  {i}/{len(archivos)}", flush=True)
        ruta = os.path.join(args.dir, fn)
        try:
            with open(ruta, encoding="utf-8") as f:
                paquete = json.load(f)
        except Exception as e:
            errores.append((fn, f"lectura: {e}"))
            continue

        meta = paquete.get("metadata")
        if not isinstance(meta, dict):
            errores.append((fn, "sin metadata"))
            continue

        cal_antes = meta.get("calidad_unity", "?")
        try:
            nueva, cal, motivo, metricas = rescore_uno(gen, paquete)
        except Exception as e:
            errores.append((fn, f"scoring: {e}"))
            continue

        antes[cal_antes] += 1
        despues[cal] += 1
        motivos[motivo] += 1
        transiciones[(cal_antes, cal)] += 1
        filas.append({
            "archivo": fn,
            "glosa": meta.get("glosa", ""),
            "calidad_antes": cal_antes,
            "motivo_antes": meta.get("motivo_calidad", ""),
            "calidad_despues": cal,
            "motivo_despues": motivo,
            "frames_clip": metricas["total"],
            "frames_activos": metricas["total_activo"],
            "padding_excluido": metricas["frames_padding_excluidos"],
            "cob_activa": round(metricas["p_cualquier"], 2),
            "cob_clip": round(metricas["p_cualquier_clip"], 2),
            "ambas_activa": round(metricas["p_ambas"], 2),
            "gap_activo": metricas["max_gap_sin_mano"],
            "gap_clip": metricas["max_gap_sin_mano_clip"],
            "unimanual": nueva["unimanual"],
        })

        if args.apply:
            backup_fh.write(json.dumps({"archivo": fn, "metadata": meta},
                                       separators=(",", ":")) + "\n")
            backup_fh.flush()
            meta.update(nueva)
            tmp = ruta + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(paquete, f, separators=(",", ":"))
            os.replace(tmp, ruta)

    if backup_fh:
        backup_fh.close()
        mb = os.path.getsize(backup_path) / 1024 / 1024
        print(f"\nBackup: {backup_path} ({mb:.1f} MB)")
        print(f"Restaurar con:  python {os.path.basename(__file__)} --restore \"{backup_path}\"")

    # ---------------- reporte ----------------
    ORD = ["ALTA", "MEDIA", "BAJA", "RECHAZAR"]
    tot = sum(despues.values())
    print("\n" + "=" * 72)
    print("DISTRIBUCION")
    print("=" * 72)
    print(f"{'Calidad':<10}{'ANTES':>8}{'%':>8}{'DESPUES':>10}{'%':>8}{'delta':>9}")
    for k in ORD:
        a, d = antes.get(k, 0), despues.get(k, 0)
        print(f"{k:<10}{a:>8}{a/tot*100:>7.1f}%{d:>10}{d/tot*100:>7.1f}%{d-a:>+9}")
    am_a = antes.get("ALTA", 0) + antes.get("MEDIA", 0)
    am_d = despues.get("ALTA", 0) + despues.get("MEDIA", 0)
    print(f"{'ALTA+MEDIA':<10}{am_a:>8}{am_a/tot*100:>7.1f}%{am_d:>10}{am_d/tot*100:>7.1f}%"
          f"{am_d-am_a:>+9}")

    print("\n--- Proyeccion del analisis vs resultado real ---")
    esperado = {"ALTA": 4144, "MEDIA": 588, "BAJA": 232, "RECHAZAR": 1}
    ok = True
    for k in ORD:
        e, r = esperado[k], despues.get(k, 0)
        dif = r - e
        flag = "OK" if abs(dif) <= max(5, e * 0.02) else "REVISAR"
        if flag != "OK":
            ok = False
        print(f"  {k:<10} esperado={e:>6}  real={r:>6}  dif={dif:>+5}  {flag}")
    print(f"\n  COINCIDE CON LA PROYECCION: {'SI' if ok else 'NO'}")

    print("\n--- Transiciones principales ---")
    for (a, d), n in sorted(transiciones.items(), key=lambda x: -x[1])[:12]:
        marca = "=" if a == d else "->"
        print(f"  {a:>8} {marca} {d:<8} : {n:>5}")

    print("\n--- Motivos resultantes ---")
    for m, n in motivos.most_common():
        print(f"  {m:<46}: {n:>5}")

    if errores:
        print(f"\nERRORES: {len(errores)}")
        for fn, e in errores[:10]:
            print(f"  {fn}: {e}")

    with open(args.csv, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0].keys()), delimiter=";")
        w.writeheader()
        w.writerows(filas)
    print(f"\nCSV detalle -> {args.csv}")
    print(f"JSON {'ESCRITOS' if args.apply else 'NO modificados (simulacion)'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
