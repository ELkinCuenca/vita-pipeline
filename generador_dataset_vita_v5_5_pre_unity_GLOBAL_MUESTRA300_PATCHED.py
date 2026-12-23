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
# CONFIGURACIÓN V5.5_GLOBAL - MUESTRA DE AUDITORÍA 300 JSON
# ══════════════════════════════════════════════════════════
ARCHIVO_CSV_ENTRADA = "corpus_conadis_unity_relevantes.csv"
CARPETA_SALIDA = "Dataset_VITA_JSON_V5_5_PRE_UNITY_GLOBAL_MUESTRA300"
ARCHIVO_MANIFIESTO = "manifest_procesamiento_v5_5_pre_unity_global_muestra300.csv"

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
MODO_PRUEBA = False

# Modo de auditoría inicial: intenta procesar el corpus hasta conseguir 300 JSON exitosos.
MODO_MUESTRA_AUDITORIA = True
LIMITE_JSON_EXITOSOS_MUESTRA = 300
PAUSA_ENTRE_DESCARGAS = 1.0

# Para una muestra de 300 no conviene guardar todos los MP4 descargados.
CONSERVAR_VIDEOS_DESCARGADOS = False
CARPETA_VIDEOS_DESCARGADOS = "Videos_CONADIS_DESCARGADOS_VITA"
if CONSERVAR_VIDEOS_DESCARGADOS and not os.path.exists(CARPETA_VIDEOS_DESCARGADOS):
    os.makedirs(CARPETA_VIDEOS_DESCARGADOS)

UMBRAL_DIVERGENCIA_MUNECA_GLOBAL = 0.35
GLOSAS_PRUEBA = []
# Glosas que, para Unity, deben conservar ambas manos. Amplía este set con glosas bimanuales críticas del corpus.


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
                glosa = fila.get("Glosa")
                estado = fila.get("EstadoProceso")

                # Solo saltamos videos realmente exitosos. Los fallidos pueden reintentarse.
                if estado == "EXITO" and video_id:
                    videos_procesados.add(video_id)

                # Pero cualquier intento reserva el índice de variante para no contaminar nombres base.
                if glosa and video_id:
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
                "PctManoIzqGlobal", "PctManoDerGlobal", "PctAmbasManosGlobal", "PctContactoGlobal",
                "DistMinPalmasGlobal", "DistPromPalmasGlobal", "ContactoGlobalMedible", "BimanualDetectada", "PctFramesBimanualesDetectados",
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


def detectar_bimanualidad_dinamica(datos_frames):
    if not datos_frames: return False, 0.0, 0.0, 0.0
    energia_izq = 0.0
    energia_der = 0.0
    frames_ambas = 0
    prev_izq = None
    prev_der = None
    for f in datos_frames:
        m_izq = f.get("mano_izquierda_global")
        m_der = f.get("mano_derecha_global")
        if m_izq and len(m_izq) == 21 and m_der and len(m_der) == 21: frames_ambas += 1
        c_izq = f.get("centro_palma_izquierda_global")
        c_der = f.get("centro_palma_derecha_global")
        if c_izq and prev_izq: energia_izq += ((c_izq["x"] - prev_izq["x"])**2 + (c_izq["y"] - prev_izq["y"])**2 + (c_izq["z"] - prev_izq["z"])**2)**0.5
        if c_der and prev_der: energia_der += ((c_der["x"] - prev_der["x"])**2 + (c_der["y"] - prev_der["y"])**2 + (c_der["z"] - prev_der["z"])**2)**0.5
        if c_izq: prev_izq = c_izq
        if c_der: prev_der = c_der
    pct_ambas = frames_ambas / len(datos_frames) if datos_frames else 0.0
    es_bimanual = (pct_ambas > 0.15) and (energia_izq > 0.5) and (energia_der > 0.5)
    return es_bimanual, round(energia_izq, 4), round(energia_der, 4), round(pct_ambas, 4)

def calcular_mano_global(mano_abs_filtrada, pose_cruda_abs, pose_norm, lado):
    if not mano_abs_filtrada or not pose_cruda_abs or not pose_norm:
        return []
    if len(mano_abs_filtrada) < 21 or len(pose_cruda_abs) < 33 or len(pose_norm) < 33:
        return []

    p11_raw = pose_cruda_abs[11]
    p12_raw = pose_cruda_abs[12]
    dist_hombros_raw = calc_dist(p11_raw, p12_raw)
    if dist_hombros_raw < 0.001:
        return []

    mid_x_raw = (p11_raw["x"] + p12_raw["x"]) / 2.0
    mid_y_raw = (p11_raw["y"] + p12_raw["y"]) / 2.0
    mid_z_raw = (p11_raw["z"] + p12_raw["z"]) / 2.0

    wrist_idx = 15 if lado == "izq" else 16

    z_pose_wrist_norm = pose_norm[wrist_idx]["z"]
    z_hand_wrist_raw = mano_abs_filtrada[0]["z"]

    mano_global = []
    for p in mano_abs_filtrada:
        x_g = (p["x"] - mid_x_raw) / dist_hombros_raw
        y_g = (p["y"] - mid_y_raw) / dist_hombros_raw

        # Z honesta: profundidad de la mano relativa a su propia muñeca,
        # anclada al z normalizado de la muñeca de pose.
        z_g = z_pose_wrist_norm + ((p["z"] - z_hand_wrist_raw) / dist_hombros_raw)

        mano_global.append({
            "x": round(x_g, 4),
            "y": round(y_g, 4),
            "z": round(z_g, 4),
            "v": round(p.get("v", 1.0), 4)
        })

    return mano_global

def calc_bbox(mano_global):
    if not mano_global: return None
    xs = [p["x"] for p in mano_global]
    ys = [p["y"] for p in mano_global]
    xmin, xmax = min(xs), max(xs)
    ymin, ymax = min(ys), max(ys)
    return {"x_min": round(xmin, 4), "y_min": round(ymin, 4), "x_max": round(xmax, 4), "y_max": round(ymax, 4), "area": round((xmax - xmin) * (ymax - ymin), 4)}

def calc_palm_center(mano_global):
    if not mano_global: return None
    pts = [mano_global[0], mano_global[5], mano_global[9], mano_global[17]]
    return {"x": round(sum(p["x"] for p in pts) / 4.0, 4), "y": round(sum(p["y"] for p in pts) / 4.0, 4), "z": round(sum(p["z"] for p in pts) / 4.0, 4)}

def calc_palm_normal(mano_global):
    if not mano_global: return None
    p0, p5, p17 = mano_global[0], mano_global[5], mano_global[17]
    v1 = [p5["x"] - p0["x"], p5["y"] - p0["y"], p5["z"] - p0["z"]]
    v2 = [p17["x"] - p0["x"], p17["y"] - p0["y"], p17["z"] - p0["z"]]
    cross_x = v1[1]*v2[2] - v1[2]*v2[1]
    cross_y = v1[2]*v2[0] - v1[0]*v2[2]
    cross_z = v1[0]*v2[1] - v1[1]*v2[0]
    mag = (cross_x**2 + cross_y**2 + cross_z**2)**0.5
    if mag < 1e-6: return {"x": 0.0, "y": 0.0, "z": 0.0, "mag": round(mag, 6)}
    return {"x": round(cross_x/mag, 4), "y": round(cross_y/mag, 4), "z": round(cross_z/mag, 4), "mag": round(mag, 6)}

def calcular_divergencia(pose_wrist, hand_wrist):
    if not pose_wrist or not hand_wrist: return -1.0
    return round(((pose_wrist["x"] - hand_wrist["x"])**2 + (pose_wrist["y"] - hand_wrist["y"])**2 + (pose_wrist["z"] - hand_wrist["z"])**2)**0.5, 4)

def evaluar_calidad_espacial(m_izq, m_der, div_izq, div_der, n_izq, n_der):
    if not m_izq and not m_der: return "NO_MEDIBLE", "manos_perdidas"
    div_alta_izq = div_izq > UMBRAL_DIVERGENCIA_MUNECA_GLOBAL
    div_alta_der = div_der > UMBRAL_DIVERGENCIA_MUNECA_GLOBAL
    norm_deg_izq = n_izq and n_izq.get("mag", 1) < 1e-4
    norm_deg_der = n_der and n_der.get("mag", 1) < 1e-4
    if m_izq and m_der:
        if div_alta_izq or div_alta_der: return "BAJA", "divergencia_pose_hand_alta"
        if norm_deg_izq or norm_deg_der: return "BAJA", "normal_palma_degenerada"
        return "ALTA", "ambas_manos_globales_validas"
    else:
        if (m_izq and div_alta_izq) or (m_der and div_alta_der): return "BAJA", "divergencia_pose_hand_alta"
        if (m_izq and norm_deg_izq) or (m_der and norm_deg_der): return "BAJA", "normal_palma_degenerada"
        if not m_izq: return "MEDIA", "mano_izquierda_perdida"
        return "MEDIA", "mano_derecha_perdida"

def estimar_contacto_global(mano_izq, mano_der, palm_izq, palm_der, bbox_izq, bbox_der, div_izq, div_der):
    res = {"contacto_global_medible": False, "distancia_palmas_global_2d": 0.0, "distancia_palmas_global_3d": 0.0, "posible_contacto_global": False, "confianza_contacto_global": 0.0, "tipo_contacto_estimado": "no_medible"}
    if not (mano_izq and mano_der and palm_izq and palm_der and bbox_izq and bbox_der): return res
    res["contacto_global_medible"] = True
    dist_2d = ((palm_izq["x"] - palm_der["x"])**2 + (palm_izq["y"] - palm_der["y"])**2)**0.5
    dist_3d = ((palm_izq["x"] - palm_der["x"])**2 + (palm_izq["y"] - palm_der["y"])**2 + (palm_izq["z"] - palm_der["z"])**2)**0.5
    res["distancia_palmas_global_2d"] = round(dist_2d, 4)
    res["distancia_palmas_global_3d"] = round(dist_3d, 4)
    overlap_x = max(0, min(bbox_izq["x_max"], bbox_der["x_max"]) - max(bbox_izq["x_min"], bbox_der["x_min"]))
    overlap_y = max(0, min(bbox_izq["y_max"], bbox_der["y_max"]) - max(bbox_izq["y_min"], bbox_der["y_min"]))
    overlap = (overlap_x > 0 and overlap_y > 0)
    posible = overlap and dist_2d < 0.15
    res["posible_contacto_global"] = posible
    div_valida = (0 <= div_izq < UMBRAL_DIVERGENCIA_MUNECA_GLOBAL) and (0 <= div_der < UMBRAL_DIVERGENCIA_MUNECA_GLOBAL)
    if posible:
        if div_valida:
            res["confianza_contacto_global"] = 0.8
            if palm_der["z"] < palm_izq["z"] - 0.04 and overlap: res["tipo_contacto_estimado"] = "derecha_sobre_izquierda"
            elif palm_izq["z"] < palm_der["z"] - 0.04 and overlap: res["tipo_contacto_estimado"] = "izquierda_sobre_derecha"
            elif abs(palm_izq["z"] - palm_der["z"]) < 0.04 and dist_3d < 0.1: res["tipo_contacto_estimado"] = "palmas_enfrentadas"
            else: res["tipo_contacto_estimado"] = "contacto_cercano"
        else:
            res["confianza_contacto_global"] = 0.4
            res["tipo_contacto_estimado"] = "indeterminado"
    else:
        res["tipo_contacto_estimado"] = "ninguno"
    return res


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
        """
        Devuelve puntos de muñeca para el radar cinético sin romper si MediaPipe
        perdió pose o mano en un frame.

        En algunos videos, las llaves internas existen pero su valor es None:
        frame["_pose_muneca_izq_cruda"] = None.
        El código anterior hacía .get("v") sobre None y detenía toda la muestra.
        """
        if not frame:
            return None, None

        pose_izq = frame.get("_pose_muneca_izq_cruda") or {}
        pose_der = frame.get("_pose_muneca_der_cruda") or {}

        m_izq = pose_izq if pose_izq.get("v", 1.0) > 0.3 else frame.get("_mano_izquierda_abs")
        m_der = pose_der if pose_der.get("v", 1.0) > 0.3 else frame.get("_mano_derecha_abs")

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

    bimanual, e_izq, e_der, pct = detectar_bimanualidad_dinamica(datos_frames)
    metricas["bimanual_detectada"] = bimanual
    metricas["energia_mano_izq"] = e_izq
    metricas["energia_mano_der"] = e_der
    metricas["pct_ambas_manos_globales"] = pct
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
    bimanual_detectada = metricas.get("bimanual_detectada", False)
    requiere_ambas = es_bimanual_csv or bimanual_detectada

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

    if not glosa_base or not video_id or not url:
        registro_manifiesto.update({
            "EstadoProceso": "FALLIDO_FILA_INVALIDA",
            "Error": "Fila incompleta: falta GlosaID, VideoID o URL"
        })
        registrar_manifiesto(registro_manifiesto)
        return False

    nombre_json = f"{glosa_base}.json" if variante_num == 1 else f"{glosa_base}_VAR{variante_num:02d}.json"
    ruta_json = os.path.join(CARPETA_SALIDA, nombre_json)
    video_temporal = f"temp_{nombre_seguro(video_id)}.mp4"
    registro_manifiesto["ArchivoJSON"] = nombre_json

    print(f"⬇️ Descargando {video_id} ({nombre_json})...")
    ydl_opts = {
        # Preferir MP4 progresivo con video+audio para evitar dependencia de FFmpeg en modo muestra.
        "format": "best[ext=mp4][vcodec!=none][acodec!=none][height<=720]/best[ext=mp4][vcodec!=none][acodec!=none]/best[vcodec!=none][acodec!=none]",
        "outtmpl": video_temporal,
        "quiet": True,
        "nocheckcertificate": True,
        "no_warnings": True
    }
    
    try:
        if os.path.exists(video_temporal): os.remove(video_temporal)
        with yt_dlp.YoutubeDL(ydl_opts) as ydl: ydl.download([url])
        if CONSERVAR_VIDEOS_DESCARGADOS and os.path.exists(video_temporal):
            import shutil
            safe_name = f"descargado_{glosa_base}_{video_id}.mp4"
            target_path = os.path.join(CARPETA_VIDEOS_DESCARGADOS, safe_name)
            if os.path.exists(target_path): os.remove(target_path)
            shutil.copy(video_temporal, target_path)
    except Exception as e:
        registro_manifiesto.update({
            "EstadoProceso": "FALLIDO_DESCARGA",
            "Error": str(e)
        })
        registrar_manifiesto(registro_manifiesto)
        if os.path.exists(video_temporal):
            os.remove(video_temporal)
        return False

    print(f"⚙️ Analizando esqueleto con Validación V5.5_GLOBAL...")
    cap = cv2.VideoCapture(video_temporal)
    if not cap.isOpened():
        registro_manifiesto.update({
            "EstadoProceso": "FALLIDO_VIDEO",
            "Error": "No se pudo abrir video descargado"
        })
        registrar_manifiesto(registro_manifiesto)
        if os.path.exists(video_temporal):
            os.remove(video_temporal)
        return False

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
                pose_cruda_abs = [redondear_punto(lm, tipo="pose") for lm in results.pose_landmarks.landmark]
                frame_data["_pose_cruda_abs"] = pose_cruda_abs
                crudo_pose = normalize_pose_scale(pose_cruda_abs, prev_normalized_pose)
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
                frame_data["_mano_izquierda_filtrada_abs"] = ema_izq
                frame_data["_freeze_izq"] = freeze_izq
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
                frame_data["_mano_derecha_filtrada_abs"] = ema_der
                frame_data["_freeze_der"] = freeze_der
                prev_ema_der = ema_der
                prev_dist_der = dist_der
                prev_out_der = out_der
                prev_freeze_der = freeze_der
            else:
                prev_ema_der, prev_dist_der, prev_out_der, prev_freeze_der = None, None, [], 0

            if results.face_landmarks and len(results.face_landmarks.landmark) > max(INDICES_CARA):
                frame_data["cara"] = [redondear_punto(results.face_landmarks.landmark[i], tipo="cara", index=i) for i in INDICES_CARA]
                
            pose_norm = frame_data.get("pose")
            pose_cruda = frame_data.get("_pose_cruda_abs")
            
            # Use absolute smoothed hand from procesar_mano but only if the hand wasn't rejected
            ema_i = frame_data.get("_mano_izquierda_filtrada_abs") if frame_data.get("mano_izquierda") else None
            ema_d = frame_data.get("_mano_derecha_filtrada_abs") if frame_data.get("mano_derecha") else None
            
            # Construct global hands
            mano_izq_g = calcular_mano_global(ema_i, pose_cruda, pose_norm, "izq")
            mano_der_g = calcular_mano_global(ema_d, pose_cruda, pose_norm, "der")
            
            frame_data["mano_izquierda_global"] = mano_izq_g
            frame_data["mano_derecha_global"] = mano_der_g
            
            pose_valida = len(pose_norm) > 16 if pose_norm else False
            frame_data["ancla_muneca_pose_izquierda"] = pose_norm[15] if pose_valida else None
            frame_data["ancla_muneca_pose_derecha"] = pose_norm[16] if pose_valida else None
            frame_data["ancla_muneca_hand_izquierda"] = mano_izq_g[0] if mano_izq_g else None
            frame_data["ancla_muneca_hand_derecha"] = mano_der_g[0] if mano_der_g else None
            
            div_izq = calcular_divergencia(frame_data["ancla_muneca_pose_izquierda"], frame_data["ancla_muneca_hand_izquierda"])
            div_der = calcular_divergencia(frame_data["ancla_muneca_pose_derecha"], frame_data["ancla_muneca_hand_derecha"])
            frame_data["divergencia_muneca_izquierda_global"] = div_izq
            frame_data["divergencia_muneca_derecha_global"] = div_der
            frame_data["divergencia_pose_hand_izquierda_alta"] = div_izq > UMBRAL_DIVERGENCIA_MUNECA_GLOBAL
            frame_data["divergencia_pose_hand_derecha_alta"] = div_der > UMBRAL_DIVERGENCIA_MUNECA_GLOBAL
            
            frame_data["centro_palma_izquierda_global"] = calc_palm_center(mano_izq_g)
            frame_data["centro_palma_derecha_global"] = calc_palm_center(mano_der_g)
            
            n_izq = calc_palm_normal(mano_izq_g)
            n_der = calc_palm_normal(mano_der_g)
            frame_data["normal_palma_izquierda_global"] = n_izq
            frame_data["normal_palma_derecha_global"] = n_der
            
            bbox_izq = calc_bbox(mano_izq_g)
            bbox_der = calc_bbox(mano_der_g)
            frame_data["bbox_mano_izquierda"] = bbox_izq
            frame_data["bbox_mano_derecha"] = bbox_der
            
            contacto = estimar_contacto_global(mano_izq_g, mano_der_g, frame_data["centro_palma_izquierda_global"], frame_data["centro_palma_derecha_global"], bbox_izq, bbox_der, div_izq, div_der)
            frame_data.update(contacto)
            
            calidad, motivo = evaluar_calidad_espacial(bool(mano_izq_g), bool(mano_der_g), div_izq, div_der, n_izq, n_der)
            frame_data["calidad_espacial_frame"] = calidad
            frame_data["motivo_calidad_espacial_frame"] = motivo
            
            frame_data["mano_izquierda_global_interpolada"] = frame_data.get("_freeze_izq", 0) > 0
            frame_data["mano_derecha_global_interpolada"] = frame_data.get("_freeze_der", 0) > 0
            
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
        "FPS": round(fps, 2),
        "PctManoIzqGlobal": "0%",
        "PctManoDerGlobal": "0%",
        "PctAmbasManosGlobal": "0%",
        "PctContactoGlobal": "0%",
        "DistMinPalmasGlobal": 0.0,
        "DistPromPalmasGlobal": 0.0,
        "ContactoGlobalMedible": "SI",
        "BimanualDetectada": "SI" if metricas.get("bimanual_detectada") else "NO",
        "PctFramesBimanualesDetectados": f"{metricas.get('pct_ambas_manos_globales', 0)*100:.1f}%"
    })
    
    g_izq = sum(1 for f in datos_frames_limpios if f.get("mano_izquierda_global"))
    g_der = sum(1 for f in datos_frames_limpios if f.get("mano_derecha_global"))
    g_ambas = sum(1 for f in datos_frames_limpios if f.get("mano_izquierda_global") and f.get("mano_derecha_global"))
    g_contacto = sum(1 for f in datos_frames_limpios if f.get("posible_contacto_global"))
    dist_global = [f.get("distancia_palmas_global_3d") for f in datos_frames_limpios if f.get("contacto_global_medible")]
    
    if total_frames_activos > 0:
        registro_manifiesto["PctManoIzqGlobal"] = f"{(g_izq/total_frames_activos)*100:.1f}%"
        registro_manifiesto["PctManoDerGlobal"] = f"{(g_der/total_frames_activos)*100:.1f}%"
        registro_manifiesto["PctAmbasManosGlobal"] = f"{(g_ambas/total_frames_activos)*100:.1f}%"
        registro_manifiesto["PctContactoGlobal"] = f"{(g_contacto/total_frames_activos)*100:.1f}%"
        registro_manifiesto["ContactoGlobalMedible"] = "SI" if g_ambas > 0 else "NO"
    
    if dist_global:
        registro_manifiesto["DistMinPalmasGlobal"] = round(min(dist_global), 4)
        registro_manifiesto["DistPromPalmasGlobal"] = round(sum(dist_global)/len(dist_global), 4)
    
    if total_frames_activos == 0 or p_cualquier < UMBRAL_MINIMO_MANOS or p_pose < UMBRAL_MINIMO_POSE:
        print(f"⚠️ QC Fallido tras Trim. Descartando.")
        registro_manifiesto.update({"EstadoProceso": "FALLIDO_MEDIAPIPE", "Error": "Fallo en QC"})
        registrar_manifiesto(registro_manifiesto)
        return False

    datos_frames_limpios = limpiar_campos_internos(datos_frames_limpios)

    print(f"💾 Guardando JSON V5.5_GLOBAL ({total_frames_activos} frames útiles de {total_crudo} originales | CalidadUnity={calidad_unity})...")
    paquete_final = {
        "metadata": {
            "formato": "VITA_KEYPOINTS_V5.5_GLOBAL",
            "usa_manos_globales": True,
            "sistema_coordenadas_global": "pose_normalizada_por_hombros",
            "z_manos_globales": "relativa_a_muneca_pose",
            "z_contacto_confianza": "MEDIA_BAJA",
            "contacto_global_soportado": True,
            "contacto_global_medible_en_video": g_ambas > 0,
            "frames_contacto_global_medible": g_ambas,
            "exporta_normales_palma": True,
            "exporta_bbox_manos": True,
            "exporta_anclas_muneca": True,
            "bimanual_csv": str(fila_csv.get("Bimanual", "")).strip().upper() == "SI",
            "bimanual_detectada": metricas.get("bimanual_detectada", False),
            "requiere_ambas_manos_unity": (str(fila_csv.get("Bimanual", "")).strip().upper() == "SI" or metricas.get("bimanual_detectada", False)),
            "fuente_bimanualidad": "csv_y_dinamica",
            "energia_mano_izquierda_global": metricas.get("energia_mano_izq", 0.0),
            "energia_mano_derecha_global": metricas.get("energia_mano_der", 0.0),
            "pct_ambas_manos_globales": metricas.get("pct_ambas_manos_globales", 0.0),
            "qc_mano_izq_global_pct": round((g_izq/max(1, total_frames_activos))*100, 2),
            "qc_mano_der_global_pct": round((g_der/max(1, total_frames_activos))*100, 2),
            "qc_ambas_manos_global_pct": round((g_ambas/max(1, total_frames_activos))*100, 2),
            "qc_contacto_global_pct": round((g_contacto/max(1, total_frames_activos))*100, 2),
            "dist_min_palmas_global": round(min(dist_global), 4) if dist_global else -1,
            "dist_prom_palmas_global": round(sum(dist_global)/len(dist_global), 4) if dist_global else -1,
            "divergencia_prom_muneca_izq": round(sum(f.get("divergencia_muneca_izquierda_global", 0) for f in datos_frames_limpios if f.get("divergencia_muneca_izquierda_global", -1) >= 0)/max(1, g_izq), 4),
            "divergencia_prom_muneca_der": round(sum(f.get("divergencia_muneca_derecha_global", 0) for f in datos_frames_limpios if f.get("divergencia_muneca_derecha_global", -1) >= 0)/max(1, g_der), 4),
            "divergencia_max_muneca_izq": round(max([f.get("divergencia_muneca_izquierda_global", -1) for f in datos_frames_limpios] + [-1]), 4),
            "divergencia_max_muneca_der": round(max([f.get("divergencia_muneca_derecha_global", -1) for f in datos_frames_limpios] + [-1]), 4),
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
    print(f"✅ ¡Completado: {nombre_json}!")
    print("--- DIAGNÓSTICO GLOBAL V5.5 ---")
    print(f"Frames con mano izq global: {g_izq}")
    print(f"Frames con mano der global: {g_der}")
    print(f"Frames con ambas manos globales: {g_ambas}")
    print(f"Frames con contacto global posible: {g_contacto}")
    print(f"Pct contacto global posible: {(g_contacto/max(1, total_frames_activos))*100:.1f}%")
    if dist_global:
        print(f"Dist minima palmas global: {min(dist_global):.4f}")
        print(f"Dist prom palmas global: {sum(dist_global)/len(dist_global):.4f}")
    print("\n")
    return True

# ══════════════════════════════════════════════════════════
def contar_exitos_manifest():
    """Cuenta JSON exitosos ya registrados para poder reanudar una muestra interrumpida."""
    if not os.path.exists(ARCHIVO_MANIFIESTO):
        return 0

    total = 0
    with open(ARCHIVO_MANIFIESTO, mode='r', encoding='utf-8-sig') as f:
        lector = csv.DictReader(f, delimiter=';')
        for fila in lector:
            if fila.get("EstadoProceso") == "EXITO":
                total += 1
    return total


def registrar_fallo_runtime(fila_csv, variante_num, error):
    """Registra excepciones inesperadas para que una corrida masiva no pierda trazabilidad."""
    video_id = fila_csv.get("VideoID")
    glosa_base = fila_csv.get("GlosaID")
    url = fila_csv.get("URL")
    nombre_json = f"{glosa_base}.json" if variante_num == 1 else f"{glosa_base}_VAR{variante_num:02d}.json"

    registrar_manifiesto({
        "VideoID": video_id,
        "Glosa": glosa_base,
        "ArchivoJSON": nombre_json,
        "URL": url,
        "EstadoProceso": "FALLIDO_RUNTIME",
        "Fecha": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "Error": str(error)
    })


def iniciar_procesamiento_masivo():
    print("=" * 70)
    print("🚀 FÁBRICA V.I.T.A. (V5.5_GLOBAL - VALIDACIÓN SEGURA)")
    print("=" * 70)
    
    try:
        with open(ARCHIVO_CSV_ENTRADA, mode='r', encoding='utf-8-sig') as f:
            videos_a_procesar = [fila for fila in csv.DictReader(f, delimiter=';') if fila.get("AptoUnity") == "SI"]
    except Exception as e:
        sys.exit(f"❌ Error al abrir el CSV: {e}")

    videos_ya_procesados, conteo_glosas = cargar_manifiesto()
    
    if MODO_PRUEBA:
        videos_pendientes = [v for v in videos_a_procesar if v.get("GlosaID") in GLOSAS_PRUEBA and v.get("VideoID") not in videos_ya_procesados]
        print(f"⚠️ MODO PRUEBA V5.5_GLOBAL: Procesando {len(videos_pendientes)} videos: {GLOSAS_PRUEBA}.")
    else:
        videos_pendientes = [v for v in videos_a_procesar if v.get("VideoID") not in videos_ya_procesados]
        if MODO_MUESTRA_AUDITORIA:
            print(f"🧪 MODO MUESTRA V5.5_GLOBAL: buscando {LIMITE_JSON_EXITOSOS_MUESTRA} JSON exitosos desde {len(videos_pendientes)} videos aptos.")
        else:
            print(f"🚀 MODO MASIVO V5.5_GLOBAL: Procesando {len(videos_pendientes)} videos aptos para Unity.")
        
    exitosos_previos = contar_exitos_manifest() if MODO_MUESTRA_AUDITORIA else 0
    exitosos = exitosos_previos
    intentos = 0

    if MODO_MUESTRA_AUDITORIA and exitosos_previos > 0:
        print(f"🔁 Reanudando muestra: ya existen {exitosos_previos}/{LIMITE_JSON_EXITOSOS_MUESTRA} JSON exitosos en el manifest.")

    for i, fila in enumerate(videos_pendientes, 1):
        if MODO_MUESTRA_AUDITORIA and exitosos >= LIMITE_JSON_EXITOSOS_MUESTRA:
            print(f"✅ Muestra completada: {exitosos} JSON exitosos.")
            break

        glosa = fila.get("GlosaID")
        variante_num = conteo_glosas.get(glosa, 0) + 1

        # Reservar el índice de variante antes de procesar, aunque falle la descarga.
        conteo_glosas[glosa] = variante_num

        intentos += 1
        try:
            ok = procesar_video(fila, variante_num)
        except Exception as e:
            ok = False
            print(f"❌ FALLIDO_RUNTIME en {fila.get('VideoID')} ({fila.get('GlosaID')}): {e}")
            registrar_fallo_runtime(fila, variante_num, e)

            # Limpieza defensiva del archivo temporal si quedó abierto/parcial.
            video_temporal = f"temp_{nombre_seguro(fila.get('VideoID'))}.mp4"
            if os.path.exists(video_temporal):
                try:
                    os.remove(video_temporal)
                except Exception:
                    pass

        if ok:
            exitosos += 1

        if MODO_MUESTRA_AUDITORIA:
            print(f"📊 Progreso muestra: {exitosos}/{LIMITE_JSON_EXITOSOS_MUESTRA} JSON exitosos | intentos_nuevos={intentos}")

        time.sleep(PAUSA_ENTRE_DESCARGAS)

    print("🎉 EXPERIMENTO TERMINADO. Revisa el archivo CSV generado.")
    if MODO_MUESTRA_AUDITORIA:
        print(f"📦 Resultado muestra: {exitosos} JSON exitosos totales | intentos nuevos={intentos}.")

if __name__ == "__main__":
    iniciar_procesamiento_masivo()
