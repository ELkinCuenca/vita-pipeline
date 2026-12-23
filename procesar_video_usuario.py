#!/usr/bin/env python3
"""
procesar_video_usuario.py — V.I.T.A.

Video de un usuario (.mp4) -> JSON de glosa personal + veredicto con mensajes
para un usuario común.

NO modifica el generador. Lo importa tal cual y lo usa así:
  1. Copia el video a CARPETA_VIDEOS_DESCARGADOS con el nombre que el generador
     busca (descargado_<GLOSA>_<VideoID>.mp4), así no descarga nada.
  2. Redirige CARPETA_SALIDA, CARPETA_VIDEOS_DESCARGADOS y ARCHIVO_MANIFIESTO a
     una carpeta temporal.
  3. Intercepta registrar_manifiesto() para leer las métricas, incluso cuando el
     video no pasa el QC (en ese caso el generador no escribe JSON).

Antes del generador corre un prechequeo rápido (unos 60 frames muestreados) con
lo que el corpus nunca necesitó revisar, porque los intérpretes graban bien:
duración, resolución, luz, cuántas personas aparecen, si la persona se ve y el
ángulo de la cámara. Si el prechequeo rechaza, no se gasta tiempo en el generador.

Uso:
  python procesar_video_usuario.py video.mp4 --glosa MI_SENA --salida salida/MI_SENA.json
  python procesar_video_usuario.py "https://www.youtube.com/watch?v=..." --glosa HOLA   (pruebas)
  python procesar_video_usuario.py video.mp4 --glosa X --solo-prechequeo
  python procesar_video_usuario.py video.mp4 --glosa X --formato json   (para el servicio)

Códigos de salida: 0 = aceptada, 2 = rechazada (con mensaje para el usuario),
1 = error técnico.
"""

import argparse
import contextlib
import importlib.util
import io
import json
import math
import os
import re
import shutil
import statistics
import sys
import tempfile
import time
import unicodedata
import warnings
from pathlib import Path

# Silenciar el ruido de TensorFlow Lite / absl / protobuf antes de importar MediaPipe
os.environ.setdefault("GLOG_minloglevel", "2")
os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "3")
warnings.filterwarnings("ignore", category=UserWarning, module="google.protobuf")

import cv2
import numpy as np
import mediapipe as mp

VERSION_WRAPPER = "1.1.0"

# Ritmo del corpus (videos CONADIS a 15 fps). Los videos más rápidos se remuestrean
# antes del generador: el motor avanza como máximo un frame del JSON por Update, así
# que un JSON a 30 o 60 fps se reproduciría lento en un celular a 30 fps. Además los
# umbrales del generador (energía acumulada, huecos en frames) quedan en la escala del
# corpus y el JSON pesa menos. 0 = no remuestrear.
FPS_OBJETIVO = 15.0

AQUI = Path(__file__).resolve().parent
GENERADOR_POR_DEFECTO = AQUI / "generador_dataset_vita_v5_7_1_global_contact_pair_preserving_FULL.py"

# ─────────────────────────────────────────────────────────────────────────────
# Umbrales del prechequeo. Los de ángulo son provisionales: calibrarlos con
# probar_lote.py sobre videos_angulo.csv y comparar con top40.csv.
# ─────────────────────────────────────────────────────────────────────────────
UMBRALES = {
    "frames_muestra": 60,
    "duracion_min_seg": 1.0,
    "duracion_max_seg": 20.0,
    "lado_corto_min_px": 240,
    "fps_min": 10.0,
    "brillo_rechazo": 40.0,          # luminancia media 0-255
    "brillo_advertencia": 70.0,
    "brillo_sobreexpuesto": 235.0,
    "persona_min_pct": 50.0,         # % de frames muestreados con pose detectada
    "personas_extra_pct": 30.0,      # % de frames con más de un rostro
    "yaw_advertencia_grados": 20.0,  # tope MEDIA
    "yaw_rechazo_grados": 35.0,
    "rostro_min_pct_para_yaw": 50.0, # si el rostro se ve menos, se usa el yaw de hombros
    "encuadre_cabeza_cortada_pct": 50.0,
    "encuadre_hombros_fuera_pct": 50.0,
}

# Política equivalente a CualquierNoRechazada del corpus: BAJA se guarda, con aviso.
ACEPTAR_BAJA = True

ORDEN = {"RECHAZAR": 0, "BAJA": 1, "MEDIA": 2, "ALTA": 3}

# ─────────────────────────────────────────────────────────────────────────────
# Mensajes para el usuario. Un código por situación; la app puede mostrar
# "texto" tal cual o traducir por "codigo".
# ─────────────────────────────────────────────────────────────────────────────
MENSAJES = {
    # Prechequeo
    "VIDEO_ILEGIBLE": "No pudimos abrir tu video. Intenta grabarlo de nuevo con la cámara de tu celular.",
    "VIDEO_MUY_CORTO": "El video es demasiado corto. Graba la seña completa, de principio a fin.",
    "VIDEO_MUY_LARGO": "El video es demasiado largo. Graba una sola seña por video (unos pocos segundos).",
    "RESOLUCION_BAJA": "La imagen del video es muy pequeña. Graba con la cámara de tu celular en calidad normal o alta.",
    "FPS_BAJO": "El video se ve entrecortado. Graba de nuevo con la cámara normal de tu celular, sin modo cámara lenta ni time-lapse.",
    "MUY_OSCURO": "El video está muy oscuro. Grábate en un lugar con buena luz, con la luz frente a ti y no detrás.",
    "POCA_LUZ": "Hay poca luz. Se procesó, pero con más luz tus manos se reconocerán mejor.",
    "SOBREEXPUESTO": "Hay demasiada luz o un brillo fuerte. Evita tener una ventana o lámpara detrás de ti.",
    "PERSONA_NO_VISIBLE": "No logramos verte bien en el video. Grábate de frente, de la cintura para arriba, con buena luz.",
    "VARIAS_PERSONAS": "Aparece más de una persona en el video. Graba solo a la persona que hace la seña.",
    "ANGULO_LATERAL": "Estás grabando de lado. Ponte de frente a la cámara, con los hombros rectos hacia ella.",
    "ANGULO_LEVE": "Estás un poco girado respecto a la cámara. Se procesó, pero de frente la seña quedará más fiel.",
    "CABEZA_CORTADA": "Tu cabeza queda fuera de la imagen. Aléjate un poco de la cámara para que se vea tu cara completa.",
    "HOMBROS_FUERA": "Tus hombros quedan fuera de la imagen. Aléjate un poco de la cámara.",
    # Generador: QC de ingesta
    "QC_POSE_INSUFICIENTE": "No logramos seguir tu cuerpo durante el video. Grábate de frente, de la cintura para arriba, con buena luz y un fondo sin mucho movimiento.",
    "QC_MANOS_INSUFICIENTES": "Casi no se vieron tus manos. Mantén las manos dentro de la imagen durante toda la seña; si se salen, aléjate un poco de la cámara.",
    # Generador: calidad (motivo_calidad)
    "muy_pocos_frames": "La seña es muy corta o casi no se ven tus manos moviéndose. Graba la seña completa, de principio a fin.",
    "cobertura_cualquier_mano_menor_50": "Tus manos no se vieron durante buena parte de la seña. Mantenlas siempre dentro de la imagen; si se salen, aléjate un poco de la cámara.",
    "glosa_bimanual_con_una_mano_ausente": "Parece una seña con las dos manos, pero una de ellas no se vio. Revisa que ambas manos queden dentro de la imagen.",
    "bimanual_con_cobertura_limitada": "Se guardó, pero una de tus manos se perdió de vista varias veces y la animación puede tener saltos. Si puedes, grábala de nuevo con las dos manos siempre visibles.",
    "unimanual_estructural_cobertura_limitada": "Se guardó, pero tu mano se perdió de vista varias veces y la animación puede tener saltos. Si puedes, grábala de nuevo con la mano siempre visible.",
    "unimanual_con_cobertura_limitada": "Se guardó, pero tus manos se perdieron de vista varias veces y la animación puede tener saltos. Si puedes, grábala de nuevo con las manos siempre visibles.",
    "bimanual_util_con_huecos_moderados": "Se guardó. En algunos momentos no se vieron bien tus manos, así que la animación puede tener pequeños saltos.",
    "unimanual_estructural_util": "Se guardó. En algunos momentos no se vio bien tu mano, así que la animación puede tener pequeños saltos.",
    "unimanual_util_con_huecos_moderados": "Se guardó. En algunos momentos no se vieron bien tus manos, así que la animación puede tener pequeños saltos.",
    "bimanual_estable": "Tu seña se ve bien.",
    "unimanual_estructural_estable": "Tu seña se ve bien.",
    "unimanual_estable": "Tu seña se ve bien.",
    # Errores técnicos
    "ERROR_TECNICO": "Tuvimos un problema al procesar tu video. Intenta de nuevo en unos minutos.",
}

TITULOS = {
    "ALTA": "¡Listo! Tu seña se guardó.",
    "MEDIA": "Tu seña se guardó.",
    "BAJA": "Tu seña se guardó, pero puede verse imperfecta.",
    "RECHAZAR": "No pudimos usar este video.",
}


def _msg(codigo, nivel):
    return {"codigo": codigo, "nivel": nivel, "texto": MENSAJES.get(codigo, codigo)}


# ─────────────────────────────────────────────────────────────────────────────
# Utilidades
# ─────────────────────────────────────────────────────────────────────────────
def normalizar_glosa(texto):
    """Mismo criterio que la app: MAYÚSCULAS, dígitos y _, máximo 60. Ñ -> NY."""
    t = (texto or "").strip().upper().replace("Ñ", "NY")
    t = unicodedata.normalize("NFKD", t)
    t = "".join(c for c in t if not unicodedata.combining(c))
    t = re.sub(r"[^A-Z0-9]+", "_", t).strip("_")
    return (t or "GLOSA")[:60]


def descargar_url(url, destino):
    """Solo para pruebas con videos de YouTube. Mismas opciones que el generador,
    salvo el formato: sin exigir audio, porque los videos de CONADIS no lo tienen."""
    import yt_dlp
    opts = {
        "format": "best[ext=mp4][height<=720]/best[ext=mp4]/best[height<=720]/best",
        "outtmpl": str(destino),
        "quiet": True,
        "no_warnings": True,
        "nocheckcertificate": True,
        "js_runtimes": {"node": {}},
        "remote_components": {"ejs:github"},
        "extractor_args": {"youtube": {"player_client": ["web_embedded"]}},
    }
    with yt_dlp.YoutubeDL(opts) as ydl:
        ydl.download([url])
    return Path(destino)


def _mediana(valores):
    return float(statistics.median(valores)) if valores else None


def _yaw(dx, dz):
    """Ángulo de giro en grados a partir de un vector horizontal (dx) y profundidad (dz)."""
    return math.degrees(math.atan2(dz, abs(dx) + 1e-9))


# ─────────────────────────────────────────────────────────────────────────────
# Prechequeo
# ─────────────────────────────────────────────────────────────────────────────
def leer_muestra(ruta_video, n_muestra):
    cap = cv2.VideoCapture(str(ruta_video))
    if not cap.isOpened():
        return None
    fps = cap.get(cv2.CAP_PROP_FPS) or 0.0
    ancho = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    alto = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    n_meta = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    paso = max(1, n_meta // n_muestra) if n_meta > 0 else 1

    frames, total = [], 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if total % paso == 0:
            frames.append(frame)
        total += 1
    cap.release()

    # Si el contador de la metadata no existía, se submuestrea al final.
    if len(frames) > n_muestra:
        idx = np.linspace(0, len(frames) - 1, n_muestra).astype(int)
        frames = [frames[i] for i in idx]
    if frames:  # la rotación del celular ya la aplica OpenCV; las dimensiones reales salen del frame
        alto, ancho = frames[0].shape[:2]
    return {"fps": fps, "ancho": ancho, "alto": alto, "total_frames": total, "frames": frames}


def prechequeo(ruta_video):
    u = UMBRALES
    mensajes, tope = [], "ALTA"
    metr = {}

    info = leer_muestra(ruta_video, u["frames_muestra"])
    if info is None or info["total_frames"] == 0:
        return {"veredicto": "RECHAZAR", "tope": "RECHAZAR",
                "mensajes": [_msg("VIDEO_ILEGIBLE", "error")], "metricas": metr}

    fps = info["fps"] if info["fps"] > 0 else 30.0
    duracion = info["total_frames"] / fps
    metr.update({"fps": round(fps, 2), "ancho": info["ancho"], "alto": info["alto"],
                 "total_frames": info["total_frames"], "duracion_seg": round(duracion, 2),
                 "frames_muestreados": len(info["frames"])})

    def rechazar(codigo):
        mensajes.append(_msg(codigo, "error"))

    def avisar(codigo, nuevo_tope=None):
        nonlocal tope
        mensajes.append(_msg(codigo, "aviso"))
        if nuevo_tope and ORDEN[nuevo_tope] < ORDEN[tope]:
            tope = nuevo_tope

    # Formato básico (no necesita modelos)
    if duracion < u["duracion_min_seg"]:
        rechazar("VIDEO_MUY_CORTO")
    if duracion > u["duracion_max_seg"]:
        rechazar("VIDEO_MUY_LARGO")
    if min(info["ancho"], info["alto"]) < u["lado_corto_min_px"]:
        rechazar("RESOLUCION_BAJA")
    if info["fps"] and info["fps"] < u["fps_min"]:
        rechazar("FPS_BAJO")

    brillos = [float(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY).mean()) for f in info["frames"]]
    brillo = _mediana(brillos)
    metr["brillo_mediana"] = round(brillo, 1)
    if brillo < u["brillo_rechazo"]:
        rechazar("MUY_OSCURO")
    elif brillo < u["brillo_advertencia"]:
        avisar("POCA_LUZ")
    elif brillo > u["brillo_sobreexpuesto"]:
        avisar("SOBREEXPUESTO")

    if mensajes and any(m["nivel"] == "error" for m in mensajes):
        return {"veredicto": "RECHAZAR", "tope": "RECHAZAR", "mensajes": mensajes, "metricas": metr}

    # Persona, encuadre, número de rostros y ángulo
    n = len(info["frames"])
    con_pose = cabeza_cortada = hombros_fuera = 0
    con_rostro = con_varios_rostros = 0
    yaw_cara, yaw_hombros = [], []

    with mp.solutions.pose.Pose(static_image_mode=True, model_complexity=1,
                                min_detection_confidence=0.5) as pose, \
         mp.solutions.face_mesh.FaceMesh(static_image_mode=True, max_num_faces=3,
                                         refine_landmarks=False,
                                         min_detection_confidence=0.5) as malla:
        for frame in info["frames"]:
            h, w = frame.shape[:2]
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

            rp = pose.process(rgb)
            if rp.pose_landmarks:
                con_pose += 1
                lm = rp.pose_landmarks.landmark
                nariz = lm[0]
                if nariz.visibility < 0.5 or nariz.y < 0.02:
                    cabeza_cortada += 1
                hi, hd = lm[11], lm[12]
                if min(hi.x, hd.x) < 0.0 or max(hi.x, hd.x) > 1.0:
                    hombros_fuera += 1
                if rp.pose_world_landmarks:
                    wl = rp.pose_world_landmarks.landmark
                    yaw_hombros.append(_yaw(wl[11].x - wl[12].x, wl[11].z - wl[12].z))

            rf = malla.process(rgb)
            caras = rf.multi_face_landmarks or []
            if caras:
                con_rostro += 1
                if len(caras) > 1:
                    con_varios_rostros += 1
                # Rostro más grande = la persona que hace la seña
                principal = max(caras, key=lambda c: abs(c.landmark[454].x - c.landmark[234].x))
                a, b = principal.landmark[234], principal.landmark[454]
                yaw_cara.append(_yaw((b.x - a.x) * w, (b.z - a.z) * w))

    pct = lambda c: 100.0 * c / max(1, n)
    metr.update({
        "pct_persona": round(pct(con_pose), 1),
        "pct_rostro": round(pct(con_rostro), 1),
        "pct_varios_rostros": round(pct(con_varios_rostros), 1),
        "pct_cabeza_cortada": round(pct(cabeza_cortada), 1),
        "pct_hombros_fuera": round(pct(hombros_fuera), 1),
        "yaw_cara_mediana": None if not yaw_cara else round(_mediana(yaw_cara), 1),
        "yaw_hombros_mediana": None if not yaw_hombros else round(_mediana(yaw_hombros), 1),
    })

    if pct(con_pose) < u["persona_min_pct"]:
        rechazar("PERSONA_NO_VISIBLE")
    if pct(con_varios_rostros) >= u["personas_extra_pct"]:
        rechazar("VARIAS_PERSONAS")

    # Ángulo: el rostro es más fiable que los hombros (z de pose es ruidoso),
    # se usa la mediana con signo para que negar con la cabeza no cuente como giro.
    if yaw_cara and pct(con_rostro) >= u["rostro_min_pct_para_yaw"]:
        yaw, fuente = abs(_mediana(yaw_cara)), "cara"
    elif yaw_hombros:
        yaw, fuente = abs(_mediana(yaw_hombros)), "hombros"
    else:
        yaw, fuente = None, "sin_dato"
    metr["yaw_usado"] = None if yaw is None else round(yaw, 1)
    metr["yaw_fuente"] = fuente
    if yaw is not None:
        if yaw >= u["yaw_rechazo_grados"]:
            rechazar("ANGULO_LATERAL")
        elif yaw >= u["yaw_advertencia_grados"]:
            avisar("ANGULO_LEVE", "MEDIA")

    if pct(cabeza_cortada) >= u["encuadre_cabeza_cortada_pct"] and pct(con_pose) >= u["persona_min_pct"]:
        avisar("CABEZA_CORTADA")
    if pct(hombros_fuera) >= u["encuadre_hombros_fuera_pct"]:
        avisar("HOMBROS_FUERA")

    rechazado = any(m["nivel"] == "error" for m in mensajes)
    return {"veredicto": "RECHAZAR" if rechazado else tope,
            "tope": "RECHAZAR" if rechazado else tope,
            "mensajes": mensajes, "metricas": metr}


def remuestrear(ruta_video, destino, fps_objetivo):
    """Escribe en destino el video a fps_objetivo, eligiendo el frame más cercano a
    cada instante k / fps_objetivo. No sube el ritmo: si el video ya va a fps_objetivo
    o menos (con un 5 % de margen), devuelve None y se usa el original."""
    cap = cv2.VideoCapture(str(ruta_video))
    fps = cap.get(cv2.CAP_PROP_FPS) or 0.0
    if fps <= 0 or fps <= fps_objetivo * 1.05:
        cap.release()
        return None
    escritor, siguiente, leidos, escritos = None, 0.0, 0, 0
    while True:
        ok, frame = cap.read()
        if not ok:
            break
        if leidos / fps >= siguiente - 0.5 / fps:
            if escritor is None:  # la rotación del celular ya la aplicó OpenCV al leer
                alto, ancho = frame.shape[:2]
                escritor = cv2.VideoWriter(str(destino), cv2.VideoWriter_fourcc(*"mp4v"),
                                           fps_objetivo, (ancho, alto))
            escritor.write(frame)
            escritos += 1
            siguiente += 1.0 / fps_objetivo
        leidos += 1
    cap.release()
    if escritor is None:
        return None
    escritor.release()
    return {"fps_original": round(fps, 2), "fps_procesado": fps_objetivo,
            "frames_original": leidos, "frames_procesados": escritos}


# ─────────────────────────────────────────────────────────────────────────────
# Generador (sin modificarlo)
# ─────────────────────────────────────────────────────────────────────────────
_GENERADOR_CACHE = {}


def cargar_generador(ruta_generador, carpeta_trabajo):
    ruta = str(Path(ruta_generador).resolve())
    if ruta in _GENERADOR_CACHE:
        return _GENERADOR_CACHE[ruta]
    if not os.path.exists(ruta):
        raise FileNotFoundError(f"No encuentro el generador: {ruta}")
    cwd = os.getcwd()
    os.chdir(carpeta_trabajo)  # al importarse crea CARPETA_SALIDA en el directorio actual
    try:
        spec = importlib.util.spec_from_file_location("vita_generador_full", ruta)
        mod = importlib.util.module_from_spec(spec)
        with contextlib.redirect_stdout(io.StringIO()):
            spec.loader.exec_module(mod)
    finally:
        os.chdir(cwd)
    _GENERADOR_CACHE[ruta] = mod
    return mod


def ejecutar_generador(mod, ruta_video, glosa, carpeta_trabajo, bimanual=None):
    video_id = "usuario"
    carpeta_trabajo = Path(carpeta_trabajo)
    carpeta_videos = carpeta_trabajo / "videos"
    carpeta_json = carpeta_trabajo / "json"
    carpeta_videos.mkdir(parents=True, exist_ok=True)
    carpeta_json.mkdir(parents=True, exist_ok=True)
    shutil.copy(ruta_video, carpeta_videos / f"descargado_{glosa}_{video_id}.mp4")

    mod.CARPETA_SALIDA = str(carpeta_json)
    mod.CARPETA_VIDEOS_DESCARGADOS = str(carpeta_videos)
    mod.USAR_VIDEOS_LOCALES_SI_EXISTEN = True
    mod.CONSERVAR_VIDEOS_DESCARGADOS = False
    mod.ARCHIVO_MANIFIESTO = str(carpeta_trabajo / "manifest.csv")

    capturado = {}
    original = mod.registrar_manifiesto

    def capturar(fila):
        capturado.clear()
        capturado.update(fila)

    mod.registrar_manifiesto = capturar
    fila = {"VideoID": video_id, "GlosaID": glosa, "URL": "archivo_local",
            "Duracion_seg": "", "Bimanual": "SI" if bimanual else ""}
    log = io.StringIO()
    cwd = os.getcwd()
    os.chdir(carpeta_trabajo)
    try:
        with contextlib.redirect_stdout(log):
            ok = mod.procesar_video(fila, 1)
    finally:
        os.chdir(cwd)
        mod.registrar_manifiesto = original

    ruta_json = carpeta_json / f"{glosa}.json"
    return bool(ok), dict(capturado), (ruta_json if ok and ruta_json.exists() else None), log.getvalue()


def _pct(texto):
    try:
        return float(str(texto).replace("%", "").strip())
    except ValueError:
        return None


# ─────────────────────────────────────────────────────────────────────────────
# Proceso completo
# ─────────────────────────────────────────────────────────────────────────────
def procesar(entrada, glosa, salida=None, bimanual=None, solo_prechequeo=False,
             generador=None, guardar_rechazados=False, conservar_trabajo=False,
             fps_objetivo=FPS_OBJETIVO):
    t0 = time.time()
    glosa = normalizar_glosa(glosa)
    trabajo = Path(tempfile.mkdtemp(prefix="vita_usuario_"))
    resultado = {
        "version_wrapper": VERSION_WRAPPER, "glosa": glosa, "entrada": str(entrada),
        "aceptada": False, "veredicto": "RECHAZAR", "titulo": TITULOS["RECHAZAR"],
        "mensajes": [], "prechequeo": None, "generador": None,
        "json_salida": None, "segundos": None,
    }
    try:
        if str(entrada).startswith(("http://", "https://")):
            ruta_video = descargar_url(str(entrada), trabajo / "entrada.mp4")
            origen = "url"
        else:
            ruta_video = Path(entrada)
            origen = "archivo_local"
            if not ruta_video.exists():
                raise FileNotFoundError(f"No existe el video: {ruta_video}")

        pre = prechequeo(ruta_video)
        resultado["prechequeo"] = pre["metricas"]
        resultado["mensajes"].extend(pre["mensajes"])

        if pre["veredicto"] == "RECHAZAR" or solo_prechequeo:
            resultado["veredicto"] = pre["veredicto"]
            resultado["aceptada"] = pre["veredicto"] != "RECHAZAR" and not solo_prechequeo
            return resultado

        video_generador = ruta_video
        if fps_objetivo:
            remuestreo = remuestrear(ruta_video, trabajo / "remuestreado.mp4", fps_objetivo)
            if remuestreo:
                video_generador = trabajo / "remuestreado.mp4"
                resultado["remuestreo"] = remuestreo

        mod = cargar_generador(generador or os.environ.get("VITA_GENERADOR") or GENERADOR_POR_DEFECTO, trabajo)
        ok, manifiesto, ruta_json, _log = ejecutar_generador(mod, video_generador, glosa, trabajo, bimanual)
        estado = manifiesto.get("EstadoProceso", "")
        calidad = manifiesto.get("CalidadUnity", "N/A")
        motivo = manifiesto.get("MotivoCalidad", "N/A")
        resultado["generador"] = {
            "estado": estado, "calidad_unity": calidad, "motivo_calidad": motivo,
            "frames_originales": manifiesto.get("FramesOriginales"),
            "frames_utiles": manifiesto.get("FramesTotales"),
            "pct_pose": _pct(manifiesto.get("PctPose")),
            "pct_cualquier_mano": _pct(manifiesto.get("PctCualquierMano")),
            "pct_mano_izq": _pct(manifiesto.get("PctManoIzq")),
            "pct_mano_der": _pct(manifiesto.get("PctManoDer")),
            "max_gap_sin_mano": manifiesto.get("MaxGapSinMano"),
            "mano_dominante": manifiesto.get("ManoDominante"),
            "bimanual_detectada": manifiesto.get("BimanualDetectada"),
            "error": manifiesto.get("Error") or None,
        }

        if not ok:
            if estado == "FALLIDO_MEDIAPIPE":
                p_pose = _pct(manifiesto.get("PctPose")) or 0.0
                codigo = "QC_POSE_INSUFICIENTE" if p_pose < getattr(mod, "UMBRAL_MINIMO_POSE", 50.0) else "QC_MANOS_INSUFICIENTES"
                resultado["mensajes"].append(_msg(codigo, "error"))
                resultado["veredicto"] = "RECHAZAR"
                return resultado
            if estado == "FALLIDO_VIDEO":
                resultado["mensajes"].append(_msg("VIDEO_ILEGIBLE", "error"))
                resultado["veredicto"] = "RECHAZAR"
                return resultado
            raise RuntimeError(f"El generador terminó en {estado or 'estado desconocido'}: {manifiesto.get('Error')}")

        # Veredicto final: la calidad del generador, limitada por el tope del prechequeo.
        final = calidad if calidad in ORDEN else "BAJA"
        if ORDEN[pre["tope"]] < ORDEN[final]:
            final = pre["tope"]
        nivel = {"RECHAZAR": "error", "BAJA": "aviso", "MEDIA": "aviso", "ALTA": "info"}[calidad if calidad in ORDEN else "BAJA"]
        resultado["mensajes"].append(_msg(motivo, nivel))

        aceptada = final in ("ALTA", "MEDIA") or (final == "BAJA" and ACEPTAR_BAJA)
        resultado["veredicto"] = final
        resultado["aceptada"] = aceptada

        if ruta_json and (aceptada or guardar_rechazados) and salida:
            with open(ruta_json, encoding="utf-8") as f:
                paquete = json.load(f)
            meta = paquete["metadata"]
            meta["origen"] = "USUARIO"
            meta["fuente"] = origen
            meta["url"] = str(entrada) if origen == "url" else ""
            meta["validacion_usuario"] = {
                "version_wrapper": VERSION_WRAPPER,
                "veredicto": final,
                "aceptada": aceptada,
                "codigos": [m["codigo"] for m in resultado["mensajes"]],
                "prechequeo": pre["metricas"],
                "remuestreo": resultado.get("remuestreo"),
            }
            salida = Path(salida)
            salida.parent.mkdir(parents=True, exist_ok=True)
            with open(salida, "w", encoding="utf-8") as f:
                json.dump(paquete, f, separators=(",", ":"), ensure_ascii=False)
            resultado["json_salida"] = str(salida)
        return resultado

    except Exception as e:  # error técnico: no es culpa del usuario
        resultado["veredicto"] = "ERROR"
        resultado["error_tecnico"] = f"{type(e).__name__}: {e}"
        resultado["mensajes"].append(_msg("ERROR_TECNICO", "error"))
        return resultado
    finally:
        if resultado["veredicto"] in TITULOS:
            resultado["titulo"] = TITULOS[resultado["veredicto"]]
        elif resultado["veredicto"] == "ERROR":
            resultado["titulo"] = "Algo salió mal."
        resultado["segundos"] = round(time.time() - t0, 1)
        if conservar_trabajo:
            resultado["carpeta_trabajo"] = str(trabajo)
        else:
            shutil.rmtree(trabajo, ignore_errors=True)


def imprimir_para_humanos(r):
    print(f"\n{r['titulo']}")
    for m in r["mensajes"]:
        marca = {"error": "✗", "aviso": "!", "info": "✓"}.get(m["nivel"], "-")
        print(f"  {marca} {m['texto']}")
    print(f"\n  Veredicto: {r['veredicto']}  |  aceptada: {r['aceptada']}  |  {r['segundos']} s")
    if r.get("json_salida"):
        print(f"  JSON: {r['json_salida']}")
    if r.get("error_tecnico"):
        print(f"  Detalle técnico: {r['error_tecnico']}")
    p, g = r.get("prechequeo") or {}, r.get("generador") or {}
    if p:
        print(f"  Prechequeo: {p.get('duracion_seg')} s, {p.get('ancho')}x{p.get('alto')} @ {p.get('fps')} fps, "
              f"brillo {p.get('brillo_mediana')}, persona {p.get('pct_persona')} %, "
              f"yaw {p.get('yaw_usado')}° ({p.get('yaw_fuente')}), varios rostros {p.get('pct_varios_rostros')} %")
    if g:
        print(f"  Generador: {g.get('estado')} | {g.get('calidad_unity')} ({g.get('motivo_calidad')}) | "
              f"manos {g.get('pct_cualquier_mano')} % | gap {g.get('max_gap_sin_mano')} | "
              f"frames {g.get('frames_utiles')}/{g.get('frames_originales')}")


def main():
    ap = argparse.ArgumentParser(description="V.I.T.A.: video de usuario -> JSON de glosa + veredicto")
    ap.add_argument("entrada", help="ruta a .mp4 o URL (las URL son solo para pruebas)")
    ap.add_argument("--glosa", required=True, help="nombre de la glosa (se normaliza a MAYÚSCULAS_CON_GUION_BAJO)")
    ap.add_argument("--salida", help="ruta del JSON de salida (si se omite, solo valida)")
    ap.add_argument("--bimanual", action="store_true", help="forzar que la seña se evalúe como bimanual")
    ap.add_argument("--solo-prechequeo", action="store_true", help="solo el prechequeo rápido, sin el generador")
    ap.add_argument("--generador", help=f"ruta del generador (por defecto {GENERADOR_POR_DEFECTO.name} o $VITA_GENERADOR)")
    ap.add_argument("--guardar-rechazados", action="store_true", help="escribir el JSON aunque se rechace (depuración)")
    ap.add_argument("--conservar-trabajo", action="store_true", help="no borrar la carpeta temporal (depuración)")
    ap.add_argument("--fps-objetivo", type=float, default=FPS_OBJETIVO,
                    help=f"remuestrear a este ritmo antes del generador (por defecto {FPS_OBJETIVO:g}; 0 = no)")
    ap.add_argument("--formato", choices=["texto", "json"], default="texto")
    a = ap.parse_args()

    r = procesar(a.entrada, a.glosa, salida=a.salida, bimanual=a.bimanual or None,
                 solo_prechequeo=a.solo_prechequeo, generador=a.generador,
                 guardar_rechazados=a.guardar_rechazados, conservar_trabajo=a.conservar_trabajo,
                 fps_objetivo=a.fps_objetivo)
    if a.formato == "json":
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        imprimir_para_humanos(r)
    if r["veredicto"] == "ERROR":
        sys.exit(1)
    sys.exit(0 if r["aceptada"] or a.solo_prechequeo and r["veredicto"] != "RECHAZAR" else 2)


if __name__ == "__main__":
    main()
