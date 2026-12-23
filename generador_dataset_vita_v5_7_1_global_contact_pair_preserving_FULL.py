import cv2
import mediapipe as mp
import yt_dlp
import os
import json
import csv
import sys
import time
from datetime import datetime

# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# CONFIGURACION V5.7.1_GLOBAL_CONTACT_PAIR_PRESERVING - CORRIDA FULL
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
ARCHIVO_CSV_ENTRADA = "corpus_pair_mode_only.csv"
CARPETA_SALIDA = "Dataset_VITA_JSON_V5_7_3_GLOBAL_CONTACT_PAIR_PRESERVING_FULL"
ARCHIVO_MANIFIESTO = "manifest_procesamiento_v5_7_3_global_contact_pair_preserving_full.csv"
ARCHIVO_FALLOS_MUESTRA_BASE = "manifest_v5_7_3_fallos_muestra_base.csv"

UMBRAL_MINIMO_MANOS = 30.0
UMBRAL_MINIMO_POSE = 50.0

# ParÃ¡metros V5.4: evita freeze indefinido, rechaza escala anatÃ³mica extrema y clasifica calidad Unity.
HAND_TARGET_PALM_DIST = 0.055      # Distancia anatÃ³mica normalizada p0â†’p9 que Unity recibirÃ¡.
HAND_DIST_MIN = 0.012              # Distancia cruda mÃ­nima vÃ¡lida p0â†’p9.
HAND_DIST_MAX = 0.160              # Distancia cruda mÃ¡xima vÃ¡lida p0â†’p9.
HAND_JUMP_THRESHOLD = 0.30         # Cambio relativo permitido antes de considerar outlier.
HAND_MAX_FREEZE_FRAMES = 3         # Nunca congelar mÃ¡s de 3 frames consecutivos.
HAND_EXACT_FREEZE_RUN = 18         # AuditorÃ­a post-proceso: corrida exacta sospechosa conservadora.
HAND_EXACT_FREEZE_KEEP = 4         # Si el modo destructivo se activa, frames exactos que se conservan.
HAND_SCALE_REJECT_MIN = 0.45       # Si target/dist_ref exige menos escala que esto, la mano cruda estÃ¡ anÃ³malamente grande.
HAND_SCALE_REJECT_MAX = 2.20       # Si target/dist_ref exige mÃ¡s escala que esto, la mano cruda estÃ¡ colapsada o muy lejos.
HAND_TRIM_PADDING = 8              # Padding sincronizado con PADDING_FRAMES del radar cinÃ©tico.
# --- Scoring de calidad V5.7.5 -------------------------------------------------
# C4: puntuar sobre la mano global (la que Unity anima), no sobre la local cruda.
USAR_MANO_GLOBAL_EN_CALIDAD = True
# C1: excluir del calculo de la nota los HAND_TRIM_PADDING frames de rampa que
# recortar_bordes_sin_manos() conserva a proposito en cada extremo. Sin esto el
# clasificador penaliza la glosa por frames que el propio pipeline anadio.
ACOTAR_REGION_ACTIVA_EN_CALIDAD = True
QC_SCORING_VERSION = "5.7.6-C1C3C4C5C6C7"
AUDITORIA_FREEZE_MODO = "diagnostico"  # opciones: "diagnostico", "marcar_perdida", "desactivada"
MODO_PRUEBA = False

# Modo de auditorÃ­a inicial: intenta procesar el corpus hasta conseguir 300 JSON exitosos.
MODO_MUESTRA_AUDITORIA = False
LIMITE_JSON_EXITOSOS_MUESTRA = 300
MAX_INTENTOS_NUEVOS_MUESTRA = 600
MAX_REINTENTOS_POR_VIDEO_MUESTRA = 2
PAUSA_ENTRE_DESCARGAS = 1.0

# Para una muestra de 300 no conviene guardar todos los MP4 descargados.
CONSERVAR_VIDEOS_DESCARGADOS = False
CARPETA_VIDEOS_DESCARGADOS = "Videos_CONADIS_DESCARGADOS_VITA"
USAR_VIDEOS_LOCALES_SI_EXISTEN = True   # si existe descargado_<GLOSA>_<VideoID>.mp4, usarlo sin descargar
if CONSERVAR_VIDEOS_DESCARGADOS and not os.path.exists(CARPETA_VIDEOS_DESCARGADOS):
    os.makedirs(CARPETA_VIDEOS_DESCARGADOS)

UMBRAL_DIVERGENCIA_MUNECA_GLOBAL = 0.35
UMBRAL_DIVERGENCIA_BAJA = 0.20
UMBRAL_DIVERGENCIA_ALTA = 0.60
FORMATO_SALIDA = "VITA_KEYPOINTS_V5.7.3_SUAVIZADO_UNIVERSAL"
VERSION_GENERADOR = "5.7.4"
GAP_INTERPOLATION_GLOBAL_MAX_FRAMES = 3
UMBRAL_CONTACTO_CONFIANZA = 0.75
MIN_RACHA_CONTACTO_VALIDADO = 3
NORMAL_EMA_ALPHA = 0.35
PESO_ANCHORING_BASE = 0.65
PESO_ANCHORING_EMA_ALPHA = 0.45
MAX_DELTA_PESO_ANCHORING_POR_FRAME = 0.18   # tope duro de cambio por frame en peso_anchoring_*
MAX_DELTA_PESO_PAIR_POR_FRAME = 0.15        # tope duro de cambio por frame en peso_pair_activo
PESO_PAIR_ACTIVO_EMA_ALPHA = 0.40           # rampa de entrada/salida del modo pair (~2-3 frames)
MICRO_FADE_FRAMES_EXIT = 5                  # V5.7.4: frames de micro-fade al salir de pair mode (~167ms@30fps, cubre fade_start≥0.1)
UMBRAL_DIVERGENCIA_CONTACTO_MODERADA = 0.55
REPROCESAR_MISMA_MUESTRA_DESDE_MANIFEST = False
MANIFEST_MUESTRA_BASE = "manifest_procesamiento_v5_5_pre_unity_global_muestra300.csv"
GLOSAS_PRUEBA = []
# Glosas que, para Unity, deben conservar ambas manos. AmplÃ­a este set con glosas bimanuales crÃ­ticas del corpus.


if not os.path.exists(CARPETA_SALIDA):
    os.makedirs(CARPETA_SALIDA)

mp_holistic = mp.solutions.holistic
# Set facial ampliado para RNM. Unity V3.6 aÃºn consume 107, 336, 13 y 14,
# pero guardar mÃ¡s puntos ahora evita reprocesar el corpus cuando calibremos RNM.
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
    # Contorno Ãºtil para normalizaciÃ³n RNM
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

                # Pero cualquier intento reserva el Ã­ndice de variante para no contaminar nombres base.
                if glosa and video_id:
                    conteo_glosas[glosa] = conteo_glosas.get(glosa, 0) + 1

    return videos_procesados, conteo_glosas

def registrar_fallo_muestra_base(datos_fila):
    columnas = ["VideoID", "Glosa", "EstadoProceso", "Error", "URL"]
    archivo_existe = os.path.exists(ARCHIVO_FALLOS_MUESTRA_BASE)
    with open(ARCHIVO_FALLOS_MUESTRA_BASE, mode='a', newline='', encoding='utf-8-sig') as f:
        escritor = csv.DictWriter(f, fieldnames=columnas, delimiter=';')
        if not archivo_existe:
            escritor.writeheader()
        escritor.writerow({
            "VideoID": datos_fila.get("VideoID", ""),
            "Glosa": datos_fila.get("Glosa", ""),
            "EstadoProceso": datos_fila.get("EstadoProceso", ""),
            "Error": datos_fila.get("Error", ""),
            "URL": datos_fila.get("URL", "")
        })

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
                "PctManoIzqGlobalObservada", "PctManoDerGlobalObservada",
                "PctManoIzqGlobalAnchored", "PctManoDerGlobalAnchored",
                "PctNormalesEstablesIzq", "PctNormalesEstablesDer",
                "NormalesFlipsCorregidosIzq", "NormalesFlipsCorregidosDer",
                "PctContactoCandidato", "PctContactoValidado",
                "ContactoDescartadoRachaInsuficiente", "ContactoDescartadoManoInterpolada",
                "PerdidaRawHandMissingIzq", "PerdidaRawHandMissingDer",
                "PerdidaPoseMissingIzq", "PerdidaPoseMissingDer",
                "PerdidaLocalHandRejectedIzq", "PerdidaLocalHandRejectedDer",
                "PerdidaGlobalNoCalculableIzq", "PerdidaGlobalNoCalculableDer",
                "PctManoIzqGlobalBlended", "PctManoDerGlobalBlended",
                "PesoAnchoringPromIzq", "PesoAnchoringPromDer",
                "PctContactoObservadoCandidato", "PctContactoObservadoEstable",
                "PctContactoAnchoredCandidato", "PctContactoBlendedCandidato",
                "ContactoPerdidoPorAnchoringFrames",
                "ContactoValidadoConDivergenciaModeradaFrames",
                "ContactoDescartadoDivergenciaExtrema",
                "PctContactoPairCandidato",
                "ContactoPreservadoPorPairModeFrames",
                "ContactoRecuperadoPorPairModeFrames",
                "PesoPairAnchorProm",
                "MuestraBaseComparable",
                "FPS", "Fecha", "Error"]
    
    archivo_existe = os.path.exists(ARCHIVO_MANIFIESTO)
    with open(ARCHIVO_MANIFIESTO, mode='a', newline='', encoding='utf-8-sig') as f:
        escritor = csv.DictWriter(f, fieldnames=columnas, delimiter=';')
        if not archivo_existe: escritor.writeheader()
        escritor.writerow(datos_fila)

    if datos_fila.get("MuestraBaseComparable") == "SI" and str(datos_fila.get("EstadoProceso", "")).startswith("FALLIDO"):
        registrar_fallo_muestra_base(datos_fila)

def determinar_mano_dominante(pct_izq, pct_der):
    # C6 (V5.7.6): 15% era demasiado bajo sobre la region activa: una mano presente
    # 16-24% marcaba la sena como "ambas" y la mandaba a una puerta bimanual que no
    # podia pasar. Ninguna glosa ALTA/MEDIA bimanual tiene la secundaria bajo 45%,
    # asi que subir a 25 no afecta a ninguna sena bimanual real.
    UMBRAL_USO = 25.0
    if pct_izq >= UMBRAL_USO and pct_der >= UMBRAL_USO: return "ambas"
    if pct_izq >= UMBRAL_USO and pct_der < UMBRAL_USO: return "izquierda"
    if pct_der >= UMBRAL_USO and pct_izq < UMBRAL_USO: return "derecha"
    return "ninguna"

def detectar_unimanual_estructural(metricas):
    """Detecta si una mano está estructuralmente ausente en ≥80% de los frames.
    Indica señas inherentemente unimanales (HOLA, ADIOS, GRACIAS, etc.).
    Retorna (es_unimanual, mano_activa) donde mano_activa es 'izquierda'/'derecha'/None.
    Se evalua sobre la region activa (C1): c_mano_* y total_activo son coherentes entre si."""
    total = metricas.get("total_activo") or metricas.get("total", 0)
    if total == 0:
        return False, None
    UMBRAL_AUSENCIA = 0.80
    pct_ausente_der = 1.0 - (metricas.get("c_mano_der", 0) / total)
    pct_ausente_izq = 1.0 - (metricas.get("c_mano_izq", 0) / total)
    if pct_ausente_der >= UMBRAL_AUSENCIA and pct_ausente_izq < UMBRAL_AUSENCIA:
        return True, "izquierda"
    if pct_ausente_izq >= UMBRAL_AUSENCIA and pct_ausente_der < UMBRAL_AUSENCIA:
        return True, "derecha"
    return False, None

# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# ðŸ›¡ï¸ BLINDAJE DE DATOS V5.4 ðŸ›¡ï¸
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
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
        # âš ï¸ FREEZE visual si los hombros colapsan para evitar escalado infinito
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
    - Conserva la forma local de la mano respecto a la muÃ±eca.
    - Normaliza la escala anatÃ³mica usando p0â†’p9 para que una mano cerca de la cÃ¡mara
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
    # V5.4: si la escala necesaria cae fuera del rango anatÃ³mico, no exportar una mano deformada.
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
    - El bug V5.1 era el freeze indefinido: si p0â†’p9 cambiaba >40%, se devolvÃ­a
      prev_out sin actualizar prev_dist. Eso podÃ­a congelar una mano por decenas de frames.
    - Ahora se toleran outliers cortos, pero se reacquiere la mano tras pocos frames.
    - AdemÃ¡s se normaliza la escala local de mano para reducir deformaciones por perspectiva.
    """
    diagnostico = {"estado": "unknown", "motivo": ""}

    if len(puntos_crudos) < 21:
        diagnostico.update({"estado": "raw_hand_missing", "motivo": "MediaPipe no entrego 21 landmarks de mano"})
        return [], None, None, 0, diagnostico

    dist_act = calc_dist(puntos_crudos[0], puntos_crudos[9])

    # Sanity check anatÃ³mico. Si la palma colapsa de verdad, se permite un freeze muy corto.
    if dist_act < HAND_DIST_MIN or dist_act > HAND_DIST_MAX:
        if prev_out and prev_freeze < HAND_MAX_FREEZE_FRAMES:
            diagnostico.update({"estado": "invalid_scale", "motivo": "escala cruda fuera de rango; usando freeze corto"})
            return prev_out, prev_ema, prev_dist, prev_freeze + 1, diagnostico
        diagnostico.update({"estado": "invalid_scale", "motivo": "escala cruda fuera de rango"})
        return [], None, None, 0, diagnostico

    # Outlier temporal: se congela mÃ¡ximo HAND_MAX_FREEZE_FRAMES y luego se reacquiere.
    if prev_dist is not None:
        change = abs(dist_act - prev_dist) / (prev_dist + 1e-6)
        if change > HAND_JUMP_THRESHOLD:
            if prev_out and prev_freeze < HAND_MAX_FREEZE_FRAMES:
                diagnostico.update({"estado": "outlier_jump", "motivo": "salto temporal de escala; usando freeze corto"})
                return prev_out, prev_ema, prev_dist, prev_freeze + 1, diagnostico
            # Re-adquisiciÃ³n: el cambio persistiÃ³, asÃ­ que probablemente no era ruido.
            prev_ema = None

    puntos_suavizados = apply_ema(puntos_crudos, prev_ema, alpha)
    puntos_relativos = normalize_hand_relative(puntos_suavizados)

    if not puntos_relativos:
        diagnostico.update({"estado": "local_hand_rejected", "motivo": "mano local rechazada por escala anatomica"})
        return [], None, None, 0, diagnostico

    diagnostico.update({"estado": "ok", "motivo": ""})
    return puntos_relativos, puntos_suavizados, dist_act, 0, diagnostico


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

        # Z honesta: profundidad de la mano relativa a su propia muÃ±eca,
        # anclada al z normalizado de la muÃ±eca de pose.
        z_g = z_pose_wrist_norm + ((p["z"] - z_hand_wrist_raw) / dist_hombros_raw)

        mano_global.append({
            "x": round(x_g, 4),
            "y": round(y_g, 4),
            "z": round(z_g, 4),
            "v": round(p.get("v", 1.0), 4)
        })

    return mano_global

def clonar_punto(p):
    if not p:
        return None
    q = {
        "x": round(float(p.get("x", 0.0)), 4),
        "y": round(float(p.get("y", 0.0)), 4),
        "z": round(float(p.get("z", 0.0)), 4),
        "v": round(float(p.get("v", 1.0)), 4)
    }
    if "i" in p:
        q["i"] = p["i"]
    return q

def clonar_mano(mano):
    if not mano:
        return []
    return [clonar_punto(p) for p in mano if p]

def mano_global_valida(mano):
    return bool(mano and len(mano) >= 21)

def normal_valida(normal):
    if not normal:
        return False
    mag = (normal.get("x", 0.0)**2 + normal.get("y", 0.0)**2 + normal.get("z", 0.0)**2)**0.5
    return mag > 1e-6 and normal.get("mag", mag) > 1e-8

def punto_muneca_pose(pose_norm, lado):
    if not pose_norm or len(pose_norm) < 33:
        return None
    return pose_norm[15 if lado == "izq" else 16]

def calcular_mano_global_pose_anchored(mano_global_observada, pose_norm, lado):
    """
    V5.6:
    Conserva la forma global observada de V5.5, pero traslada la mano para que
    su punto 0 coincida con la muÃ±eca de pose. No cambia escala ni orientaciÃ³n local.
    """
    if not mano_global_valida(mano_global_observada):
        return []
    muneca_pose = punto_muneca_pose(pose_norm, lado)
    if not muneca_pose:
        return []

    muneca_hand = mano_global_observada[0]
    anchored = []
    for p in mano_global_observada:
        q = {
            "x": round(muneca_pose["x"] + (p["x"] - muneca_hand["x"]), 4),
            "y": round(muneca_pose["y"] + (p["y"] - muneca_hand["y"]), 4),
            "z": round(muneca_pose["z"] + (p["z"] - muneca_hand["z"]), 4),
            "v": round(p.get("v", 1.0), 4)
        }
        if "i" in p:
            q["i"] = p["i"]
        anchored.append(q)
    return anchored

def diagnosticar_estado_global(diag_mano, pose_norm, mano_observada, mano_anchored):
    estado = (diag_mano or {}).get("estado", "unknown")
    motivo = (diag_mano or {}).get("motivo", "")

    if not pose_norm or len(pose_norm) < 33:
        return "pose_missing", "pose corporal no disponible"
    if estado in ("raw_hand_missing", "local_hand_rejected", "invalid_scale", "outlier_jump") and not mano_global_valida(mano_observada):
        return estado, motivo
    if not mano_global_valida(mano_observada):
        return "global_no_calculable", motivo or "mano observada global no calculable"
    if not mano_global_valida(mano_anchored):
        return "global_no_calculable", "mano pose_anchored no calculable"
    if estado in ("invalid_scale", "outlier_jump"):
        return estado, motivo
    return "ok", ""

def normal_a_vector(normal):
    if not normal_valida(normal):
        return None
    return [float(normal["x"]), float(normal["y"]), float(normal["z"])]

def dot_vec(a, b):
    return a[0]*b[0] + a[1]*b[1] + a[2]*b[2]

def normalizar_vec(v):
    mag = (v[0]**2 + v[1]**2 + v[2]**2)**0.5
    if mag < 1e-8:
        return None
    return [v[0]/mag, v[1]/mag, v[2]/mag]

def vec_a_normal(v):
    vn = normalizar_vec(v)
    if not vn:
        return {"x": 0.0, "y": 0.0, "z": 0.0, "mag": 0.0}
    return {"x": round(vn[0], 4), "y": round(vn[1], 4), "z": round(vn[2], 4), "mag": 1.0}

def interpolar_puntos(p0, p1, t):
    puntos = []
    for a, b in zip(p0, p1):
        q = {
            "x": round(a["x"] + (b["x"] - a["x"]) * t, 4),
            "y": round(a["y"] + (b["y"] - a["y"]) * t, 4),
            "z": round(a["z"] + (b["z"] - a["z"]) * t, 4),
            "v": round(min(a.get("v", 1.0), b.get("v", 1.0)), 4)
        }
        if "i" in a:
            q["i"] = a["i"]
        puntos.append(q)
    return puntos

def limitar_paso(valor_prev, valor_nuevo, max_delta):
    if valor_prev is None:
        return valor_nuevo
    delta = valor_nuevo - valor_prev
    if delta > max_delta:
        return round(valor_prev + max_delta, 4)
    if delta < -max_delta:
        return round(valor_prev - max_delta, 4)
    return round(valor_nuevo, 4)

def interpolar_gaps_mano_global(datos_frames, lado, max_gap=GAP_INTERPOLATION_GLOBAL_MAX_FRAMES):
    if not datos_frames:
        return

    nombre = "izquierda" if lado == "izq" else "derecha"
    mano_key = f"mano_{nombre}_global"
    anchored_key = f"mano_{nombre}_global_pose_anchored"
    pose_key = f"ancla_muneca_pose_{nombre}"
    interpolada_key = f"mano_{nombre}_global_interpolada"
    motivo_key = f"motivo_interpolacion_{nombre}"
    estado_key = f"estado_mano_{nombre}_global"
    perdida_key = f"motivo_perdida_mano_{nombre}"

    for f in datos_frames:
        f.setdefault(interpolada_key, False)
        f.setdefault(motivo_key, "")

    i = 0
    n = len(datos_frames)
    while i < n:
        if mano_global_valida(datos_frames[i].get(mano_key)):
            i += 1
            continue

        inicio_gap = i
        while i < n and not mano_global_valida(datos_frames[i].get(mano_key)):
            i += 1
        fin_gap = i
        prev_idx = inicio_gap - 1
        next_idx = fin_gap
        gap_len = fin_gap - inicio_gap

        if prev_idx < 0 or next_idx >= n or gap_len < 1 or gap_len > max_gap:
            continue
        if not mano_global_valida(datos_frames[prev_idx].get(mano_key)) or not mano_global_valida(datos_frames[next_idx].get(mano_key)):
            continue
        if any(not datos_frames[k].get(pose_key) for k in range(inicio_gap, fin_gap)):
            continue

        mano_ini = datos_frames[prev_idx][mano_key]
        mano_fin = datos_frames[next_idx][mano_key]
        for k in range(inicio_gap, fin_gap):
            t = (k - prev_idx) / (next_idx - prev_idx)
            interpolada = interpolar_puntos(mano_ini, mano_fin, t)
            datos_frames[k][mano_key] = interpolada
            datos_frames[k][anchored_key] = clonar_mano(interpolada)
            datos_frames[k][interpolada_key] = True
            datos_frames[k][motivo_key] = "gap_corto_global"
            datos_frames[k][estado_key] = "interpolated_gap_short"
            datos_frames[k][perdida_key] = ""

def blend_mano_global(observada, anchored, peso_anchoring):
    if mano_global_valida(observada) and not mano_global_valida(anchored):
        return clonar_mano(observada)
    if mano_global_valida(anchored) and not mano_global_valida(observada):
        return clonar_mano(anchored)
    if not mano_global_valida(observada) and not mano_global_valida(anchored):
        return []

    peso = max(0.0, min(1.0, float(peso_anchoring)))
    blended = []
    for p_obs, p_anchor in zip(observada, anchored):
        q = {
            "x": round(p_obs["x"] * (1.0 - peso) + p_anchor["x"] * peso, 4),
            "y": round(p_obs["y"] * (1.0 - peso) + p_anchor["y"] * peso, 4),
            "z": round(p_obs["z"] * (1.0 - peso) + p_anchor["z"] * peso, 4),
            "v": round(min(p_obs.get("v", 1.0), p_anchor.get("v", 1.0)), 4)
        }
        if "i" in p_obs:
            q["i"] = p_obs["i"]
        blended.append(q)
    return blended

def evaluar_contacto_manos(mano_izq, mano_der, div_izq, div_der):
    centro_izq = calc_palm_center(mano_izq)
    centro_der = calc_palm_center(mano_der)
    bbox_izq = calc_bbox(mano_izq)
    bbox_der = calc_bbox(mano_der)
    return estimar_contacto_global(mano_izq, mano_der, centro_izq, centro_der, bbox_izq, bbox_der, div_izq, div_der)

def aplicar_contacto_prefijo(frame, prefijo, contacto):
    prefijo_distancia = "observada" if prefijo == "observado" else prefijo
    frame[f"contacto_{prefijo}_medible"] = contacto.get("contacto_global_medible", False)
    frame[f"contacto_{prefijo}_candidato"] = contacto.get("posible_contacto_global", False)
    frame[f"confianza_contacto_{prefijo}"] = contacto.get("confianza_contacto_global", 0.0)
    frame[f"tipo_contacto_{prefijo}"] = contacto.get("tipo_contacto_estimado", "no_medible")
    frame[f"distancia_palmas_{prefijo_distancia}_2d"] = contacto.get("distancia_palmas_global_2d", 0.0)
    frame[f"distancia_palmas_{prefijo_distancia}_3d"] = contacto.get("distancia_palmas_global_3d", 0.0)

def detectar_contactos_pre_blend_v57(datos_frames):
    for f in datos_frames:
        div_obs_izq = f.get("divergencia_muneca_izquierda_global_observada", -1.0)
        div_obs_der = f.get("divergencia_muneca_derecha_global_observada", -1.0)
        div_anchor_izq = f.get("divergencia_muneca_izquierda_global_anchored", -1.0)
        div_anchor_der = f.get("divergencia_muneca_derecha_global_anchored", -1.0)

        contacto_obs = evaluar_contacto_manos(
            f.get("mano_izquierda_global_observada"),
            f.get("mano_derecha_global_observada"),
            div_obs_izq,
            div_obs_der
        )
        aplicar_contacto_prefijo(f, "observado", contacto_obs)

        contacto_anchor = evaluar_contacto_manos(
            f.get("mano_izquierda_global_pose_anchored"),
            f.get("mano_derecha_global_pose_anchored"),
            div_anchor_izq,
            div_anchor_der
        )
        aplicar_contacto_prefijo(f, "anchored", contacto_anchor)

        delta_2d = contacto_anchor.get("distancia_palmas_global_2d", 0.0) - contacto_obs.get("distancia_palmas_global_2d", 0.0)
        delta_3d = contacto_anchor.get("distancia_palmas_global_3d", 0.0) - contacto_obs.get("distancia_palmas_global_3d", 0.0)
        f["delta_distancia_palmas_anchored_vs_observada_2d"] = round(delta_2d, 4)
        f["delta_distancia_palmas_anchored_vs_observada_3d"] = round(delta_3d, 4)
        f["contacto_perdido_por_anchoring"] = bool(
            contacto_obs.get("posible_contacto_global", False)
            and (
                not contacto_anchor.get("posible_contacto_global", False)
                or delta_2d > 0.08
                or delta_3d > 0.12
            )
        )

def marcar_contacto_observado_estable(datos_frames):
    for f in datos_frames:
        f["contacto_observado_estable"] = False
        f["contacto_observado_racha_id"] = 0
        f["contacto_observado_racha_len"] = 0

    run_id = 0
    i = 0
    while i < len(datos_frames):
        if not datos_frames[i].get("contacto_observado_candidato", False):
            i += 1
            continue

        inicio = i
        while i < len(datos_frames) and datos_frames[i].get("contacto_observado_candidato", False):
            i += 1
        fin = i
        largo = fin - inicio
        if largo < MIN_RACHA_CONTACTO_VALIDADO:
            continue

        run_id += 1
        expand_inicio = inicio
        expand_fin = fin
        if inicio > 0 and datos_frames[inicio - 1].get("contacto_observado_medible") and datos_frames[inicio - 1].get("distancia_palmas_observada_2d", 9.0) <= 0.18:
            expand_inicio = inicio - 1
        if fin < len(datos_frames) and datos_frames[fin].get("contacto_observado_medible") and datos_frames[fin].get("distancia_palmas_observada_2d", 9.0) <= 0.18:
            expand_fin = fin + 1

        for k in range(expand_inicio, expand_fin):
            datos_frames[k]["contacto_observado_estable"] = True
            datos_frames[k]["contacto_observado_racha_id"] = run_id
            datos_frames[k]["contacto_observado_racha_len"] = largo

def hay_contacto_cercano_contextual(datos_frames, idx):
    inicio = max(0, idx - 1)
    fin = min(len(datos_frames), idx + 2)
    return any(
        datos_frames[k].get("contacto_observado_estable", False)
        or datos_frames[k].get("contacto_perdido_por_anchoring", False)
        for k in range(inicio, fin)
    )

def calcular_peso_anchoring(frame, lado, contexto_contacto):
    nombre = "izquierda" if lado == "izq" else "derecha"
    observada = frame.get(f"mano_{nombre}_global_observada")
    anchored = frame.get(f"mano_{nombre}_global_pose_anchored")
    interpolada = frame.get(f"mano_{nombre}_global_interpolada", False)
    div = frame.get(f"divergencia_muneca_{nombre}_global_observada", -1.0)

    if mano_global_valida(observada) and not mano_global_valida(anchored):
        return 0.0, "fallback_unica_fuente"
    if mano_global_valida(anchored) and not mano_global_valida(observada):
        return 1.0, "fallback_unica_fuente"
    if not mano_global_valida(observada) and not mano_global_valida(anchored):
        return 1.0, "fallback_unica_fuente"

    if div < 0:
        peso = PESO_ANCHORING_BASE
    elif div < 0.20:
        peso = 0.35
    elif div <= UMBRAL_DIVERGENCIA_MUNECA_GLOBAL:
        peso = 0.55
    elif div <= 0.60:
        peso = 0.80
    else:
        peso = 0.95

    if contexto_contacto:
        peso = min(peso, 0.45)

    if interpolada:
        peso = max(peso, 0.75)

    if contexto_contacto:
        estrategia = "blend_contact_aware"
    elif div > UMBRAL_DIVERGENCIA_MUNECA_GLOBAL:
        estrategia = "anchored_por_divergencia_alta"
    else:
        estrategia = "blend_sin_contacto"

    return round(peso, 4), estrategia

def calcular_pesos_blend_v57(datos_frames):
    prev = {"izquierda": None, "derecha": None}
    for idx, f in enumerate(datos_frames):
        contexto = hay_contacto_cercano_contextual(datos_frames, idx)
        for lado, nombre in (("izq", "izquierda"), ("der", "derecha")):
            peso_raw, estrategia = calcular_peso_anchoring(f, lado, contexto)
            observada = f.get(f"mano_{nombre}_global_observada")
            anchored = f.get(f"mano_{nombre}_global_pose_anchored")
            tiene_alguna = mano_global_valida(observada) or mano_global_valida(anchored)
            tiene_ambas = mano_global_valida(observada) and mano_global_valida(anchored)

            f[f"peso_anchoring_{nombre}_raw"] = peso_raw
            if not tiene_alguna:
                f[f"peso_anchoring_{nombre}"] = peso_raw
                f[f"estrategia_global_{nombre}"] = estrategia
                prev[nombre] = None
                continue

            if tiene_ambas and prev[nombre] is not None:
                peso = prev[nombre] + PESO_ANCHORING_EMA_ALPHA * (peso_raw - prev[nombre])
                peso = limitar_paso(prev[nombre], peso, MAX_DELTA_PESO_ANCHORING_POR_FRAME)
            else:
                peso = peso_raw

            peso = round(max(0.0, min(1.0, peso)), 4)
            f[f"peso_anchoring_{nombre}"] = peso
            f[f"estrategia_global_{nombre}"] = estrategia
            prev[nombre] = peso if tiene_ambas else None

def aplicar_blend_global_v57(datos_frames):
    for f in datos_frames:
        for nombre in ("izquierda", "derecha"):
            observada = f.get(f"mano_{nombre}_global_observada")
            anchored = f.get(f"mano_{nombre}_global_pose_anchored")
            peso = f.get(f"peso_anchoring_{nombre}", 1.0)
            blended = blend_mano_global(observada, anchored, peso)
            f[f"mano_{nombre}_global_blended"] = blended
            f[f"mano_{nombre}_global"] = clonar_mano(blended)

def trasladar_mano(mano, offset, peso):
    if not mano_global_valida(mano):
        return []
    return [
        {
            "x": round(p["x"] + offset["x"] * peso, 4),
            "y": round(p["y"] + offset["y"] * peso, 4),
            "z": round(p["z"] + offset["z"] * peso, 4),
            "v": round(p.get("v", 1.0), 4),
            **({"i": p["i"]} if "i" in p else {})
        }
        for p in mano
    ]

def promedio_puntos(p1, p2):
    if not p1 or not p2:
        return None
    return {
        "x": (p1["x"] + p2["x"]) / 2.0,
        "y": (p1["y"] + p2["y"]) / 2.0,
        "z": (p1["z"] + p2["z"]) / 2.0
    }

def calcular_pair_contact_preserving(frame):
    """Versión pura sin efectos secundarios: calcula la geometría candidata y si conviene activarla."""
    resultado = {
        "disponible": False, "activar": False, "peso_pair": 0.0,
        "mano_izq_pair": [], "mano_der_pair": [], "contacto_pair": None
    }

    mano_izq_obs = frame.get("mano_izquierda_global_observada")
    mano_der_obs = frame.get("mano_derecha_global_observada")
    if not (mano_global_valida(mano_izq_obs) and mano_global_valida(mano_der_obs)):
        return resultado

    resultado["activar"] = bool(
        frame.get("contacto_observado_estable", False)
        or frame.get("contacto_perdido_por_anchoring", False)
    )

    muneca_izq_pose = frame.get("ancla_muneca_pose_izquierda")
    muneca_der_pose = frame.get("ancla_muneca_pose_derecha")
    wrist_mid_observado = promedio_puntos(mano_izq_obs[0], mano_der_obs[0])
    wrist_mid_pose = promedio_puntos(muneca_izq_pose, muneca_der_pose)
    if not wrist_mid_observado or not wrist_mid_pose:
        return resultado

    peso_pair = 0.15 if frame.get("contacto_perdido_por_anchoring", False) else 0.25
    if frame.get("contacto_observado_estable", False) and frame.get("contacto_perdido_por_anchoring", False):
        peso_pair = 0.15
    peso_pair = min(0.35, max(0.0, peso_pair))

    offset = {
        "x": wrist_mid_pose["x"] - wrist_mid_observado["x"],
        "y": wrist_mid_pose["y"] - wrist_mid_observado["y"],
        "z": wrist_mid_pose["z"] - wrist_mid_observado["z"]
    }
    mano_izq_pair = trasladar_mano(mano_izq_obs, offset, peso_pair)
    mano_der_pair = trasladar_mano(mano_der_obs, offset, peso_pair)
    contacto_pair = evaluar_contacto_manos(
        mano_izq_pair, mano_der_pair,
        frame.get("divergencia_muneca_izquierda_global_observada", -1.0),
        frame.get("divergencia_muneca_derecha_global_observada", -1.0)
    )

    resultado.update({
        "disponible": True, "peso_pair": round(peso_pair, 4),
        "mano_izq_pair": mano_izq_pair, "mano_der_pair": mano_der_pair,
        "contacto_pair": contacto_pair
    })
    return resultado

def aplicar_pair_contact_preserving_frames(datos_frames):
    prev_activo = None
    prev_peso_izq_pre_pair = None  # V5.7.3: referencia pre-pair para rampa de salida
    prev_peso_der_pre_pair = None  # V5.7.3
    fade_counter = 0               # V5.7.4: cuántos frames de micro-fade se han emitido
    fade_peso_izq_exit = None      # V5.7.4: último peso_anchoring_izq antes de cruzar umbral
    fade_peso_der_exit = None      # V5.7.4
    for f in datos_frames:
        f.setdefault("usa_pair_contact_preserving", False)
        f.setdefault("peso_pair_anchor", 0.0)
        f.setdefault("peso_pair_activo", 0.0)
        f.setdefault("contacto_preservado_por_pair_mode", False)
        f.setdefault("contacto_recuperado_por_pair_mode", False)
        f.setdefault("contacto_pair_candidato", False)
        f.setdefault("confianza_contacto_pair", 0.0)
        f.setdefault("tipo_contacto_pair", "no_medible")

        objetivo = calcular_pair_contact_preserving(f)
        target = 1.0 if (objetivo["disponible"] and objetivo["activar"]) else 0.0

        if prev_activo is None:
            activo = target
        else:
            activo = prev_activo + PESO_PAIR_ACTIVO_EMA_ALPHA * (target - prev_activo)
            activo = limitar_paso(prev_activo, activo, MAX_DELTA_PESO_PAIR_POR_FRAME)
        activo = round(max(0.0, min(1.0, activo)), 4)
        prev_activo = activo
        f["peso_pair_activo"] = activo

        if objetivo["disponible"] and activo > 0.001:
            # Guardar pesos ANTES de modificarlos (referencia para rampa de salida V5.7.3)
            prev_peso_izq_pre_pair = f.get("peso_anchoring_izquierda", 1.0)
            prev_peso_der_pre_pair = f.get("peso_anchoring_derecha", 1.0)

            base_izq = f.get("mano_izquierda_global")
            base_der = f.get("mano_derecha_global")
            mezcla_izq = blend_mano_global(base_izq, objetivo["mano_izq_pair"], activo)
            mezcla_der = blend_mano_global(base_der, objetivo["mano_der_pair"], activo)

            f["mano_izquierda_global_blended"] = mezcla_izq
            f["mano_derecha_global_blended"] = mezcla_der
            f["mano_izquierda_global"] = clonar_mano(mezcla_izq)
            f["mano_derecha_global"] = clonar_mano(mezcla_der)

            f["peso_pair_anchor"] = objetivo["peso_pair"]
            f["peso_anchoring_izquierda"] = round(prev_peso_izq_pre_pair * (1.0 - activo), 4)
            f["peso_anchoring_derecha"] = round(prev_peso_der_pre_pair * (1.0 - activo), 4)
            fade_peso_izq_exit = f["peso_anchoring_izquierda"]  # V5.7.4: referencia para micro-fade de salida
            fade_peso_der_exit = f["peso_anchoring_derecha"]    # V5.7.4
            fade_counter = 0                                     # V5.7.4: reiniciar si pair se reactiva
            f["usa_pair_contact_preserving"] = activo >= 0.5
            if activo >= 0.5:
                f["estrategia_global_izquierda"] = "pair_contact_preserving"
                f["estrategia_global_derecha"] = "pair_contact_preserving"

            contacto_pair = objetivo["contacto_pair"]
            f["contacto_pair_candidato"] = contacto_pair.get("posible_contacto_global", False)
            f["confianza_contacto_pair"] = contacto_pair.get("confianza_contacto_global", 0.0)
            f["tipo_contacto_pair"] = contacto_pair.get("tipo_contacto_estimado", "no_medible")
            f["contacto_preservado_por_pair_mode"] = bool(
                f.get("contacto_observado_candidato", False) and f["contacto_pair_candidato"])
            f["contacto_recuperado_por_pair_mode"] = bool(
                f.get("contacto_perdido_por_anchoring", False) and f["contacto_pair_candidato"])

        elif activo > 0.001 and prev_peso_izq_pre_pair is not None:
            # V5.7.3: disponible=False pero par aún activo — rampa de salida con pesos guardados
            f["peso_anchoring_izquierda"] = round(max(0.0, min(1.0,
                prev_peso_izq_pre_pair * (1.0 - activo))), 4)
            f["peso_anchoring_derecha"] = round(max(0.0, min(1.0,
                prev_peso_der_pre_pair * (1.0 - activo))), 4)
            fade_peso_izq_exit = f["peso_anchoring_izquierda"]  # V5.7.4
            fade_peso_der_exit = f["peso_anchoring_derecha"]    # V5.7.4

        elif fade_counter < MICRO_FADE_FRAMES_EXIT and fade_peso_izq_exit is not None:
            # V5.7.4: micro-fade desde último peso pair hasta 1.0 — elimina tail-jump residual
            alpha = (fade_counter + 1) / MICRO_FADE_FRAMES_EXIT
            f["peso_anchoring_izquierda"] = round(max(0.0, min(1.0,
                fade_peso_izq_exit + alpha * (1.0 - fade_peso_izq_exit))), 4)
            f["peso_anchoring_derecha"] = round(max(0.0, min(1.0,
                fade_peso_der_exit + alpha * (1.0 - fade_peso_der_exit))), 4)
            fade_counter += 1

        if activo <= 0.001:
            prev_peso_izq_pre_pair = None
            prev_peso_der_pre_pair = None

def recomputar_derivados_globales(datos_frames):
    for f in datos_frames:
        for lado, nombre in (("izq", "izquierda"), ("der", "derecha")):
            mano_key = f"mano_{nombre}_global"
            mano = f.get(mano_key)
            anchored_key = f"mano_{nombre}_global_pose_anchored"
            anchored = f.get(anchored_key)
            pose_anchor_key = f"ancla_muneca_pose_{nombre}"
            hand_anchor_key = f"ancla_muneca_hand_{nombre}"
            div_anchored_key = f"divergencia_muneca_{nombre}_global_anchored"
            div_obs_key = f"divergencia_muneca_{nombre}_global_observada"
            div_key = f"divergencia_muneca_{nombre}_global"
            centro_key = f"centro_palma_{nombre}_global"
            normal_key = f"normal_palma_{nombre}_global"
            normal_raw_key = f"normal_palma_{nombre}_global_raw"
            bbox_key = f"bbox_mano_{nombre}"
            alta_key = f"divergencia_pose_hand_{nombre}_alta"

            f[hand_anchor_key] = mano[0] if mano_global_valida(mano) else None
            div_anchored = calcular_divergencia(f.get(pose_anchor_key), anchored[0] if mano_global_valida(anchored) else None)
            f[div_anchored_key] = div_anchored
            f[div_key] = calcular_divergencia(f.get(pose_anchor_key), f.get(hand_anchor_key))
            div_obs = f.get(div_obs_key, -1.0)
            f[alta_key] = div_obs > UMBRAL_DIVERGENCIA_MUNECA_GLOBAL if div_obs >= 0 else False
            f[centro_key] = calc_palm_center(mano)
            raw_normal = calc_palm_normal(mano)
            f[normal_raw_key] = raw_normal
            f[normal_key] = raw_normal
            f[bbox_key] = calc_bbox(mano)

def estabilizar_normales_palma(datos_frames, lado):
    nombre = "izquierda" if lado == "izq" else "derecha"
    raw_key = f"normal_palma_{nombre}_global_raw"
    normal_key = f"normal_palma_{nombre}_global"
    flip_key = f"normal_palma_{nombre}_global_flip_corregido"
    estable_key = f"normal_palma_{nombre}_global_estable"

    prev = None
    for f in datos_frames:
        f[flip_key] = False
        f[estable_key] = False
        v = normal_a_vector(f.get(raw_key))
        if not v:
            f[normal_key] = f.get(raw_key)
            continue

        if prev and dot_vec(prev, v) < 0:
            v = [-v[0], -v[1], -v[2]]
            f[flip_key] = True

        if prev:
            v = [
                prev[0] + NORMAL_EMA_ALPHA * (v[0] - prev[0]),
                prev[1] + NORMAL_EMA_ALPHA * (v[1] - prev[1]),
                prev[2] + NORMAL_EMA_ALPHA * (v[2] - prev[2])
            ]

        v_norm = normalizar_vec(v)
        if not v_norm:
            f[normal_key] = f.get(raw_key)
            continue

        prev = v_norm
        f[normal_key] = vec_a_normal(v_norm)
        f[estable_key] = True

def tipo_contacto_final(tipo):
    tipos_validos = {
        "derecha_sobre_izquierda",
        "izquierda_sobre_derecha",
        "palmas_enfrentadas",
        "contacto_cercano",
        "indeterminado"
    }
    return tipo if tipo in tipos_validos else "contacto_cercano"

def postprocesar_contacto_temporal(datos_frames):
    elegibles = [False] * len(datos_frames)

    for idx, f in enumerate(datos_frames):
        mano_izq = f.get("mano_izquierda_global")
        mano_der = f.get("mano_derecha_global")
        contacto = estimar_contacto_global(
            mano_izq,
            mano_der,
            f.get("centro_palma_izquierda_global"),
            f.get("centro_palma_derecha_global"),
            f.get("bbox_mano_izquierda"),
            f.get("bbox_mano_derecha"),
            f.get("divergencia_muneca_izquierda_global_observada", -1.0),
            f.get("divergencia_muneca_derecha_global_observada", -1.0)
        )
        aplicar_contacto_prefijo(f, "blended", contacto)

        candidato = bool(contacto.get("posible_contacto_global"))
        confianza = float(contacto.get("confianza_contacto_global", 0.0))
        tipo = contacto.get("tipo_contacto_estimado", "no_medible")

        f["contacto_global_medible"] = contacto.get("contacto_global_medible", False)
        f["distancia_palmas_global_2d"] = contacto.get("distancia_palmas_global_2d", 0.0)
        f["distancia_palmas_global_3d"] = contacto.get("distancia_palmas_global_3d", 0.0)
        f["contacto_global_candidato"] = candidato
        f["confianza_contacto_candidato"] = confianza
        f["tipo_contacto_candidato"] = tipo
        f["posible_contacto_global"] = False
        f["confianza_contacto_global"] = 0.0
        f["tipo_contacto_estimado"] = "ninguno" if f["contacto_global_medible"] else "no_medible"
        f["contacto_descartado_por"] = ""
        f["contacto_validado_con_divergencia_moderada"] = False
        f["_contacto_divergencia_moderada_elegible"] = False

        if not candidato:
            continue

        if f.get("mano_izquierda_global_interpolada") or f.get("mano_derecha_global_interpolada"):
            f["contacto_descartado_por"] = "mano_interpolada"
            continue

        div_izq = f.get("divergencia_muneca_izquierda_global_observada", -1.0)
        div_der = f.get("divergencia_muneca_derecha_global_observada", -1.0)
        divs_validas = [v for v in (div_izq, div_der) if v >= 0]
        div_max = max(divs_validas) if divs_validas else -1.0
        if div_max > UMBRAL_DIVERGENCIA_CONTACTO_MODERADA:
            f["contacto_descartado_por"] = "divergencia_observada_extrema"
            continue
        if div_max > UMBRAL_DIVERGENCIA_MUNECA_GLOBAL:
            if f.get("contacto_observado_estable", False):
                confianza = max(confianza, UMBRAL_CONTACTO_CONFIANZA)
                f["_contacto_divergencia_moderada_elegible"] = True
            else:
                f["contacto_descartado_por"] = "divergencia_observada_alta"
                continue

        if confianza < UMBRAL_CONTACTO_CONFIANZA:
            f["contacto_descartado_por"] = "confianza_baja"
            continue

        normal_izq_ok = normal_valida(f.get("normal_palma_izquierda_global")) and f.get("normal_palma_izquierda_global_estable", False)
        normal_der_ok = normal_valida(f.get("normal_palma_derecha_global")) and f.get("normal_palma_derecha_global_estable", False)
        if not (normal_izq_ok and normal_der_ok):
            f["contacto_descartado_por"] = "normal_inestable"
            continue

        elegibles[idx] = True

    i = 0
    while i < len(datos_frames):
        if not elegibles[i]:
            i += 1
            continue

        inicio = i
        while i < len(datos_frames) and elegibles[i]:
            i += 1
        fin = i
        largo = fin - inicio

        if largo < MIN_RACHA_CONTACTO_VALIDADO:
            for k in range(inicio, fin):
                datos_frames[k]["contacto_descartado_por"] = "racha_insuficiente"
            continue

        for k in range(inicio, fin):
            tipo = tipo_contacto_final(datos_frames[k].get("tipo_contacto_candidato"))
            datos_frames[k]["posible_contacto_global"] = True
            confianza_final = float(datos_frames[k].get("confianza_contacto_candidato", 0.0))
            if datos_frames[k].get("_contacto_divergencia_moderada_elegible", False):
                confianza_final = max(confianza_final, UMBRAL_CONTACTO_CONFIANZA)
                datos_frames[k]["contacto_validado_con_divergencia_moderada"] = True
            datos_frames[k]["confianza_contacto_global"] = round(confianza_final, 4)
            datos_frames[k]["tipo_contacto_estimado"] = tipo
            datos_frames[k]["contacto_descartado_por"] = ""

def actualizar_calidad_espacial_v57(datos_frames):
    for f in datos_frames:
        calidad, motivo = evaluar_calidad_espacial(
            bool(f.get("mano_izquierda_global")),
            bool(f.get("mano_derecha_global")),
            f.get("divergencia_muneca_izquierda_global_observada", -1.0),
            f.get("divergencia_muneca_derecha_global_observada", -1.0),
            f.get("normal_palma_izquierda_global"),
            f.get("normal_palma_derecha_global")
        )

        if (f.get("mano_izquierda_global_interpolada") or f.get("mano_derecha_global_interpolada")) and calidad == "ALTA":
            calidad = "MEDIA"
            motivo = "mano_global_interpolada"
        if f.get("contacto_global_candidato") and not f.get("posible_contacto_global") and calidad == "ALTA":
            calidad = "MEDIA"
            motivo = "contacto_candidato_no_validado"

        f["calidad_espacial_frame"] = calidad
        f["motivo_calidad_espacial_frame"] = motivo

def clasificar_divergencia(div):
    if div is None or div < 0:
        return "no_medible"
    if div < UMBRAL_DIVERGENCIA_BAJA:
        return "bajo"
    if div <= UMBRAL_DIVERGENCIA_MUNECA_GLOBAL:
        return "moderado"
    if div <= UMBRAL_DIVERGENCIA_ALTA:
        return "alto"
    return "critico"

def calcular_confidence_mano(frame, nombre):
    mano = frame.get(f"mano_{nombre}_global")
    if not mano_global_valida(mano):
        return 0.0
    vis_prom = sum(p.get("v", 1.0) for p in mano) / len(mano)
    div = frame.get(f"divergencia_muneca_{nombre}_global_observada", -1.0)
    factor_div = 1.0 if div < 0 else max(0.0, 1.0 - min(div, 1.0))
    factor_interp = 0.6 if frame.get(f"mano_{nombre}_global_interpolada", False) else 1.0
    return round(max(0.0, min(1.0, vis_prom * factor_div * factor_interp)), 4)

def agregar_transparencia_universal_v572(datos_frames):
    for f in datos_frames:
        for nombre in ("izquierda", "derecha"):
            div = f.get(f"divergencia_muneca_{nombre}_global_observada", -1.0)
            f[f"divergence_level_{nombre}"] = clasificar_divergencia(div)
            f[f"confidence_{nombre}"] = calcular_confidence_mano(f, nombre)
            mano_final = f.get(f"mano_{nombre}_global")
            f[f"render_mano_{nombre}"] = "activa" if mano_global_valida(mano_final) else "hold"
        f["is_contact_forced"] = f.get("peso_pair_activo", 0.0) >= 0.5

def postprocesar_global_v57(datos_frames):
    interpolar_gaps_mano_global(datos_frames, "izq")
    interpolar_gaps_mano_global(datos_frames, "der")
    recomputar_derivados_globales(datos_frames)
    detectar_contactos_pre_blend_v57(datos_frames)
    marcar_contacto_observado_estable(datos_frames)
    calcular_pesos_blend_v57(datos_frames)
    aplicar_blend_global_v57(datos_frames)
    aplicar_pair_contact_preserving_frames(datos_frames)
    recomputar_derivados_globales(datos_frames)
    estabilizar_normales_palma(datos_frames, "izq")
    estabilizar_normales_palma(datos_frames, "der")
    postprocesar_contacto_temporal(datos_frames)
    actualizar_calidad_espacial_v57(datos_frames)
    agregar_transparencia_universal_v572(datos_frames)
    return datos_frames

def calcular_metricas_v57(datos_frames):
    total = max(1, len(datos_frames))

    def pct(cond):
        return round((sum(1 for f in datos_frames if cond(f)) / total) * 100, 2)

    def contar_estado(lado_nombre, estado):
        key = f"estado_mano_{lado_nombre}_global"
        return sum(1 for f in datos_frames if f.get(key) == estado)

    pesos_izq = [float(f.get("peso_anchoring_izquierda", 0.0)) for f in datos_frames if mano_global_valida(f.get("mano_izquierda_global_blended"))]
    pesos_der = [float(f.get("peso_anchoring_derecha", 0.0)) for f in datos_frames if mano_global_valida(f.get("mano_derecha_global_blended"))]
    pesos_pair = [float(f.get("peso_pair_anchor", 0.0)) for f in datos_frames if f.get("usa_pair_contact_preserving", False)]

    metricas = {
        "pct_mano_izq_global_observada": pct(lambda f: mano_global_valida(f.get("mano_izquierda_global_observada"))),
        "pct_mano_der_global_observada": pct(lambda f: mano_global_valida(f.get("mano_derecha_global_observada"))),
        "pct_mano_izq_global_anchored": pct(lambda f: mano_global_valida(f.get("mano_izquierda_global_pose_anchored"))),
        "pct_mano_der_global_anchored": pct(lambda f: mano_global_valida(f.get("mano_derecha_global_pose_anchored"))),
        "pct_mano_izq_global_blended": pct(lambda f: mano_global_valida(f.get("mano_izquierda_global_blended"))),
        "pct_mano_der_global_blended": pct(lambda f: mano_global_valida(f.get("mano_derecha_global_blended"))),
        "peso_anchoring_prom_izq": round(sum(pesos_izq) / max(1, len(pesos_izq)), 4),
        "peso_anchoring_prom_der": round(sum(pesos_der) / max(1, len(pesos_der)), 4),
        "pct_normales_estables_izq": pct(lambda f: f.get("normal_palma_izquierda_global_estable", False)),
        "pct_normales_estables_der": pct(lambda f: f.get("normal_palma_derecha_global_estable", False)),
        "normales_flips_corregidos_izq": sum(1 for f in datos_frames if f.get("normal_palma_izquierda_global_flip_corregido")),
        "normales_flips_corregidos_der": sum(1 for f in datos_frames if f.get("normal_palma_derecha_global_flip_corregido")),
        "contacto_observado_candidato_pct": pct(lambda f: f.get("contacto_observado_candidato", False)),
        "contacto_observado_estable_pct": pct(lambda f: f.get("contacto_observado_estable", False)),
        "contacto_anchored_candidato_pct": pct(lambda f: f.get("contacto_anchored_candidato", False)),
        "contacto_blended_candidato_pct": pct(lambda f: f.get("contacto_blended_candidato", False)),
        "contacto_pair_candidato_pct": pct(lambda f: f.get("contacto_pair_candidato", False)),
        "contacto_candidato_pct": pct(lambda f: f.get("contacto_global_candidato", False)),
        "contacto_validado_pct": pct(lambda f: f.get("posible_contacto_global", False)),
        "contacto_perdido_por_anchoring_frames": sum(1 for f in datos_frames if f.get("contacto_perdido_por_anchoring", False)),
        "contacto_preservado_por_pair_mode_frames": sum(1 for f in datos_frames if f.get("contacto_preservado_por_pair_mode", False)),
        "contacto_recuperado_por_pair_mode_frames": sum(1 for f in datos_frames if f.get("contacto_recuperado_por_pair_mode", False)),
        "peso_pair_anchor_prom": round(sum(pesos_pair) / max(1, len(pesos_pair)), 4),
        "contacto_validado_con_divergencia_moderada_frames": sum(1 for f in datos_frames if f.get("contacto_validado_con_divergencia_moderada", False)),
        "contacto_descartado_racha_insuficiente": sum(1 for f in datos_frames if f.get("contacto_descartado_por") == "racha_insuficiente"),
        "contacto_descartado_mano_interpolada": sum(1 for f in datos_frames if f.get("contacto_descartado_por") == "mano_interpolada"),
        "contacto_descartado_divergencia_extrema": sum(1 for f in datos_frames if f.get("contacto_descartado_por") == "divergencia_observada_extrema"),
        "perdida_raw_hand_missing_izq": contar_estado("izquierda", "raw_hand_missing"),
        "perdida_raw_hand_missing_der": contar_estado("derecha", "raw_hand_missing"),
        "perdida_pose_missing_izq": contar_estado("izquierda", "pose_missing"),
        "perdida_pose_missing_der": contar_estado("derecha", "pose_missing"),
        "perdida_local_hand_rejected_izq": contar_estado("izquierda", "local_hand_rejected"),
        "perdida_local_hand_rejected_der": contar_estado("derecha", "local_hand_rejected"),
        "perdida_global_no_calculable_izq": contar_estado("izquierda", "global_no_calculable"),
        "perdida_global_no_calculable_der": contar_estado("derecha", "global_no_calculable")
    }
    return metricas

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
    AuditorÃ­a segura por defecto.
    - No borra datos en modo "diagnostico".
    - Reporta corridas exactas sospechosas para revisiÃ³n visual.
    - Solo marca frames como perdidos si AUDITORIA_FREEZE_MODO = "marcar_perdida".

    Nota lingÃ¼Ã­stica: en LSEC una fase de sostenimiento puede ser semÃ¡ntica.
    Por eso esta auditorÃ­a NO debe ser destructiva antes de validar glosas crÃ­ticas.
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
            f"ðŸ§Š AuditorÃ­a freeze ({AUDITORIA_FREEZE_MODO}): "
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
    """Genera un CSV lateral con las corridas sospechosas para inspecciÃ³n manual."""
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

# âš¡ RADAR DE ENERGÃA CINÃ‰TICA âš¡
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

    def obtener_munecas(frame):
        """
        Devuelve puntos de muÃ±eca para el radar cinÃ©tico sin romper si MediaPipe
        perdiÃ³ pose o mano en un frame.

        En algunos videos, las llaves internas existen pero su valor es None:
        frame["_pose_muneca_izq_cruda"] = None.
        El cÃ³digo anterior hacÃ­a .get("v") sobre None y detenÃ­a toda la muestra.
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
        m_izq_ant, m_der_ant = obtener_munecas(datos_frames[i-1])
        m_izq_act, m_der_act = obtener_munecas(datos_frames[i])
        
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
    V5.4: segundo recorte, posterior al radar cinÃ©tico.
    El radar detecta movimiento de muÃ±eca/brazo; este recorte elimina colas iniciales/finales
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


def _max_racha_ausente(presencias):
    """Racha maxima de frames consecutivos sin el elemento presente."""
    mejor = actual = 0
    for v in presencias:
        actual = 0 if v else actual + 1
        if actual > mejor:
            mejor = actual
    return mejor


def calcular_metricas_tracking(datos_frames,
                               usar_mano_global=USAR_MANO_GLOBAL_EN_CALIDAD,
                               acotar_region_activa=ACOTAR_REGION_ACTIVA_EN_CALIDAD):
    """
    V5.7.5 - cambios C1 y C4 del re-scoring de calidad.

    C4: mide sobre la mano GLOBAL (mano_*_global), que es la que Unity anima tras
        anchoring/blending/pair-preserving, en vez de la mano local cruda.
    C1: acota conteos, porcentajes y gaps a la REGION ACTIVA -- del primer al ultimo
        frame con mano -- excluyendo los HAND_TRIM_PADDING frames de rampa que
        recortar_bordes_sin_manos() conserva a proposito en cada extremo. Sin esto el
        clasificador penaliza la glosa por frames que el propio pipeline anadio.
        El padding sigue existiendo en el JSON: solo queda fuera de la nota.

    Claves p_* / max_gap_* / c_* describen la REGION ACTIVA.
    Claves *_clip conservan la medicion sobre el clip completo (trazabilidad).
    """
    total = len(datos_frames)
    campo_izq = "mano_izquierda_global" if usar_mano_global else "mano_izquierda"
    campo_der = "mano_derecha_global" if usar_mano_global else "mano_derecha"

    pres_pose = [len(f.get("pose") or []) > 0 for f in datos_frames]
    pres_izq = [len(f.get(campo_izq) or []) == 21 for f in datos_frames]
    pres_der = [len(f.get(campo_der) or []) == 21 for f in datos_frames]
    pres_any = [i or d for i, d in zip(pres_izq, pres_der)]
    pres_ambas = [i and d for i, d in zip(pres_izq, pres_der)]

    indices_con_mano = [i for i, v in enumerate(pres_any) if v]
    if acotar_region_activa and indices_con_mano:
        ini, fin = indices_con_mano[0], indices_con_mano[-1]
    else:
        ini, fin = 0, total - 1
    sl = slice(ini, fin + 1)
    total_activo = (fin - ini + 1) if total > 0 else 0

    a_pose, a_izq, a_der = pres_pose[sl], pres_izq[sl], pres_der[sl]
    a_any, a_ambas = pres_any[sl], pres_ambas[sl]

    metricas = {
        "total": total,
        "total_activo": total_activo,
        "activo_inicio": ini if total > 0 else 0,
        "activo_fin": fin if total > 0 else 0,
        "frames_padding_excluidos": max(0, total - total_activo),
        "medido_sobre_mano_global": bool(usar_mano_global),
        "medido_sobre_region_activa": bool(acotar_region_activa),
        "c_pose": sum(a_pose),
        "c_mano_izq": sum(a_izq),
        "c_mano_der": sum(a_der),
        "c_ambas_manos": sum(a_ambas),
        "c_cualquier_mano": sum(a_any),
        "p_pose": 0.0, "p_izq": 0.0, "p_der": 0.0, "p_ambas": 0.0, "p_cualquier": 0.0,
        "max_gap_sin_mano": _max_racha_ausente(a_any),
        "max_gap_mano_izq": _max_racha_ausente(a_izq),
        "max_gap_mano_der": _max_racha_ausente(a_der),
        # --- clip completo, para trazabilidad y para las guardas de ingesta ---
        "p_izq_clip": 0.0, "p_der_clip": 0.0, "p_ambas_clip": 0.0, "p_cualquier_clip": 0.0,
        "max_gap_sin_mano_clip": _max_racha_ausente(pres_any),
    }

    bimanual, e_izq, e_der, pct = detectar_bimanualidad_dinamica(datos_frames)
    metricas["bimanual_detectada"] = bimanual
    metricas["energia_mano_izq"] = e_izq
    metricas["energia_mano_der"] = e_der
    metricas["pct_ambas_manos_globales"] = pct

    if total_activo > 0:
        metricas["p_pose"] = (metricas["c_pose"] / total_activo) * 100
        metricas["p_izq"] = (metricas["c_mano_izq"] / total_activo) * 100
        metricas["p_der"] = (metricas["c_mano_der"] / total_activo) * 100
        metricas["p_ambas"] = (metricas["c_ambas_manos"] / total_activo) * 100
        metricas["p_cualquier"] = (metricas["c_cualquier_mano"] / total_activo) * 100
    if total > 0:
        metricas["p_izq_clip"] = (sum(pres_izq) / total) * 100
        metricas["p_der_clip"] = (sum(pres_der) / total) * 100
        metricas["p_ambas_clip"] = (sum(pres_ambas) / total) * 100
        metricas["p_cualquier_clip"] = (sum(pres_any) / total) * 100

    return metricas


def clasificar_calidad_unity(fila_csv, metricas, mano_dominante):
    """
    ClasificaciÃ³n no destructiva para decidir quÃ© JSON conviene enviar al motor.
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

    if (metricas.get("total_activo") or metricas["total"]) < 10:
        return "RECHAZAR", "muy_pocos_frames"
    if p_any < 50:
        return "RECHAZAR", "cobertura_cualquier_mano_menor_50"
    if requiere_ambas and (p_izq == 0 or p_der == 0):
        return "RECHAZAR", "glosa_bimanual_con_una_mano_ausente"

    if requiere_ambas or mano_dominante == "ambas":
        # C5: con el gap ya libre de padding (C1), gap<=4 dejaba fuera casi todo el
        # corpus y p_ambas>=75 es severo para senas bimanuales asimetricas.
        if p_any >= 90 and p_ambas >= 60 and p_izq >= 70 and p_der >= 70 and gap_any <= 6:
            return "ALTA", "bimanual_estable"
        # C7 (V5.7.6): p_ambas>=45 no era un corte natural (la distribucion es suave
        # alrededor de 45) y no correlaciona con la calidad real: div_p90 es 0.115 en
        # las BAJA por este motivo y 0.115 en las MEDIA. Medía simultaneidad de manos,
        # no calidad de animacion. La cobertura y el gap siguen filtrando de verdad.
        if p_any >= 70 and p_ambas >= 25 and gap_any <= 10:
            return "MEDIA", "bimanual_util_con_huecos_moderados"
        return "BAJA", "bimanual_con_cobertura_limitada"

    # Seña unimanual estructural: una mano ausente ≥80% → evaluar solo la mano activa
    es_unimanual, mano_activa = detectar_unimanual_estructural(metricas)
    if es_unimanual:
        if mano_activa == "izquierda":
            p_activa = metricas["p_izq"]
            gap_activa = metricas["max_gap_mano_izq"]
        else:
            p_activa = metricas["p_der"]
            gap_activa = metricas["max_gap_mano_der"]
        if p_activa >= 85 and gap_activa <= 6:
            return "ALTA", "unimanual_estructural_estable"
        if p_activa >= 60 and gap_activa <= 12:
            return "MEDIA", "unimanual_estructural_util"
        return "BAJA", "unimanual_estructural_cobertura_limitada"

    if p_any >= 90 and gap_any <= 4:
        return "ALTA", "unimanual_estable"
    if p_any >= 70 and gap_any <= 10:
        return "MEDIA", "unimanual_util_con_huecos_moderados"
    return "BAJA", "unimanual_con_cobertura_limitada"


def limpiar_campos_internos(datos_frames):
    """Elimina llaves internas usadas para recorte/auditorÃ­a antes de exportar JSON."""
    for f in datos_frames:
        for k in list(f.keys()):
            if k.startswith("_"):
                del f[k]
    return datos_frames

# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
# PROCESADOR PRINCIPAL
# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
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
        "MuestraBaseComparable": fila_csv.get("_muestra_base_comparable", "NO_APLICA"),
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

    print(f"â¬‡ï¸ Descargando {video_id} ({nombre_json})...")
    ydl_opts = {
        # Preferir MP4 progresivo con video+audio para evitar dependencia de FFmpeg en modo muestra.
        "format": "best[ext=mp4][vcodec!=none][acodec!=none][height<=720]/best[ext=mp4][vcodec!=none][acodec!=none]/best[vcodec!=none][acodec!=none]",
        "outtmpl": video_temporal,
        "quiet": True,
        "nocheckcertificate": True,
        "no_warnings": True,
        # Fix 403: web_embedded client resuelve JS challenges sin PO Token
        "js_runtimes": {"node": {}},
        "remote_components": {"ejs:github"},
        "extractor_args": {"youtube": {"player_client": ["web_embedded"]}},
    }
    
    try:
        _local_backup = os.path.join(CARPETA_VIDEOS_DESCARGADOS, f"descargado_{glosa_base}_{video_id}.mp4")
        if USAR_VIDEOS_LOCALES_SI_EXISTEN and os.path.exists(_local_backup):
            import shutil as _shutil
            _shutil.copy(_local_backup, video_temporal)
            print(f"  [LOCAL] Usando video preexistente: {os.path.basename(_local_backup)}")
        else:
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

    print(f"Analizando esqueleto con Validacion V5.7.3_GLOBAL_CONTACT_PAIR_PRESERVING...")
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
                # Capturar crudo antes de normalizar para que el radar de energÃ­a opere 100% en espacio crudo.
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
                out_izq, ema_izq, dist_izq, freeze_izq, diag_izq = procesar_mano(crudo_izq, prev_ema_izq, prev_dist_izq, prev_out_izq, prev_freeze_izq, alpha=0.5)
                frame_data["mano_izquierda"] = out_izq
                frame_data["_mano_izquierda_filtrada_abs"] = ema_izq
                frame_data["_freeze_izq"] = freeze_izq
                frame_data["_diag_mano_izquierda"] = diag_izq
                prev_ema_izq = ema_izq
                prev_dist_izq = dist_izq
                prev_out_izq = out_izq
                prev_freeze_izq = freeze_izq
            else:
                prev_ema_izq, prev_dist_izq, prev_out_izq, prev_freeze_izq = None, None, [], 0
                frame_data["_diag_mano_izquierda"] = {"estado": "raw_hand_missing", "motivo": "MediaPipe no detecto mano izquierda"}
                
            if results.right_hand_landmarks:
                crudo_der = [redondear_punto(lm, tipo="mano") for lm in results.right_hand_landmarks.landmark]
                frame_data["_mano_derecha_abs"] = crudo_der[0] if crudo_der else None
                out_der, ema_der, dist_der, freeze_der, diag_der = procesar_mano(crudo_der, prev_ema_der, prev_dist_der, prev_out_der, prev_freeze_der, alpha=0.5)
                frame_data["mano_derecha"] = out_der
                frame_data["_mano_derecha_filtrada_abs"] = ema_der
                frame_data["_freeze_der"] = freeze_der
                frame_data["_diag_mano_derecha"] = diag_der
                prev_ema_der = ema_der
                prev_dist_der = dist_der
                prev_out_der = out_der
                prev_freeze_der = freeze_der
            else:
                prev_ema_der, prev_dist_der, prev_out_der, prev_freeze_der = None, None, [], 0
                frame_data["_diag_mano_derecha"] = {"estado": "raw_hand_missing", "motivo": "MediaPipe no detecto mano derecha"}

            if results.face_landmarks and len(results.face_landmarks.landmark) > max(INDICES_CARA):
                frame_data["cara"] = [redondear_punto(results.face_landmarks.landmark[i], tipo="cara", index=i) for i in INDICES_CARA]
                
            pose_norm = frame_data.get("pose")
            pose_cruda = frame_data.get("_pose_cruda_abs")
            
            # Use absolute smoothed hand from procesar_mano but only if the hand wasn't rejected
            ema_i = frame_data.get("_mano_izquierda_filtrada_abs") if frame_data.get("mano_izquierda") else None
            ema_d = frame_data.get("_mano_derecha_filtrada_abs") if frame_data.get("mano_derecha") else None
            
            pose_valida = len(pose_norm) > 16 if pose_norm else False
            frame_data["ancla_muneca_pose_izquierda"] = pose_norm[15] if pose_valida else None
            frame_data["ancla_muneca_pose_derecha"] = pose_norm[16] if pose_valida else None

            # V5.6: separar observaciÃ³n V5.5 y exportaciÃ³n final anclada a pose.
            mano_izq_observada = calcular_mano_global(ema_i, pose_cruda, pose_norm, "izq")
            mano_der_observada = calcular_mano_global(ema_d, pose_cruda, pose_norm, "der")
            mano_izq_anchored = calcular_mano_global_pose_anchored(mano_izq_observada, pose_norm, "izq")
            mano_der_anchored = calcular_mano_global_pose_anchored(mano_der_observada, pose_norm, "der")

            frame_data["mano_izquierda_global_observada"] = mano_izq_observada
            frame_data["mano_derecha_global_observada"] = mano_der_observada
            frame_data["mano_izquierda_global_pose_anchored"] = mano_izq_anchored
            frame_data["mano_derecha_global_pose_anchored"] = mano_der_anchored
            frame_data["mano_izquierda_global"] = clonar_mano(mano_izq_anchored)
            frame_data["mano_derecha_global"] = clonar_mano(mano_der_anchored)

            frame_data["ancla_muneca_hand_izquierda_observada"] = mano_izq_observada[0] if mano_izq_observada else None
            frame_data["ancla_muneca_hand_derecha_observada"] = mano_der_observada[0] if mano_der_observada else None
            frame_data["ancla_muneca_hand_izquierda"] = mano_izq_anchored[0] if mano_izq_anchored else None
            frame_data["ancla_muneca_hand_derecha"] = mano_der_anchored[0] if mano_der_anchored else None

            div_izq_obs = calcular_divergencia(frame_data["ancla_muneca_pose_izquierda"], frame_data["ancla_muneca_hand_izquierda_observada"])
            div_der_obs = calcular_divergencia(frame_data["ancla_muneca_pose_derecha"], frame_data["ancla_muneca_hand_derecha_observada"])
            div_izq_anchored = calcular_divergencia(frame_data["ancla_muneca_pose_izquierda"], frame_data["ancla_muneca_hand_izquierda"])
            div_der_anchored = calcular_divergencia(frame_data["ancla_muneca_pose_derecha"], frame_data["ancla_muneca_hand_derecha"])
            frame_data["divergencia_muneca_izquierda_global_observada"] = div_izq_obs
            frame_data["divergencia_muneca_derecha_global_observada"] = div_der_obs
            frame_data["divergencia_muneca_izquierda_global_anchored"] = div_izq_anchored
            frame_data["divergencia_muneca_derecha_global_anchored"] = div_der_anchored
            frame_data["divergencia_muneca_izquierda_global"] = div_izq_anchored
            frame_data["divergencia_muneca_derecha_global"] = div_der_anchored
            frame_data["divergencia_pose_hand_izquierda_alta"] = div_izq_obs > UMBRAL_DIVERGENCIA_MUNECA_GLOBAL if div_izq_obs >= 0 else False
            frame_data["divergencia_pose_hand_derecha_alta"] = div_der_obs > UMBRAL_DIVERGENCIA_MUNECA_GLOBAL if div_der_obs >= 0 else False

            estado_izq, motivo_izq = diagnosticar_estado_global(frame_data.get("_diag_mano_izquierda"), pose_norm, mano_izq_observada, mano_izq_anchored)
            estado_der, motivo_der = diagnosticar_estado_global(frame_data.get("_diag_mano_derecha"), pose_norm, mano_der_observada, mano_der_anchored)
            frame_data["estado_mano_izquierda_global"] = estado_izq
            frame_data["estado_mano_derecha_global"] = estado_der
            frame_data["motivo_perdida_mano_izquierda"] = motivo_izq
            frame_data["motivo_perdida_mano_derecha"] = motivo_der

            frame_data["centro_palma_izquierda_global"] = calc_palm_center(frame_data["mano_izquierda_global"])
            frame_data["centro_palma_derecha_global"] = calc_palm_center(frame_data["mano_derecha_global"])

            n_izq = calc_palm_normal(frame_data["mano_izquierda_global"])
            n_der = calc_palm_normal(frame_data["mano_derecha_global"])
            frame_data["normal_palma_izquierda_global_raw"] = n_izq
            frame_data["normal_palma_derecha_global_raw"] = n_der
            frame_data["normal_palma_izquierda_global"] = n_izq
            frame_data["normal_palma_derecha_global"] = n_der
            frame_data["normal_palma_izquierda_global_flip_corregido"] = False
            frame_data["normal_palma_derecha_global_flip_corregido"] = False
            frame_data["normal_palma_izquierda_global_estable"] = normal_valida(n_izq)
            frame_data["normal_palma_derecha_global_estable"] = normal_valida(n_der)

            bbox_izq = calc_bbox(frame_data["mano_izquierda_global"])
            bbox_der = calc_bbox(frame_data["mano_derecha_global"])
            frame_data["bbox_mano_izquierda"] = bbox_izq
            frame_data["bbox_mano_derecha"] = bbox_der

            contacto = estimar_contacto_global(
                frame_data["mano_izquierda_global"],
                frame_data["mano_derecha_global"],
                frame_data["centro_palma_izquierda_global"],
                frame_data["centro_palma_derecha_global"],
                bbox_izq,
                bbox_der,
                div_izq_obs,
                div_der_obs
            )
            frame_data["contacto_global_medible"] = contacto.get("contacto_global_medible", False)
            frame_data["distancia_palmas_global_2d"] = contacto.get("distancia_palmas_global_2d", 0.0)
            frame_data["distancia_palmas_global_3d"] = contacto.get("distancia_palmas_global_3d", 0.0)
            frame_data["contacto_global_candidato"] = contacto.get("posible_contacto_global", False)
            frame_data["confianza_contacto_candidato"] = contacto.get("confianza_contacto_global", 0.0)
            frame_data["tipo_contacto_candidato"] = contacto.get("tipo_contacto_estimado", "no_medible")
            frame_data["posible_contacto_global"] = False
            frame_data["confianza_contacto_global"] = 0.0
            frame_data["tipo_contacto_estimado"] = "ninguno" if frame_data["contacto_global_medible"] else "no_medible"
            frame_data["contacto_descartado_por"] = ""

            calidad, motivo = evaluar_calidad_espacial(
                bool(frame_data["mano_izquierda_global"]),
                bool(frame_data["mano_derecha_global"]),
                div_izq_obs,
                div_der_obs,
                n_izq,
                n_der
            )
            frame_data["calidad_espacial_frame"] = calidad
            frame_data["motivo_calidad_espacial_frame"] = motivo

            frame_data["mano_izquierda_global_interpolada"] = frame_data.get("_freeze_izq", 0) > 0
            frame_data["mano_derecha_global_interpolada"] = frame_data.get("_freeze_der", 0) > 0
            frame_data["motivo_interpolacion_izquierda"] = "freeze_corto_v54" if frame_data["mano_izquierda_global_interpolada"] else ""
            frame_data["motivo_interpolacion_derecha"] = "freeze_corto_v54" if frame_data["mano_derecha_global_interpolada"] else ""
            
            datos_frames_crudos.append(frame_data)
            total_crudo += 1
            
    cap.release()
    if os.path.exists(video_temporal): os.remove(video_temporal)
    
    # âš¡ AUDITAR FREEZES ANTES DE RECORTAR âš¡
    info_freeze = auditar_congelamientos(datos_frames_crudos)
    
    # âš¡ APLICAMOS EL RADAR DE ENERGÃA âš¡
    datos_frames_limpios, info_trim = recortar_frames_activos(datos_frames_crudos, fps)

    # âœ‚ï¸ RECORTE SECUNDARIO POR PRESENCIA REAL DE MANOS âœ‚ï¸
    datos_frames_limpios, info_hand_trim = recortar_bordes_sin_manos(datos_frames_limpios, fps)

    # V5.7: blend adaptativo contact-aware sobre la mano global final.
    datos_frames_limpios = postprocesar_global_v57(datos_frames_limpios)
    total_frames_activos = len(datos_frames_limpios)

    metricas = calcular_metricas_tracking(datos_frames_limpios)
    metricas_v57 = calcular_metricas_v57(datos_frames_limpios)
    p_pose = metricas["p_pose"]
    p_izq = metricas["p_izq"]
    p_der = metricas["p_der"]
    p_ambas = metricas["p_ambas"]
    p_cualquier = metricas["p_cualquier"]
    mano_dominante = determinar_mano_dominante(p_izq, p_der)
    es_unimanual_detectada, mano_activa_unimanual = detectar_unimanual_estructural(metricas)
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
        "PctFramesBimanualesDetectados": f"{metricas.get('pct_ambas_manos_globales', 0)*100:.1f}%",
        "PctManoIzqGlobalObservada": f"{metricas_v57['pct_mano_izq_global_observada']:.1f}%",
        "PctManoDerGlobalObservada": f"{metricas_v57['pct_mano_der_global_observada']:.1f}%",
        "PctManoIzqGlobalAnchored": f"{metricas_v57['pct_mano_izq_global_anchored']:.1f}%",
        "PctManoDerGlobalAnchored": f"{metricas_v57['pct_mano_der_global_anchored']:.1f}%",
        "PctManoIzqGlobalBlended": f"{metricas_v57['pct_mano_izq_global_blended']:.1f}%",
        "PctManoDerGlobalBlended": f"{metricas_v57['pct_mano_der_global_blended']:.1f}%",
        "PesoAnchoringPromIzq": metricas_v57["peso_anchoring_prom_izq"],
        "PesoAnchoringPromDer": metricas_v57["peso_anchoring_prom_der"],
        "PctNormalesEstablesIzq": f"{metricas_v57['pct_normales_estables_izq']:.1f}%",
        "PctNormalesEstablesDer": f"{metricas_v57['pct_normales_estables_der']:.1f}%",
        "NormalesFlipsCorregidosIzq": metricas_v57["normales_flips_corregidos_izq"],
        "NormalesFlipsCorregidosDer": metricas_v57["normales_flips_corregidos_der"],
        "PctContactoObservadoCandidato": f"{metricas_v57['contacto_observado_candidato_pct']:.1f}%",
        "PctContactoObservadoEstable": f"{metricas_v57['contacto_observado_estable_pct']:.1f}%",
        "PctContactoAnchoredCandidato": f"{metricas_v57['contacto_anchored_candidato_pct']:.1f}%",
        "PctContactoBlendedCandidato": f"{metricas_v57['contacto_blended_candidato_pct']:.1f}%",
        "PctContactoPairCandidato": f"{metricas_v57['contacto_pair_candidato_pct']:.1f}%",
        "PctContactoCandidato": f"{metricas_v57['contacto_candidato_pct']:.1f}%",
        "PctContactoValidado": f"{metricas_v57['contacto_validado_pct']:.1f}%",
        "ContactoPerdidoPorAnchoringFrames": metricas_v57["contacto_perdido_por_anchoring_frames"],
        "ContactoValidadoConDivergenciaModeradaFrames": metricas_v57["contacto_validado_con_divergencia_moderada_frames"],
        "ContactoDescartadoDivergenciaExtrema": metricas_v57["contacto_descartado_divergencia_extrema"],
        "ContactoPreservadoPorPairModeFrames": metricas_v57["contacto_preservado_por_pair_mode_frames"],
        "ContactoRecuperadoPorPairModeFrames": metricas_v57["contacto_recuperado_por_pair_mode_frames"],
        "PesoPairAnchorProm": metricas_v57["peso_pair_anchor_prom"],
        "ContactoDescartadoRachaInsuficiente": metricas_v57["contacto_descartado_racha_insuficiente"],
        "ContactoDescartadoManoInterpolada": metricas_v57["contacto_descartado_mano_interpolada"],
        "PerdidaRawHandMissingIzq": metricas_v57["perdida_raw_hand_missing_izq"],
        "PerdidaRawHandMissingDer": metricas_v57["perdida_raw_hand_missing_der"],
        "PerdidaPoseMissingIzq": metricas_v57["perdida_pose_missing_izq"],
        "PerdidaPoseMissingDer": metricas_v57["perdida_pose_missing_der"],
        "PerdidaLocalHandRejectedIzq": metricas_v57["perdida_local_hand_rejected_izq"],
        "PerdidaLocalHandRejectedDer": metricas_v57["perdida_local_hand_rejected_der"],
        "PerdidaGlobalNoCalculableIzq": metricas_v57["perdida_global_no_calculable_izq"],
        "PerdidaGlobalNoCalculableDer": metricas_v57["perdida_global_no_calculable_der"],
        "MuestraBaseComparable": fila_csv.get("_muestra_base_comparable", "NO_APLICA")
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
    
    # Guarda de ingesta: mide el clip completo, no la region activa. Decide si el video
    # es utilizable, no que nota merece -- por eso no usa las metricas acotadas por C1.
    if total_frames_activos == 0 or metricas["p_cualquier_clip"] < UMBRAL_MINIMO_MANOS or p_pose < UMBRAL_MINIMO_POSE:
        print(f"âš ï¸ QC Fallido tras Trim. Descartando.")
        registro_manifiesto.update({"EstadoProceso": "FALLIDO_MEDIAPIPE", "Error": "Fallo en QC"})
        registrar_manifiesto(registro_manifiesto)
        return False

    datos_frames_limpios = limpiar_campos_internos(datos_frames_limpios)

    print(f"Guardando JSON V5.7.3_GLOBAL_CONTACT_PAIR_PRESERVING ({total_frames_activos} frames utiles de {total_crudo} originales | CalidadUnity={calidad_unity})...")
    paquete_final = {
        "metadata": {
            "formato": FORMATO_SALIDA,
            "version_generador": VERSION_GENERADOR,
            "usa_pose_anchored_hands": True,
            "usa_contact_aware_blending": True,
            "usa_pair_contact_preserving": True,
            "conserva_global_observada": True,
            "exporta_global_blended": True,
            "normales_estabilizadas": True,
            "contacto_temporal_filtrado": True,
            "contacto_observado_usado_para_blend": True,
            "gap_interpolation_global_max_frames": GAP_INTERPOLATION_GLOBAL_MAX_FRAMES,
            "umbral_contacto_confianza": UMBRAL_CONTACTO_CONFIANZA,
            "min_racha_contacto_validado": MIN_RACHA_CONTACTO_VALIDADO,
            "usa_manos_globales": True,
            "sistema_coordenadas_global": "pose_normalizada_por_hombros",
            "z_manos_globales": "blend_contact_aware_observada_pose_anchored",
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
            "pct_mano_izq_global_observada": metricas_v57["pct_mano_izq_global_observada"],
            "pct_mano_der_global_observada": metricas_v57["pct_mano_der_global_observada"],
            "pct_mano_izq_global_anchored": metricas_v57["pct_mano_izq_global_anchored"],
            "pct_mano_der_global_anchored": metricas_v57["pct_mano_der_global_anchored"],
            "pct_mano_izq_global_blended": metricas_v57["pct_mano_izq_global_blended"],
            "pct_mano_der_global_blended": metricas_v57["pct_mano_der_global_blended"],
            "peso_anchoring_prom_izq": metricas_v57["peso_anchoring_prom_izq"],
            "peso_anchoring_prom_der": metricas_v57["peso_anchoring_prom_der"],
            "pct_normales_estables_izq": metricas_v57["pct_normales_estables_izq"],
            "pct_normales_estables_der": metricas_v57["pct_normales_estables_der"],
            "normales_flips_corregidos_izq": metricas_v57["normales_flips_corregidos_izq"],
            "normales_flips_corregidos_der": metricas_v57["normales_flips_corregidos_der"],
            "contacto_observado_candidato_pct": metricas_v57["contacto_observado_candidato_pct"],
            "contacto_observado_estable_pct": metricas_v57["contacto_observado_estable_pct"],
            "contacto_anchored_candidato_pct": metricas_v57["contacto_anchored_candidato_pct"],
            "contacto_blended_candidato_pct": metricas_v57["contacto_blended_candidato_pct"],
            "contacto_pair_candidato_pct": metricas_v57["contacto_pair_candidato_pct"],
            "contacto_candidato_pct": metricas_v57["contacto_candidato_pct"],
            "contacto_validado_pct": metricas_v57["contacto_validado_pct"],
            "contacto_perdido_por_anchoring_frames": metricas_v57["contacto_perdido_por_anchoring_frames"],
            "contacto_preservado_por_pair_mode_frames": metricas_v57["contacto_preservado_por_pair_mode_frames"],
            "contacto_recuperado_por_pair_mode_frames": metricas_v57["contacto_recuperado_por_pair_mode_frames"],
            "peso_pair_anchor_prom": metricas_v57["peso_pair_anchor_prom"],
            "contacto_validado_con_divergencia_moderada_frames": metricas_v57["contacto_validado_con_divergencia_moderada_frames"],
            "contacto_descartado_divergencia_extrema": metricas_v57["contacto_descartado_divergencia_extrema"],
            "contacto_descartado_racha_insuficiente": metricas_v57["contacto_descartado_racha_insuficiente"],
            "contacto_descartado_mano_interpolada": metricas_v57["contacto_descartado_mano_interpolada"],
            "perdida_raw_hand_missing_izq": metricas_v57["perdida_raw_hand_missing_izq"],
            "perdida_raw_hand_missing_der": metricas_v57["perdida_raw_hand_missing_der"],
            "perdida_pose_missing_izq": metricas_v57["perdida_pose_missing_izq"],
            "perdida_pose_missing_der": metricas_v57["perdida_pose_missing_der"],
            "perdida_local_hand_rejected_izq": metricas_v57["perdida_local_hand_rejected_izq"],
            "perdida_local_hand_rejected_der": metricas_v57["perdida_local_hand_rejected_der"],
            "perdida_global_no_calculable_izq": metricas_v57["perdida_global_no_calculable_izq"],
            "perdida_global_no_calculable_der": metricas_v57["perdida_global_no_calculable_der"],
            "dist_min_palmas_global": round(min(dist_global), 4) if dist_global else -1,
            "dist_prom_palmas_global": round(sum(dist_global)/len(dist_global), 4) if dist_global else -1,
            "divergencia_prom_muneca_izq": round(sum(f.get("divergencia_muneca_izquierda_global", 0) for f in datos_frames_limpios if f.get("divergencia_muneca_izquierda_global", -1) >= 0)/max(1, g_izq), 4),
            "divergencia_prom_muneca_der": round(sum(f.get("divergencia_muneca_derecha_global", 0) for f in datos_frames_limpios if f.get("divergencia_muneca_derecha_global", -1) >= 0)/max(1, g_der), 4),
            "divergencia_max_muneca_izq": round(max([f.get("divergencia_muneca_izquierda_global", -1) for f in datos_frames_limpios] + [-1]), 4),
            "divergencia_max_muneca_der": round(max([f.get("divergencia_muneca_derecha_global", -1) for f in datos_frames_limpios] + [-1]), 4),
            "divergencia_observada_prom_muneca_izq": round(sum(f.get("divergencia_muneca_izquierda_global_observada", 0) for f in datos_frames_limpios if f.get("divergencia_muneca_izquierda_global_observada", -1) >= 0)/max(1, sum(1 for f in datos_frames_limpios if f.get("divergencia_muneca_izquierda_global_observada", -1) >= 0)), 4),
            "divergencia_observada_prom_muneca_der": round(sum(f.get("divergencia_muneca_derecha_global_observada", 0) for f in datos_frames_limpios if f.get("divergencia_muneca_derecha_global_observada", -1) >= 0)/max(1, sum(1 for f in datos_frames_limpios if f.get("divergencia_muneca_derecha_global_observada", -1) >= 0)), 4),
            "divergencia_observada_max_muneca_izq": round(max([f.get("divergencia_muneca_izquierda_global_observada", -1) for f in datos_frames_limpios] + [-1]), 4),
            "divergencia_observada_max_muneca_der": round(max([f.get("divergencia_muneca_derecha_global_observada", -1) for f in datos_frames_limpios] + [-1]), 4),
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
            "qc_scoring_version": QC_SCORING_VERSION,
            "qc_medido_sobre_mano_global": metricas["medido_sobre_mano_global"],
            "qc_medido_sobre_region_activa": metricas["medido_sobre_region_activa"],
            "qc_total_activo": metricas["total_activo"],
            "qc_activo_inicio": metricas["activo_inicio"],
            "qc_activo_fin": metricas["activo_fin"],
            "qc_frames_padding_excluidos": metricas["frames_padding_excluidos"],
            "qc_cualquier_mano_pct_clip": round(metricas["p_cualquier_clip"], 2),
            "qc_max_gap_sin_mano_clip": metricas["max_gap_sin_mano_clip"],
            "mano_dominante": mano_dominante,
            "unimanual": es_unimanual_detectada,
            "mano_activa_unimanual": mano_activa_unimanual,
            "calidad_unity": calidad_unity,
            "motivo_calidad": motivo_calidad
        },
        "frames": datos_frames_limpios
    }

    with open(ruta_json, 'w', encoding='utf-8') as f:
        json.dump(paquete_final, f, separators=(',', ':'))

    ruta_reporte_freeze = escribir_reporte_freeze(ruta_json, info_freeze)
    if ruta_reporte_freeze:
        print(f"ðŸ“‹ Reporte freeze: {os.path.basename(ruta_reporte_freeze)}")
        
    registro_manifiesto.update({"EstadoProceso": "EXITO"})
    registrar_manifiesto(registro_manifiesto)
    print(f"âœ… Â¡Completado: {nombre_json}!")
    print("--- DIAGNOSTICO GLOBAL V5.7.1 ---")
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

# â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•â•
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
        "MuestraBaseComparable": fila_csv.get("_muestra_base_comparable", "NO_APLICA"),
        "Fecha": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "Error": str(error)
    })


def cargar_videoids_muestra_base():
    if not REPROCESAR_MISMA_MUESTRA_DESDE_MANIFEST:
        return None
    if not os.path.exists(MANIFEST_MUESTRA_BASE):
        return None

    videoids = []
    with open(MANIFEST_MUESTRA_BASE, mode='r', encoding='utf-8-sig') as f:
        lector = csv.DictReader(f, delimiter=';')
        for fila in lector:
            if fila.get("EstadoProceso") == "EXITO" and fila.get("VideoID"):
                videoids.append(fila["VideoID"])

    return videoids or None


def iniciar_procesamiento_masivo():
    print("=" * 70)
    print("FABRICA V.I.T.A. (V5.7.1_GLOBAL_CONTACT_PAIR_PRESERVING)")
    print("=" * 70)
    
    try:
        with open(ARCHIVO_CSV_ENTRADA, mode='r', encoding='utf-8-sig') as f:
            videos_a_procesar = [fila for fila in csv.DictReader(f, delimiter=';') if fila.get("AptoUnity") == "SI"]
    except Exception as e:
        sys.exit(f"âŒ Error al abrir el CSV: {e}")

    videos_ya_procesados, conteo_glosas = cargar_manifiesto()
    muestra_base_videoids = cargar_videoids_muestra_base()
    
    if MODO_PRUEBA:
        videos_pendientes = [v for v in videos_a_procesar if v.get("GlosaID") in GLOSAS_PRUEBA and v.get("VideoID") not in videos_ya_procesados]
        print(f"MODO PRUEBA V5.7.3_GLOBAL_CONTACT_PAIR_PRESERVING: Procesando {len(videos_pendientes)} videos: {GLOSAS_PRUEBA}.")
    elif MODO_MUESTRA_AUDITORIA and muestra_base_videoids:
        filas_por_videoid = {}
        for fila in videos_a_procesar:
            filas_por_videoid.setdefault(fila.get("VideoID"), fila)

        videos_pendientes = []
        faltantes_corpus = []
        for video_id in muestra_base_videoids:
            fila = filas_por_videoid.get(video_id)
            if not fila:
                faltantes_corpus.append(video_id)
                continue
            if video_id in videos_ya_procesados:
                continue
            fila = dict(fila)
            fila["_muestra_base_comparable"] = "SI"
            videos_pendientes.append(fila)

        print(f"MODO MUESTRA V5.7.1: reprocesando manifest base {MANIFEST_MUESTRA_BASE}.")
        print(f"VideoID base={len(muestra_base_videoids)} | pendientes={len(videos_pendientes)} | ya_exitosos={len(videos_ya_procesados)}")
        if faltantes_corpus:
            print(f"âš ï¸ {len(faltantes_corpus)} VideoID del manifest base no estÃ¡n en el corpus actual; la muestra no serÃ¡ 100% comparable.")
            for video_id in faltantes_corpus:
                registrar_fallo_muestra_base({
                    "VideoID": video_id,
                    "Glosa": "",
                    "EstadoProceso": "FALLIDO_CORPUS",
                    "Error": "VideoID del manifest base no encontrado en corpus actual",
                    "URL": ""
                })
    else:
        videos_pendientes = [v for v in videos_a_procesar if v.get("VideoID") not in videos_ya_procesados]
        if MODO_MUESTRA_AUDITORIA:
            print(f"MODO MUESTRA V5.7.1_GLOBAL_CONTACT_PAIR_PRESERVING: buscando {LIMITE_JSON_EXITOSOS_MUESTRA} JSON exitosos desde {len(videos_pendientes)} videos aptos.")
        else:
            print(f"MODO MASIVO V5.7.1_GLOBAL_CONTACT_PAIR_PRESERVING: Procesando {len(videos_pendientes)} videos aptos para Unity.")
        
    exitosos_previos = contar_exitos_manifest() if MODO_MUESTRA_AUDITORIA else 0
    exitosos = exitosos_previos
    intentos = 0
    reintentos_por_video = {}
    videos_descartados_por_reintentos = 0

    if MODO_MUESTRA_AUDITORIA and exitosos_previos > 0:
        print(f"Reanudando muestra: ya existen {exitosos_previos}/{LIMITE_JSON_EXITOSOS_MUESTRA} JSON exitosos en el manifest.")

    indice_candidato = 0
    while True:
        if MODO_MUESTRA_AUDITORIA:
            if exitosos >= LIMITE_JSON_EXITOSOS_MUESTRA:
                print(f"Muestra completada: {exitosos} JSON exitosos reales.")
                break
            if intentos >= MAX_INTENTOS_NUEVOS_MUESTRA:
                print(
                    f"Muestra incompleta: {exitosos}/{LIMITE_JSON_EXITOSOS_MUESTRA} JSON exitosos reales "
                    f"tras {intentos}/{MAX_INTENTOS_NUEVOS_MUESTRA} intentos nuevos."
                )
                break
            if not videos_pendientes:
                print(
                    f"Muestra incompleta: no hay candidatos pendientes. "
                    f"JSON exitosos reales={exitosos}/{LIMITE_JSON_EXITOSOS_MUESTRA}."
                )
                break
            fila = videos_pendientes.pop(0)
        else:
            if indice_candidato >= len(videos_pendientes):
                break
            fila = videos_pendientes[indice_candidato]
            indice_candidato += 1

        glosa = fila.get("GlosaID")
        variante_num = conteo_glosas.get(glosa, 0) + 1

        # Reservar el Ã­ndice de variante antes de procesar, aunque falle la descarga.
        conteo_glosas[glosa] = variante_num

        intentos += 1
        try:
            ok = procesar_video(fila, variante_num)
        except Exception as e:
            ok = False
            print(f"âŒ FALLIDO_RUNTIME en {fila.get('VideoID')} ({fila.get('GlosaID')}): {e}")
            registrar_fallo_runtime(fila, variante_num, e)

            # Limpieza defensiva del archivo temporal si quedÃ³ abierto/parcial.
            video_temporal = f"temp_{nombre_seguro(fila.get('VideoID'))}.mp4"
            if os.path.exists(video_temporal):
                try:
                    os.remove(video_temporal)
                except Exception:
                    pass

        if ok:
            exitosos += 1
        elif MODO_MUESTRA_AUDITORIA:
            video_id = fila.get("VideoID")
            reintentos_por_video[video_id] = reintentos_por_video.get(video_id, 0) + 1

            if reintentos_por_video[video_id] < MAX_REINTENTOS_POR_VIDEO_MUESTRA:
                videos_pendientes.append(fila)
            else:
                videos_descartados_por_reintentos += 1
                print(f"VideoID descartado tras reintentos maximos: {video_id}")

        if MODO_MUESTRA_AUDITORIA:
            print(
                f"Progreso muestra: {exitosos}/{LIMITE_JSON_EXITOSOS_MUESTRA} JSON exitosos reales | "
                f"intentos_nuevos={intentos}/{MAX_INTENTOS_NUEVOS_MUESTRA} | "
                f"candidatos_pendientes={len(videos_pendientes)}"
            )

        time.sleep(PAUSA_ENTRE_DESCARGAS)

    print("EXPERIMENTO TERMINADO. Revisa el archivo CSV generado.")
    if MODO_MUESTRA_AUDITORIA:
        if exitosos >= LIMITE_JSON_EXITOSOS_MUESTRA:
            print(f"Resultado muestra completada: {exitosos} JSON exitosos reales | intentos nuevos={intentos}.")
        else:
            print(
                f"Resultado muestra incompleta: {exitosos}/{LIMITE_JSON_EXITOSOS_MUESTRA} JSON exitosos reales | "
                f"intentos nuevos={intentos}/{MAX_INTENTOS_NUEVOS_MUESTRA}."
            )
            print(f"Videos descartados por reintentos maximos: {videos_descartados_por_reintentos}")
        if muestra_base_videoids:
            objetivo_base = min(LIMITE_JSON_EXITOSOS_MUESTRA, len(muestra_base_videoids))
            if exitosos < objetivo_base:
                print("La muestra V5.7.1 no quedo 100% comparable con V5.5: al menos un VideoID base fallo o no fue reprocesado.")

if __name__ == "__main__":
    iniciar_procesamiento_masivo()

