#!/usr/bin/env python3
"""
worker_local.py — V.I.T.A. (procesador de video, etapa A)

Procesa en esta laptop los videos que los usuarios suben desde la app:

    glosas_usuario (estado = 'pendiente', storage_video_path = {uid}/videos/{id}.mp4)
        → se marca 'procesando' (update condicional: nadie la toma dos veces)
        → descarga el video → procesar_video_usuario.procesar()
        → aceptada:  sube el JSON a storage_path (sin sobrescribir: si ya existe,
                     la fila pasa a 'error' con NOMBRE_DUPLICADO) y guarda el
                     hash en json_sha256; estado 'listo', calidad = veredicto
        → rechazada: sin JSON; estado 'rechazado', calidad 'RECHAZAR'
        → error técnico: estado 'error', calidad null; el video se conserva
                         para poder reprocesarlo, y el detalle va al log local
        → en listo y rechazado borra el video (cuidar el 1 GB del plan gratis)

La columna mensajes guarda {"titulo": ..., "mensajes": [{codigo, nivel, texto}]},
lo mismo que devuelve el wrapper, para que la app lo muestre tal cual.

Al arrancar pasa a 'error' (PROCESAMIENTO_INTERRUMPIDO) las filas que quedaron
en 'procesando' hace más de 10 minutos: si el worker se cayó por culpa del video,
devolverlas a 'pendiente' lo tumbaría de nuevo en bucle. Un Ctrl+C ordenado sí
devuelve la fila en curso a 'pendiente'.

Usa la service role key de .env (SUPABASE_URL, SUPABASE_SERVICE_KEY), que salta
RLS y los permisos por columna. Corre solo en esta laptop, nunca en la app.
Solo usa la biblioteca estándar para no tocar el entorno del generador.

Uso:
    python worker_local.py               # bucle, consulta cada 5 s
    python worker_local.py --una-vez     # procesa lo pendiente y termina
"""
from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import logging
import os
import shutil
import sys
import tempfile
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import procesar_video_usuario as pvu

BASE = Path(__file__).resolve().parent
TABLA = "glosas_usuario"
BUCKET = "usuarios"
INTERVALO_SEG = 5.0
RECUPERAR_TRAS_MIN = 10
TIMEOUT_HTTP_SEG = 120
# Reintentos ante 5xx (Cloudflare/Supabase devuelve 520, 502…) y errores de red.
# Un 4xx (incluido el 409 de duplicado) no se reintenta: repetirlo no lo cambia.
REINTENTOS_HTTP = 3
ESPERA_REINTENTO_SEG = 2.0   # espera creciente: 2 s, 4 s
ARCHIVO_LOG = BASE / "worker_local.log"

COLUMNAS = "id,usuario_id,nombre,storage_path,storage_video_path,eliminado_en"

log = logging.getLogger("worker_local")


# ─────────────────────────────────────────────────────────────────────────────
# Credenciales y HTTP
# ─────────────────────────────────────────────────────────────────────────────
def cargar_env(ruta: Path) -> None:
    """Lector mínimo de .env (KEY=VALUE); no pisa variables ya definidas."""
    if not ruta.exists():
        return
    for linea in ruta.read_text(encoding="utf-8").splitlines():
        linea = linea.strip()
        if not linea or linea.startswith("#") or "=" not in linea:
            continue
        clave, valor = linea.split("=", 1)
        os.environ.setdefault(clave.strip(), valor.strip().strip('"').strip("'"))


class ErrorHTTP(RuntimeError):
    def __init__(self, mensaje: str, codigo: int, cuerpo: str):
        super().__init__(mensaje)
        self.codigo = codigo
        self.cuerpo = cuerpo

    @property
    def es_duplicado(self) -> bool:
        # Storage responde 409, o 400 con {"statusCode":"409","error":"Duplicate"} según la versión.
        return self.codigo == 409 or '"409"' in self.cuerpo or "Duplicate" in self.cuerpo

    @property
    def es_no_encontrado(self) -> bool:
        return self.codigo == 404 or '"404"' in self.cuerpo or "not_found" in self.cuerpo.lower()


# Errores de red que vale la pena reintentar (HTTPError se convierte antes en ErrorHTTP).
ERRORES_RED = (urllib.error.URLError, TimeoutError, ConnectionError, http.client.HTTPException)


class Supabase:
    """Cliente mínimo de PostgREST y Storage con la service role key."""

    def __init__(self, url: str, clave: str):
        self.url = url.rstrip("/")
        self.base_headers = {"apikey": clave, "Authorization": f"Bearer {clave}"}
        self.reintentos_ultima = 0   # reintentos que necesitó la última petición

    def _pedir_una_vez(self, metodo, ruta, datos, headers, timeout):
        h = dict(self.base_headers)
        h.update(headers or {})
        req = urllib.request.Request(self.url + ruta, data=datos, method=metodo, headers=h)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            cuerpo = e.read().decode("utf-8", "replace")[:500]
            raise ErrorHTTP(f"{metodo} {ruta.split('?')[0]} → HTTP {e.code}: {cuerpo}",
                            e.code, cuerpo) from None

    def _pedir(self, metodo, ruta, datos=None, headers=None, reintentar=False,
               timeout=TIMEOUT_HTTP_SEG):
        intentos = REINTENTOS_HTTP if reintentar else 1
        for n in range(1, intentos + 1):
            self.reintentos_ultima = n - 1
            try:
                return self._pedir_una_vez(metodo, ruta, datos, headers, timeout)
            except ErrorHTTP as e:
                if e.codigo < 500 or n == intentos:
                    raise
                motivo = f"HTTP {e.codigo}"
            except ERRORES_RED as e:
                if n == intentos:
                    raise
                motivo = type(e).__name__
            espera = ESPERA_REINTENTO_SEG * n
            log.warning("%s %s: %s, reintento %d/%d en %.0f s",
                        metodo, ruta.split("?")[0], motivo, n, intentos - 1, espera)
            time.sleep(espera)

    # PostgREST
    def select(self, filtros: list[tuple[str, str]]) -> list[dict]:
        q = urllib.parse.urlencode([("select", COLUMNAS)] + filtros)
        return json.loads(self._pedir("GET", f"/rest/v1/{TABLA}?{q}"))

    def update(self, filtros: list[tuple[str, str]], campos: dict, reintentar: bool = True,
               timeout: float = TIMEOUT_HTTP_SEG) -> list[dict]:
        """Devuelve las filas actualizadas: lista vacía si el filtro no encontró nada."""
        q = urllib.parse.urlencode(filtros)
        cuerpo = json.dumps(campos, ensure_ascii=False).encode("utf-8")
        r = self._pedir("PATCH", f"/rest/v1/{TABLA}?{q}", cuerpo,
                        {"Content-Type": "application/json", "Prefer": "return=representation"},
                        reintentar=reintentar, timeout=timeout)
        return json.loads(r)

    # Storage
    def _ruta_objeto(self, ruta: str) -> str:
        return f"/storage/v1/object/{BUCKET}/{urllib.parse.quote(ruta, safe='/')}"

    def descargar(self, ruta: str) -> bytes:
        return self._pedir("GET", self._ruta_objeto(ruta))

    def subir(self, ruta: str, contenido: bytes, tipo: str) -> None:
        """Nunca sobrescribe: si el objeto ya existe, ErrorHTTP con es_duplicado.

        Si un 5xx llegó después de que el servidor guardara el objeto, el reintento
        da duplicado: se compara lo guardado con lo subido y, si es idéntico, es éxito."""
        try:
            self._pedir("POST", self._ruta_objeto(ruta), contenido,
                        {"Content-Type": tipo, "x-upsert": "false"}, reintentar=True)
        except ErrorHTTP as e:
            if e.es_duplicado and self.reintentos_ultima > 0:
                guardado = self._pedir("GET", self._ruta_objeto(ruta), reintentar=True)
                if hashlib.sha256(guardado).digest() == hashlib.sha256(contenido).digest():
                    log.warning("Subida de %s: el intento anterior ya la había guardado", ruta)
                    return
            raise

    def borrar(self, ruta: str) -> None:
        """Si un reintento ya no encuentra el objeto, el intento anterior lo borró."""
        try:
            self._pedir("DELETE", self._ruta_objeto(ruta), reintentar=True)
        except ErrorHTTP as e:
            if not (e.es_no_encontrado and self.reintentos_ultima > 0):
                raise


def ahora_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# Mensajes propios del worker (los del video los da el wrapper).
MENSAJES_WORKER = {
    "PROCESAMIENTO_INTERRUMPIDO": "El procesamiento de tu video se interrumpió. "
                                  "Intenta subirlo de nuevo en unos minutos.",
    "NOMBRE_DUPLICADO": "Ya tienes una seña guardada con este nombre. "
                        "Ponle otro nombre y vuelve a subir el video.",
}


def mensajes_error(codigo: str) -> dict:
    texto = MENSAJES_WORKER.get(codigo) or pvu.MENSAJES.get(codigo, codigo)
    return {"titulo": "Algo salió mal.",
            "mensajes": [{"codigo": codigo, "nivel": "error", "texto": texto}]}


# ─────────────────────────────────────────────────────────────────────────────
# Worker
# ─────────────────────────────────────────────────────────────────────────────
def recuperar_colgadas(sb: Supabase) -> None:
    """Las que quedaron en procesando pasan a error, no a pendiente: un video que
    tumba el proceso volvería a tumbarlo en cada arranque y bloquearía la cola."""
    limite = (datetime.now(timezone.utc) - timedelta(minutes=RECUPERAR_TRAS_MIN)).isoformat()
    filas = sb.update([("estado", "eq.procesando"), ("actualizado_en", f"lt.{limite}"),
                       ("storage_video_path", "not.is.null")],
                      {"estado": "error", "calidad": None, "procesado_en": ahora_iso(),
                       "mensajes": mensajes_error("PROCESAMIENTO_INTERRUMPIDO")})
    for f in filas:
        log.warning("Quedó en procesando, pasa a error: %s %s", f["id"], f["nombre"])


def ruta_json(fila: dict) -> str:
    # Misma ruta canónica que GlosaUsuario.rutaPara() en la app.
    return fila.get("storage_path") or f"{fila['usuario_id']}/glosas/{fila['nombre']}.json"


def cancelar_eliminadas(sb: Supabase) -> None:
    """Pendientes que el usuario borró antes de procesarse: se cancelan y se borra el video."""
    filas = sb.update([("estado", "eq.pendiente"), ("eliminado_en", "not.is.null")],
                      {"estado": "cancelado"})
    for f in filas:
        log.info("Cancelada (borrada antes de procesarse): %s %s", f["id"], f["nombre"])
        borrar_video(sb, f)


def borrar_video(sb: Supabase, fila: dict) -> bool:
    ruta = fila.get("storage_video_path")
    if not ruta:
        return True
    try:
        sb.borrar(ruta)
        return True
    except Exception as e:
        log.warning("No se pudo borrar el video %s: %s", ruta, e)
        return False


def tomar_siguiente(sb: Supabase) -> dict | None:
    candidatas = sb.select([("estado", "eq.pendiente"), ("eliminado_en", "is.null"),
                            ("storage_video_path", "not.is.null"),
                            ("order", "creado_en.asc"), ("limit", "5")])
    for c in candidatas:
        # Sin reintento: si el primero se aplicó pero la respuesta falló, el reintento
        # no encontraría la fila en pendiente. El bucle vuelve a consultar en 5 s.
        tomada = sb.update([("id", f"eq.{c['id']}"), ("estado", "eq.pendiente")],
                           {"estado": "procesando"}, reintentar=False)
        if tomada:
            return tomada[0]
    return None


def procesar_fila(sb: Supabase, fila: dict) -> None:
    ident = f"{fila['id']} {fila['nombre']}"
    log.info("Procesando %s (%s)", ident, fila["storage_video_path"])
    trabajo = Path(tempfile.mkdtemp(prefix="vita_worker_"))
    try:
        extension = Path(fila["storage_video_path"]).suffix or ".mp4"
        video = trabajo / f"entrada{extension}"
        video.write_bytes(sb.descargar(fila["storage_video_path"]))
        salida = trabajo / "glosa.json"

        r = pvu.procesar(video, fila["nombre"], salida=salida)
        mensajes = {"titulo": r["titulo"], "mensajes": r["mensajes"]}
        pre = r.get("prechequeo") or {}
        campos = {
            "mensajes": mensajes,
            "procesado_en": ahora_iso(),
            "tamanio_video_bytes": video.stat().st_size,
            "version_generador": f"wrapper {pvu.VERSION_WRAPPER} / {pvu.GENERADOR_POR_DEFECTO.stem}",
        }
        if (pre.get("duracion_seg") or 0) > 0:
            campos["duracion_video_seg"] = pre["duracion_seg"]

        if r["veredicto"] == "ERROR":
            log.error("Error técnico en %s: %s", ident, r.get("error_tecnico"))
            sb.update([("id", f"eq.{fila['id']}")], {**campos, "estado": "error", "calidad": None})
            return

        if r["aceptada"] and r.get("json_salida"):
            contenido = salida.read_bytes()
            paquete = json.loads(contenido)
            destino = ruta_json(fila)
            try:
                sb.subir(destino, contenido, "application/json")
            except ErrorHTTP as e:
                if not e.es_duplicado:
                    raise
                log.error("Ya existe %s: no se sobrescribe (%s)", destino, ident)
                sb.update([("id", f"eq.{fila['id']}")],
                          {**campos, "estado": "error", "calidad": None,
                           "mensajes": mensajes_error("NOMBRE_DUPLICADO")})
                return
            unimanual = (paquete.get("metadata") or {}).get("unimanual")
            if isinstance(unimanual, bool):
                campos["unimanual"] = unimanual
            campos.update({
                "estado": "listo",
                "calidad": r["veredicto"],
                "storage_path": destino,
                "json_sha256": hashlib.sha256(contenido).hexdigest(),
                "tamanio_json_bytes": len(contenido),
                "n_frames": len(paquete.get("frames") or []),
            })
        else:
            campos.update({"estado": "rechazado", "calidad": "RECHAZAR"})

        if borrar_video(sb, fila):
            campos["storage_video_path"] = None
        sb.update([("id", f"eq.{fila['id']}")], campos)
        log.info("%s → %s (%s) en %s s", ident, campos["estado"], r["veredicto"], r.get("segundos"))

    except KeyboardInterrupt:
        # Se interrumpió a mano: la fila vuelve a la cola y el video se conserva.
        sb.update([("id", f"eq.{fila['id']}"), ("estado", "eq.procesando")], {"estado": "pendiente"})
        log.warning("Interrumpido: %s vuelve a pendiente", ident)
        raise
    except Exception:
        log.error("Error del worker en %s:\n%s", ident, traceback.format_exc())
        try:
            sb.update([("id", f"eq.{fila['id']}")], {
                "estado": "error", "calidad": None, "procesado_en": ahora_iso(),
                "mensajes": mensajes_error("ERROR_TECNICO"),
            })
        except Exception:
            log.error("Tampoco se pudo marcar el error; se recuperará al reiniciar:\n%s",
                      traceback.format_exc())
    finally:
        shutil.rmtree(trabajo, ignore_errors=True)


def configurar_log() -> None:
    # La consola de Windows usa cp1252: sin esto, "→" o "ñ" en un mensaje fallan.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    log.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s %(levelname)s %(message)s", "%Y-%m-%d %H:%M:%S")
    for h in (logging.StreamHandler(sys.stdout), logging.FileHandler(ARCHIVO_LOG, encoding="utf-8")):
        h.setFormatter(fmt)
        log.addHandler(h)


def main() -> int:
    ap = argparse.ArgumentParser(description="V.I.T.A.: worker local del procesador de video")
    ap.add_argument("--una-vez", action="store_true", help="procesa lo pendiente y termina")
    ap.add_argument("--intervalo", type=float, default=INTERVALO_SEG, help="segundos entre consultas")
    a = ap.parse_args()

    configurar_log()
    cargar_env(BASE / ".env")
    url = os.getenv("SUPABASE_URL", "").strip()
    clave = os.getenv("SUPABASE_SERVICE_KEY", "").strip()
    if not url or not clave:
        log.error("Faltan SUPABASE_URL o SUPABASE_SERVICE_KEY en .env")
        return 1
    sb = Supabase(url, clave)

    log.info("Worker iniciado (wrapper %s, intervalo %s s)", pvu.VERSION_WRAPPER, a.intervalo)
    recuperar_colgadas(sb)
    try:
        while True:
            try:
                cancelar_eliminadas(sb)
                fila = tomar_siguiente(sb)
            except Exception as e:  # red caída, Supabase pausado…: se reintenta
                log.warning("No se pudo consultar la cola: %s", e)
                fila = None
            if fila:
                procesar_fila(sb, fila)
                continue
            if a.una_vez:
                return 0
            time.sleep(a.intervalo)
    except KeyboardInterrupt:
        log.info("Worker detenido")
        return 0


if __name__ == "__main__":
    sys.exit(main())
