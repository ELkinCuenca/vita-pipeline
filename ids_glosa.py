"""
Identificador de una glosa: la única regla que usa todo el pipeline.

El id nombra el archivo JSON (BANCO.json, BANCO_VAR02.json) y es la clave con
la que el PLN y Unity buscan la glosa, así que dos palabras distintas nunca
pueden producir el mismo id.

La Ñ se translitera como NY antes de quitar tildes. Antes se perdía (en NFD es
N + tilde combinante) y AÑO/ANO, CAÑA/CANA y SOÑAR/SONAR acababan en la misma
glosa, con Unity eligiendo el video por calidad del tracking. NY se eligió con
cero colisiones contra todo el vocabulario; solo ENYESAR, INYECCION e
INYECTAR contienen ya "NY". El PLN aplica la misma regla en _clave_busqueda.

    AÑO          -> ANYO
    BUENOS DÍAS  -> BUENOS_DIAS
    MAMÁ         -> MAMA
"""
import re
import unicodedata

ENIE = "NY"


def quitar_tildes(texto: str) -> str:
    """Quita tildes y diéresis. OJO: también quita la Ñ; usar después de
    transliterarla."""
    texto = unicodedata.normalize("NFD", str(texto))
    return "".join(c for c in texto if unicodedata.category(c) != "Mn")


def generar_glosa_id(glosa: str) -> str:
    if not glosa:
        return ""
    glosa_id = str(glosa).replace("ñ", ENIE.lower()).replace("Ñ", ENIE)
    glosa_id = quitar_tildes(glosa_id).upper()
    glosa_id = re.sub(r"[^A-Z0-9\s]", " ", glosa_id)
    return re.sub(r"\s+", "_", glosa_id).strip("_")
