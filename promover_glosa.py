#!/usr/bin/env python3
"""
promover_glosa.py — V.I.T.A. (procesador de video)

Promueve glosas personales de un usuario, ya procesadas por worker_local.py,
para que las use el traductor.

Por ahora solo el alfabeto (--alfabeto): copia la letra a
unity/Assets/Resources/JSON_ALFA/, de donde la carga LectorMediaPipe
(CargarLetraLazy). No toca el bucket, el índice ni el PLN; solo escribe datos,
así que respeta la congelación del motor. Después hay que abrir Unity (crea los
.meta de las letras nuevas), hacer el build y commitear en vitaanimacion.

Las glosas normales (subirlas a <bucket del corpus>/promovidas/ sin publicar el
índice) están diseñadas, pero se implementan después del piloto del alfabeto.

Antes de promover se exige, por fila:
  - procesado_en no nulo (solo lo escribe el worker; el usuario no puede);
  - calidad ALTA o MEDIA;
  - SHA-256 del JSON descargado igual a json_sha256 (el usuario no puede
    sobrescribir el archivo sin que se note);
  - metadata.validacion_usuario.veredicto igual a calidad;
  - metadata.unimanual = true (salvo --permitir-bimanual): una mano libre
    visible da un falso bimanual (ver docs/PROTOCOLO_grabacion.md).

Nombres: LETRA_A -> A.json; LETRA_CH, LETRA_LL, LETRA_RR -> el dígrafo;
LETRA_ENIE (o LETRA_NY) -> Ñ.json (nombre en NFC, es lo que manda el PLN) y
NY.json (respaldo por si Resources.Load falla con la Ñ en el build).

No sobrescribe una letra existente salvo con --reemplazar. Los stubs
(estado_captura = STUB) se reemplazan sin él. Lo reemplazado se respalda en
pipeline/respaldos_promocion/, fuera de Resources para que no entre al build.

Recorte (deletreo fluido): cada video trae la subida y la bajada de la mano, y
el motor pasa directo de una letra a la siguiente, así que el deletreo pasaba
por el reposo entre letras. Se conserva la racha continua más larga con la
muñeca activa elevada (pose normalizado: 0 = cadera, 1 = hombro; umbral 0,5)
más 2 frames de margen (0 en las dinámicas: sus bordes ya bajan y se veía caer
la mano al entrar y salir de la letra). En las dinámicas, además, los bordes
del tramo se recortan hasta que la elevación llega a 0,8, salvo en la Z, que
hace su último trazo a la altura del pecho (~0,7). En las letras estáticas se recorta además al sostén:
desde 3 frames antes de que la muñeca quede quieta hasta --sosten frames
después (10 por defecto). Las dinámicas (J, Ñ, LL, RR, Z y, hasta que lo
confirme la intérprete, CH) conservan el tramo entero. El recorte queda en
metadata.promocion.recorte.

--recortar-json aplica el mismo recorte a un JSON local (las letras del piloto
que ya están en JSON_ALFA y no tienen fila en Supabase) y lo escribe en
--salida, sin tocar Supabase.

Uso:
    python promover_glosa.py --alfabeto --uid UID --glosa LETRA_A --dry-run
    python promover_glosa.py --alfabeto --uid UID --glosa LETRA_A
    python promover_glosa.py --alfabeto --uid UID --todas-aceptadas
    python promover_glosa.py --alfabeto --uid UID --glosa MI_A --nombre-oficial A
    python promover_glosa.py --alfabeto --uid UID --glosa LETRA_C_H --nombre-oficial C --sosten 12
    python promover_glosa.py --alfabeto --recortar-json JSON_ALFA/A.json --salida CARPETA
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import threading
import unicodedata
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

from worker_local import TABLA, Supabase, ahora_iso, cargar_env

BASE = Path(__file__).resolve().parent
DESTINO_ALFA = BASE.parent / "unity" / "Assets" / "Resources" / "JSON_ALFA"
DIR_RESPALDOS = BASE / "respaldos_promocion"
ORIGEN_PROMOVIDA = "VITA_GRABACION"
CALIDADES_PROMOVIBLES = ("ALTA", "MEDIA")
# Plazo total para marcar promovida_en después de escribir la letra. El timeout de
# urllib es por operación de socket; este es de reloj, para no quedarse colgado.
MARCA_PLAZO_SEG = 30.0
MARCA_TIMEOUT_PETICION_SEG = 10.0

# Alfabeto dactilológico (docs/PROTOCOLO_grabacion.md §0): 30 letras.
LETRAS = ["A", "B", "C", "CH", "D", "E", "F", "G", "H", "I", "J", "K", "L", "LL",
          "M", "N", "Ñ", "O", "P", "Q", "R", "RR", "S", "T", "U", "V", "W", "X",
          "Y", "Z"]
ALIAS_LETRA = {"ENIE": "Ñ", "NY": "Ñ"}

# Recorte de la letra (ver docstring).
UMBRAL_ELEVACION = 0.5     # 0 = muñeca a la altura de la cadera, 1 = del hombro
MARGEN_TRAMO = 2           # frames a cada lado de la racha elevada (estáticas; 0 en las dinámicas)
MARGEN_PREVIO = 3          # frames antes del sostén (letras estáticas)
SOSTEN_POR_DEFECTO = 10    # frames de sostén (letras estáticas), a 15 fps
VEL_QUIETA = 0.02          # desplazamiento de la muñeca por frame, en el pose normalizado
FRAMES_QUIETA = 3          # frames seguidos bajo VEL_QUIETA para dar el sostén por empezado
DINAMICAS = {"J", "Ñ", "LL", "RR", "Z", "CH"}   # CH: hasta confirmarlo con la intérprete
UMBRAL_BORDE_DINAMICAS = 0.8   # en las dinámicas, los bordes del tramo se recortan hasta esta elevación
BORDE_BAJO = {"Z"}             # dinámicas que trazan por debajo de 0,8: se quedan con UMBRAL_ELEVACION

COLUMNAS = ("id,usuario_id,nombre,estado,calidad,storage_path,json_sha256,"
            "procesado_en,promovida_en,eliminado_en")


class Rechazo(Exception):
    """La fila no cumple una condición para promoverse."""


def nfc(texto: str) -> str:
    return unicodedata.normalize("NFC", texto)


def letra_de(nombre: str, nombre_oficial: str | None) -> str:
    """LETRA_A -> A, LETRA_ENIE -> Ñ. Lanza Rechazo si no es una letra."""
    crudo = nombre_oficial or (nombre[len("LETRA_"):] if nombre.startswith("LETRA_") else "")
    letra = nfc(crudo.strip().upper())
    letra = ALIAS_LETRA.get(letra, letra)
    if letra not in LETRAS:
        origen = f"--nombre-oficial {nombre_oficial!r}" if nombre_oficial else f"el nombre {nombre!r}"
        raise Rechazo(f"{origen} no corresponde a ninguna de las 30 letras "
                      "(se espera LETRA_A … LETRA_Z, LETRA_CH/LL/RR o LETRA_ENIE)")
    return letra


def archivos_de(letra: str) -> list[str]:
    if letra == "Ñ":
        return [nfc("Ñ.json"), "NY.json"]
    return [f"{letra}.json"]


def leer_filas(sb: Supabase, filtros: list[tuple[str, str]]) -> list[dict]:
    q = urllib.parse.urlencode([("select", COLUMNAS)] + filtros)
    return json.loads(sb._pedir("GET", f"/rest/v1/{TABLA}?{q}"))


def verificar(sb: Supabase, fila: dict, permitir_bimanual: bool) -> tuple[dict, str]:
    """Descarga y comprueba el JSON de la fila. Devuelve (paquete, sha256)."""
    if not fila.get("procesado_en"):
        raise Rechazo("no la procesó el worker (procesado_en vacío)")
    if fila.get("calidad") not in CALIDADES_PROMOVIBLES:
        raise Rechazo(f"calidad {fila.get('calidad')} (se exige ALTA o MEDIA)")
    if not fila.get("json_sha256") or not fila.get("storage_path"):
        raise Rechazo("falta json_sha256 o storage_path")

    contenido = sb.descargar(fila["storage_path"])
    sha = hashlib.sha256(contenido).hexdigest()
    if sha != fila["json_sha256"]:
        raise Rechazo("el JSON en Storage no es el que subió el worker (SHA-256 distinto)")

    paquete = json.loads(contenido)
    meta = paquete.get("metadata") or {}
    veredicto = (meta.get("validacion_usuario") or {}).get("veredicto")
    if veredicto != fila["calidad"]:
        raise Rechazo(f"validacion_usuario.veredicto = {veredicto}, distinto de calidad = {fila['calidad']}")
    if not paquete.get("frames"):
        raise Rechazo("el JSON no tiene frames")
    if meta.get("unimanual") is not True and not permitir_bimanual:
        raise Rechazo("salió bimanual (¿la mano libre se veía?); usa --permitir-bimanual si es correcto")
    return paquete, sha


def _elevacion(frame: dict, muneca: int) -> float | None:
    """Altura de la muñeca en el pose normalizado: 0 = cadera, 1 = hombro."""
    p = frame.get("pose") or []
    if len(p) < 25:
        return None
    cadera = (p[23]["y"] + p[24]["y"]) / 2
    hombro = (p[11]["y"] + p[12]["y"]) / 2
    alto = cadera - hombro
    return (cadera - p[muneca]["y"]) / alto if alto > 0 else None


def recortar_letra(paquete: dict, letra: str, sosten: int) -> dict:
    """Recorta paquete["frames"] en el sitio y devuelve la anotación del recorte."""
    frames = paquete.get("frames") or []
    total = len(frames)
    fps = float((paquete.get("metadata") or {}).get("fps") or 15.0)

    # Muñeca activa: la que más sube (15 y 16 en el pose de MediaPipe).
    elev = {m: [_elevacion(f, m) for f in frames] for m in (15, 16)}
    muneca = max(elev, key=lambda m: max((e for e in elev[m] if e is not None), default=-1.0))
    e = [x if x is not None else -1.0 for x in elev[muneca]]

    rachas, k = [], 0
    while k < total:
        if e[k] >= UMBRAL_ELEVACION:
            ini = k
            while k < total and e[k] >= UMBRAL_ELEVACION:
                k += 1
            rachas.append((ini, k - 1))
        k += 1
    if not rachas:
        raise Rechazo(f"la muñeca no sube por encima de {UMBRAL_ELEVACION} (entre cadera y hombro) en ningún frame")
    a0, b0 = max(rachas, key=lambda r: r[1] - r[0])   # la racha más larga: descarta colas de otra toma
    umbral_borde = UMBRAL_ELEVACION
    if letra in DINAMICAS and letra not in BORDE_BAJO:
        # Los bordes del tramo son la subida y la bajada del brazo, no el trazo de la letra.
        altos = [i for i in range(a0, b0 + 1) if e[i] >= UMBRAL_BORDE_DINAMICAS]
        if altos:
            a0, b0, umbral_borde = altos[0], altos[-1], UMBRAL_BORDE_DINAMICAS
    margen = 0 if letra in DINAMICAS else MARGEN_TRAMO
    a, b = max(0, a0 - margen), min(total - 1, b0 + margen)

    tipo, inicio_sosten = "dinamica", None
    if letra not in DINAMICAS:
        def pos(i):
            p = frames[i].get("pose") or []
            return (p[muneca]["x"], p[muneca]["y"]) if len(p) > muneca else None
        vel = [0.0] * total
        for i in range(1, total):
            p0, p1 = pos(i - 1), pos(i)
            vel[i] = ((p1[0] - p0[0]) ** 2 + (p1[1] - p0[1]) ** 2) ** 0.5 if p0 and p1 else 1.0
        inicio_sosten = next((i for i in range(a0, b0 - FRAMES_QUIETA + 2)
                              if all(vel[i + d] < VEL_QUIETA for d in range(FRAMES_QUIETA))), None)
        if inicio_sosten is None:
            tipo = "sin_sosten"   # no se queda quieta: se conserva el tramo entero
        else:
            tipo = "estatica"
            a, b = max(a, inicio_sosten - MARGEN_PREVIO), min(b, inicio_sosten + sosten)

    paquete["frames"] = frames[a:b + 1]
    for i, f in enumerate(paquete["frames"]):
        f["frame"] = i
        f["tiempo_ms"] = round(i / fps * 1000, 2)
    return {
        "criterio": "muneca_elevada_sosten_v1",
        "tipo": tipo,
        "umbral_elevacion": UMBRAL_ELEVACION,
        "umbral_borde": umbral_borde,
        "margen_tramo": margen,
        "margen_previo": MARGEN_PREVIO,
        "sosten": sosten,
        "muneca_pose": muneca,
        "tramo_elevado": [a0, b0],
        "inicio_sosten": inicio_sosten,
        "inicio": a,
        "fin": b,
        "frames_antes": total,
        "frames_despues": b - a + 1,
    }


def preparar(paquete: dict, fila: dict, letra: str, sha: str, cuando: str, recorte: dict) -> bytes:
    meta = paquete["metadata"]
    meta["glosa"] = letra
    meta["origen"] = ORIGEN_PROMOVIDA
    meta.pop("estado_captura", None)
    meta["promocion"] = {
        "promovida_en": cuando,
        "promovida_por": fila["usuario_id"],
        "fila_id": fila["id"],
        "glosa_usuario": fila["nombre"],
        "json_sha256_usuario": sha,
        "destino": "JSON_ALFA",
        "recorte": recorte,
    }
    return json.dumps(paquete, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def es_stub(ruta: Path) -> bool:
    try:
        meta = json.loads(ruta.read_text(encoding="utf-8")).get("metadata") or {}
    except Exception:
        return False
    return str(meta.get("estado_captura") or "").strip().upper() == "STUB"


def planear(destino: Path, nombre: str, reemplazar: bool) -> str:
    """Qué se hará con un archivo: 'nuevo', 'stub' o 'reemplazo'. Lanza Rechazo si no se puede."""
    ruta = destino / nombre
    # Un mismo nombre en NFD sería otro archivo para Git y para Unity.
    gemelos = [p.name for p in destino.iterdir()
               if p.name != nombre and nfc(p.name) == nombre] if destino.is_dir() else []
    if gemelos:
        raise Rechazo(f"ya existe {gemelos[0]!r}, el mismo nombre en otra forma Unicode (NFD); bórralo a mano")
    if not ruta.exists():
        return "nuevo"
    if es_stub(ruta):
        return "stub"
    if reemplazar:
        return "reemplazo"
    raise Rechazo(f"{nombre} ya existe y no es un stub; usa --reemplazar")


def respaldar(ruta: Path) -> Path:
    """Copia ruta a respaldos_promocion/ sin pisar nunca un respaldo anterior."""
    DIR_RESPALDOS.mkdir(parents=True, exist_ok=True)
    sello = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    copia, n = DIR_RESPALDOS / f"{sello}_{ruta.name}", 2
    while copia.exists():
        copia, n = DIR_RESPALDOS / f"{sello}_{n}_{ruta.name}", n + 1
    shutil.copy2(ruta, copia)
    return copia


def marcar_promovida(sb: Supabase, fila_id: str, cuando: str) -> str | None:
    """Marca promovida_en con un plazo de reloj. None si se confirmó; si no, el aviso."""
    resultado: dict = {}

    def tarea():
        try:
            resultado["filas"] = sb.update([("id", f"eq.{fila_id}")], {"promovida_en": cuando},
                                           reintentar=True, timeout=MARCA_TIMEOUT_PETICION_SEG)
        except Exception as e:  # red, 5xx agotados, 4xx
            resultado["error"] = e

    hilo = threading.Thread(target=tarea, daemon=True)
    hilo.start()
    hilo.join(MARCA_PLAZO_SEG)
    if hilo.is_alive():
        return f"archivo escrito, marca pendiente de confirmar (Supabase no respondió en {MARCA_PLAZO_SEG:.0f} s)"
    if "error" in resultado:
        return f"archivo escrito, marca pendiente de confirmar ({resultado['error']})"
    return None


def describir_recorte(r: dict) -> str:
    return (f"recorte {r['tipo']}: {r['frames_antes']} → {r['frames_despues']} frames "
            f"(tramo elevado {r['tramo_elevado'][0]}–{r['tramo_elevado'][1]}, se queda {r['inicio']}–{r['fin']})")


def escribir_letra(destino: Path, acciones: list[tuple[str, str]], contenido: bytes) -> None:
    for nombre, accion in acciones:
        ruta = destino / nombre
        if accion in ("stub", "reemplazo"):
            respaldar(ruta)
        ruta.write_bytes(contenido)


def promover_letra(sb: Supabase, fila: dict, a: argparse.Namespace) -> tuple[list[tuple[str, str]], str | None, dict]:
    letra = letra_de(fila["nombre"], a.nombre_oficial)
    destino = Path(a.destino)
    acciones = [(n, planear(destino, n, a.reemplazar)) for n in archivos_de(letra)]
    paquete, sha = verificar(sb, fila, a.permitir_bimanual)
    recorte = recortar_letra(paquete, letra, a.sosten)
    if a.dry_run:
        return acciones, None, recorte

    cuando = ahora_iso()
    escribir_letra(destino, acciones, preparar(paquete, fila, letra, sha, cuando, recorte))
    return acciones, marcar_promovida(sb, fila["id"], cuando), recorte


def recortar_json_local(a: argparse.Namespace) -> int:
    """--recortar-json: recorta un JSON de letra ya promovido (sin fila en Supabase)."""
    origen, destino = Path(a.recortar_json), Path(a.salida)
    paquete = json.loads(origen.read_text(encoding="utf-8"))
    meta = paquete.get("metadata") or {}
    try:
        letra = letra_de("LETRA_" + str(meta.get("glosa") or origen.stem), a.nombre_oficial)
        if (meta.get("promocion") or {}).get("recorte"):
            raise Rechazo("ya está recortado (metadata.promocion.recorte)")
        if not paquete.get("frames"):
            raise Rechazo("el JSON no tiene frames")
        acciones = [(n, planear(destino, n, a.reemplazar)) for n in archivos_de(letra)]
        recorte = recortar_letra(paquete, letra, a.sosten)
    except Rechazo as e:
        print(f"  ✗ {origen.name}: {e}")
        return 2
    recorte["json_origen"] = origen.name
    recorte["json_origen_sha256"] = hashlib.sha256(origen.read_bytes()).hexdigest()
    print(f"{'DRY-RUN — ' if a.dry_run else ''}{origen.name} → {destino}")
    print(f"  ✓ {letra}: {describir_recorte(recorte)}; " + ", ".join(f"{n} ({acc})" for n, acc in acciones))
    if not a.dry_run:
        meta["glosa"] = letra
        meta.setdefault("promocion", {})["recorte"] = recorte
        paquete["metadata"] = meta
        escribir_letra(destino, acciones, json.dumps(paquete, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
    return 0


def main() -> int:
    for flujo in (sys.stdout, sys.stderr):  # la consola de Windows usa cp1252
        if hasattr(flujo, "reconfigure"):
            flujo.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description="V.I.T.A.: promueve glosas personales (por ahora, solo el alfabeto)")
    ap.add_argument("--alfabeto", action="store_true", help="promover letras a unity/Assets/Resources/JSON_ALFA")
    ap.add_argument("--uid", help="usuario dueño de las glosas (no hace falta con --recortar-json)")
    grupo = ap.add_mutually_exclusive_group(required=True)
    grupo.add_argument("--glosa", help="nombre de la glosa personal (p. ej. LETRA_A)")
    grupo.add_argument("--todas-aceptadas", action="store_true",
                       help="todas las LETRA_* listas y aún sin promover")
    grupo.add_argument("--recortar-json", metavar="RUTA",
                       help="recortar un JSON de letra local (p. ej. del piloto en JSON_ALFA), sin Supabase")
    ap.add_argument("--nombre-oficial", help="letra de destino, si el nombre personal no es LETRA_X (solo con --glosa)")
    ap.add_argument("--reemplazar", action="store_true", help="sobrescribir una letra que no es un stub (se respalda)")
    ap.add_argument("--permitir-bimanual", action="store_true", help="promover aunque metadata.unimanual no sea true")
    ap.add_argument("--destino", default=str(DESTINO_ALFA), help=f"carpeta de las letras (por defecto {DESTINO_ALFA})")
    ap.add_argument("--sosten", type=int, default=SOSTEN_POR_DEFECTO,
                    help=f"frames de sostén en las letras estáticas, a 15 fps (por defecto {SOSTEN_POR_DEFECTO})")
    ap.add_argument("--salida", help="carpeta donde escribir el JSON recortado (solo con --recortar-json)")
    ap.add_argument("--dry-run", action="store_true", help="comprueba y muestra lo que haría, sin escribir nada")
    a = ap.parse_args()

    if not a.alfabeto:
        ap.error("por ahora solo está implementado --alfabeto (las glosas normales van después del piloto)")
    if a.sosten < 1:
        ap.error("--sosten tiene que ser al menos 1")
    if a.recortar_json:
        if not a.salida:
            ap.error("--recortar-json necesita --salida (no se escribe en el sitio)")
        if not Path(a.recortar_json).is_file():
            ap.error(f"no existe el JSON: {a.recortar_json}")
        if not Path(a.salida).is_dir():
            ap.error(f"no existe la carpeta de salida: {a.salida}")
        return recortar_json_local(a)
    if a.salida:
        ap.error("--salida solo se usa con --recortar-json (para promover, --destino)")
    if not a.uid:
        ap.error("falta --uid")
    if a.nombre_oficial and not a.glosa:
        ap.error("--nombre-oficial solo se usa con --glosa")
    if not Path(a.destino).is_dir():
        ap.error(f"no existe la carpeta de destino: {a.destino}")

    cargar_env(BASE / ".env")
    url = os.getenv("SUPABASE_URL", "").strip()
    clave = os.getenv("SUPABASE_SERVICE_KEY", "").strip()
    if not url or not clave:
        print("Faltan SUPABASE_URL o SUPABASE_SERVICE_KEY en .env")
        return 1
    sb = Supabase(url, clave)

    filtros = [("usuario_id", f"eq.{a.uid}"), ("eliminado_en", "is.null"), ("estado", "eq.listo")]
    if a.glosa:
        filtros.append(("nombre", f"eq.{a.glosa}"))
    else:
        # En LIKE el "_" es comodín de un carácter: se prefiltra sin él y se
        # exige el prefijo exacto en Python.
        filtros += [("nombre", "like.LETRA*"), ("promovida_en", "is.null"), ("order", "nombre.asc")]
    filas = leer_filas(sb, filtros)
    if a.todas_aceptadas:
        filas = [f for f in filas if f["nombre"].startswith("LETRA_")]
    if not filas:
        print("No hay filas que promover (estado 'listo', sin borrar"
              + (", sin promover" if a.todas_aceptadas else "") + ").")
        return 1

    print(f"{'DRY-RUN — ' if a.dry_run else ''}Destino: {a.destino}\n")
    errores = avisos = 0
    for fila in filas:
        try:
            acciones, aviso, recorte = promover_letra(sb, fila, a)
            detalle = ", ".join(f"{n} ({acc})" for n, acc in acciones)
            print(f"  ✓ {fila['nombre']} [{fila['calidad']}] → {detalle}")
            print(f"    {describir_recorte(recorte)}")
            if aviso:
                avisos += 1
                print(f"    ! {aviso}")
        except Rechazo as e:
            errores += 1
            print(f"  ✗ {fila['nombre']}: {e}")
        except Exception as e:  # red, Storage, disco: no es culpa de la grabación
            errores += 1
            print(f"  ✗ {fila['nombre']}: error técnico: {e}")

    if avisos:
        print(f"\n{avisos} marca(s) sin confirmar: revisa promovida_en de esas filas en Supabase "
              "(la letra ya está escrita en JSON_ALFA).")
    if not a.dry_run and errores < len(filas):
        print("\nSiguiente: abrir Unity (crea los .meta de las letras nuevas), probar el deletreo "
              "en el Game View y commitear JSON_ALFA en vitaanimacion con su .meta.")
    return 0 if errores == 0 else 2


if __name__ == "__main__":
    sys.exit(main())
