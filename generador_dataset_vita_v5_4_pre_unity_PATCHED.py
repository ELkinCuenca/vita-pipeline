import cv2
import mediapipe as mp
import yt_dlp
import os
import json
import csv
import sys
import time
from datetime import datetime

# ══════════════════════════════════════════════════════════
# CONFIGURACIÓN EXPERIMENTAL V5.4 (DATASET DEFINITIVO PRE-UNITY)
# ══════════════════════════════════════════════════════════
ARCHIVO_CSV_ENTRADA = "corpus_conadis_unity_relevantes.csv"
CARPETA_SALIDA = "Dataset_VITA_JSON_V5_4_PRE_UNITY"
ARCHIVO_MANIFIESTO = "manifest_procesamiento_v5_4_pre_unity.csv"

UMBRAL_MINIMO_MANOS = 30.0
UMBRAL_MINIMO_POSE = 50.0

# Parámetros V5.4: evita freeze indefinido, rechaza escala anatómica extrema y clasifica calidad Unity.
HAND_TARGET_PALM_DIST = 0.055      # Distancia anatómica normalizada p0→p9 que Unity recibirá.
HAND_DIST_MIN = 0.012              # Distancia cruda mínima válida p0→p9.
HAND_DIST_MAX = 0.160              # Distancia cruda máxima válida p0→p9.
HAND_JUMP_THRESHOLD = 0.30         # Cambio relativo permitido antes de considerar outlier.
HAND_MAX_FREEZE_FRAMES = 3         # Nunca congelar más de 3 frames consecutivos.
HAND_EXACT_FREEZE_RUN = 18         # Auditoría post-proceso: corrida exacta sospechosa conservadora.
HAND_EXACT_FREEZE_KEEP = 4         # Si el modo destructivo se activa, frames exactos que se conservan.
HAND_SCALE_REJECT_MIN = 0.45       # Si target/dist_ref exige menos escala que esto, la mano cruda está anómalamente grande.
HAND_SCALE_REJECT_MAX = 2.20       # Si target/dist_ref exige más escala que esto, la mano cruda está colapsada o muy lejos.
HAND_TRIM_PADDING = 8              # Padding sincronizado con PADDING_FRAMES del radar cinético.
AUDITORIA_FREEZE_MODO = "diagnostico"  # opciones: "diagnostico", "marcar_perdida", "desactivada"
MODO_PRUEBA = True
GLOSAS_PRUEBA = ["AGUA_POTABLE", "BANCO"]
# Glosas que, para Unity, deben conservar ambas manos. Amplía este set con glosas bimanuales críticas del corpus.
GLOSAS_BIMANUALES_REQUERIDAS = {"AGUA_POTABLE", "BANCO"}

if not os.path.exists(CARPETA_SALIDA):
    os.makedirs(CARPETA_SALIDA)

mp_holistic = mp.solutions.holistic
# Set facial ampliado para RNM. Unity V3.6 aún consume 107, 336, 13 y 14,
# pero guardar más puntos ahora evita reprocesar el corpus cuando calibremos RNM.
PUNTOS_CKEY_CARA = [
    # Cejas izquierda/derecha
    46, 52, 53, 55, 63, 65, 66, 70, 105, 107,
    276, 282, 283, 285, 293, 295, 296, 300, 334, 336,
    # Ojos / referencia facial
    33, 133, 159, 145, 263, 362, 386, 374,
    # Nariz / centro rostro
    1, 2, 4, 98, 327,
    # Boca exterior/interior
    0, 13, 14, 17, 37, 39, 40, 61, 78, 80, 81, 82,
    87, 88, 91, 95, 178, 181, 191, 267, 269, 270, 291,
    308, 310, 311, 312, 317, 318, 321, 324, 402, 405, 415,
    # Contorno útil para normalización RNM
    10, 152, 234, 454
]
INDICES_CARA = sorted(set(PUNTOS_CKEY_CARA))

def nombre_seguro(texto):
    if not texto: return "temp"
    return "".join(c for c in str(texto) if c.isalnum() or c in ("_", "-"))

def redondear_punto(landmark, tipo="pose", index=None):
    if tipo == "pose":
        visibilidad = getattr(landmark, "visibility", 1.0)
        if visibilidad is None: visibilidad = 1.0
    else:
        visibilidad = 1.0

    punto = {
        "x": round(float(landmark.x), 4),
        "y": round(float(landmark.y), 4),
        "z": round(float(landmark.z), 4),
        "v": round(float(visibilidad), 4)
    }
    if index is not None: punto["i"] = int(index)
    return punto

def cargar_manifiesto():
    videos_procesados = set()
    conteo_glosas = {}
    if os.path.exists(ARCHIVO_MANIFIESTO):
        with open(ARCHIVO_MANIFIESTO, mode='r', encoding='utf-8-sig') as f:
            lector = csv.DictReader(f, delimiter=';')
            for fila in lector:
                video_id = fila.get("VideoID")
                if fila.get("EstadoProceso") == "EXITO" and video_id:
                    videos_procesados.add(video_id)
                    glosa = fila.get("Glosa")
                    conteo_glosas[glosa] = conteo_glosas.get(glosa, 0) + 1
    return videos_procesados, conteo_glosas

def registrar_manifiesto(datos_fila):
    columnas = ["VideoID", "Glosa", "ArchivoJSON", "URL", "EstadoProceso", 
                "FramesOriginales", "FramesRecortados", "FramesTotales", 
                "TrimAplicado", "TrimEfectivo", "TrimInicio", "TrimFin",
                "PctPose", "PctManoIzq", "PctManoDer", "PctAmbasManos", "PctCualquierMano", 
                "ManoDominante", "MaxGapSinMano", "MaxGapManoIzq", "MaxGapManoDer",
                "HandTrimAplicado", "HandTrimEfectivo", "HandTrimInicio", "HandTrimFin",
                "CalidadUnity", "MotivoCalidad",
                "FreezeSospechosoIzq", "FreezeSospechosoDer",
                "FreezeModificadoIzq", "FreezeModificadoDer", "FreezeMaxRunIzq", "FreezeMaxRunDer",
                "FPS", "Fecha", "Error"]
    
    archivo_existe = os.path.exists(ARCHIVO_MANIFIESTO)
    with open(ARCHIVO_MANIFIESTO, mode='a', newline='', encoding='utf-8-sig') as f:
        escritor = csv.DictWriter(f, fieldnames=columnas, delimiter=';')
        if not archivo_existe: escritor.writeheader()
        escritor.writerow(datos_fila)

def determinar_mano_dominante(pct_izq, pct_der):
    UMBRAL_USO = 15.0 
    if pct_izq >= UMBRAL_USO and pct_der >= UMBRAL_USO: return "ambas"
    if pct_izq >= UMBRAL_USO and pct_der < UMBRAL_USO: return "izquierda"
    if pct_der >= UMBRAL_USO and pct_izq < UMBRAL_USO: return "derecha"
    return "ninguna"

# ══════════════════════════════════════════════════════════
# 🛡️ BLINDAJE DE DATOS V5.4 🛡️
# ══════════════════════════════════════════════════════════
def calc_dist(p1, p2):
    return ((p1["x"] - p2["x"])**2 + (p1["y"] - p2["y"])**2 + (p1["z"] - p2["z"])**2)**0.5

def apply_ema(current_points, prev_ema, alpha):
    if not prev_ema or len(current_points) != len(prev_ema):
        return current_points
    
    smoothed = []
    for c, p in zip(current_points, prev_ema):
        punto_suave = {
            "x": round(p["x"] + alpha * (c["x"] - p["x"]), 4),
            "y": round(p["y"] + alpha * (c["y"] - p["y"]), 4),
            "z": round(p["z"] + alpha * (c["z"] - p["z"]), 4),
            "v": c["v"]
        }
        if "i" in c:
            punto_suave["i"] = c["i"]
        smoothed.append(punto_suave)
    return smoothed

def normalize_pose_scale(pose_points, prev_normalized=None):
    if not pose_points or len(pose_points) < 33:
        return pose_points
    
    p11 = pose_points[11] # Hombro izquierdo
    p12 = pose_points[12] # Hombro derecho
    
    dist_hombros = calc_dist(p11, p12)
    if dist_hombros < 0.001:
        # ⚠️ FREEZE visual si los hombros colapsan para evitar escalado infinito
        return prev_normalized if prev_normalized else pose_points
        
    mid_x = (p11["x"] + p12["x"]) / 2.0
    mid_y = (p11["y"] + p12["y"]) / 2.0
    mid_z = (p11["z"] + p12["z"]) / 2.0
    
    normalized = []
    for p in pose_points:
        norm_p = {
            "x": round((p["x"] - mid_x) / dist_hombros, 4),
            "y": round((p["y"] - mid_y) / dist_hombros, 4),
            "z": round((p["z"] - mid_z) / dist_hombros, 4),
            "v": p["v"]
        }
        if "i" in p: norm_p["i"] = p["i"]
        normalized.append(norm_p)
        
    return normalized

def normalize_hand_relative(current_points, target_dist=HAND_TARGET_PALM_DIST):
    """
    V5.4:
    - Conserva la forma local de la mano respecto a la muñeca.
    - Normaliza la escala anatómica usando p0→p9 para que una mano cerca de la cámara
      no infle dedos/palma en Unity.
    """
    if not current_points or len(current_points) < 21:
        return current_points

    p0 = current_points[0]
    p9 = current_points[9]
    dist_ref = calc_dist(p0, p9)
    if dist_ref < HAND_DIST_MIN:
        return []

    escala_raw = target_dist / (dist_ref + 1e-6)
    # V5.4: si la escala necesaria cae fuera del rango anatómico, no exportar una mano deformada.
    # Unity maneja mejor un frame sin mano que una palma colapsada o inflada.
    if escala_raw < HAND_SCALE_REJECT_MIN or escala_raw > HAND_SCALE_REJECT_MAX:
        return []

    escala = max(HAND_SCALE_REJECT_MIN, min(HAND_SCALE_REJECT_MAX, escala_raw))

    normalized = []
    for p in current_points:
        norm_p = {
            "x": round((p["x"] - p0["x"]) * escala, 4),
            "y": round((p["y"] - p0["y"]) * escala, 4),
            "z": round((p["z"] - p0["z"]) * escala, 4),
            "v": p["v"]
        }
        if "i" in p: norm_p["i"] = p["i"]
        normalized.append(norm_p)
    return normalized

def procesar_mano(puntos_crudos, prev_ema, prev_dist, prev_out, prev_freeze=0, alpha=0.5):
    """
    V5.4:
    - El bug V5.1 era el freeze indefinido: si p0→p9 cambiaba >40%, se devolvía
      prev_out sin actualizar prev_dist. Eso podía congelar una mano por decenas de frames.
    - Ahora se toleran outliers cortos, pero se reacquiere la mano tras pocos frames.
    - Además se normaliza la escala local de mano para reducir deformaciones por perspectiva.
    """
    if len(puntos_crudos) < 21:
        return [], None, None, 0

    dist_act = calc_dist(puntos_crudos[0], puntos_crudos[9])

    # Sanity check anatómico. Si la palma colapsa de verdad, se permite un freeze muy corto.
    if dist_act < HAND_DIST_MIN or dist_act > HAND_DIST_MAX:
        if prev_out and prev_freeze < HAND_MAX_FREEZE_FRAMES:
            return prev_out, prev_ema, prev_dist, prev_freeze + 1
        return [], None, None, 0

    # Outlier temporal: se congela máximo HAND_MAX_FREEZE_FRAMES y luego se reacquiere.
    if prev_dist is not None:
        change = abs(dist_act - prev_dist) / (prev_dist + 1e-6)
        if change > HAND_JUMP_THRESHOLD:
            if prev_out and prev_freeze < HAND_MAX_FREEZE_FRAMES:
                return prev_out, prev_ema, prev_dist, prev_freeze + 1
            # Re-adquisición: el cambio persistió, así que probablemente no era ruido.
            prev_ema = None

    puntos_suavizados = apply_ema(puntos_crudos, prev_ema, alpha)
    puntos_relativos = normalize_hand_relative(puntos_suavizados)

    if not puntos_relativos:
        return [], None, None, 0

    return puntos_relativos, puntos_suavizados, dist_act, 0

def auditar_congelamientos_mano(datos_frames, mano_key):
    """
    V5.4:
    Auditoría segura por defecto.
    - No borra datos en modo "diagnostico".
    - Reporta corridas exactas sospechosas para revisión visual.
    - Solo marca frames como perdidos si AUDITORIA_FREEZE_MODO = "marcar_perdida".

    Nota lingüística: en LSEC una fase de sostenimiento puede ser semántica.
    Por eso esta auditoría NO debe ser destructiva antes de validar glosas críticas.
    """
    resumen = {
        "mano": mano_key,
        "sospechosos": 0,
        "modificados": 0,
        "corridas": 0,
        "max_run": 0,
        "runs": []
    }

    if AUDITORIA_FREEZE_MODO == "desactivada":
        return resumen

    run_start = None
    prev_hash = None

    def hand_hash(frame):
        pts = frame.get(mano_key, [])
        if not pts or len(pts) < 21:
            return None
        return json.dumps(pts, sort_keys=True, separators=(",", ":"))

    for i, frame in enumerate(datos_frames + [{}]):
        h = hand_hash(frame) if i < len(datos_frames) else "__END__"

        if h is not None and h == prev_hash:
            if run_start is None:
                run_start = i - 1
        else:
            if run_start is not None:
                run_end = i - 1
                run_len = run_end - run_start + 1
                if run_len >= HAND_EXACT_FREEZE_RUN:
                    resumen["corridas"] += 1
                    resumen["max_run"] = max(resumen["max_run"], run_len)
                    sospechosos = max(0, run_len - HAND_EXACT_FREEZE_KEEP)
                    resumen["sospechosos"] += sospechosos
                    resumen["runs"].append({
                        "mano": mano_key,
                        "inicio": run_start,
                        "fin": run_end,
                        "frames": run_len,
                        "sospechosos": sospechosos,
                        "modo": AUDITORIA_FREEZE_MODO
                    })

                    if AUDITORIA_FREEZE_MODO == "marcar_perdida":
                        for j in range(run_start + HAND_EXACT_FREEZE_KEEP, run_end + 1):
                            datos_frames[j][mano_key] = []
                            resumen["modificados"] += 1
            run_start = None

        prev_hash = h

    return resumen


def auditar_congelamientos(datos_frames):
    info_izq = auditar_congelamientos_mano(datos_frames, "mano_izquierda")
    info_der = auditar_congelamientos_mano(datos_frames, "mano_derecha")

    total_sospechosos = info_izq["sospechosos"] + info_der["sospechosos"]
    total_modificados = info_izq["modificados"] + info_der["modificados"]

    if total_sospechosos:
        print(
            f"🧊 Auditoría freeze ({AUDITORIA_FREEZE_MODO}): "
            f"sospechosos izq={info_izq['sospechosos']} der={info_der['sospechosos']} | "
            f"modificados izq={info_izq['modificados']} der={info_der['modificados']}"
        )

    return {
        "izq": info_izq,
        "der": info_der,
        "sospechosos_total": total_sospechosos,
        "modificados_total": total_modificados,
        "runs": info_izq["runs"] + info_der["runs"]
    }


def escribir_reporte_freeze(ruta_json, info_freeze):
    """Genera un CSV lateral con las corridas sospechosas para inspección manual."""
    if not info_freeze.get("runs"):
        return ""

    ruta_reporte = ruta_json.replace(".json", "_AUDITORIA_FREEZE.csv")
    columnas = ["mano", "inicio", "fin", "frames", "sospechosos", "modo"]
    with open(ruta_reporte, mode="w", newline="", encoding="utf-8-sig") as f:
        escritor = csv.DictWriter(f, fieldnames=columnas, delimiter=";")
        escritor.writeheader()
        for run in info_freeze["runs"]:
            escritor.writerow(run)

    return ruta_reporte

# ⚡ RADAR DE ENERGÍA CINÉTICA ⚡
def recortar_frames_activos(datos_frames, fps):
    total = len(datos_frames)
    
    if total < 10:
        return datos_frames, {
            "trim_aplicado": False, 
            "trim_efectivo": False, 
            "trim_inicio": 0, 
            "trim_fin": max(0, total - 1), 
            "frames_originales": total, 
            "frames_recortados": total
        }

    PADDING_FRAMES = 8
    UMBRAL_ENERGIA = 0.015  # Umbral ajustado para espacio crudo.

    def obtener_muñecas(frame):
        m_izq = frame.get("_pose_muneca_izq_cruda") if frame.get("_pose_muneca_izq_cruda", {}).get("v", 1.0) > 0.3 else frame.get("_mano_izquierda_abs")
        m_der = frame.get("_pose_muneca_der_cruda") if frame.get("_pose_muneca_der_cruda", {}).get("v", 1.0) > 0.3 else frame.get("_mano_derecha_abs")
        return m_izq, m_der

    def dist(p1, p2):
        if not p1 or not p2: return 0.0
        return ((p1["x"] - p2["x"])**2 + (p1["y"] - p2["y"])**2)**0.5

    energias = []
    
    for i in range(1, total):
        m_izq_ant, m_der_ant = obtener_muñecas(datos_frames[i-1])
        m_izq_act, m_der_act = obtener_muñecas(datos_frames[i])
        
        e_izq = dist(m_izq_ant, m_izq_act)
        e_der = dist(m_der_ant, m_der_act)
        
        energia_total = e_izq + e_der
        energias.append(energia_total)

    ventanas = 3
    energias_suavizadas = []
    for i in range(len(energias)):
        inicio_ventana = max(0, i - ventanas)
        fin_ventana = min(len(energias), i + ventanas + 1)
        promedio = sum(energias[inicio_ventana:fin_ventana]) / (fin_ventana - inicio_ventana)
        energias_suavizadas.append(promedio)

    inicio, fin = 0, total - 1
    
    for i, energia in enumerate(energias_suavizadas):
        if energia > UMBRAL_ENERGIA:
            inicio = i
            break
            
    for i in range(len(energias_suavizadas) - 1, -1, -1):
        if energias_suavizadas[i] > UMBRAL_ENERGIA:
            fin = i + 1 
            break

    if inicio >= fin:
        inicio, fin = 0, total - 1

    inicio = max(0, inicio - PADDING_FRAMES)
    fin = min(total - 1, fin + PADDING_FRAMES)
    
    frames_recortados = datos_frames[inicio:fin + 1]

    for i, f in enumerate(frames_recortados):
        f["frame"] = i
        f["tiempo_ms"] = round((i / fps) * 1000, 2)

    trim_efectivo = len(frames_recortados) < total

    return frames_recortados, {
        "trim_aplicado": True,
        "trim_efectivo": trim_efectivo,
        "trim_inicio": inicio,
        "trim_fin": fin,
        "frames_originales": total,
        "frames_recortados": len(frames_recortados)
    }


def recortar_bordes_sin_manos(datos_frames, fps, padding=HAND_TRIM_PADDING):
    """
    V5.4: segundo recorte, posterior al radar cinético.
    El radar detecta movimiento de muñeca/brazo; este recorte elimina colas iniciales/finales
    donde no existe ninguna mano detectada, que para Unity generan bajadas innecesarias de brazos.
    """
    total = len(datos_frames)
    indices_con_mano = [
        i for i, f in enumerate(datos_frames)
        if len(f.get("mano_izquierda", [])) == 21 or len(f.get("mano_derecha", [])) == 21
    ]

    if total == 0 or not indices_con_mano:
        return datos_frames, {
            "hand_trim_aplicado": False,
            "hand_trim_efectivo": False,
            "hand_trim_inicio": 0,
            "hand_trim_fin": max(0, total - 1),
            "frames_antes_hand_trim": total,
            "frames_despues_hand_trim": total
        }

    inicio = max(0, indices_con_mano[0] - padding)
    fin = min(total - 1, indices_con_mano[-1] + padding)

    frames_recortados = datos_frames[inicio:fin + 1]
    for i, f in enumerate(frames_recortados):
        f["frame"] = i
        f["tiempo_ms"] = round((i / fps) * 1000, 2) if fps > 0 else 0

    efectivo = len(frames_recortados) < total
    return frames_recortados, {
        "hand_trim_aplicado": True,
        "hand_trim_efectivo": efectivo,
        "hand_trim_inicio": inicio,
        "hand_trim_fin": fin,
        "frames_antes_hand_trim": total,
        "frames_despues_hand_trim": len(frames_recortados)
    }


def calcular_metricas_tracking(datos_frames):
    total = len(datos_frames)
    metricas = {
        "total": total,
        "c_pose": 0,
        "c_mano_izq": 0,
        "c_mano_der": 0,
        "c_ambas_manos": 0,
        "c_cualquier_mano": 0,
        "p_pose": 0.0,
        "p_izq": 0.0,
        "p_der": 0.0,
        "p_ambas": 0.0,
        "p_cualquier": 0.0,
        "max_gap_sin_mano": 0,
        "max_gap_mano_izq": 0,
        "max_gap_mano_der": 0,
    }

    gap_sin, gap_izq, gap_der = 0, 0, 0
    for f in datos_frames:
        has_pose = len(f.get("pose", [])) > 0
        has_izq = len(f.get("mano_izquierda", [])) == 21
        has_der = len(f.get("mano_derecha", [])) == 21
        has_any = has_izq or has_der

        if has_pose: metricas["c_pose"] += 1
        if has_izq: metricas["c_mano_izq"] += 1
        if has_der: metricas["c_mano_der"] += 1
        if has_izq and has_der: metricas["c_ambas_manos"] += 1
        if has_any: metricas["c_cualquier_mano"] += 1

        gap_sin = 0 if has_any else gap_sin + 1
        gap_izq = 0 if has_izq else gap_izq + 1
        gap_der = 0 if has_der else gap_der + 1
        metricas["max_gap_sin_mano"] = max(metricas["max_gap_sin_mano"], gap_sin)
        metricas["max_gap_mano_izq"] = max(metricas["max_gap_mano_izq"], gap_izq)
        metricas["max_gap_mano_der"] = max(metricas["max_gap_mano_der"], gap_der)

    if total > 0:
        metricas["p_pose"] = (metricas["c_pose"] / total) * 100
        metricas["p_izq"] = (metricas["c_mano_izq"] / total) * 100
        metricas["p_der"] = (metricas["c_mano_der"] / total) * 100
        metricas["p_ambas"] = (metricas["c_ambas_manos"] / total) * 100
        metricas["p_cualquier"] = (metricas["c_cualquier_mano"] / total) * 100

    return metricas


def clasificar_calidad_unity(fila_csv, metricas, mano_dominante):
    """
    Clasificación no destructiva para decidir qué JSON conviene enviar al motor.
    No impide guardar el JSON; documenta calidad y motivo en metadata + manifest.
    """
    p_any = metricas["p_cualquier"]
    p_izq = metricas["p_izq"]
    p_der = metricas["p_der"]
    p_ambas = metricas["p_ambas"]
    gap_any = metricas["max_gap_sin_mano"]

    glosa_base = fila_csv.get("GlosaID")
    es_bimanual_csv = str(fila_csv.get("Bimanual", "")).strip().upper() == "SI"
    requiere_ambas = es_bimanual_csv or (glosa_base in GLOSAS_BIMANUALES_REQUERIDAS)

    if metricas["total"] < 10:
        return "RECHAZAR", "muy_pocos_frames"
    if p_any < 50:
        return "RECHAZAR", "cobertura_cualquier_mano_menor_50"
    if requiere_ambas and (p_izq == 0 or p_der == 0):
        return "RECHAZAR", "glosa_bimanual_con_una_mano_ausente"

    if requiere_ambas or mano_dominante == "ambas":
        if p_any >= 90 and p_ambas >= 75 and p_izq >= 70 and p_der >= 70 and gap_any <= 4:
            return "ALTA", "bimanual_estable"
        if p_any >= 70 and p_ambas >= 45 and gap_any <= 10:
            return "MEDIA", "bimanual_util_con_huecos_moderados"
        return "BAJA", "bimanual_con_cobertura_limitada"

    if p_any >= 90 and gap_any <= 4:
        return "ALTA", "unimanual_estable"
    if p_any >= 70 and gap_any <= 10:
        return "MEDIA", "unimanual_util_con_huecos_moderados"
    return "BAJA", "unimanual_con_cobertura_limitada"


def limpiar_campos_internos(datos_frames):
    """Elimina llaves internas usadas para recorte/auditoría antes de exportar JSON."""
    for f in datos_frames:
        for k in list(f.keys()):
            if k.startswith("_"):
                del f[k]
    return datos_frames

# ══════════════════════════════════════════════════════════
# PROCESADOR PRINCIPAL
# ══════════════════════════════════════════════════════════
def procesar_video(fila_csv, variante_num):
    video_id = fila_csv.get("VideoID")
    glosa_base = fila_csv.get("GlosaID")
    url = fila_csv.get("URL")
    duracion_original = fila_csv.get("Duracion_seg")
    
    registro_manifiesto = {
        "VideoID": video_id, "Glosa": glosa_base, "ArchivoJSON": "", "URL": url,
        "EstadoProceso": "", "FramesOriginales": 0, "FramesRecortados": 0, "FramesTotales": 0,
        "TrimAplicado": "NO", "TrimEfectivo": "NO", "TrimInicio": 0, "TrimFin": 0,
        "PctPose": "0%", "PctManoIzq": "0%", "PctManoDer": "0%", "PctAmbasManos": "0%", "PctCualquierMano": "0%", 
        "ManoDominante": "N/A", "MaxGapSinMano": 0, "MaxGapManoIzq": 0, "MaxGapManoDer": 0,
        "HandTrimAplicado": "NO", "HandTrimEfectivo": "NO", "HandTrimInicio": 0, "HandTrimFin": 0,
        "CalidadUnity": "N/A", "MotivoCalidad": "N/A",
        "FreezeSospechosoIzq": 0, "FreezeSospechosoDer": 0,
        "FreezeModificadoIzq": 0, "FreezeModificadoDer": 0, "FreezeMaxRunIzq": 0, "FreezeMaxRunDer": 0,
        "FPS": 0, "Fecha": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "Error": ""
    }

    if not glosa_base or not video_id or not url: return False

    nombre_json = f"{glosa_base}.json" if variante_num == 1 else f"{glosa_base}_VAR{variante_num:02d}.json"
    ruta_json = os.path.join(CARPETA_SALIDA, nombre_json)
    video_temporal = f"temp_{nombre_seguro(video_id)}.mp4"
    registro_manifiesto["ArchivoJSON"] = nombre_json

    print(f"⬇️ Descargando {video_id} ({nombre_json})...")
    ydl_opts = {
        "format": "best[ext=mp4][height<=720]/best[height<=720]/best",
        "merge_output_format": "mp4",
        "outtmpl": video_temporal,
        "quiet": True, "nocheckcertificate": True, "no_warnings": True
    }
    
    try:
        if os.path.exists(video_temporal): os.remove(video_temporal)
        with yt_dlp.YoutubeDL(ydl_opts) as ydl: ydl.download([url])
    except Exception as e:
        return False

    print(f"⚙️ Analizando esqueleto con Validación V5.4...")
    cap = cv2.VideoCapture(video_temporal)
    if not cap.isOpened(): return False

    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    ancho = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    alto = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    
    datos_frames_crudos = []
    total_crudo = 0
    
    # Memoria para Filtros
    prev_ema_pose = None
    prev_normalized_pose = None
    prev_ema_izq = None
    prev_ema_der = None
    prev_dist_izq = None
    prev_dist_der = None
    prev_out_izq = []
    prev_out_der = []
    prev_freeze_izq = 0
    prev_freeze_der = 0
    
    with mp_holistic.Holistic(min_detection_confidence=0.5, min_tracking_confidence=0.5, model_complexity=1) as holistic:
        while cap.isOpened():
            ret, frame = cap.read()
            if not ret: break

            image_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            results = holistic.process(image_rgb)
            
            frame_data = {
                "frame": total_crudo,
                "tiempo_ms": round((total_crudo / fps) * 1000, 2) if fps > 0 else 0,
                "pose": [], "mano_izquierda": [], "mano_derecha": [], "cara": [],
                "_mano_izquierda_abs": None, "_mano_derecha_abs": None,
                "_pose_muneca_izq_cruda": None, "_pose_muneca_der_cruda": None
            }
            
            if results.pose_landmarks:
                # Capturar crudo antes de normalizar para que el radar de energía opere 100% en espacio crudo.
                frame_data["_pose_muneca_izq_cruda"] = redondear_punto(results.pose_landmarks.landmark[15], tipo="pose")
                frame_data["_pose_muneca_der_cruda"] = redondear_punto(results.pose_landmarks.landmark[16], tipo="pose")
                crudo_pose = [redondear_punto(lm, tipo="pose") for lm in results.pose_landmarks.landmark]
                crudo_pose = normalize_pose_scale(crudo_pose, prev_normalized_pose)
                prev_normalized_pose = crudo_pose
                suave_pose = apply_ema(crudo_pose, prev_ema_pose, alpha=0.3)
                frame_data["pose"] = suave_pose
                prev_ema_pose = suave_pose
            else:
                prev_ema_pose = None
                prev_normalized_pose = None
                
            if results.left_hand_landmarks:
                crudo_izq = [redondear_punto(lm, tipo="mano") for lm in results.left_hand_landmarks.landmark]
                frame_data["_mano_izquierda_abs"] = crudo_izq[0] if crudo_izq else None
                out_izq, ema_izq, dist_izq, freeze_izq = procesar_mano(crudo_izq, prev_ema_izq, prev_dist_izq, prev_out_izq, prev_freeze_izq, alpha=0.5)
                frame_data["mano_izquierda"] = out_izq
                prev_ema_izq = ema_izq
                prev_dist_izq = dist_izq
                prev_out_izq = out_izq
                prev_freeze_izq = freeze_izq
            else:
                prev_ema_izq, prev_dist_izq, prev_out_izq, prev_freeze_izq = None, None, [], 0
                
            if results.right_hand_landmarks:
                crudo_der = [redondear_punto(lm, tipo="mano") for lm in results.right_hand_landmarks.landmark]
                frame_data["_mano_derecha_abs"] = crudo_der[0] if crudo_der else None
                out_der, ema_der, dist_der, freeze_der = procesar_mano(crudo_der, prev_ema_der, prev_dist_der, prev_out_der, prev_freeze_der, alpha=0.5)
                frame_data["mano_derecha"] = out_der
                prev_ema_der = ema_der
                prev_dist_der = dist_der
                prev_out_der = out_der
                prev_freeze_der = freeze_der
            else:
                prev_ema_der, prev_dist_der, prev_out_der, prev_freeze_der = None, None, [], 0

            if results.face_landmarks and len(results.face_landmarks.landmark) > max(INDICES_CARA):
                frame_data["cara"] = [redondear_punto(results.face_landmarks.landmark[i], tipo="cara", index=i) for i in INDICES_CARA]
                
            datos_frames_crudos.append(frame_data)
            total_crudo += 1
            
    cap.release()
    if os.path.exists(video_temporal): os.remove(video_temporal)
    
    # ⚡ AUDITAR FREEZES ANTES DE RECORTAR ⚡
    info_freeze = auditar_congelamientos(datos_frames_crudos)
    
    # ⚡ APLICAMOS EL RADAR DE ENERGÍA ⚡
    datos_frames_limpios, info_trim = recortar_frames_activos(datos_frames_crudos, fps)

    # ✂️ RECORTE SECUNDARIO POR PRESENCIA REAL DE MANOS ✂️
    datos_frames_limpios, info_hand_trim = recortar_bordes_sin_manos(datos_frames_limpios, fps)
    total_frames_activos = len(datos_frames_limpios)

    metricas = calcular_metricas_tracking(datos_frames_limpios)
    p_pose = metricas["p_pose"]
    p_izq = metricas["p_izq"]
    p_der = metricas["p_der"]
    p_ambas = metricas["p_ambas"]
    p_cualquier = metricas["p_cualquier"]
    mano_dominante = determinar_mano_dominante(p_izq, p_der)
    calidad_unity, motivo_calidad = clasificar_calidad_unity(fila_csv, metricas, mano_dominante)
    
    registro_manifiesto.update({
        "FramesOriginales": info_trim["frames_originales"],
        "FramesRecortados": total_frames_activos,
        "FramesTotales": total_frames_activos, 
        "TrimAplicado": "SI" if info_trim["trim_aplicado"] else "NO",
        "TrimEfectivo": "SI" if info_trim.get("trim_efectivo", False) else "NO",
        "TrimInicio": info_trim["trim_inicio"], "TrimFin": info_trim["trim_fin"],
        "PctPose": f"{p_pose:.1f}%", "PctManoIzq": f"{p_izq:.1f}%", 
        "PctManoDer": f"{p_der:.1f}%", "PctAmbasManos": f"{p_ambas:.1f}%", "PctCualquierMano": f"{p_cualquier:.1f}%",
        "ManoDominante": mano_dominante,
        "MaxGapSinMano": metricas["max_gap_sin_mano"],
        "MaxGapManoIzq": metricas["max_gap_mano_izq"],
        "MaxGapManoDer": metricas["max_gap_mano_der"],
        "HandTrimAplicado": "SI" if info_hand_trim["hand_trim_aplicado"] else "NO",
        "HandTrimEfectivo": "SI" if info_hand_trim["hand_trim_efectivo"] else "NO",
        "HandTrimInicio": info_hand_trim["hand_trim_inicio"],
        "HandTrimFin": info_hand_trim["hand_trim_fin"],
        "CalidadUnity": calidad_unity,
        "MotivoCalidad": motivo_calidad,
        "FreezeSospechosoIzq": info_freeze["izq"]["sospechosos"],
        "FreezeSospechosoDer": info_freeze["der"]["sospechosos"],
        "FreezeModificadoIzq": info_freeze["izq"]["modificados"],
        "FreezeModificadoDer": info_freeze["der"]["modificados"],
        "FreezeMaxRunIzq": info_freeze["izq"]["max_run"],
        "FreezeMaxRunDer": info_freeze["der"]["max_run"],
        "FPS": round(fps, 2)
    })
    
    if total_frames_activos == 0 or p_cualquier < UMBRAL_MINIMO_MANOS or p_pose < UMBRAL_MINIMO_POSE:
        print(f"⚠️ QC Fallido tras Trim. Descartando.")
        registro_manifiesto.update({"EstadoProceso": "FALLIDO_MEDIAPIPE", "Error": "Fallo en QC"})
        registrar_manifiesto(registro_manifiesto)
        return False

    datos_frames_limpios = limpiar_campos_internos(datos_frames_limpios)

    print(f"💾 Guardando JSON V5.4 ({total_frames_activos} frames útiles de {total_crudo} originales | CalidadUnity={calidad_unity})...")
    paquete_final = {
        "metadata": {
            "formato": "VITA_KEYPOINTS_V5.4",
            "normalize_pose_escala": True,
            "pose_referencia": "distancia_hombros",
            "normalize_hand_escala": True,
            "hand_referencia": "distancia_muneca_mcp_medio",
            "hand_target_palm_dist": HAND_TARGET_PALM_DIST,
            "hand_scale_reject_min": HAND_SCALE_REJECT_MIN,
            "hand_scale_reject_max": HAND_SCALE_REJECT_MAX,
            "hand_trim_padding": HAND_TRIM_PADDING,
            "auditoria_freeze_modo": AUDITORIA_FREEZE_MODO,
            "freeze_sospechosos_mano_izq": info_freeze["izq"]["sospechosos"],
            "freeze_sospechosos_mano_der": info_freeze["der"]["sospechosos"],
            "freeze_modificados_mano_izq": info_freeze["izq"]["modificados"],
            "freeze_modificados_mano_der": info_freeze["der"]["modificados"],
            "freeze_max_run_mano_izq": info_freeze["izq"]["max_run"],
            "freeze_max_run_mano_der": info_freeze["der"]["max_run"],
            "glosa": glosa_base, "video_id": video_id, "fuente": url, "url": url, "origen": "CONADIS",
            "fps": round(fps, 2), "duracion_original_seg": duracion_original,
            "total_frames": total_frames_activos, "frames_procesados": total_frames_activos,
            "ancho": ancho, "alto": alto,
            "trim_aplicado": info_trim["trim_aplicado"],
            "trim_efectivo": info_trim.get("trim_efectivo", False),
            "trim_inicio": info_trim["trim_inicio"], "trim_fin": info_trim["trim_fin"],
            "frames_originales": info_trim["frames_originales"],
            "frames_recortados": total_frames_activos,
            "frames_post_radar_trim": info_trim["frames_recortados"],
            "hand_trim_aplicado": info_hand_trim["hand_trim_aplicado"],
            "hand_trim_efectivo": info_hand_trim["hand_trim_efectivo"],
            "hand_trim_inicio": info_hand_trim["hand_trim_inicio"],
            "hand_trim_fin": info_hand_trim["hand_trim_fin"],
            "frames_antes_hand_trim": info_hand_trim["frames_antes_hand_trim"],
            "frames_despues_hand_trim": info_hand_trim["frames_despues_hand_trim"],
            "qc_pose_pct": round(p_pose, 2), "qc_mano_izq_pct": round(p_izq, 2),
            "qc_mano_der_pct": round(p_der, 2), "qc_ambas_manos_pct": round(p_ambas, 2),
            "qc_cualquier_mano_pct": round(p_cualquier, 2),
            "qc_max_gap_sin_mano": metricas["max_gap_sin_mano"],
            "qc_max_gap_mano_izq": metricas["max_gap_mano_izq"],
            "qc_max_gap_mano_der": metricas["max_gap_mano_der"],
            "mano_dominante": mano_dominante,
            "calidad_unity": calidad_unity,
            "motivo_calidad": motivo_calidad
        },
        "frames": datos_frames_limpios
    }

    with open(ruta_json, 'w', encoding='utf-8') as f:
        json.dump(paquete_final, f, separators=(',', ':'))

    ruta_reporte_freeze = escribir_reporte_freeze(ruta_json, info_freeze)
    if ruta_reporte_freeze:
        print(f"📋 Reporte freeze: {os.path.basename(ruta_reporte_freeze)}")
        
    registro_manifiesto.update({"EstadoProceso": "EXITO"})
    registrar_manifiesto(registro_manifiesto)
    print(f"✅ ¡Completado: {nombre_json}!\n")
    return True

# ══════════════════════════════════════════════════════════
def iniciar_procesamiento_masivo():
    print("=" * 70)
    print("🚀 FÁBRICA V.I.T.A. (V5.4 - VALIDACIÓN SEGURA)")
    print("=" * 70)
    
    try:
        with open(ARCHIVO_CSV_ENTRADA, mode='r', encoding='utf-8-sig') as f:
            videos_a_procesar = [fila for fila in csv.DictReader(f, delimiter=';') if fila.get("AptoUnity") == "SI"]
    except Exception as e:
        sys.exit(f"❌ Error al abrir el CSV: {e}")

    videos_ya_procesados, conteo_glosas = cargar_manifiesto()
    
    if MODO_PRUEBA:
        videos_pendientes = [v for v in videos_a_procesar if v.get("GlosaID") in GLOSAS_PRUEBA and v.get("VideoID") not in videos_ya_procesados]
        print(f"⚠️ MODO PRUEBA V5.4: Procesando {len(videos_pendientes)} videos: {GLOSAS_PRUEBA}.")
    else:
        videos_pendientes = [v for v in videos_a_procesar if v.get("VideoID") not in videos_ya_procesados]
        print(f"🚀 MODO MASIVO V5.4: Procesando {len(videos_pendientes)} videos aptos para Unity.")
        
    for i, fila in enumerate(videos_pendientes, 1):
        glosa = fila.get("GlosaID")
        variante_num = conteo_glosas.get(glosa, 0) + 1
        
        if procesar_video(fila, variante_num):
            conteo_glosas[glosa] = variante_num
        time.sleep(1) 
        
    print("🎉 EXPERIMENTO TERMINADO. Revisa el archivo CSV generado.")

if __name__ == "__main__":
    iniciar_procesamiento_masivo()
