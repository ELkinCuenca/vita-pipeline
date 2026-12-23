import cv2
import mediapipe as mp
import yt_dlp
import os
import json
import sys

# ==========================================
# CONFIGURACIÓN GENERAL Y CONSTANTES
# ==========================================
MODO_DISPLAY = True

mp_holistic = mp.solutions.holistic
mp_drawing = mp.solutions.drawing_utils

video_url = "https://youtu.be/Y2Fm5yMiowU"
video_filename = "video_prueba.mp4"
json_filename = "coordenadas_credito.json"

# <--- MEJORA: Constante en memoria global (creada una sola vez)
PUNTOS_CLAVE_CARA = [33, 7, 163, 144, 145, 153, 154, 155, 133,   # Ojo izquierdo
                     362, 382, 381, 380, 374, 373, 390, 249, 263,  # Ojo derecho
                     61, 185, 40, 39, 37, 0, 267, 269, 270, 409, 291, # Boca
                     9, 8, 168, 107, 336]                          # Cejas y nariz

print("Descargando video del CONADIS...")
ydl_opts = {
    "format": "best[ext=mp4]/best",
    "outtmpl": video_filename,
    "quiet": True
}

try:
    if not os.path.exists(video_filename):
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([video_url])
    print("¡Video listo!")
except Exception as e:
    sys.exit(f"Error crítico al descargar el video: {e}")

# ==========================================
# 2. FUNCIÓN DE EXTRACCIÓN (Ahora ultra ligera)
# ==========================================
def extraer_puntos(results):
    datos_frame = {"pose": [], "mano_izquierda": [], "mano_derecha": [], "cara": []}

    if results.pose_landmarks:
        for res in results.pose_landmarks.landmark:
            datos_frame["pose"].append({
                "x": round(res.x, 4), "y": round(res.y, 4), "z": round(res.z, 4), "v": round(res.visibility, 4)
            })

    if results.left_hand_landmarks:
        for res in results.left_hand_landmarks.landmark:
            datos_frame["mano_izquierda"].append({"x": round(res.x, 4), "y": round(res.y, 4), "z": round(res.z, 4)})

    if results.right_hand_landmarks:
        for res in results.right_hand_landmarks.landmark:
            datos_frame["mano_derecha"].append({"x": round(res.x, 4), "y": round(res.y, 4), "z": round(res.z, 4)})

    if results.face_landmarks:
        for i in PUNTOS_CLAVE_CARA: # <--- Consume la lista global sin recrearla
            res = results.face_landmarks.landmark[i]
            datos_frame["cara"].append({"i": i, "x": round(res.x, 4), "y": round(res.y, 4), "z": round(res.z, 4)})

    return datos_frame

# ==========================================
# INICIAR CAPTURA DE VIDEO Y METADATOS
# ==========================================
cap = cv2.VideoCapture(video_filename)
datos_video = []

if not cap.isOpened():
    sys.exit("Error al abrir el video.")

fps_video = cap.get(cv2.CAP_PROP_FPS)
total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
ancho_video = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
alto_video = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

print(f"Iniciando extracción matemática... (Video a {fps_video} FPS)")
frame_numero = 0

# ==========================================
# PROCESAMIENTO CON HOLISTIC
# ==========================================
with mp_holistic.Holistic(
    min_detection_confidence=0.5,
    min_tracking_confidence=0.5
) as holistic:

    while cap.isOpened():
        ret, frame = cap.read()

        if not ret:
            print("Fin del video o no hay más frames.")
            break

        image_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        image_rgb.flags.writeable = False
        results = holistic.process(image_rgb)
        image_rgb.flags.writeable = True
        image_bgr = cv2.cvtColor(image_rgb, cv2.COLOR_RGB2BGR)

        # Extracción temporal
        frame_actual = extraer_puntos(results)
        frame_actual["frame"] = frame_numero
        frame_actual["tiempo_ms"] = round(cap.get(cv2.CAP_PROP_POS_MSEC), 2)
        
        datos_video.append(frame_actual)
        
        if frame_numero % 150 == 0:
            print(f"  Frame {frame_numero}/{total_frames} | {round(frame_actual['tiempo_ms']/1000, 1)}s procesados...")

        frame_numero += 1

        # Lógica visual
        if MODO_DISPLAY:
            if results.pose_landmarks:
                mp_drawing.draw_landmarks(image_bgr, results.pose_landmarks, mp_holistic.POSE_CONNECTIONS)
            if results.left_hand_landmarks:
                mp_drawing.draw_landmarks(image_bgr, results.left_hand_landmarks, mp_holistic.HAND_CONNECTIONS)
            if results.right_hand_landmarks:
                mp_drawing.draw_landmarks(image_bgr, results.right_hand_landmarks, mp_holistic.HAND_CONNECTIONS)
            if results.face_landmarks:
                mp_drawing.draw_landmarks(image_bgr, results.face_landmarks, mp_holistic.FACEMESH_TESSELATION,
                                          mp_drawing.DrawingSpec(color=(80,110,10), thickness=1, circle_radius=1),
                                          mp_drawing.DrawingSpec(color=(80,255,121), thickness=1, circle_radius=1))

            cv2.imshow("VITA - Deteccion de Puntos LSE", image_bgr)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break

# ==========================================
# CERRAR Y GUARDAR JSON CON METADATOS
# ==========================================
cap.release()
cv2.destroyAllWindows()

print(f"Procesamiento terminado. Empaquetando {len(datos_video)} frames con metadatos...")

# Estructura final del JSON con Metadatos
datos_guardados = {
    "metadata": {
        "fuente": video_url,
        "fps": fps_video,
        "total_frames": total_frames,
        "frames_procesados": len(datos_video), 
        "ancho": ancho_video,
        "alto": alto_video
    },
    "frames": datos_video
}

with open(json_filename, 'w', encoding='utf-8') as f:
    json.dump(datos_guardados, f, separators=(',', ':'))

print(f"¡Éxito total! Archivo '{json_filename}' generado y listo para Unity.")