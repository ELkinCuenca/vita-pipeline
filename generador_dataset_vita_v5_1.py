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
# CONFIGURACIÓN EXPERIMENTAL V5.1 (BLINDAJE DE DATOS)
# ══════════════════════════════════════════════════════════
ARCHIVO_CSV_ENTRADA = "corpus_conadis_unity_relevantes.csv"
CARPETA_SALIDA = "Dataset_VITA_JSON_V5_1_BLINDADO"
ARCHIVO_MANIFIESTO = "manifest_procesamiento_v5_1_blindado.csv"

UMBRAL_MINIMO_MANOS = 30.0
UMBRAL_MINIMO_POSE = 50.0

if not os.path.exists(CARPETA_SALIDA):
    os.makedirs(CARPETA_SALIDA)

mp_holistic = mp.solutions.holistic
INDICES_CARA = [107, 336, 13, 14]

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
                "PctPose", "PctManoIzq", "PctManoDer", "PctCualquierMano", 
                "ManoDominante", "FPS", "Fecha", "Error"]
    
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
# 🛡️ BLINDAJE DE DATOS V5.1 🛡️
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

def normalize_hand_relative(current_points):
    if not current_points or len(current_points) < 21:
        return current_points
    
    p0 = current_points[0]
    normalized = []
    for p in current_points:
        norm_p = {
            "x": round(p["x"] - p0["x"], 4),
            "y": round(p["y"] - p0["y"], 4),
            "z": round(p["z"] - p0["z"], 4),
            "v": p["v"]
        }
        if "i" in p: norm_p["i"] = p["i"]
        normalized.append(norm_p)
    return normalized

def procesar_mano(puntos_crudos, prev_ema, prev_dist, prev_out, alpha=0.5):
    if len(puntos_crudos) < 21:
        return [], None, None
    
    # 1. Validación de Geometría Física (Colapso en Z)
    dist_act = calc_dist(puntos_crudos[0], puntos_crudos[9])
    
    if prev_dist is not None:
        change = abs(dist_act - prev_dist) / (prev_dist + 1e-6)
        if change > 0.40:
            # ⚠️ Rechazar frame por deformación súbita (ruido Z)
            # Esto produce un 'FREEZE' visual devolviendo prev_out para evitar colapsos de profundidad.
            return prev_out, prev_ema, prev_dist
            
    # 2. Filtro EMA (Suavizado Temporal Exponencial)
    puntos_suavizados = apply_ema(puntos_crudos, prev_ema, alpha)
    
    # 3. Normalización Relativa a la Muñeca (Inmunidad al Tracking Espacial)
    puntos_relativos = normalize_hand_relative(puntos_suavizados)
    
    return puntos_relativos, puntos_suavizados, dist_act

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
    # Actualizado a 0.025 porque ahora las coordenadas de pose están normalizadas por el ancho de hombros
    UMBRAL_ENERGIA = 0.025

    def obtener_muñecas(frame):
        pose = frame.get("pose", [])
        if pose and len(pose) > 16:
            m_izq = pose[15] if pose[15].get("v", 1.0) > 0.3 else None
            m_der = pose[16] if pose[16].get("v", 1.0) > 0.3 else None
            return m_izq, m_der
        return None, None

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
        "PctPose": "0%", "PctManoIzq": "0%", "PctManoDer": "0%", "PctCualquierMano": "0%", 
        "ManoDominante": "N/A", "FPS": 0, "Fecha": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "Error": ""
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

    print(f"⚙️ Analizando esqueleto con Blindaje V5.1...")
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
    
    with mp_holistic.Holistic(min_detection_confidence=0.5, min_tracking_confidence=0.5, model_complexity=1) as holistic:
        while cap.isOpened():
            ret, frame = cap.read()
            if not ret: break

            image_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            results = holistic.process(image_rgb)
            
            frame_data = {
                "frame": total_crudo,
                "tiempo_ms": round((total_crudo / fps) * 1000, 2) if fps > 0 else 0,
                "pose": [], "mano_izquierda": [], "mano_derecha": [], "cara": []
            }
            
            if results.pose_landmarks:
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
                out_izq, ema_izq, dist_izq = procesar_mano(crudo_izq, prev_ema_izq, prev_dist_izq, prev_out_izq, alpha=0.5)
                frame_data["mano_izquierda"] = out_izq
                prev_ema_izq = ema_izq
                prev_dist_izq = dist_izq
                prev_out_izq = out_izq
            else:
                prev_ema_izq, prev_dist_izq, prev_out_izq = None, None, []
                
            if results.right_hand_landmarks:
                crudo_der = [redondear_punto(lm, tipo="mano") for lm in results.right_hand_landmarks.landmark]
                out_der, ema_der, dist_der = procesar_mano(crudo_der, prev_ema_der, prev_dist_der, prev_out_der, alpha=0.5)
                frame_data["mano_derecha"] = out_der
                prev_ema_der = ema_der
                prev_dist_der = dist_der
                prev_out_der = out_der
            else:
                prev_ema_der, prev_dist_der, prev_out_der = None, None, []

            if results.face_landmarks:
                frame_data["cara"] = [redondear_punto(results.face_landmarks.landmark[i], tipo="cara", index=i) for i in INDICES_CARA]
                
            datos_frames_crudos.append(frame_data)
            total_crudo += 1
            
    cap.release()
    if os.path.exists(video_temporal): os.remove(video_temporal)
    
    # ⚡ APLICAMOS EL RADAR DE ENERGÍA ⚡
    datos_frames_limpios, info_trim = recortar_frames_activos(datos_frames_crudos, fps)
    total_frames_activos = len(datos_frames_limpios)

    c_pose, c_mano_izq, c_mano_der, c_cualquier_mano = 0, 0, 0, 0
    for f in datos_frames_limpios:
        if len(f["pose"]) > 0: c_pose += 1
        if len(f["mano_izquierda"]) > 0: c_mano_izq += 1
        if len(f["mano_derecha"]) > 0: c_mano_der += 1
        if len(f["mano_izquierda"]) > 0 or len(f["mano_derecha"]) > 0: c_cualquier_mano += 1

    p_pose = (c_pose / total_frames_activos) * 100 if total_frames_activos > 0 else 0
    p_izq = (c_mano_izq / total_frames_activos) * 100 if total_frames_activos > 0 else 0
    p_der = (c_mano_der / total_frames_activos) * 100 if total_frames_activos > 0 else 0
    p_cualquier = (c_cualquier_mano / total_frames_activos) * 100 if total_frames_activos > 0 else 0
    mano_dominante = determinar_mano_dominante(p_izq, p_der)
    
    registro_manifiesto.update({
        "FramesOriginales": info_trim["frames_originales"],
        "FramesRecortados": info_trim["frames_recortados"],
        "FramesTotales": total_frames_activos, 
        "TrimAplicado": "SI" if info_trim["trim_aplicado"] else "NO",
        "TrimEfectivo": "SI" if info_trim.get("trim_efectivo", False) else "NO",
        "TrimInicio": info_trim["trim_inicio"], "TrimFin": info_trim["trim_fin"],
        "PctPose": f"{p_pose:.1f}%", "PctManoIzq": f"{p_izq:.1f}%", 
        "PctManoDer": f"{p_der:.1f}%", "PctCualquierMano": f"{p_cualquier:.1f}%",
        "ManoDominante": mano_dominante, "FPS": round(fps, 2)
    })
    
    if total_frames_activos == 0 or p_cualquier < UMBRAL_MINIMO_MANOS or p_pose < UMBRAL_MINIMO_POSE:
        print(f"⚠️ QC Fallido tras Trim. Descartando.")
        registro_manifiesto.update({"EstadoProceso": "FALLIDO_MEDIAPIPE", "Error": "Fallo en QC"})
        registrar_manifiesto(registro_manifiesto)
        return False

    print(f"💾 Guardando JSON V5.1 ({total_frames_activos} frames útiles de {total_crudo} originales)...")
    paquete_final = {
        "metadata": {
            "formato": "VITA_KEYPOINTS_V5.1",
            "normalize_pose_escala": True,
            "pose_referencia": "distancia_hombros",
            "glosa": glosa_base, "video_id": video_id, "fuente": url, "url": url, "origen": "CONADIS",
            "fps": round(fps, 2), "duracion_original_seg": duracion_original,
            "total_frames": total_frames_activos, "frames_procesados": total_frames_activos,
            "ancho": ancho, "alto": alto,
            "trim_aplicado": info_trim["trim_aplicado"],
            "trim_efectivo": info_trim.get("trim_efectivo", False),
            "trim_inicio": info_trim["trim_inicio"], "trim_fin": info_trim["trim_fin"],
            "frames_originales": info_trim["frames_originales"],
            "frames_recortados": info_trim["frames_recortados"],
            "qc_pose_pct": round(p_pose, 2), "qc_mano_izq_pct": round(p_izq, 2),
            "qc_mano_der_pct": round(p_der, 2), "qc_cualquier_mano_pct": round(p_cualquier, 2),
            "mano_dominante": mano_dominante
        },
        "frames": datos_frames_limpios
    }

    with open(ruta_json, 'w', encoding='utf-8') as f:
        json.dump(paquete_final, f, separators=(',', ':'))
        
    registro_manifiesto.update({"EstadoProceso": "EXITO"})
    registrar_manifiesto(registro_manifiesto)
    print(f"✅ ¡Completado: {nombre_json}!\n")
    return True

# ══════════════════════════════════════════════════════════
def iniciar_procesamiento_masivo():
    print("=" * 70)
    print("🚀 FÁBRICA V.I.T.A. (V5.1 - BLINDAJE DE DATOS)")
    print("=" * 70)
    
    try:
        with open(ARCHIVO_CSV_ENTRADA, mode='r', encoding='utf-8-sig') as f:
            videos_a_procesar = [fila for fila in csv.DictReader(f, delimiter=';') if fila.get("AptoUnity") == "SI"]
    except Exception as e:
        sys.exit(f"❌ Error al abrir el CSV: {e}")

    videos_ya_procesados, conteo_glosas = cargar_manifiesto()
    
    glosas_a_probar = ["AGUA_POTABLE", "BANCO"]
    videos_pendientes = [v for v in videos_a_procesar if v.get("GlosaID") in glosas_a_probar and v.get("VideoID") not in videos_ya_procesados]
    
    print(f"⚠️ MODO PRUEBA V5.1: Procesando {len(videos_pendientes)} videos.")
        
    for i, fila in enumerate(videos_pendientes, 1):
        glosa = fila.get("GlosaID")
        variante_num = conteo_glosas.get(glosa, 0) + 1
        
        if procesar_video(fila, variante_num):
            conteo_glosas[glosa] = variante_num
        time.sleep(1) 
        
    print("🎉 EXPERIMENTO TERMINADO. Revisa el archivo CSV generado.")

if __name__ == "__main__":
    iniciar_procesamiento_masivo()
