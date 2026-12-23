import yt_dlp
import csv
import sys
import re
import json
import unicodedata
from datetime import datetime
from pathlib import Path

# ══════════════════════════════════════════════════════════
# EXTRACTOR DEFINITIVO DE CORPUS CONADIS — PROYECTO V.I.T.A.
# Objetivo:
#   1) Extraer metadatos del canal CONADIS.
#   2) Filtrar videos que NO sirven como glosas modulares.
#   3) Normalizar títulos a glosas limpias.
#   4) Generar un CSV maestro y un CSV exclusivo para Unity/MediaPipe.
#
# Regla central:
#   SOLO Estado = RELEVANTE y AptoUnity = SI puede pasar al extractor MediaPipe.
# ══════════════════════════════════════════════════════════

# ══════════════════════════════════════════════════════════
# CONFIGURACIÓN GENERAL
# ══════════════════════════════════════════════════════════

URL_CANAL = "https://www.youtube.com/@conadisecuador/videos"

ARCHIVO_CSV_MAESTRO = "corpus_conadis_clasificado.csv"
ARCHIVO_CSV_UNITY = "corpus_conadis_unity_relevantes.csv"
ARCHIVO_CACHE_DURACIONES = "cache_duraciones_conadis.json"

# Para V.I.T.A., una glosa modular debe ser corta.
MAX_DURACION_MODULAR = 10

# Cantidad máxima de palabras permitidas en una glosa sugerida.
# Permite casos como BUENOS DIAS, HASTA LUEGO, MUCHO GUSTO.
MAX_PALABRAS_GLOSA = 4

# Si yt-dlp en modo plano no trae duración, se hace una segunda consulta.
# Es más lento, pero evita que videos largos entren por error como glosas.
OBTENER_DURACION_DETALLADA = True

# Usa un cache local para no volver a consultar duraciones ya obtenidas.
USAR_CACHE_DURACIONES = True

# None = revisar todo lo que entregue el canal.
# Si quieres limitar para pruebas, usa un número, por ejemplo 100.
LIMITE_VIDEOS = None

# Política para videos legales/constitucionales:
# - "DESCARTAR": no se usan en esta fase ni para NLP.
# - "NO_MODULAR": se guardan como secuencias no modulares, pero no pasan a Unity.
POLITICA_TEXTO_LEGAL = "DESCARTAR"

# Umbrales de confianza
UMBRAL_RELEVANTE = 60
UMBRAL_REVISAR = 30


# ══════════════════════════════════════════════════════════
# PALABRAS DE CONTROL
# ══════════════════════════════════════════════════════════

DESCARTE_INSTITUCIONAL = [
    "noticias", "noticia",
    "reunión", "reunion",
    "sesión", "sesion",
    "asamblea",
    "informe",
    "resolución", "resolucion",
    "decreto",
    "acuerdo",
    "convenio",
    "evento",
    "ceremonia",
    "inauguración", "inauguracion",
    "campaña", "campana",
    "convocatoria",
    "capacitación", "capacitacion",
    "seminario",
    "taller",
    "entrevista",
    "reportaje",
    "rendición de cuentas", "rendicion de cuentas",
    "presupuesto",
    "aniversario",
    "celebración", "celebracion",
    "webinar",
    "foro",
    "congreso",
    "conmemoración", "conmemoracion",
]

PALABRAS_TEXTO_LEGAL = [
    "artículo", "articulo",
    "constitución", "constitucion",
    "constitucional",
    "carta magna",
    "ley",
    "ley orgánica", "ley organica",
    "código", "codigo",
    "reglamento",
]

# Patrones especiales para capturar títulos como:
# Articulo007, Artículo 27, Art. 14, ARTICULO-001.
PATRONES_TEXTO_LEGAL_REGEX = [
    r"\barticulo\s*\d+\b",
    r"\barticulo\d+\b",
    r"\bart\.?\s*\d+\b",
    r"\bconstitucion\b",
    r"\bconstitucional\b",
    r"\bley\b",
    r"\bcodigo\b",
    r"\breglamento\b",
]

PALABRAS_LSEC = [
    "seña", "señas", "sena", "senas",
    "lengua de señas", "lengua de senas",
    "lenguaje de señas", "lenguaje de senas",
    "lse", "lsec",
    "diccionario",
    "glosario",
    "vocabulario",
    "intérprete", "interprete",
    "señante", "senante",
    "cómo se dice", "como se dice",
    "en señas", "en senas",
]


# ══════════════════════════════════════════════════════════
# CATEGORÍAS DEL CORPUS LSEC
# ══════════════════════════════════════════════════════════

CATEGORIAS_CORPUS = {
    "Saludos y despedidas": [
        "hola", "adiós", "adios", "hasta luego",
        "buenos días", "buenos dias",
        "buenas tardes", "buenas noches",
        "bienvenido", "saludo", "despedida",
        "mucho gusto", "cómo estás", "como estas",
        "bien gracias",
    ],

    "Familia y relaciones": [
        "mamá", "mama", "papá", "papa",
        "madre", "padre",
        "hijo", "hija",
        "hermano", "hermana",
        "abuelo", "abuela",
        "familia",
        "esposo", "esposa",
        "tío", "tio", "tía", "tia",
        "primo", "prima",
        "bebé", "bebe",
    ],

    "Números y cantidades": [
        "uno", "dos", "tres", "cuatro", "cinco",
        "seis", "siete", "ocho", "nueve", "diez",
        "número", "numero",
        "cantidad",
        "cero", "cien", "mil",
        "primero", "segundo", "tercero",
    ],

    "Colores": [
        "rojo", "azul", "verde", "amarillo",
        "blanco", "negro", "naranja",
        "morado", "rosado",
        "marrón", "marron",
        "color", "gris",
    ],

    "Tiempo y fechas": [
        "hoy", "mañana", "manana", "ayer",
        "semana", "mes", "año", "ano",
        "hora", "minuto",
        "lunes", "martes", "miércoles", "miercoles",
        "jueves", "viernes", "sábado", "sabado", "domingo",
        "enero", "febrero", "marzo", "abril", "mayo", "junio",
        "julio", "agosto", "septiembre", "octubre",
        "noviembre", "diciembre",
        "fecha", "calendario", "tiempo",
    ],

    "Salud y cuerpo": [
        "médico", "medico", "doctor", "hospital",
        "enfermedad", "dolor", "medicina",
        "cabeza", "mano", "brazo", "pierna",
        "ojo", "oreja", "boca", "nariz",
        "cuerpo", "salud", "enfermo",
        "sangre", "corazón", "corazon",
        "embarazo", "discapacidad",
        "sordo", "sorda",
    ],

    "Educación": [
        "escuela", "colegio", "universidad",
        "estudiar", "libro", "clase",
        "profesor", "maestro",
        "alumno", "estudiante",
        "aprender", "leer", "escribir",
        "tarea", "examen",
    ],

    "Trabajo y economía": [
        "trabajo", "trabajar", "empleo",
        "dinero", "pagar", "banco",
        "empresa", "oficina", "jefe",
        "sueldo", "cobrar", "costo", "precio",
        "crédito", "credito",
        "deuda", "préstamo", "prestamo",
    ],

    "Alimentos": [
        "agua", "comer", "comida",
        "arroz", "pan", "leche",
        "fruta", "pollo", "carne", "verdura",
        "desayuno", "almuerzo", "cena",
        "hambre", "sed", "cocina",
    ],

    "Emociones y estados": [
        "feliz", "triste", "enojado",
        "miedo", "amor",
        "emoción", "emocion",
        "alegría", "alegria",
        "llorar", "reír", "reir",
        "pensar", "sentir", "querer",
        "cansado", "dormido",
    ],

    "Lugares": [
        "casa", "ciudad", "país", "pais",
        "ecuador", "quito", "guayaquil",
        "mercado", "tienda", "iglesia",
        "parque", "calle", "barrio",
        "aeropuerto", "hospital", "farmacia", "banco",
    ],

    "Transporte": [
        "bus", "carro", "auto", "taxi",
        "avión", "avion",
        "bicicleta", "moto",
        "caminar", "viajar",
        "parada", "transporte",
    ],

    "Pronombres y gramática": [
        "yo", "tú", "tu", "él", "el", "ella",
        "nosotros", "ellos",
        "este", "ese",
        "aquí", "aqui", "allá", "alla",
        "dónde", "donde", "cómo", "como",
        "cuándo", "cuando", "qué", "que",
        "quién", "quien",
        "mucho", "poco", "todos", "nadie", "nada",
    ],

    "Verbos comunes": [
        "ir", "venir", "tener", "hacer", "decir",
        "ver", "dar", "poder", "querer", "saber",
        "llegar", "salir", "comprar", "vender",
        "hablar", "escuchar", "ayudar", "necesitar",
    ],

    "LSEc - Diccionario": [
        "seña", "señas", "sena", "senas",
        "lse", "lsec",
        "lengua de señas", "lengua de senas",
        "lenguaje de señas", "lenguaje de senas",
        "diccionario", "glosario", "vocabulario",
        "señante", "senante",
        "intérprete", "interprete",
    ],
}


# ══════════════════════════════════════════════════════════
# FUNCIONES DE LIMPIEZA Y NORMALIZACIÓN
# ══════════════════════════════════════════════════════════

def limpiar_texto(texto):
    if not texto:
        return "Sin titulo"

    texto = str(texto).strip()
    texto = re.sub(r"\s+", " ", texto)
    return texto


def quitar_tildes(texto):
    if not texto:
        return ""

    texto = unicodedata.normalize("NFD", str(texto))
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    return texto


def normalizar_texto(texto):
    if not texto:
        return ""

    texto = quitar_tildes(texto).lower()
    texto = re.sub(r"\s+", " ", texto)
    return texto.strip()


def contiene_patron(texto_normalizado, patron):
    """
    Busca palabras o frases completas.
    Evita detectar 'yo' dentro de 'mayo'.
    """
    patron_normalizado = normalizar_texto(patron)

    if not patron_normalizado:
        return False

    patron_regex = re.escape(patron_normalizado)
    regex = r"(?<!\w)" + patron_regex + r"(?!\w)"

    return re.search(regex, texto_normalizado) is not None


def buscar_coincidencias(texto_normalizado, lista_palabras):
    coincidencias = []

    for palabra in lista_palabras:
        if contiene_patron(texto_normalizado, palabra):
            coincidencias.append(palabra)

    return coincidencias


def buscar_coincidencias_regex(texto_normalizado, patrones_regex):
    coincidencias = []

    for patron in patrones_regex:
        if re.search(patron, texto_normalizado):
            coincidencias.append(patron)

    return coincidencias


def generar_glosa_pura(titulo_original):
    """
    Convierte un título de YouTube en una glosa limpia.
    Ejemplos:
      010 BUENOS DIAS       -> BUENOS DIAS
      Seña de Mamá - LSEc   -> MAMÁ
      FLAUTA 1              -> FLAUTA
      ARQUITECTO A          -> ARQUITECTO
    """
    if not titulo_original:
        return ""

    glosa = limpiar_texto(titulo_original).upper()

    # Eliminar texto entre paréntesis o corchetes
    glosa = re.sub(r"\([^)]*\)", " ", glosa)
    glosa = re.sub(r"\[[^\]]*\]", " ", glosa)

    # Quitar etiquetas comunes como palabras/frases independientes
    patrones_eliminar = [
        r"\bSEÑAS?\s+DE\b",
        r"\bSEÑAS?\b",
        r"\bCÓMO\s+SE\s+DICE\b",
        r"\bCOMO\s+SE\s+DICE\b",
        r"\bEN\s+LENGUA\s+DE\s+SEÑAS\b",
        r"\bEN\s+LENGUA\s+DE\s+SENAS\b",
        r"\bLENGUA\s+DE\s+SEÑAS\b",
        r"\bLENGUA\s+DE\s+SENAS\b",
        r"\bLENGUAJE\s+DE\s+SEÑAS\b",
        r"\bLENGUAJE\s+DE\s+SENAS\b",
        r"\bEN\s+SEÑAS\b",
        r"\bEN\s+SENAS\b",
        r"\bLSEC\b",
        r"\bLSE\b",
        r"\bCONADIS\b",
        r"\bDICCIONARIO\b",
        r"\bGLOSARIO\b",
        r"\bVOCABULARIO\b",
    ]

    for patron in patrones_eliminar:
        glosa = re.sub(patron, " ", glosa, flags=re.IGNORECASE)

    # Separadores a espacios
    glosa = re.sub(r"[-|_:/\\]+", " ", glosa)

    # Quitar códigos al inicio: "010 CASA" -> "CASA"
    glosa = re.sub(r"^\s*\d+\s*", " ", glosa)

    # Quitar números finales: "FLAUTA 1" -> "FLAUTA"
    glosa = re.sub(r"\s+\d+\s*$", " ", glosa)

    # Quitar género final suelto: "ARQUITECTO A" -> "ARQUITECTO"
    glosa = re.sub(r"\s+[AO]\s*$", " ", glosa)

    # Mantener letras, números y espacios. Quitar símbolos.
    glosa = re.sub(r"[^A-ZÁÉÍÓÚÜÑ0-9\s]", " ", glosa)

    # Limpiar espacios
    glosa = re.sub(r"\s+", " ", glosa).strip()

    return glosa


# El id de la glosa vive en ids_glosa.py: una sola regla (Ñ -> NY) para el
# minero, la migración del corpus y cualquier generación futura.
from ids_glosa import generar_glosa_id  # noqa: E402


def validar_glosa(glosa):
    """
    Valida que la glosa sea usable como nombre lógico.
    """
    if not glosa:
        return False, "Glosa vacía"

    palabras = glosa.split()

    if len(palabras) > MAX_PALABRAS_GLOSA:
        return False, f"Glosa demasiado larga ({len(palabras)} palabras)"

    if len(glosa) < 2:
        return False, "Glosa demasiado corta"

    if re.fullmatch(r"\d+", glosa):
        return False, "Glosa solo numérica"

    return True, "Glosa válida"


def obtener_url_video(video):
    """
    En extract_flat, yt-dlp a veces devuelve solo el ID.
    Esta función intenta reconstruir una URL completa.
    """
    video_id = video.get("id", "")

    if isinstance(video_id, str):
        video_id = video_id.strip()
    else:
        video_id = ""

    for campo in ["webpage_url", "url"]:
        valor = video.get(campo, "")

        if isinstance(valor, str) and valor.startswith("http"):
            return valor

    url = video.get("url", "")

    if isinstance(url, str) and url.startswith("http"):
        return url

    if video_id:
        return f"https://www.youtube.com/watch?v={video_id}"

    if isinstance(url, str) and url:
        return f"https://www.youtube.com/watch?v={url}"

    return ""


def detectar_categoria(titulo_normalizado):
    mejor_categoria = "Sin categoría"
    mejores_coincidencias = []

    for categoria, palabras_clave in CATEGORIAS_CORPUS.items():
        coincidencias = buscar_coincidencias(titulo_normalizado, palabras_clave)

        if len(coincidencias) > len(mejores_coincidencias):
            mejores_coincidencias = coincidencias
            mejor_categoria = categoria

    return mejor_categoria, mejores_coincidencias


# ══════════════════════════════════════════════════════════
# CACHE DE DURACIONES
# ══════════════════════════════════════════════════════════

def cargar_cache_duraciones():
    if not USAR_CACHE_DURACIONES:
        return {}

    path = Path(ARCHIVO_CACHE_DURACIONES)

    if not path.exists():
        return {}

    try:
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)

        if isinstance(data, dict):
            return data

        return {}

    except Exception:
        return {}


def guardar_cache_duraciones(cache):
    if not USAR_CACHE_DURACIONES:
        return

    path = Path(ARCHIVO_CACHE_DURACIONES)

    try:
        with path.open("w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False, indent=2)

    except Exception:
        pass


def obtener_duracion_detallada(url_video, video_id="", cache=None):
    """
    Segunda consulta opcional para obtener duración real.
    No descarga el video.
    """
    if not url_video:
        return None

    cache = cache if cache is not None else {}
    clave_cache = video_id or url_video

    if USAR_CACHE_DURACIONES and clave_cache in cache:
        try:
            return int(cache[clave_cache])
        except Exception:
            pass

    ydl_opts_detalle = {
        "quiet": True,
        "ignoreerrors": True,
        "skip_download": True,
        "noplaylist": True,
    }

    try:
        with yt_dlp.YoutubeDL(ydl_opts_detalle) as ydl:
            info = ydl.extract_info(url_video, download=False)

            if not info:
                return None

            duracion = info.get("duration")

            if duracion is None:
                return None

            duracion = int(duracion)

            if USAR_CACHE_DURACIONES:
                cache[clave_cache] = duracion

            return duracion

    except Exception:
        return None


# ══════════════════════════════════════════════════════════
# MOTOR DE CLASIFICACIÓN
# ══════════════════════════════════════════════════════════

def clasificar_video(titulo, duracion_seg=None):
    """
    Estados:
    - RELEVANTE: glosa modular corta, lista para MediaPipe/Unity.
    - REVISAR: posible glosa, pero requiere ojo humano.
    - NO_MODULAR: secuencia larga; no sirve como glosa individual.
    - DESCARTAR: contenido legal, institucional o no útil para esta fase.
    """
    titulo_limpio = limpiar_texto(titulo)
    titulo_normalizado = normalizar_texto(titulo_limpio)

    puntos = 0
    razones = []

    glosa_sugerida = generar_glosa_pura(titulo_limpio)
    glosa_id = generar_glosa_id(glosa_sugerida)
    glosa_valida, razon_glosa = validar_glosa(glosa_sugerida)

    # 1. Purga legal/constitucional
    coincidencias_legales = buscar_coincidencias(titulo_normalizado, PALABRAS_TEXTO_LEGAL)
    coincidencias_legales_regex = buscar_coincidencias_regex(
        titulo_normalizado,
        PATRONES_TEXTO_LEGAL_REGEX
    )

    if coincidencias_legales or coincidencias_legales_regex:
        razon = (
            "Purga legal/constitucional: "
            + ", ".join(coincidencias_legales + coincidencias_legales_regex)
        )

        if POLITICA_TEXTO_LEGAL == "NO_MODULAR":
            return {
                "estado": "NO_MODULAR",
                "tipo_corpus": "TEXTO_LEGAL_NO_MODULAR",
                "apto_unity": "NO",
                "categoria": "Constitución y derechos",
                "confianza": 0,
                "razon": razon,
                "glosa_sugerida": glosa_sugerida,
                "glosa_id": glosa_id,
                "razon_glosa": razon_glosa,
            }

        return {
            "estado": "DESCARTAR",
            "tipo_corpus": "DESCARTE_LEGAL",
            "apto_unity": "NO",
            "categoria": "Constitución y derechos",
            "confianza": 0,
            "razon": razon,
            "glosa_sugerida": glosa_sugerida,
            "glosa_id": glosa_id,
            "razon_glosa": razon_glosa,
        }

    # 2. Descarte institucional
    coincidencias_institucionales = buscar_coincidencias(
        titulo_normalizado,
        DESCARTE_INSTITUCIONAL
    )

    if coincidencias_institucionales:
        return {
            "estado": "DESCARTAR",
            "tipo_corpus": "DESCARTE_INSTITUCIONAL",
            "apto_unity": "NO",
            "categoria": "Institucional",
            "confianza": 0,
            "razon": "Descarte institucional: " + ", ".join(coincidencias_institucionales),
            "glosa_sugerida": glosa_sugerida,
            "glosa_id": glosa_id,
            "razon_glosa": razon_glosa,
        }

    # 3. Categoría
    categoria_detectada, coincidencias_categoria = detectar_categoria(titulo_normalizado)

    if coincidencias_categoria:
        puntos += min(50, len(coincidencias_categoria) * 25)
        razones.append(
            f"Categoría detectada: {categoria_detectada} "
            f"({', '.join(coincidencias_categoria)})"
        )

    # 4. Señales explícitas de LSEc
    coincidencias_lsec = buscar_coincidencias(titulo_normalizado, PALABRAS_LSEC)

    if coincidencias_lsec:
        puntos += 40
        razones.append("Señales LSEc: " + ", ".join(coincidencias_lsec))

    # 5. Longitud del título original
    cantidad_palabras_titulo = len(titulo_limpio.split())

    if cantidad_palabras_titulo <= 2:
        puntos += 30
        razones.append("Título muy corto: probable glosa única")
    elif cantidad_palabras_titulo <= 4:
        puntos += 15
        razones.append("Título corto: posible glosa")
    else:
        puntos -= 15
        razones.append("Título largo: posible frase, explicación o secuencia")

    # 6. Validación de glosa sugerida
    if glosa_valida:
        puntos += 10
        razones.append("Glosa sugerida válida")
    else:
        puntos -= 30
        razones.append(f"Glosa sugerida no válida: {razon_glosa}")

    # 7. Duración: compuerta obligatoria para Unity
    duracion_valida = None

    if duracion_seg is not None and duracion_seg != "":
        try:
            duracion_valida = int(duracion_seg)
        except Exception:
            duracion_valida = None

    if duracion_valida is None:
        razones.append("Duración no disponible: no puede pasar directo a Unity")

        confianza = min(100, max(0, puntos))

        if confianza >= UMBRAL_REVISAR:
            estado = "REVISAR"
            tipo_corpus = "POSIBLE_GLOSA_SIN_DURACION"
        else:
            estado = "DESCARTAR"
            tipo_corpus = "NO_UTIL_SIN_DURACION"

        return {
            "estado": estado,
            "tipo_corpus": tipo_corpus,
            "apto_unity": "NO",
            "categoria": categoria_detectada,
            "confianza": confianza,
            "razon": " | ".join(razones),
            "glosa_sugerida": glosa_sugerida,
            "glosa_id": glosa_id,
            "razon_glosa": razon_glosa,
        }

    if duracion_valida > MAX_DURACION_MODULAR:
        puntos -= 40
        confianza = min(100, max(0, puntos))
        razones.append(
            f"No modular: duración {duracion_valida}s > {MAX_DURACION_MODULAR}s"
        )

        return {
            "estado": "NO_MODULAR",
            "tipo_corpus": "SECUENCIA_NO_MODULAR",
            "apto_unity": "NO",
            "categoria": categoria_detectada,
            "confianza": confianza,
            "razon": " | ".join(razones),
            "glosa_sugerida": glosa_sugerida,
            "glosa_id": glosa_id,
            "razon_glosa": razon_glosa,
        }

    # Si llegó aquí, cumple la compuerta de duración.
    puntos += 50
    razones.append(
        f"Duración modular ideal: {duracion_valida}s ≤ {MAX_DURACION_MODULAR}s"
    )

    confianza = min(100, max(0, puntos))

    if confianza >= UMBRAL_RELEVANTE and glosa_valida:
        estado = "RELEVANTE"
        tipo_corpus = "GLOSA_MODULAR"
        apto_unity = "SI"
    elif confianza >= UMBRAL_REVISAR:
        estado = "REVISAR"
        tipo_corpus = "POSIBLE_GLOSA"
        apto_unity = "NO"
    else:
        estado = "DESCARTAR"
        tipo_corpus = "NO_UTIL"
        apto_unity = "NO"

    return {
        "estado": estado,
        "tipo_corpus": tipo_corpus,
        "apto_unity": apto_unity,
        "categoria": categoria_detectada,
        "confianza": confianza,
        "razon": " | ".join(razones),
        "glosa_sugerida": glosa_sugerida,
        "glosa_id": glosa_id,
        "razon_glosa": razon_glosa,
    }


# ══════════════════════════════════════════════════════════
# EXTRACCIÓN CON YT-DLP
# ══════════════════════════════════════════════════════════

def construir_ydl_opts():
    opts = {
        "extract_flat": True,
        "quiet": True,
        "ignoreerrors": True,
        "skip_download": True,
    }

    if LIMITE_VIDEOS is not None:
        opts["playlistend"] = int(LIMITE_VIDEOS)

    return opts


def marcar_duplicados_glosa(filas):
    """
    Marca glosas repetidas entre los RELEVANTE.
    Esto ayuda a decidir si hay variantes o duplicados reales.
    """
    conteo = {}

    for fila in filas:
        if fila["Estado"] == "RELEVANTE" and fila["GlosaID"]:
            conteo[fila["GlosaID"]] = conteo.get(fila["GlosaID"], 0) + 1

    for fila in filas:
        glosa_id = fila.get("GlosaID", "")

        if fila["Estado"] == "RELEVANTE" and glosa_id and conteo.get(glosa_id, 0) > 1:
            fila["DuplicadoGlosa"] = "SI"
            fila["GrupoDuplicado"] = glosa_id
        else:
            fila["DuplicadoGlosa"] = "NO"
            fila["GrupoDuplicado"] = ""


def main():
    datos_extraidos = []
    videos_vistos = set()
    cache_duraciones = cargar_cache_duraciones()

    fecha_extraccion = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    conteo = {
        "RELEVANTE": 0,
        "REVISAR": 0,
        "NO_MODULAR": 0,
        "DESCARTAR": 0,
    }

    print("=" * 76)
    print("  Extractor Definitivo de Corpus CONADIS — Proyecto V.I.T.A.")
    print("=" * 76)
    print(f"Fuente: {URL_CANAL}")
    print(f"Duración máxima modular: {MAX_DURACION_MODULAR} segundos")
    print(f"Límite de videos: {'sin límite' if LIMITE_VIDEOS is None else LIMITE_VIDEOS}")
    print(f"Duración detallada: {'activada' if OBTENER_DURACION_DETALLADA else 'desactivada'}")
    print(f"Política legal: {POLITICA_TEXTO_LEGAL}")
    print("Extrayendo metadatos del canal...\n")

    try:
        with yt_dlp.YoutubeDL(construir_ydl_opts()) as ydl:
            info_dict = ydl.extract_info(URL_CANAL, download=False)
            entradas = info_dict.get("entries", [])

            if not entradas:
                sys.exit("No se encontraron videos en el canal o playlist.")

            total_estimado = len(entradas)

            for indice, video in enumerate(entradas, 1):
                if not video:
                    continue

                video_id = video.get("id", "")

                if isinstance(video_id, str):
                    video_id = video_id.strip()
                else:
                    video_id = ""

                titulo = limpiar_texto(video.get("title", "Sin titulo"))
                url_video = obtener_url_video(video)
                duracion = video.get("duration")

                clave_unica = video_id if video_id else url_video

                if clave_unica in videos_vistos:
                    continue

                videos_vistos.add(clave_unica)

                # Si falta duración, intentamos obtenerla antes de decidir.
                if OBTENER_DURACION_DETALLADA and (duracion is None or duracion == ""):
                    duracion_detallada = obtener_duracion_detallada(
                        url_video,
                        video_id=video_id,
                        cache=cache_duraciones,
                    )

                    if duracion_detallada is not None:
                        duracion = duracion_detallada

                clasificacion = clasificar_video(titulo, duracion)

                estado = clasificacion["estado"]
                conteo[estado] += 1

                icono = {
                    "RELEVANTE": "✓",
                    "REVISAR": "?",
                    "NO_MODULAR": "!",
                    "DESCARTAR": "✗",
                }.get(estado, " ")

                print(f"[{indice:>4}/{total_estimado:<4}] [{icono}] [{estado:<10}] {titulo[:72]}")

                glosa_final = clasificacion["glosa_sugerida"] if estado == "RELEVANTE" else ""
                glosa_id_final = clasificacion["glosa_id"] if estado == "RELEVANTE" else ""

                datos_extraidos.append({
                    "Estado": estado,
                    "TipoCorpus": clasificacion["tipo_corpus"],
                    "AptoUnity": clasificacion["apto_unity"],
                    "Confianza": clasificacion["confianza"],
                    "Categoria": clasificacion["categoria"],
                    "TituloOriginal": titulo,
                    "Glosa": glosa_final,
                    "GlosaSugerida": clasificacion["glosa_sugerida"],
                    "GlosaID": glosa_id_final,
                    "GlosaIDSugerida": clasificacion["glosa_id"],
                    "ArchivoJSON": f"{glosa_id_final}.json" if glosa_id_final else "",
                    "VideoID": video_id,
                    "URL": url_video,
                    "Duracion_seg": duracion if duracion else "",
                    "Inicio_seg": "0",
                    "Fin_seg": "",
                    "Razon": clasificacion["razon"],
                    "RazonGlosa": clasificacion["razon_glosa"],
                    "DecisionHumana": "",
                    "Notas": "",
                    "DuplicadoGlosa": "",
                    "GrupoDuplicado": "",
                    "FechaExtraccion": fecha_extraccion,
                })

    except Exception as e:
        guardar_cache_duraciones(cache_duraciones)
        sys.exit(f"Error crítico durante la extracción: {e}")

    guardar_cache_duraciones(cache_duraciones)

    marcar_duplicados_glosa(datos_extraidos)

    orden_estado = {
        "RELEVANTE": 0,
        "REVISAR": 1,
        "NO_MODULAR": 2,
        "DESCARTAR": 3,
    }

    datos_extraidos.sort(
        key=lambda fila: (
            orden_estado.get(fila["Estado"], 99),
            -int(fila["Confianza"]),
            fila["TituloOriginal"]
        )
    )

    datos_unity = [fila for fila in datos_extraidos if fila["AptoUnity"] == "SI"]

    columnas = [
        "Estado",
        "TipoCorpus",
        "AptoUnity",
        "Confianza",
        "Categoria",
        "TituloOriginal",
        "Glosa",
        "GlosaSugerida",
        "GlosaID",
        "GlosaIDSugerida",
        "ArchivoJSON",
        "VideoID",
        "URL",
        "Duracion_seg",
        "Inicio_seg",
        "Fin_seg",
        "Razon",
        "RazonGlosa",
        "DecisionHumana",
        "Notas",
        "DuplicadoGlosa",
        "GrupoDuplicado",
        "FechaExtraccion",
    ]

    try:
        with open(ARCHIVO_CSV_MAESTRO, mode="w", newline="", encoding="utf-8-sig") as archivo_csv:
            escritor = csv.DictWriter(
                archivo_csv,
                fieldnames=columnas,
                delimiter=";"
            )

            escritor.writeheader()
            escritor.writerows(datos_extraidos)

        with open(ARCHIVO_CSV_UNITY, mode="w", newline="", encoding="utf-8-sig") as archivo_csv:
            escritor = csv.DictWriter(
                archivo_csv,
                fieldnames=columnas,
                delimiter=";"
            )

            escritor.writeheader()
            escritor.writerows(datos_unity)

    except Exception as e:
        sys.exit(f"Error al guardar CSV: {e}")

    print("\n" + "=" * 76)
    print("  RESUMEN DE CLASIFICACIÓN")
    print("=" * 76)
    print(f"  Total de videos evaluados                : {len(datos_extraidos)}")
    print(f"  ✓ RELEVANTE    Glosas modulares           : {conteo['RELEVANTE']}")
    print(f"  ? REVISAR      Posibles glosas            : {conteo['REVISAR']}")
    print(f"  ! NO_MODULAR   Secuencias o textos largos : {conteo['NO_MODULAR']}")
    print(f"  ✗ DESCARTAR    Legal/institucional/no útil: {conteo['DESCARTAR']}")
    print(f"\nArchivos generados:")
    print(f"  - CSV maestro completo : {ARCHIVO_CSV_MAESTRO}")
    print(f"  - CSV para Unity       : {ARCHIVO_CSV_UNITY}")
    print(f"  - Cache duraciones     : {ARCHIVO_CACHE_DURACIONES}")

    print("\nFLUJO RECOMENDADO:")
    print("  1. Usa corpus_conadis_unity_relevantes.csv para MediaPipe/Unity.")
    print("  2. Ese archivo contiene solo AptoUnity = SI.")
    print("  3. Revisa manualmente el CSV maestro para corregir GlosaSugerida si hace falta.")
    print("  4. NO_MODULAR no debe pasar a Unity como glosa individual.")
    print("  5. DESCARTAR se ignora en esta fase del corpus modular.")
    print("  6. Si hay DuplicadoGlosa = SI, revisa si son variantes o duplicados reales.")


if __name__ == "__main__":
    main()
