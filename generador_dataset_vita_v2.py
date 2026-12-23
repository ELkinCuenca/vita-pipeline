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
# CONFIGURACIÓN DEL MOTOR DE PROCESAMIENTO MASIVO V4.0
# ══════════════════════════════════════════════════════════
ARCHIVO_CSV_ENTRADA = "corpus_conadis_unity_relevantes.csv"
# ¡NUEVAS RUTAS PARA PROTEGER LOS DATOS V3.2!
CARPETA_SALIDA = "Dataset_VITA_JSON_V4_TRIM"
ARCHIVO_MANIFIESTO = "manifest_procesamiento_v4_trim.csv"

UMBRAL_MINIMO_MANOS = 30.0
UMBRAL_MINIMO_POSE = 50.0

if not os.path.exists(CARPETA_SALIDA):
    os.makedirs(CARPETA_SALIDA)

mp_holistic = mp.solutions.holistic
INDICES_CARA = [107, 336, 13, 14]

# ══════════════════════════════════════════════════════════
# FUNCIONES DE SOPORTE V4.0
# ══════════════════════════════════════════════════════════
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

    if index is not None:
        punto["i"] = int(index)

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
    # ¡CORRECCIÓN CRÍTICA: FramesTotales añadido a la lista!
    columnas = ["VideoID", "Glosa", "ArchivoJSON", "URL", "EstadoProceso", 
                "FramesOriginales", "FramesRecortados", "FramesTotales", 
                "TrimAplicado", "TrimInicio", "TrimFin",
                "PctPose", "PctManoIzq", "PctManoDer", "PctCualquierMano", 
                "ManoDominante", "FPS", "Fecha", "Error"]
    
    archivo_existe = os.path.exists(ARCHIVO_MANIFIESTO)
    with open(ARCHIVO_MANIFIESTO, mode='a', newline='', encoding='utf-8-sig') as f:
        escritor = csv.DictWriter(f, fieldnames=columnas, delimiter=';')
        if not archivo_existe:
            escritor.writeheader()
        escritor.writerow(datos_fila)

def determinar_mano_dominante(pct_izq, pct_der):
    UMBRAL_USO = 15.0 
    if pct_izq >= UMBRAL_USO and pct_der >= UMBRAL_USO: return "ambas"
    if pct_izq >= UMBRAL_USO and pct_der < UMBRAL_USO: return "izquierda"
    if pct_der >= UMBRAL_USO and pct_izq < UMBRAL_USO: return "derecha"
    return "ninguna"

# 🧠 LA MAGIA DEL AUTO-TRIM GEOMÉTRICO 🧠
def recortar_frames_activos(datos_frames, fps):
    if not datos_frames:
        return datos_frames, {"trim_aplicado": False, "trim_inicio": 0, "trim_fin": 0, "frames_originales": 0, "frames_recortados": 0}

    PADDING_FRAMES = 5
    MIN_FRAMES_RESULTADO = 15
    MARGEN_SOBRE_CADERA = 0.06
    UMBRAL_MOVIMIENTO = 0.035

    total = len(datos_frames)

    def obtener_pose(frame):
        pose = frame.get("pose", [])
        return pose if pose and len(pose) >= 33 else None

    def punto_valido(p):
        return p is not None and p.get("v", 1.0) >= 0.3

    def distancia_2d(a, b):
        dx = a["x"] - b["x"]
        dy = a["y"] - b["y"]
        return (dx * dx + dy * dy) ** 0.5

    ref_izq, ref_der = None, None
    for f in datos_frames[:min(10, total)]:
        pose = obtener_pose(f)
        if pose:
            if punto_valido(pose[15]) and ref_izq is None: ref_izq = pose[15]
            if punto_valido(pose[16]) and ref_der is None: ref_der = pose[16]
        if ref_izq is not None and ref_der is not None: break

    def frame_activo(frame):
        pose = obtener_pose(frame)
        if not pose: return False

        muneca_izq, muneca_der = pose[15], pose[16]
        cadera_izq, cadera_der = pose[23], pose[24]

        nivel_cadera = 0.75
        if punto_valido(cadera_izq) and punto_valido(cadera_der):
            nivel_cadera = (cadera_izq["y"] + cadera_der["y"]) / 2.0

        activo_por_altura, activo_por_movimiento = False, False

        if punto_valido(muneca_izq):
            if muneca_izq["y"] < nivel_cadera - MARGEN_SOBRE_CADERA: activo_por_altura = True
            if ref_izq is not None and distancia_2d(muneca_izq, ref_izq) > UMBRAL_MOVIMIENTO: activo_por_movimiento = True

        if punto_valido(muneca_der):
            if muneca_der["y"] < nivel_cadera - MARGEN_SOBRE_CADERA: activo_por_altura = True
            if ref_der is not None and distancia_2d(muneca_der, ref_der) > UMBRAL_MOVIMIENTO: activo_por_movimiento = True

        return activo_por_altura or activo_por_movimiento

    inicio, fin = None, None
    for i, frame in enumerate(datos_frames):
        if frame_activo(frame): 
            inicio = i
            break

    for i in range(total - 1, -1, -1):
        if frame_activo(datos_frames[i]): 
            fin = i
            break

    if inicio is None or fin is None or fin <= inicio:
        return datos_frames, {"trim_aplicado": False, "trim_inicio": 0, "trim_fin": total - 1, "frames_originales": total, "frames_recortados": total}

    inicio = max(0, inicio - PADDING_FRAMES)
    fin = min(total - 1, fin + PADDING_FRAMES)
    frames_recortados = datos_frames[inicio:fin + 1]

    if len(frames_recortados) < MIN_FRAMES_RESULTADO:
        return datos_frames, {"trim_aplicado": False, "trim_inicio": 0, "trim_fin": total - 1, "frames_originales": total, "frames_recortados": total}

    for i, f in enumerate(frames_recortados):
        f["frame"] = i
        f["tiempo_ms"] = round((i / fps) * 1000, 2)

    return frames_recortados, {
        "trim_aplicado": True,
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
    
    # Asegurando que las llaves iniciales coincidan 100% con 'columnas'
    registro_manifiesto = {
        "VideoID": video_id, "Glosa": glosa_base, "ArchivoJSON": "", "URL": url,
        "EstadoProceso": "", "FramesOriginales": 0, "FramesRecortados": 0, "FramesTotales": 0,
        "TrimAplicado": "NO", "TrimInicio": 0, "TrimFin": 0,
        "PctPose": "0%", "PctManoIzq": "0%", "PctManoDer": "0%", "PctCualquierMano": "0%", 
        "ManoDominante": "N/A", "FPS": 0, "Fecha": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "Error": ""
    }

    errores = []
    if not glosa_base: errores.append(("ERROR_GLOSA_VACIA", "Fila sin GlosaID"))
    if not video_id: errores.append(("ERROR_VIDEO_ID_VACIO", "Fila sin VideoID"))
    if not url: errores.append(("ERROR_URL_VACIA", "Fila sin URL"))
    
    if errores:
        registro_manifiesto.update({"EstadoProceso": errores[0][0], "Error": errores[0][1]})
        registrar_manifiesto(registro_manifiesto)
        print(f"❌ Error Crítico: {errores[0][1]}")
        return False

    nombre_json = f"{glosa_base}.json" if variante_num == 1 else f"{glosa_base}_VAR{variante_num:02d}.json"
    ruta_json = os.path.join(CARPETA_SALIDA, nombre_json)
    video_temporal = f"temp_{nombre_seguro(video_id)}.mp4"
    registro_manifiesto["ArchivoJSON"] = nombre_json

    print(f"⬇️ Descargando {video_id} ({nombre_json})...")
    ydl_opts = {
        "format": "best[ext=mp4][height<=720]/best[height<=720]/best",
        "merge_output_format": "mp4",
        "outtmpl": video_temporal,
        "quiet": True,
        "nocheckcertificate": True,
        "no_warnings": True
    }
    
    try:
        if os.path.exists(video_temporal): os.remove(video_temporal)
        with yt_dlp.YoutubeDL(ydl_opts) as ydl: ydl.download([url])
    except Exception as e:
        print(f"❌ Error yt-dlp: {e}")
        registro_manifiesto.update({"EstadoProceso": "ERROR_DESCARGA", "Error": str(e)[:100]})
        registrar_manifiesto(registro_manifiesto)
        if os.path.exists(video_temporal): os.remove(video_temporal)
        return False

    print(f"⚙️ Analizando esqueleto...")
    cap = cv2.VideoCapture(video_temporal)
    if not cap.isOpened():
        registro_manifiesto.update({"EstadoProceso": "ERROR_LECTURA_VIDEO", "Error": "OpenCV falló"})
        registrar_manifiesto(registro_manifiesto)
        if os.path.exists(video_temporal): os.remove(video_temporal)
        return False

    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    ancho = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    alto = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    
    datos_frames_crudos = []
    total_crudo = 0
    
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
                frame_data["pose"] = [redondear_punto(lm, tipo="pose") for lm in results.pose_landmarks.landmark]
            if results.left_hand_landmarks:
                frame_data["mano_izquierda"] = [redondear_punto(lm, tipo="mano") for lm in results.left_hand_landmarks.landmark]
            if results.right_hand_landmarks:
                frame_data["mano_derecha"] = [redondear_punto(lm, tipo="mano") for lm in results.right_hand_landmarks.landmark]
            if results.face_landmarks:
                frame_data["cara"] = [redondear_punto(results.face_landmarks.landmark[i], tipo="cara", index=i) for i in INDICES_CARA]
                
            datos_frames_crudos.append(frame_data)
            total_crudo += 1
            
    cap.release()
    if os.path.exists(video_temporal): os.remove(video_temporal)
    
    # ✂️ APLICAMOS EL RECORTADOR ✂️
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
        "TrimInicio": info_trim["trim_inicio"],
        "TrimFin": info_trim["trim_fin"],
        "PctPose": f"{p_pose:.1f}%", "PctManoIzq": f"{p_izq:.1f}%", 
        "PctManoDer": f"{p_der:.1f}%", "PctCualquierMano": f"{p_cualquier:.1f}%",
        "ManoDominante": mano_dominante, "FPS": round(fps, 2)
    })
    
    if total_frames_activos == 0 or p_cualquier < UMBRAL_MINIMO_MANOS or p_pose < UMBRAL_MINIMO_POSE:
        error_msg = f"QC Fallido tras Trim: Pose={p_pose:.1f}%, Manos={p_cualquier:.1f}%"
        print(f"⚠️ {error_msg}. Descartando.")
        registro_manifiesto.update({"EstadoProceso": "FALLIDO_MEDIAPIPE", "Error": error_msg})
        registrar_manifiesto(registro_manifiesto)
        return False

    print(f"💾 Guardando JSON ({total_frames_activos} frames útiles de {total_crudo} originales)...")
    paquete_final = {
        "metadata": {
            "formato": "VITA_KEYPOINTS_V4.0",
            "glosa": glosa_base,
            "video_id": video_id,
            "fuente": url,
            "url": url,
            "origen": "CONADIS",
            "fps": round(fps, 2),
            "duracion_original_seg": duracion_original,
            "total_frames": total_frames_activos,
            "frames_procesados": total_frames_activos,
            "ancho": ancho,
            "alto": alto,
            "trim_aplicado": info_trim["trim_aplicado"],
            "trim_inicio": info_trim["trim_inicio"],
            "trim_fin": info_trim["trim_fin"],
            "frames_originales": info_trim["frames_originales"],
            "frames_recortados": info_trim["frames_recortados"],
            "qc_pose_pct": round(p_pose, 2),
            "qc_mano_izq_pct": round(p_izq, 2),
            "qc_mano_der_pct": round(p_der, 2),
            "qc_cualquier_mano_pct": round(p_cualquier, 2),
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
    print("🚀 FÁBRICA DE ANIMACIONES V.I.T.A. (V4.0 - AutoTrim Activo)")
    print("=" * 70)
    
    try:
        with open(ARCHIVO_CSV_ENTRADA, mode='r', encoding='utf-8-sig') as f:
            videos_a_procesar = [fila for fila in csv.DictReader(f, delimiter=';') if fila.get("AptoUnity") == "SI"]
    except Exception as e:
        sys.exit(f"❌ Error al abrir el CSV: {e}")

    videos_ya_procesados, conteo_glosas = cargar_manifiesto()
    
    # 🔥 MODO DE PRUEBA ENFOCADO 🔥
    glosas_a_probar = ["AGUA_POTABLE", "BANCO"]
    videos_pendientes = [v for v in videos_a_procesar if v.get("GlosaID") in glosas_a_probar and v.get("VideoID") not in videos_ya_procesados]
    
    print(f"⚠️ MODO PRUEBA TRIM: Procesando {len(videos_pendientes)} videos.")
        
    exitosos, fallidos = 0, 0
    
    for i, fila in enumerate(videos_pendientes, 1):
        glosa = fila.get("GlosaID")
        variante_num = conteo_glosas.get(glosa, 0) + 1
        
        if procesar_video(fila, variante_num):
            exitosos += 1
            conteo_glosas[glosa] = variante_num
        else:
            fallidos += 1
            
        time.sleep(1) 
        
    print("🎉 TERMINADO. Revisa el archivo JSON generado.")

if __name__ == "__main__":
    iniciar_procesamiento_masivo()