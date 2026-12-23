#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Auditoría batch V.I.T.A. V5.7.1_GLOBAL_CONTACT_PAIR_PRESERVING / V5.7 / V5.6 / V5.5

Objetivo:
- Evaluar todo el glosario JSON antes de integrar manos globales al motor principal.
- Detectar problemas estructurales de datos sin usar reglas por glosa.
- Calibrar umbrales universales a partir de la distribución real del corpus.

Uso típico:
python auditoria_glosario_vita_v57_1.py \
  --json_dir Dataset_VITA_JSON_V5_7_1_GLOBAL_CONTACT_PAIR_PRESERVING_MUESTRA300 \
  --corpus corpus_conadis_unity_relevantes.csv \
  --out_dir auditoria_v57_1_muestra300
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


def audit_one_json(path: Path, corpus_by_glosa: Dict[str, List[Dict[str, str]]], args: argparse.Namespace) -> Tuple[Dict[str, Any], List[Dict[str, Any]], List[float], List[float], List[float]]:
    flags: List[Dict[str, Any]] = []
    per_frame_divs_observadas: List[float] = []
    per_frame_divs_finales: List[float] = []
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
        return row, flags, per_frame_divs_observadas, per_frame_divs_finales, contact_confidences

    meta = data.get("metadata", {}) if isinstance(data, dict) else {}
    frames = data.get("frames", []) if isinstance(data, dict) else []
    if not isinstance(frames, list):
        frames = []

    glosa = meta.get("glosa") or base_name
    formato = meta.get("formato", "DESCONOCIDO")
    formato_upper = str(formato).upper()
    is_global_supported = (
        ("V5.5" in formato_upper or "V5.6" in formato_upper or "V5.7" in formato_upper or "V5.7.1" in formato_upper)
        and bool(meta.get("usa_manos_globales", False))
    )
    is_v56 = "V5.6" in formato_upper
    is_v57 = "V5.7" in formato_upper
    is_v571 = "V5.7.1" in formato_upper
    total = len(frames)

    local_i = [is_hand_valid(f.get("mano_izquierda")) for f in frames]
    local_d = [is_hand_valid(f.get("mano_derecha")) for f in frames]
    global_i = [is_hand_valid(f.get("mano_izquierda_global")) for f in frames]
    global_d = [is_hand_valid(f.get("mano_derecha_global")) for f in frames]
    normal_i = [is_normal_valid(f.get("normal_palma_izquierda_global")) for f in frames]
    normal_d = [is_normal_valid(f.get("normal_palma_derecha_global")) for f in frames]

    interp_i = [bool(f.get("mano_izquierda_global_interpolada")) for f in frames]
    interp_d = [bool(f.get("mano_derecha_global_interpolada")) for f in frames]

    div_final_i = [safe_float(f.get("divergencia_muneca_izquierda_global"), -1.0) for f in frames]
    div_final_d = [safe_float(f.get("divergencia_muneca_derecha_global"), -1.0) for f in frames]
    div_obs_i = [safe_float(f.get("divergencia_muneca_izquierda_global_observada", f.get("divergencia_muneca_izquierda_global")), -1.0) for f in frames]
    div_obs_d = [safe_float(f.get("divergencia_muneca_derecha_global_observada", f.get("divergencia_muneca_derecha_global")), -1.0) for f in frames]
    div_final_valid_all = [v for v in (div_final_i + div_final_d) if v >= 0]
    div_obs_valid_all = [v for v in (div_obs_i + div_obs_d) if v >= 0]
    per_frame_divs_finales.extend(div_final_valid_all)
    per_frame_divs_observadas.extend(div_obs_valid_all)

    contact_medible = [bool(f.get("contacto_global_medible")) for f in frames]
    contact_candidate = [bool(f.get("contacto_global_candidato", f.get("posible_contacto_global"))) for f in frames]
    contact_validated = [bool(f.get("posible_contacto_global")) for f in frames]
    contact_observado = [bool(f.get("contacto_observado_candidato", False)) for f in frames]
    contact_observado_estable = [bool(f.get("contacto_observado_estable", False)) for f in frames]
    contact_anchored = [bool(f.get("contacto_anchored_candidato", False)) for f in frames]
    contact_blended = [bool(f.get("contacto_blended_candidato", f.get("contacto_global_candidato", f.get("posible_contacto_global")))) for f in frames]
    contact_lost_by_anchoring = [bool(f.get("contacto_perdido_por_anchoring", False)) for f in frames]
    contact_moderate_div = [bool(f.get("contacto_validado_con_divergencia_moderada", False)) for f in frames]
    pair_mode = [bool(f.get("usa_pair_contact_preserving", False)) for f in frames]
    contact_pair = [bool(f.get("contacto_pair_candidato", False)) for f in frames]
    contact_pair_preserved = [bool(f.get("contacto_preservado_por_pair_mode", False)) for f in frames]
    contact_pair_recovered = [bool(f.get("contacto_recuperado_por_pair_mode", False)) for f in frames]
    contact_candidate_conf = [safe_float(f.get("confianza_contacto_candidato", f.get("confianza_contacto_global")), 0.0) for f in frames if bool(f.get("contacto_global_candidato", f.get("posible_contacto_global")))]
    contact_pair_conf = [safe_float(f.get("confianza_contacto_pair"), 0.0) for f in frames if bool(f.get("contacto_pair_candidato", False))]
    contact_conf = [safe_float(f.get("confianza_contacto_global"), 0.0) for f in frames if bool(f.get("posible_contacto_global"))]
    contact_confidences.extend(contact_conf)
    contact_lost_by_anchoring_frames = sum(contact_lost_by_anchoring)
    contact_pair_recovered_frames = sum(contact_pair_recovered)
    contact_no_recovered_by_pair_frames = max(0, contact_lost_by_anchoring_frames - contact_pair_recovered_frames)
    contact_observed_base_frames = max(sum(contact_observado_estable), sum(contact_observado), 1)
    ratio_lost_no_recovered_vs_observed = pct(contact_no_recovered_by_pair_frames, contact_observed_base_frames)
    contact_types = Counter((f.get("tipo_contacto_estimado") or "") for f in frames)
    contact_candidate_types = Counter((f.get("tipo_contacto_candidato") or "") for f in frames)
    contact_pair_types = Counter((f.get("tipo_contacto_pair") or "") for f in frames)
    discard_counter = Counter((f.get("contacto_descartado_por") or "") for f in frames if f.get("contacto_descartado_por"))
    invalid_final_contact_type_frames = [
        f for f in frames
        if bool(f.get("posible_contacto_global")) and str(f.get("tipo_contacto_estimado", "")).strip().lower() in ("ninguno", "no_medible", "")
    ]
    observado_no_blended = [
        f for f in frames
        if (
            bool(f.get("contacto_observado_candidato", False))
            and not bool(f.get("contacto_blended_candidato", f.get("contacto_global_candidato", False)))
            and not bool(f.get("contacto_pair_candidato", False))
            and not bool(f.get("contacto_recuperado_por_pair_mode", False))
            and not bool(f.get("posible_contacto_global", False))
        )
    ]

    pesos_anchoring = [
        safe_float(f.get(k), -1.0)
        for f in frames
        for k in ("peso_anchoring_izquierda", "peso_anchoring_derecha")
        if safe_float(f.get(k), -1.0) >= 0
    ]
    pesos_anchoring_izq = [safe_float(f.get("peso_anchoring_izquierda"), -1.0) for f in frames if safe_float(f.get("peso_anchoring_izquierda"), -1.0) >= 0]
    pesos_anchoring_der = [safe_float(f.get("peso_anchoring_derecha"), -1.0) for f in frames if safe_float(f.get("peso_anchoring_derecha"), -1.0) >= 0]
    pesos_extremos = [p for p in pesos_anchoring if p <= 0.10 or p >= 0.90]
    pesos_pair = [safe_float(f.get("peso_pair_anchor"), -1.0) for f in frames if safe_float(f.get("peso_pair_anchor"), -1.0) >= 0]

    normal_stable_i = [bool(f.get("normal_palma_izquierda_global_estable", is_normal_valid(f.get("normal_palma_izquierda_global")))) for f in frames]
    normal_stable_d = [bool(f.get("normal_palma_derecha_global_estable", is_normal_valid(f.get("normal_palma_derecha_global")))) for f in frames]
    corrected_flips_i = sum(1 for f in frames if bool(f.get("normal_palma_izquierda_global_flip_corregido")))
    corrected_flips_d = sum(1 for f in frames if bool(f.get("normal_palma_derecha_global_flip_corregido")))

    quality_counter = Counter((f.get("calidad_espacial_frame") or "SIN_DATO") for f in frames)
    motif_counter = Counter((f.get("motivo_calidad_espacial_frame") or "SIN_DATO") for f in frames)

    contact_interp_frames = sum(1 for f in frames if bool(f.get("contacto_global_candidato", f.get("posible_contacto_global"))) and (f.get("mano_izquierda_global_interpolada") or f.get("mano_derecha_global_interpolada")))
    contact_interp_validated_frames = sum(1 for f in frames if bool(f.get("posible_contacto_global")) and (f.get("mano_izquierda_global_interpolada") or f.get("mano_derecha_global_interpolada")))
    contact_interp_discarded_frames = max(0, contact_interp_frames - contact_interp_validated_frames)
    contact_high_conf = [bool(f.get("posible_contacto_global")) and safe_float(f.get("confianza_contacto_global"), 0.0) >= args.umbral_confianza_contacto for f in frames]
    contact_validated_frames = sum(contact_validated)
    ratio_contacto_interpolado_vs_validado = round(contact_interp_validated_frames / max(1, contact_validated_frames), 4)

    # Fallback universal sugerido: si el global no es confiable o no es un formato global soportado.
    pct_i_global = pct(sum(global_i), total)
    pct_d_global = pct(sum(global_d), total)
    pct_ambas_global = pct(sum(gi and gd for gi, gd in zip(global_i, global_d)), total)
    pct_norm_i = pct(sum(normal_i), total)
    pct_norm_d = pct(sum(normal_d), total)
    div_obs_p90 = percentile(div_obs_valid_all, 0.90)
    div_final_p90 = percentile(div_final_valid_all, 0.90)
    max_div_obs = max(div_obs_valid_all) if div_obs_valid_all else -1.0
    max_div_final = max(div_final_valid_all) if div_final_valid_all else -1.0
    max_div = max_div_obs
    final_corrigio = (is_v56 or is_v57) and div_obs_p90 >= 0 and div_final_p90 >= 0 and (div_obs_p90 - div_final_p90) > 0.05

    caer_fallback_v54 = False
    fallback_motivos: List[str] = []
    if not is_global_supported:
        caer_fallback_v54 = True
        fallback_motivos.append("formato_no_global_supported")
    if max(pct_i_global, pct_d_global) < args.min_global_usable_pct:
        caer_fallback_v54 = True
        fallback_motivos.append("cobertura_global_insuficiente")
    if div_obs_p90 >= 0 and div_obs_p90 > args.umbral_divergencia:
        caer_fallback_v54 = True
        fallback_motivos.append("divergencia_observada_p90_alta")
    if pct_norm_i + pct_norm_d > 0 and max(pct_norm_i, pct_norm_d) < args.min_normal_usable_pct:
        fallback_motivos.append("normales_palma_debiles")

    # Flags estructurales.
    def add_flag(flag: str, detalle: str, severidad: str = "MEDIA") -> None:
        flags.append({"archivo": path.name, "glosa": glosa, "flag": flag, "detalle": detalle, "severidad": severidad})

    if is_global_supported and sum(global_i) == 0 and sum(global_d) == 0:
        add_flag("sin_global_usable", "0 frames con manos globales", "CRITICA")
    if div_obs_valid_all and pct(sum(v > args.umbral_divergencia for v in div_obs_valid_all), len(div_obs_valid_all)) >= 15:
        add_flag("divergencia_alta_frecuente", f">=15% de divergencias observadas > {args.umbral_divergencia}", "ALTA")
    if sum(contact_candidate) > 0 and max_run_bool(contact_candidate) < args.min_racha_contacto:
        add_flag("contacto_aislado", f"contacto posible pero racha máxima < {args.min_racha_contacto}", "MEDIA")
    if count_isolated_runs(contact_candidate, max_len=2) > 0:
        add_flag("contacto_spikes_aislados", f"{count_isolated_runs(contact_candidate, max_len=2)} rachas candidatas de 1-2 frames", "MEDIA")
    if sum(local_i[i] and local_d[i] for i in range(total)) > 0 and sum(contact_medible) == 0:
        add_flag("contacto_no_medible_con_manos_locales", "hay manos locales bimanuales pero no contacto global medible", "ALTA")
    flips_i = normal_flips(frames, "normal_palma_izquierda_global", args.flip_dot_threshold)
    flips_d = normal_flips(frames, "normal_palma_derecha_global", args.flip_dot_threshold)
    if flips_i or flips_d:
        add_flag("normales_flips_bruscos", f"izq={flips_i}, der={flips_d}, dot<{args.flip_dot_threshold}", "ALTA")
    if final_corrigio:
        add_flag("divergencia_final_corregida", f"p90 observada={div_obs_p90:.4f}, p90 final/blended={div_final_p90:.4f}", "INFO")
    if contact_interp_validated_frames:
        severidad_interp = "ALTA" if ratio_contacto_interpolado_vs_validado >= 0.50 else "MEDIA"
        add_flag(
            "contacto_interpolado_validado",
            f"{contact_interp_validated_frames}/{contact_validated_frames} frames de contacto final validado usan mano interpolada",
            severidad_interp,
        )
    elif contact_interp_frames:
        severidad_interp = "INFO" if contact_validated_frames == 0 else "MEDIA"
        add_flag(
            "contacto_interpolado_descartado",
            f"{contact_interp_discarded_frames} frames de contacto candidato con mano interpolada no entraron al contacto final",
            severidad_interp,
        )
    if max_div > args.umbral_divergencia * 1.5:
        add_flag("posible_freeze_pose_hand", f"divergencia observada maxima muy alta={max_div:.4f}", "MEDIA")
    if contact_lost_by_anchoring_frames > 0 and contact_no_recovered_by_pair_frames == 0:
        add_flag(
            "contacto_perdido_por_anchoring_recuperado_por_pair_mode",
            f"perdido_por_anchoring={contact_lost_by_anchoring_frames}, recuperado_por_pair={contact_pair_recovered_frames}",
            "INFO",
        )
    elif contact_no_recovered_by_pair_frames >= 3 or ratio_lost_no_recovered_vs_observed >= 15.0:
        add_flag(
            "contacto_perdido_por_anchoring_frecuente",
            f"no_recuperado_por_pair={contact_no_recovered_by_pair_frames}, perdido_total={contact_lost_by_anchoring_frames}, ratio_observado={ratio_lost_no_recovered_vs_observed}%",
            "ALTA",
        )
    if pesos_anchoring and pct(len(pesos_extremos), len(pesos_anchoring)) >= 15.0:
        add_flag("peso_anchoring_extremo_frecuente", f"{len(pesos_extremos)}/{len(pesos_anchoring)} pesos <=0.10 o >=0.90", "MEDIA")
    if len(observado_no_blended) >= 3:
        add_flag("contacto_observado_no_recuperado_en_blend", f"{len(observado_no_blended)} frames con contacto observado sin candidato blended", "ALTA")
    if invalid_final_contact_type_frames:
        add_flag("contacto_final_tipo_invalido", f"{len(invalid_final_contact_type_frames)} frames finales con tipo ninguno/no_medible", "CRITICA")
    if sum(pair_mode) > 0 and contact_pair_recovered_frames == 0 and contact_lost_by_anchoring_frames > 0:
        add_flag("pair_contact_preserving_sin_recuperacion", f"pair_frames={sum(pair_mode)}, perdido_por_anchoring={contact_lost_by_anchoring_frames}", "ALTA")
    if contact_pair_recovered_frames > 0:
        add_flag("contacto_recuperado_por_pair_mode", f"{contact_pair_recovered_frames} frames", "INFO")

    corpus_rows = corpus_by_glosa.get(glosa, [])
    expected_video_ids = ",".join([r.get("VideoID", "") for r in corpus_rows[:6]])
    if len(corpus_rows) > 6:
        expected_video_ids += f",...(+{len(corpus_rows)-6})"

    estados_izq = Counter((f.get("estado_mano_izquierda_global") or "") for f in frames)
    estados_der = Counter((f.get("estado_mano_derecha_global") or "") for f in frames)
    pct_obs_i = pct(sum(is_hand_valid(f.get("mano_izquierda_global_observada")) for f in frames), total)
    pct_obs_d = pct(sum(is_hand_valid(f.get("mano_derecha_global_observada")) for f in frames), total)
    pct_anchor_i = pct(sum(is_hand_valid(f.get("mano_izquierda_global_pose_anchored", f.get("mano_izquierda_global"))) for f in frames), total)
    pct_anchor_d = pct(sum(is_hand_valid(f.get("mano_derecha_global_pose_anchored", f.get("mano_derecha_global"))) for f in frames), total)
    pct_blended_i = pct(sum(is_hand_valid(f.get("mano_izquierda_global_blended", f.get("mano_izquierda_global"))) for f in frames), total)
    pct_blended_d = pct(sum(is_hand_valid(f.get("mano_derecha_global_blended", f.get("mano_derecha_global"))) for f in frames), total)

    row = {
        "archivo": path.name,
        "ruta": str(path),
        "glosa": glosa,
        "variante": var_index,
        "video_id": meta.get("video_id", ""),
        "formato": formato,
        "version_generador": meta.get("version_generador", ""),
        "usa_pose_anchored_hands": meta.get("usa_pose_anchored_hands", False),
        "usa_contact_aware_blending": meta.get("usa_contact_aware_blending", False),
        "exporta_global_blended": meta.get("exporta_global_blended", False),
        "usa_pair_contact_preserving": meta.get("usa_pair_contact_preserving", False),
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
        "pct_mano_izq_global_observada": meta.get("pct_mano_izq_global_observada", pct_obs_i),
        "pct_mano_der_global_observada": meta.get("pct_mano_der_global_observada", pct_obs_d),
        "pct_mano_izq_global_anchored": meta.get("pct_mano_izq_global_anchored", pct_anchor_i),
        "pct_mano_der_global_anchored": meta.get("pct_mano_der_global_anchored", pct_anchor_d),
        "pct_mano_izq_global_blended": meta.get("pct_mano_izq_global_blended", pct_blended_i),
        "pct_mano_der_global_blended": meta.get("pct_mano_der_global_blended", pct_blended_d),
        "peso_anchoring_prom_izq": meta.get("peso_anchoring_prom_izq", round(statistics.mean(pesos_anchoring_izq), 4) if pesos_anchoring_izq else 0.0),
        "peso_anchoring_prom_der": meta.get("peso_anchoring_prom_der", round(statistics.mean(pesos_anchoring_der), 4) if pesos_anchoring_der else 0.0),
        "peso_pair_anchor_prom": meta.get("peso_pair_anchor_prom", round(statistics.mean(pesos_pair), 4) if pesos_pair else 0.0),
        "pct_normal_izq_global": pct_norm_i,
        "pct_normal_der_global": pct_norm_d,
        "div_observada_p50": percentile(div_obs_valid_all, 0.50),
        "div_observada_p75": percentile(div_obs_valid_all, 0.75),
        "div_observada_p90": div_obs_p90,
        "div_observada_p95": percentile(div_obs_valid_all, 0.95),
        "div_observada_max": round(max_div_obs, 4) if max_div_obs >= 0 else -1,
        "div_final_p50": percentile(div_final_valid_all, 0.50),
        "div_final_p75": percentile(div_final_valid_all, 0.75),
        "div_final_p90": div_final_p90,
        "div_final_p95": percentile(div_final_valid_all, 0.95),
        "div_final_max": round(max_div_final, 4) if max_div_final >= 0 else -1,
        "divergencia_final_corregida": "SI" if final_corrigio else "NO",
        "divergencia_anchored_corregida": "SI" if final_corrigio else "NO",
        "div_global_p50": percentile(div_obs_valid_all, 0.50),
        "div_global_p75": percentile(div_obs_valid_all, 0.75),
        "div_global_p90": div_obs_p90,
        "div_global_p95": percentile(div_obs_valid_all, 0.95),
        "div_global_max": round(max_div_obs, 4) if max_div_obs >= 0 else -1,
        "interp_izq_frames": sum(interp_i),
        "interp_der_frames": sum(interp_d),
        "contacto_medible_frames": sum(contact_medible),
        "contacto_observado_candidato_frames": sum(contact_observado),
        "contacto_observado_estable_frames": sum(contact_observado_estable),
        "contacto_anchored_candidato_frames": sum(contact_anchored),
        "contacto_blended_candidato_frames": sum(contact_blended),
        "contacto_pair_candidato_frames": sum(contact_pair),
        "contacto_candidato_frames": sum(contact_candidate),
        "contacto_validado_frames": sum(contact_validated),
        "contacto_perdido_por_anchoring_frames": contact_lost_by_anchoring_frames,
        "contacto_no_recuperado_por_pair_mode_frames": contact_no_recovered_by_pair_frames,
        "contacto_preservado_por_pair_mode_frames": sum(contact_pair_preserved),
        "contacto_recuperado_por_pair_mode_frames": contact_pair_recovered_frames,
        "contacto_validado_con_divergencia_moderada_frames": sum(contact_moderate_div),
        "contacto_validado_pct": pct(sum(contact_validated), total),
        "contacto_posible_frames": sum(contact_validated),
        "contacto_high_conf_frames": sum(contact_high_conf),
        "contacto_candidato_conf_prom": round(statistics.mean(contact_candidate_conf), 4) if contact_candidate_conf else 0.0,
        "contacto_pair_conf_prom": round(statistics.mean(contact_pair_conf), 4) if contact_pair_conf else 0.0,
        "contacto_conf_prom": round(statistics.mean(contact_conf), 4) if contact_conf else 0.0,
        "contacto_conf_max": round(max(contact_conf), 4) if contact_conf else 0.0,
        "contacto_racha_max": max_run_bool(contact_validated),
        "contacto_candidato_racha_max": max_run_bool(contact_candidate),
        "contacto_rachas_aisladas_1_2": count_isolated_runs(contact_candidate, max_len=2),
        "contacto_frames_interpolados": contact_interp_frames,
        "ratio_contacto_interpolado_vs_validado": ratio_contacto_interpolado_vs_validado,
        "contacto_interpolado_validado_estimado": contact_interp_validated_frames,
        "tipo_contacto_top": contact_types.most_common(1)[0][0] if contact_types else "",
        "tipo_contacto_candidato_top": contact_candidate_types.most_common(1)[0][0] if contact_candidate_types else "",
        "tipo_contacto_pair_top": contact_pair_types.most_common(1)[0][0] if contact_pair_types else "",
        "contacto_descartado_racha_insuficiente": discard_counter.get("racha_insuficiente", 0),
        "contacto_descartado_mano_interpolada": discard_counter.get("mano_interpolada", 0),
        "contacto_descartado_divergencia_observada_alta": discard_counter.get("divergencia_observada_alta", 0),
        "contacto_descartado_divergencia_extrema": discard_counter.get("divergencia_observada_extrema", 0),
        "contacto_descartado_normal_inestable": discard_counter.get("normal_inestable", 0),
        "contacto_final_tipo_invalido_frames": len(invalid_final_contact_type_frames),
        "contacto_observado_no_recuperado_en_blend_frames": len(observado_no_blended),
        "peso_anchoring_extremo_pct": pct(len(pesos_extremos), len(pesos_anchoring)),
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
        "pct_normales_estables_izq": meta.get("pct_normales_estables_izq", pct(sum(normal_stable_i), total)),
        "pct_normales_estables_der": meta.get("pct_normales_estables_der", pct(sum(normal_stable_d), total)),
        "normales_flips_corregidos_izq": meta.get("normales_flips_corregidos_izq", corrected_flips_i),
        "normales_flips_corregidos_der": meta.get("normales_flips_corregidos_der", corrected_flips_d),
        "perdida_raw_hand_missing_izq": meta.get("perdida_raw_hand_missing_izq", estados_izq.get("raw_hand_missing", 0)),
        "perdida_raw_hand_missing_der": meta.get("perdida_raw_hand_missing_der", estados_der.get("raw_hand_missing", 0)),
        "perdida_pose_missing_izq": meta.get("perdida_pose_missing_izq", estados_izq.get("pose_missing", 0)),
        "perdida_pose_missing_der": meta.get("perdida_pose_missing_der", estados_der.get("pose_missing", 0)),
        "perdida_local_hand_rejected_izq": meta.get("perdida_local_hand_rejected_izq", estados_izq.get("local_hand_rejected", 0)),
        "perdida_local_hand_rejected_der": meta.get("perdida_local_hand_rejected_der", estados_der.get("local_hand_rejected", 0)),
        "perdida_global_no_calculable_izq": meta.get("perdida_global_no_calculable_izq", estados_izq.get("global_no_calculable", 0)),
        "perdida_global_no_calculable_der": meta.get("perdida_global_no_calculable_der", estados_der.get("global_no_calculable", 0)),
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
    return row, flags, per_frame_divs_observadas, per_frame_divs_finales, contact_confidences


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


def build_calibration(rows: List[Dict[str, Any]], frame_divs_observadas: List[float], frame_divs_finales: List[float], contact_confidences: List[float], corpus_stats: Dict[str, Any]) -> Dict[str, Any]:
    div_p90_values = [safe_float(r.get("div_observada_p90"), -1) for r in rows if safe_float(r.get("div_observada_p90"), -1) >= 0]
    div_p95_values = [safe_float(r.get("div_observada_p95"), -1) for r in rows if safe_float(r.get("div_observada_p95"), -1) >= 0]
    div_final_p90_values = [safe_float(r.get("div_final_p90"), -1) for r in rows if safe_float(r.get("div_final_p90"), -1) >= 0]
    pesos_izq = [safe_float(r.get("peso_anchoring_prom_izq"), -1) for r in rows if safe_float(r.get("peso_anchoring_prom_izq"), -1) >= 0]
    pesos_der = [safe_float(r.get("peso_anchoring_prom_der"), -1) for r in rows if safe_float(r.get("peso_anchoring_prom_der"), -1) >= 0]
    pesos_all = pesos_izq + pesos_der
    pesos_pair = [safe_float(r.get("peso_pair_anchor_prom"), -1) for r in rows if safe_float(r.get("peso_pair_anchor_prom"), -1) >= 0]
    contacto_observado = [int(safe_float(r.get("contacto_observado_candidato_frames"), 0)) for r in rows]
    contacto_observado_estable = [int(safe_float(r.get("contacto_observado_estable_frames"), 0)) for r in rows]
    contacto_anchored = [int(safe_float(r.get("contacto_anchored_candidato_frames"), 0)) for r in rows]
    contacto_blended = [int(safe_float(r.get("contacto_blended_candidato_frames"), 0)) for r in rows]
    contacto_pair = [int(safe_float(r.get("contacto_pair_candidato_frames"), 0)) for r in rows]
    contacto_pair_preservado = [int(safe_float(r.get("contacto_preservado_por_pair_mode_frames"), 0)) for r in rows]
    contacto_pair_recuperado = [int(safe_float(r.get("contacto_recuperado_por_pair_mode_frames"), 0)) for r in rows]
    contacto_pair_no_recuperado = [int(safe_float(r.get("contacto_no_recuperado_por_pair_mode_frames"), 0)) for r in rows]
    contacto_candidato = [int(safe_float(r.get("contacto_candidato_frames"), 0)) for r in rows]
    contacto_validado = [int(safe_float(r.get("contacto_validado_frames"), 0)) for r in rows]
    contacto_interpolado_validado = [int(safe_float(r.get("contacto_interpolado_validado_estimado"), 0)) for r in rows]
    ratios_interpolado_validado = [safe_float(r.get("ratio_contacto_interpolado_vs_validado"), 0.0) for r in rows]
    contact_runs = [int(safe_float(r.get("contacto_racha_max"), 0)) for r in rows]
    high_conf_counts = [int(safe_float(r.get("contacto_high_conf_frames"), 0)) for r in rows]

    return {
        "corpus": corpus_stats,
        "jsons_auditados": len(rows),
        "formatos": Counter(r.get("formato", "") for r in rows),
        "calidades_unity": Counter(r.get("calidad_unity", "") for r in rows),
        "fallback_v54": Counter(r.get("caeria_fallback_v54", "") for r in rows),
        "divergencia_frame": {
            "nota": "Alias compatible: divergencia observada, no anchored final.",
            "count": len(frame_divs_observadas),
            "p50": percentile(frame_divs_observadas, 0.50),
            "p75": percentile(frame_divs_observadas, 0.75),
            "p90": percentile(frame_divs_observadas, 0.90),
            "p95": percentile(frame_divs_observadas, 0.95),
            "p99": percentile(frame_divs_observadas, 0.99),
            "max": round(max(frame_divs_observadas), 4) if frame_divs_observadas else -1,
        },
        "divergencia_observada_frame": {
            "count": len(frame_divs_observadas),
            "p50": percentile(frame_divs_observadas, 0.50),
            "p75": percentile(frame_divs_observadas, 0.75),
            "p90": percentile(frame_divs_observadas, 0.90),
            "p95": percentile(frame_divs_observadas, 0.95),
            "p99": percentile(frame_divs_observadas, 0.99),
            "max": round(max(frame_divs_observadas), 4) if frame_divs_observadas else -1,
        },
        "divergencia_final_blended_frame": {
            "count": len(frame_divs_finales),
            "p50": percentile(frame_divs_finales, 0.50),
            "p75": percentile(frame_divs_finales, 0.75),
            "p90": percentile(frame_divs_finales, 0.90),
            "p95": percentile(frame_divs_finales, 0.95),
            "p99": percentile(frame_divs_finales, 0.99),
            "max": round(max(frame_divs_finales), 4) if frame_divs_finales else -1,
        },
        "divergencia_final_anchored_frame": {
            "nota": "Alias historico; en V5.7 corresponde a global final/blended.",
            "count": len(frame_divs_finales),
            "p50": percentile(frame_divs_finales, 0.50),
            "p75": percentile(frame_divs_finales, 0.75),
            "p90": percentile(frame_divs_finales, 0.90),
            "p95": percentile(frame_divs_finales, 0.95),
            "p99": percentile(frame_divs_finales, 0.99),
            "max": round(max(frame_divs_finales), 4) if frame_divs_finales else -1,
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
        "divergencia_final_por_json_p90": {
            "count": len(div_final_p90_values),
            "p50": percentile(div_final_p90_values, 0.50),
            "p75": percentile(div_final_p90_values, 0.75),
            "p90": percentile(div_final_p90_values, 0.90),
            "p95": percentile(div_final_p90_values, 0.95),
            "max": round(max(div_final_p90_values), 4) if div_final_p90_values else -1,
        },
        "contacto_candidato_vs_validado": {
            "observado_candidato_frames_total": sum(contacto_observado),
            "observado_estable_frames_total": sum(contacto_observado_estable),
            "anchored_candidato_frames_total": sum(contacto_anchored),
            "blended_candidato_frames_total": sum(contacto_blended),
            "pair_candidato_frames_total": sum(contacto_pair),
            "pair_preservado_frames_total": sum(contacto_pair_preservado),
            "pair_recuperado_frames_total": sum(contacto_pair_recuperado),
            "pair_no_recuperado_frames_total": sum(contacto_pair_no_recuperado),
            "candidato_frames_total": sum(contacto_candidato),
            "validado_frames_total": sum(contacto_validado),
            "interpolado_validado_frames_total": sum(contacto_interpolado_validado),
            "ratio_interpolado_vs_validado_p50": percentile(ratios_interpolado_validado, 0.50),
            "ratio_interpolado_vs_validado_p90": percentile(ratios_interpolado_validado, 0.90),
            "observado_por_json_p50": percentile(contacto_observado, 0.50),
            "anchored_por_json_p50": percentile(contacto_anchored, 0.50),
            "blended_por_json_p50": percentile(contacto_blended, 0.50),
            "pair_por_json_p50": percentile(contacto_pair, 0.50),
            "candidato_por_json_p50": percentile(contacto_candidato, 0.50),
            "validado_por_json_p50": percentile(contacto_validado, 0.50),
        },
        "pesos_anchoring": {
            "count": len(pesos_all),
            "p50": percentile(pesos_all, 0.50),
            "p75": percentile(pesos_all, 0.75),
            "p90": percentile(pesos_all, 0.90),
            "p95": percentile(pesos_all, 0.95),
            "max": round(max(pesos_all), 4) if pesos_all else -1,
            "min": round(min(pesos_all), 4) if pesos_all else -1,
        },
        "pesos_pair_anchor": {
            "count": len(pesos_pair),
            "p50": percentile(pesos_pair, 0.50),
            "p75": percentile(pesos_pair, 0.75),
            "p90": percentile(pesos_pair, 0.90),
            "p95": percentile(pesos_pair, 0.95),
            "max": round(max(pesos_pair), 4) if pesos_pair else -1,
            "min": round(min(pesos_pair), 4) if pesos_pair else -1,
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
            "fallbackV54": "activar si no es V5.5/V5.6/V5.7/V5.7.1 global, global usable bajo, o divergencia observada p90 supera umbral calibrado",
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
    worst_div = sorted(rows, key=lambda r: safe_float(r.get("div_observada_p95"), -1), reverse=True)[:10]
    worst_global = sorted(rows, key=lambda r: (safe_float(r.get("pct_ambas_global"), 0), safe_float(r.get("pct_mano_izq_global"), 0)+safe_float(r.get("pct_mano_der_global"), 0)))[:10]
    contacts = sorted([r for r in rows if int(safe_float(r.get("contacto_candidato_frames"), 0)) > 0], key=lambda r: safe_float(r.get("contacto_candidato_racha_max"), 0), reverse=True)[:10]
    loss_cols = [
        "perdida_raw_hand_missing_izq", "perdida_raw_hand_missing_der",
        "perdida_pose_missing_izq", "perdida_pose_missing_der",
        "perdida_local_hand_rejected_izq", "perdida_local_hand_rejected_der",
        "perdida_global_no_calculable_izq", "perdida_global_no_calculable_der",
    ]
    loss_totals = {c: sum(int(safe_float(r.get(c), 0)) for r in rows) for c in loss_cols}
    contact_totals = {
        "observado_candidato": sum(int(safe_float(r.get("contacto_observado_candidato_frames"), 0)) for r in rows),
        "observado_estable": sum(int(safe_float(r.get("contacto_observado_estable_frames"), 0)) for r in rows),
        "anchored_candidato": sum(int(safe_float(r.get("contacto_anchored_candidato_frames"), 0)) for r in rows),
        "blended_candidato": sum(int(safe_float(r.get("contacto_blended_candidato_frames"), 0)) for r in rows),
        "pair_candidato": sum(int(safe_float(r.get("contacto_pair_candidato_frames"), 0)) for r in rows),
        "pair_preservado": sum(int(safe_float(r.get("contacto_preservado_por_pair_mode_frames"), 0)) for r in rows),
        "pair_recuperado": sum(int(safe_float(r.get("contacto_recuperado_por_pair_mode_frames"), 0)) for r in rows),
        "pair_no_recuperado": sum(int(safe_float(r.get("contacto_no_recuperado_por_pair_mode_frames"), 0)) for r in rows),
        "final_validado": sum(int(safe_float(r.get("contacto_validado_frames"), 0)) for r in rows),
        "perdido_por_anchoring": sum(int(safe_float(r.get("contacto_perdido_por_anchoring_frames"), 0)) for r in rows),
        "interpolado_validado_estimado": sum(int(safe_float(r.get("contacto_interpolado_validado_estimado"), 0)) for r in rows),
        "validado_divergencia_moderada": sum(int(safe_float(r.get("contacto_validado_con_divergencia_moderada_frames"), 0)) for r in rows),
    }

    lines: List[str] = []
    lines.append("# Auditoría V.I.T.A. V5.7.1_GLOBAL_CONTACT_PAIR_PRESERVING\n")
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
    lines.append(json.dumps(calibration.get("divergencia_observada_frame", {}), ensure_ascii=False, indent=2))
    lines.append("```")
    lines.append("\n## Divergencia final/blended\n")
    lines.append("```json")
    lines.append(json.dumps(calibration.get("divergencia_final_blended_frame", calibration.get("divergencia_final_anchored_frame", {})), ensure_ascii=False, indent=2))
    lines.append("```")
    lines.append("\n## Contacto observado vs anchored vs blended vs pair vs validado\n")
    lines.append("```json")
    lines.append(json.dumps(contact_totals, ensure_ascii=False, indent=2))
    lines.append("```")
    lines.append(
        f"\nContacto perdido no recuperado por pair mode: **{contact_totals['pair_no_recuperado']}** frames "
        f"(perdido={contact_totals['perdido_por_anchoring']}, recuperado={contact_totals['pair_recuperado']})."
    )
    lines.append("\n## Distribucion de pesos de anchoring\n")
    lines.append("```json")
    lines.append(json.dumps(calibration.get("pesos_anchoring", {}), ensure_ascii=False, indent=2))
    lines.append("```")
    lines.append("\n## Distribucion de pesos pair anchor\n")
    lines.append("```json")
    lines.append(json.dumps(calibration.get("pesos_pair_anchor", {}), ensure_ascii=False, indent=2))
    lines.append("```")
    lines.append("\n## Perdidas de mano por causa\n")
    lines.append("```json")
    lines.append(json.dumps(loss_totals, ensure_ascii=False, indent=2))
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

    table("Peor divergencia observada p95", worst_div, ["archivo", "glosa", "calidad_unity", "div_observada_p95", "div_final_p95", "divergencia_final_corregida", "caeria_fallback_v54", "flags"])
    table("Menor cobertura global bimanual", worst_global, ["archivo", "glosa", "pct_ambas_global", "pct_mano_izq_global", "pct_mano_der_global", "calidad_unity", "flags"])
    table("Contactos observado/anchored/blended/pair/final", contacts, ["archivo", "glosa", "contacto_observado_candidato_frames", "contacto_anchored_candidato_frames", "contacto_blended_candidato_frames", "contacto_pair_candidato_frames", "contacto_recuperado_por_pair_mode_frames", "contacto_no_recuperado_por_pair_mode_frames", "contacto_validado_frames", "tipo_contacto_top"])

    lines.append("\n## Política universal recomendada para el motor\n")
    lines.append("1. Usar mano global solo si existe, no está interpolada durante contacto fuerte y su divergencia está bajo el umbral calibrado.")
    lines.append("2. Usar normal global solo si la normal es válida y no tiene flips bruscos en una ventana temporal corta.")
    lines.append("3. Activar contacto solo si hay confianza suficiente y racha consecutiva mínima; ignorar spikes de 1-2 frames.")
    lines.append("4. Caer a fallback local/V5.4 si el JSON no es V5.5/V5.6/V5.7/V5.7.1 global o si la cobertura/divergencia observada no supera criterios universales.")
    lines.append("5. No crear reglas por glosa; si falta información lingüística, agregar metadata externa, no hardcode en Unity.")
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Auditoría batch V.I.T.A. V5.7.1_GLOBAL_CONTACT_PAIR_PRESERVING")
    parser.add_argument("--json_dir", required=True, help="Directorio con JSON del glosario")
    parser.add_argument("--corpus", default="", help="Ruta opcional a corpus_conadis_unity_relevantes.csv")
    parser.add_argument("--out_dir", default="auditoria_v57_1_global", help="Directorio de salida")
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
    all_divs_observadas: List[float] = []
    all_divs_finales: List[float] = []
    all_conf: List[float] = []

    for path in json_files:
        row, flags, divs_obs, divs_final, conf = audit_one_json(path, corpus_by_glosa, args)
        rows.append(row)
        all_flags.extend(flags)
        all_divs_observadas.extend(divs_obs)
        all_divs_finales.extend(divs_final)
        all_conf.extend(conf)

    calibration = build_calibration(rows, all_divs_observadas, all_divs_finales, all_conf, corpus_stats)

    out_dir.mkdir(parents=True, exist_ok=True)
    write_csv(out_dir / "audit_glosario_v57_1_resumen.csv", rows)
    write_csv(out_dir / "audit_glosario_v57_1_flags.csv", all_flags)
    (out_dir / "audit_glosario_v57_1_calibracion.json").write_text(json.dumps(calibration, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    write_markdown(out_dir / "audit_glosario_v57_1_resumen.md", rows, all_flags, calibration)

    print("Auditoría completada")
    print(f"JSON auditados: {len(rows)}")
    print(f"Flags: {len(all_flags)}")
    print(f"Salida: {out_dir}")
    print("Archivos:")
    for name in ["audit_glosario_v57_1_resumen.csv", "audit_glosario_v57_1_flags.csv", "audit_glosario_v57_1_calibracion.json", "audit_glosario_v57_1_resumen.md"]:
        print(f"- {out_dir / name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

