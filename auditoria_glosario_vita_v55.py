#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Auditoría batch V.I.T.A. V5.5_GLOBAL / V5.4 / V4.x

Objetivo:
- Evaluar todo el glosario JSON antes de integrar V5.5_GLOBAL al motor principal.
- Detectar problemas estructurales de datos sin usar reglas por glosa.
- Calibrar umbrales universales a partir de la distribución real del corpus.

Uso típico:
python auditoria_glosario_vita_v55.py \
  --json_dir Dataset_VITA_JSON_V5_5_PRE_UNITY_GLOBAL \
  --corpus corpus_conadis_unity_relevantes.csv \
  --out_dir auditoria_v55_global
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import re
import statistics
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

QUALITY_LEVELS = ("ALTA", "MEDIA", "BAJA", "NO_MEDIBLE")

# Umbrales iniciales solo para marcar flags. La calibración final se calcula con la distribución real.
DEFAULT_DIVERGENCIA_ALTA = 0.35
DEFAULT_CONFIANZA_CONTACTO = 0.75
DEFAULT_MIN_RACHA_CONTACTO = 3
DEFAULT_MIN_GLOBAL_USABLE_PCT = 70.0
DEFAULT_MIN_NORMAL_USABLE_PCT = 50.0
DEFAULT_FLIP_DOT_THRESHOLD = -0.15

JSON_NAME_RE = re.compile(r"^(?P<base>.+?)(?:_VAR(?P<var>\d+))?\.json$", re.IGNORECASE)


def safe_float(x: Any, default: float = -1.0) -> float:
    try:
        if x is None or x == "":
            return default
        return float(x)
    except Exception:
        return default


def pct(num: float, den: float) -> float:
    return round((num / den) * 100.0, 2) if den else 0.0


def percentile(values: List[float], q: float, default: float = -1.0) -> float:
    if not values:
        return default
    values = sorted(values)
    if len(values) == 1:
        return round(values[0], 4)
    k = (len(values) - 1) * q
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return round(values[int(k)], 4)
    return round(values[f] * (c - k) + values[c] * (k - f), 4)


def max_gap_bool(valids: List[bool]) -> int:
    max_gap = 0
    cur = 0
    for ok in valids:
        if ok:
            cur = 0
        else:
            cur += 1
            max_gap = max(max_gap, cur)
    return max_gap


def max_run_bool(flags: List[bool]) -> int:
    max_run = 0
    cur = 0
    for ok in flags:
        if ok:
            cur += 1
            max_run = max(max_run, cur)
        else:
            cur = 0
    return max_run


def count_isolated_runs(flags: List[bool], max_len: int = 2) -> int:
    count = 0
    cur = 0
    for ok in flags + [False]:
        if ok:
            cur += 1
        else:
            if 0 < cur <= max_len:
                count += 1
            cur = 0
    return count


def dot3(a: Dict[str, Any], b: Dict[str, Any]) -> Optional[float]:
    try:
        return float(a["x"]) * float(b["x"]) + float(a["y"]) * float(b["y"]) + float(a["z"]) * float(b["z"])
    except Exception:
        return None


def is_hand_valid(hand: Any) -> bool:
    return isinstance(hand, list) and len(hand) == 21


def is_point_valid(p: Any) -> bool:
    return isinstance(p, dict) and all(k in p for k in ("x", "y", "z"))


def is_normal_valid(n: Any) -> bool:
    if not isinstance(n, dict):
        return False
    mag = safe_float(n.get("mag"), default=0.0)
    # Si no existe mag, validamos por componentes no nulas.
    if "mag" not in n:
        return any(abs(safe_float(n.get(k), 0.0)) > 1e-6 for k in ("x", "y", "z"))
    return mag >= 1e-4


def normal_flips(frames: List[Dict[str, Any]], key: str, threshold: float) -> int:
    prev = None
    flips = 0
    for f in frames:
        n = f.get(key)
        if not is_normal_valid(n):
            continue
        if prev is not None:
            d = dot3(prev, n)
            if d is not None and d < threshold:
                flips += 1
        prev = n
    return flips


def infer_name_parts(path: Path) -> Tuple[str, int]:
    m = JSON_NAME_RE.match(path.name)
    if not m:
        return path.stem, 1
    base = m.group("base") or path.stem
    var = int(m.group("var") or 1)
    return base, var


def load_corpus(corpus_path: Optional[Path]) -> Tuple[Dict[str, List[Dict[str, str]]], Dict[str, Any]]:
    by_glosa: Dict[str, List[Dict[str, str]]] = defaultdict(list)
    stats: Dict[str, Any] = {
        "corpus_path": str(corpus_path) if corpus_path else "",
        "corpus_rows": 0,
        "unique_glosas": 0,
        "duplicate_groups": 0,
        "has_bimanual_column": False,
        "columns": [],
    }
    if not corpus_path or not corpus_path.exists():
        return by_glosa, stats

    with open(corpus_path, "r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f, delimiter=";")
        stats["columns"] = reader.fieldnames or []
        stats["has_bimanual_column"] = "Bimanual" in (reader.fieldnames or [])
        for row in reader:
            stats["corpus_rows"] += 1
            glosa = (row.get("GlosaID") or row.get("GlosaIDSugerida") or row.get("Glosa") or "").strip()
            if glosa:
                by_glosa[glosa].append(row)

    stats["unique_glosas"] = len(by_glosa)
    stats["duplicate_groups"] = sum(1 for rows in by_glosa.values() if len(rows) > 1)
    return by_glosa, stats


def audit_one_json(path: Path, corpus_by_glosa: Dict[str, List[Dict[str, str]]], args: argparse.Namespace) -> Tuple[Dict[str, Any], List[Dict[str, Any]], List[float], List[float]]:
    flags: List[Dict[str, Any]] = []
    per_frame_divs: List[float] = []
    contact_confidences: List[float] = []

    base_name, var_index = infer_name_parts(path)
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as e:
        row = {
            "archivo": path.name,
            "ruta": str(path),
            "glosa": base_name,
            "variante": var_index,
            "estado_auditoria": "ERROR_JSON",
            "error": str(e),
        }
        flags.append({"archivo": path.name, "glosa": base_name, "flag": "json_invalido", "detalle": str(e), "severidad": "CRITICA"})
        return row, flags, per_frame_divs, contact_confidences

    meta = data.get("metadata", {}) if isinstance(data, dict) else {}
    frames = data.get("frames", []) if isinstance(data, dict) else []
    if not isinstance(frames, list):
        frames = []

    glosa = meta.get("glosa") or base_name
    formato = meta.get("formato", "DESCONOCIDO")
    total = len(frames)

    local_i = [is_hand_valid(f.get("mano_izquierda")) for f in frames]
    local_d = [is_hand_valid(f.get("mano_derecha")) for f in frames]
    global_i = [is_hand_valid(f.get("mano_izquierda_global")) for f in frames]
    global_d = [is_hand_valid(f.get("mano_derecha_global")) for f in frames]
    normal_i = [is_normal_valid(f.get("normal_palma_izquierda_global")) for f in frames]
    normal_d = [is_normal_valid(f.get("normal_palma_derecha_global")) for f in frames]

    interp_i = [bool(f.get("mano_izquierda_global_interpolada")) for f in frames]
    interp_d = [bool(f.get("mano_derecha_global_interpolada")) for f in frames]

    div_i = [safe_float(f.get("divergencia_muneca_izquierda_global"), -1.0) for f in frames]
    div_d = [safe_float(f.get("divergencia_muneca_derecha_global"), -1.0) for f in frames]
    div_valid_i = [v for v in div_i if v >= 0]
    div_valid_d = [v for v in div_d if v >= 0]
    div_valid_all = div_valid_i + div_valid_d
    per_frame_divs.extend(div_valid_all)

    contact_medible = [bool(f.get("contacto_global_medible")) for f in frames]
    contact_possible = [bool(f.get("posible_contacto_global")) for f in frames]
    contact_conf = [safe_float(f.get("confianza_contacto_global"), 0.0) for f in frames if bool(f.get("posible_contacto_global"))]
    contact_confidences.extend(contact_conf)
    contact_types = Counter((f.get("tipo_contacto_estimado") or "") for f in frames)

    quality_counter = Counter((f.get("calidad_espacial_frame") or "SIN_DATO") for f in frames)
    motif_counter = Counter((f.get("motivo_calidad_espacial_frame") or "SIN_DATO") for f in frames)

    contact_interp_frames = sum(1 for f in frames if f.get("posible_contacto_global") and (f.get("mano_izquierda_global_interpolada") or f.get("mano_derecha_global_interpolada")))
    contact_high_conf = [bool(f.get("posible_contacto_global")) and safe_float(f.get("confianza_contacto_global"), 0.0) >= args.umbral_confianza_contacto for f in frames]

    # Fallback universal sugerido para V5.5: si el global no es confiable para ambas manos o no es V5.5.
    is_v55 = "V5.5" in str(formato).upper() and bool(meta.get("usa_manos_globales", False))
    pct_i_global = pct(sum(global_i), total)
    pct_d_global = pct(sum(global_d), total)
    pct_ambas_global = pct(sum(gi and gd for gi, gd in zip(global_i, global_d)), total)
    pct_norm_i = pct(sum(normal_i), total)
    pct_norm_d = pct(sum(normal_d), total)
    div_p90 = percentile(div_valid_all, 0.90)
    max_div = max(div_valid_all) if div_valid_all else -1.0

    caer_fallback_v54 = False
    fallback_motivos: List[str] = []
    if not is_v55:
        caer_fallback_v54 = True
        fallback_motivos.append("formato_no_v55_global")
    if max(pct_i_global, pct_d_global) < args.min_global_usable_pct:
        caer_fallback_v54 = True
        fallback_motivos.append("cobertura_global_insuficiente")
    if div_p90 >= 0 and div_p90 > args.umbral_divergencia:
        caer_fallback_v54 = True
        fallback_motivos.append("divergencia_p90_alta")
    if pct_norm_i + pct_norm_d > 0 and max(pct_norm_i, pct_norm_d) < args.min_normal_usable_pct:
        fallback_motivos.append("normales_palma_debiles")

    # Flags estructurales.
    def add_flag(flag: str, detalle: str, severidad: str = "MEDIA") -> None:
        flags.append({"archivo": path.name, "glosa": glosa, "flag": flag, "detalle": detalle, "severidad": severidad})

    if is_v55 and sum(global_i) == 0 and sum(global_d) == 0:
        add_flag("sin_global_usable", "0 frames con manos globales", "CRITICA")
    if div_valid_all and pct(sum(v > args.umbral_divergencia for v in div_valid_all), len(div_valid_all)) >= 15:
        add_flag("divergencia_alta_frecuente", f">=15% de divergencias > {args.umbral_divergencia}", "ALTA")
    if sum(contact_possible) > 0 and max_run_bool(contact_possible) < args.min_racha_contacto:
        add_flag("contacto_aislado", f"contacto posible pero racha máxima < {args.min_racha_contacto}", "MEDIA")
    if count_isolated_runs(contact_possible, max_len=2) > 0:
        add_flag("contacto_spikes_aislados", f"{count_isolated_runs(contact_possible, max_len=2)} rachas de 1-2 frames", "MEDIA")
    if sum(local_i[i] and local_d[i] for i in range(total)) > 0 and sum(contact_medible) == 0:
        add_flag("contacto_no_medible_con_manos_locales", "hay manos locales bimanuales pero no contacto global medible", "ALTA")
    flips_i = normal_flips(frames, "normal_palma_izquierda_global", args.flip_dot_threshold)
    flips_d = normal_flips(frames, "normal_palma_derecha_global", args.flip_dot_threshold)
    if flips_i or flips_d:
        add_flag("normales_flips_bruscos", f"izq={flips_i}, der={flips_d}, dot<{args.flip_dot_threshold}", "ALTA")
    if contact_interp_frames:
        add_flag("contacto_con_mano_interpolada", f"{contact_interp_frames} frames de contacto con mano interpolada", "ALTA")
    if max_div > args.umbral_divergencia * 1.5:
        add_flag("posible_freeze_pose_hand", f"divergencia máxima muy alta={max_div:.4f}", "MEDIA")

    corpus_rows = corpus_by_glosa.get(glosa, [])
    expected_video_ids = ",".join([r.get("VideoID", "") for r in corpus_rows[:6]])
    if len(corpus_rows) > 6:
        expected_video_ids += f",...(+{len(corpus_rows)-6})"

    row = {
        "archivo": path.name,
        "ruta": str(path),
        "glosa": glosa,
        "variante": var_index,
        "video_id": meta.get("video_id", ""),
        "formato": formato,
        "estado_auditoria": "OK",
        "calidad_unity": meta.get("calidad_unity", ""),
        "motivo_calidad": meta.get("motivo_calidad", ""),
        "total_frames": total,
        "corpus_variantes_esperadas": len(corpus_rows),
        "corpus_video_ids": expected_video_ids,
        "pct_mano_izq_local": pct(sum(local_i), total),
        "pct_mano_der_local": pct(sum(local_d), total),
        "pct_ambas_local": pct(sum(li and ld for li, ld in zip(local_i, local_d)), total),
        "pct_mano_izq_global": pct_i_global,
        "pct_mano_der_global": pct_d_global,
        "pct_ambas_global": pct_ambas_global,
        "pct_normal_izq_global": pct_norm_i,
        "pct_normal_der_global": pct_norm_d,
        "div_global_p50": percentile(div_valid_all, 0.50),
        "div_global_p75": percentile(div_valid_all, 0.75),
        "div_global_p90": div_p90,
        "div_global_p95": percentile(div_valid_all, 0.95),
        "div_global_max": round(max_div, 4) if max_div >= 0 else -1,
        "interp_izq_frames": sum(interp_i),
        "interp_der_frames": sum(interp_d),
        "contacto_medible_frames": sum(contact_medible),
        "contacto_posible_frames": sum(contact_possible),
        "contacto_high_conf_frames": sum(contact_high_conf),
        "contacto_conf_prom": round(statistics.mean(contact_conf), 4) if contact_conf else 0.0,
        "contacto_conf_max": round(max(contact_conf), 4) if contact_conf else 0.0,
        "contacto_racha_max": max_run_bool(contact_possible),
        "contacto_rachas_aisladas_1_2": count_isolated_runs(contact_possible, max_len=2),
        "contacto_frames_interpolados": contact_interp_frames,
        "tipo_contacto_top": contact_types.most_common(1)[0][0] if contact_types else "",
        "gap_max_mano_izq_local": max_gap_bool(local_i),
        "gap_max_mano_der_local": max_gap_bool(local_d),
        "gap_max_mano_izq_global": max_gap_bool(global_i),
        "gap_max_mano_der_global": max_gap_bool(global_d),
        "gap_max_normal_izq": max_gap_bool(normal_i),
        "gap_max_normal_der": max_gap_bool(normal_d),
        "frames_calidad_ALTA": quality_counter.get("ALTA", 0),
        "frames_calidad_MEDIA": quality_counter.get("MEDIA", 0),
        "frames_calidad_BAJA": quality_counter.get("BAJA", 0),
        "frames_calidad_NO_MEDIBLE": quality_counter.get("NO_MEDIBLE", 0),
        "motivo_calidad_espacial_top": motif_counter.most_common(1)[0][0] if motif_counter else "",
        "normal_flips_izq": flips_i,
        "normal_flips_der": flips_d,
        "bimanual_csv": meta.get("bimanual_csv", ""),
        "bimanual_detectada": meta.get("bimanual_detectada", ""),
        "requiere_ambas_manos_unity": meta.get("requiere_ambas_manos_unity", ""),
        "contacto_global_soportado": meta.get("contacto_global_soportado", meta.get("usa_manos_globales", False)),
        "contacto_global_medible_en_video": meta.get("contacto_global_medible_en_video", sum(contact_medible) > 0),
        "frames_contacto_global_medible_meta": meta.get("frames_contacto_global_medible", ""),
        "caeria_fallback_v54": "SI" if caer_fallback_v54 else "NO",
        "fallback_motivos": "|".join(fallback_motivos),
        "flags_count": len(flags),
        "flags": "|".join([f["flag"] for f in flags]),
        "error": "",
    }
    return row, flags, per_frame_divs, contact_confidences


def write_csv(path: Path, rows: List[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not rows:
        path.write_text("", encoding="utf-8-sig")
        return
    # Stable field order: first row fields + any extras discovered.
    fields: List[str] = list(rows[0].keys())
    for r in rows:
        for k in r.keys():
            if k not in fields:
                fields.append(k)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, delimiter=";")
        writer.writeheader()
        for r in rows:
            writer.writerow(r)


def build_calibration(rows: List[Dict[str, Any]], frame_divs: List[float], contact_confidences: List[float], corpus_stats: Dict[str, Any]) -> Dict[str, Any]:
    div_p90_values = [safe_float(r.get("div_global_p90"), -1) for r in rows if safe_float(r.get("div_global_p90"), -1) >= 0]
    div_p95_values = [safe_float(r.get("div_global_p95"), -1) for r in rows if safe_float(r.get("div_global_p95"), -1) >= 0]
    contact_runs = [int(safe_float(r.get("contacto_racha_max"), 0)) for r in rows]
    high_conf_counts = [int(safe_float(r.get("contacto_high_conf_frames"), 0)) for r in rows]

    return {
        "corpus": corpus_stats,
        "jsons_auditados": len(rows),
        "formatos": Counter(r.get("formato", "") for r in rows),
        "calidades_unity": Counter(r.get("calidad_unity", "") for r in rows),
        "fallback_v54": Counter(r.get("caeria_fallback_v54", "") for r in rows),
        "divergencia_frame": {
            "count": len(frame_divs),
            "p50": percentile(frame_divs, 0.50),
            "p75": percentile(frame_divs, 0.75),
            "p90": percentile(frame_divs, 0.90),
            "p95": percentile(frame_divs, 0.95),
            "p99": percentile(frame_divs, 0.99),
            "max": round(max(frame_divs), 4) if frame_divs else -1,
        },
        "divergencia_por_json_p90": {
            "count": len(div_p90_values),
            "p50": percentile(div_p90_values, 0.50),
            "p75": percentile(div_p90_values, 0.75),
            "p90": percentile(div_p90_values, 0.90),
            "p95": percentile(div_p90_values, 0.95),
            "max": round(max(div_p90_values), 4) if div_p90_values else -1,
        },
        "divergencia_por_json_p95": {
            "count": len(div_p95_values),
            "p50": percentile(div_p95_values, 0.50),
            "p75": percentile(div_p95_values, 0.75),
            "p90": percentile(div_p95_values, 0.90),
            "p95": percentile(div_p95_values, 0.95),
            "max": round(max(div_p95_values), 4) if div_p95_values else -1,
        },
        "confianza_contacto_frames": {
            "count": len(contact_confidences),
            "p50": percentile(contact_confidences, 0.50),
            "p75": percentile(contact_confidences, 0.75),
            "p90": percentile(contact_confidences, 0.90),
            "p95": percentile(contact_confidences, 0.95),
            "max": round(max(contact_confidences), 4) if contact_confidences else -1,
        },
        "rachas_contacto_por_json": {
            "p50": percentile(contact_runs, 0.50),
            "p75": percentile(contact_runs, 0.75),
            "p90": percentile(contact_runs, 0.90),
            "p95": percentile(contact_runs, 0.95),
            "max": max(contact_runs) if contact_runs else 0,
        },
        "sugerencias_motor_iniciales": {
            "umbralDivergenciaMunecaGlobalV55": "usar p90/p95 real; candidato conservador = min(0.35, p90_frame si el corpus completo es sano)",
            "umbralConfianzaContactoGlobalV55": "mantener 0.75 si las confianzas son discretas 0.8/0.4; recalibrar si el generador produce valores continuos",
            "minimoFramesConsecutivosContacto": "max(3, p50 de rachas válidas en glosas con contacto)",
            "toleranciaInterpolacionDuranteContacto": "0 frames para contacto fuerte; permitir solo en contacto_cercano si racha estable",
            "fallbackV54": "activar si no es V5.5, global usable bajo, o divergencia p90 supera umbral calibrado",
        },
        "advertencias": [
            "Si jsons_auditados es pequeño, no usar estos umbrales como definitivos.",
            "La columna Bimanual no existe en el corpus actual; la bimanualidad depende de detección dinámica o de metadata externa.",
        ],
    }


def write_markdown(path: Path, rows: List[Dict[str, Any]], flags: List[Dict[str, Any]], calibration: Dict[str, Any]) -> None:
    total = len(rows)
    flags_by_sev = Counter(f.get("severidad", "") for f in flags)
    fallback = Counter(r.get("caeria_fallback_v54", "") for r in rows)
    top_flags = Counter(f.get("flag", "") for f in flags).most_common(15)
    worst_div = sorted(rows, key=lambda r: safe_float(r.get("div_global_p95"), -1), reverse=True)[:10]
    worst_global = sorted(rows, key=lambda r: (safe_float(r.get("pct_ambas_global"), 0), safe_float(r.get("pct_mano_izq_global"), 0)+safe_float(r.get("pct_mano_der_global"), 0)))[:10]
    contacts = sorted([r for r in rows if int(safe_float(r.get("contacto_posible_frames"), 0)) > 0], key=lambda r: safe_float(r.get("contacto_racha_max"), 0), reverse=True)[:10]

    lines: List[str] = []
    lines.append("# Auditoría V.I.T.A. V5.5_GLOBAL\n")
    lines.append("## Resumen\n")
    lines.append(f"- JSON auditados: **{total}**")
    lines.append(f"- Flags totales: **{len(flags)}**")
    lines.append(f"- Severidades: {dict(flags_by_sev)}")
    lines.append(f"- Caerían a fallback V5.4: {dict(fallback)}")
    lines.append(f"- Corpus filas: {calibration.get('corpus', {}).get('corpus_rows', 0)}")
    lines.append(f"- Glosas únicas en corpus: {calibration.get('corpus', {}).get('unique_glosas', 0)}")
    lines.append(f"- Corpus tiene columna Bimanual: {calibration.get('corpus', {}).get('has_bimanual_column', False)}")
    lines.append("\n## Distribución de divergencia\n")
    lines.append("```json")
    lines.append(json.dumps(calibration.get("divergencia_frame", {}), ensure_ascii=False, indent=2))
    lines.append("```")
    lines.append("\n## Flags más comunes\n")
    if top_flags:
        for flag, count in top_flags:
            lines.append(f"- {flag}: {count}")
    else:
        lines.append("- Sin flags.")

    def table(title: str, items: List[Dict[str, Any]], cols: List[str]) -> None:
        lines.append(f"\n## {title}\n")
        if not items:
            lines.append("Sin datos.")
            return
        lines.append("| " + " | ".join(cols) + " |")
        lines.append("|" + "|".join(["---"] * len(cols)) + "|")
        for r in items:
            lines.append("| " + " | ".join(str(r.get(c, "")) for c in cols) + " |")

    table("Peor divergencia p95", worst_div, ["archivo", "glosa", "calidad_unity", "div_global_p95", "div_global_max", "caeria_fallback_v54", "flags"])
    table("Menor cobertura global bimanual", worst_global, ["archivo", "glosa", "pct_ambas_global", "pct_mano_izq_global", "pct_mano_der_global", "calidad_unity", "flags"])
    table("Contactos más largos", contacts, ["archivo", "glosa", "contacto_posible_frames", "contacto_racha_max", "contacto_conf_prom", "tipo_contacto_top", "contacto_frames_interpolados"])

    lines.append("\n## Política universal recomendada para el motor\n")
    lines.append("1. Usar mano global solo si existe, no está interpolada durante contacto fuerte y su divergencia está bajo el umbral calibrado.")
    lines.append("2. Usar normal global solo si la normal es válida y no tiene flips bruscos en una ventana temporal corta.")
    lines.append("3. Activar contacto solo si hay confianza suficiente y racha consecutiva mínima; ignorar spikes de 1-2 frames.")
    lines.append("4. Caer a fallback local/V5.4 si el JSON no es V5.5_GLOBAL o si la cobertura/divergencia global no supera criterios universales.")
    lines.append("5. No crear reglas por glosa; si falta información lingüística, agregar metadata externa, no hardcode en Unity.")
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Auditoría batch V.I.T.A. V5.5_GLOBAL")
    parser.add_argument("--json_dir", required=True, help="Directorio con JSON del glosario")
    parser.add_argument("--corpus", default="", help="Ruta opcional a corpus_conadis_unity_relevantes.csv")
    parser.add_argument("--out_dir", default="auditoria_v55_global", help="Directorio de salida")
    parser.add_argument("--umbral_divergencia", type=float, default=DEFAULT_DIVERGENCIA_ALTA)
    parser.add_argument("--umbral_confianza_contacto", type=float, default=DEFAULT_CONFIANZA_CONTACTO)
    parser.add_argument("--min_racha_contacto", type=int, default=DEFAULT_MIN_RACHA_CONTACTO)
    parser.add_argument("--min_global_usable_pct", type=float, default=DEFAULT_MIN_GLOBAL_USABLE_PCT)
    parser.add_argument("--min_normal_usable_pct", type=float, default=DEFAULT_MIN_NORMAL_USABLE_PCT)
    parser.add_argument("--flip_dot_threshold", type=float, default=DEFAULT_FLIP_DOT_THRESHOLD)
    parser.add_argument("--recursive", action="store_true", help="Buscar JSON recursivamente")
    args = parser.parse_args()

    json_dir = Path(args.json_dir)
    out_dir = Path(args.out_dir)
    corpus_path = Path(args.corpus) if args.corpus else None

    if not json_dir.exists():
        raise SystemExit(f"No existe --json_dir: {json_dir}")

    corpus_by_glosa, corpus_stats = load_corpus(corpus_path)

    pattern = "**/*.json" if args.recursive else "*.json"
    json_files = sorted(p for p in json_dir.glob(pattern) if p.is_file() and not p.name.startswith("audit_"))
    if not json_files:
        raise SystemExit(f"No encontré JSON en: {json_dir}")

    rows: List[Dict[str, Any]] = []
    all_flags: List[Dict[str, Any]] = []
    all_divs: List[float] = []
    all_conf: List[float] = []

    for path in json_files:
        row, flags, divs, conf = audit_one_json(path, corpus_by_glosa, args)
        rows.append(row)
        all_flags.extend(flags)
        all_divs.extend(divs)
        all_conf.extend(conf)

    calibration = build_calibration(rows, all_divs, all_conf, corpus_stats)

    out_dir.mkdir(parents=True, exist_ok=True)
    write_csv(out_dir / "audit_glosario_v55_resumen.csv", rows)
    write_csv(out_dir / "audit_glosario_v55_flags.csv", all_flags)
    (out_dir / "audit_glosario_v55_calibracion.json").write_text(json.dumps(calibration, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    write_markdown(out_dir / "audit_glosario_v55_resumen.md", rows, all_flags, calibration)

    print("✅ Auditoría completada")
    print(f"JSON auditados: {len(rows)}")
    print(f"Flags: {len(all_flags)}")
    print(f"Salida: {out_dir}")
    print("Archivos:")
    for name in ["audit_glosario_v55_resumen.csv", "audit_glosario_v55_flags.csv", "audit_glosario_v55_calibracion.json", "audit_glosario_v55_resumen.md"]:
        print(f"- {out_dir / name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
