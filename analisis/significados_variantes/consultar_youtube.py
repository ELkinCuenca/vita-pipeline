"""
Contexto: ¿las variantes de una glosa con el mismo título son significados
distintos? (docs/ANALISIS_significados_variantes.md, 2026-09-27).

consultar_youtube.py
Metadatos del canal de CONADIS sin descargar ningún video (yt-dlp con
skip_download):
  datos/canal.json         los videos del canal en orden de subida, del más
                           nuevo al más antiguo (posición, id, título, duración)
  datos/listas.json        las listas de reproducción y sus videos; 491 son
                           páginas de diccionario ("Mano1Pag57")
  datos/metadatos_12.json  fecha, descripción y etiquetas de los videos de las
                           12 glosas de PLN/docs/REVISION_videos_homografos.md

Uso (necesita yt-dlp, que no está en el venv del pipeline):
    python consultar_youtube.py
"""
import csv
import json
from datetime import date
from pathlib import Path

import yt_dlp

CANAL = "https://www.youtube.com/@conadisecuador"
CSV = Path(__file__).resolve().parents[2] / "corpus_conadis_clasificado.csv"
DATOS = Path(__file__).resolve().parent / "datos"
DOCE = "PAPA BANCO CAPITAL CARRERA ESTRELLA HOJA MUNYECA RED COMETA BATERIA CAFE SAL".split()
PLANO = {"extract_flat": True, "quiet": True, "skip_download": True, "ignoreerrors": True}


def guardar(nombre, datos):
    DATOS.mkdir(exist_ok=True)
    json.dump({"consultado": date.today().isoformat(), "datos": datos},
              open(DATOS / nombre, "w", encoding="utf-8"), ensure_ascii=False, indent=0)


def main():
    with yt_dlp.YoutubeDL(PLANO) as y:
        videos = [e for e in y.extract_info(f"{CANAL}/videos", download=False)["entries"] if e]
        guardar("canal.json", [{"posicion": i, "id": e["id"], "titulo": e.get("title"),
                                "duracion": e.get("duration")} for i, e in enumerate(videos)])

        listas = []
        for p in [e for e in y.extract_info(f"{CANAL}/playlists", download=False)["entries"] if e]:
            info = y.extract_info(p["url"], download=False)
            listas.append({"id": p.get("id"), "titulo": p.get("title"),
                           "videos": [e["id"] for e in (info.get("entries") or []) if e]})
        guardar("listas.json", listas)

    filas = [r for r in csv.DictReader(open(CSV, encoding="utf-8-sig"), delimiter=";")
             if r["GlosaID"] in DOCE and r["Estado"] == "RELEVANTE"]
    meta = {}
    with yt_dlp.YoutubeDL({"quiet": True, "skip_download": True, "ignoreerrors": True, "noplaylist": True}) as y:
        for r in filas:
            i = y.extract_info(f"https://www.youtube.com/watch?v={r['VideoID']}", download=False)
            if i:
                meta[r["VideoID"]] = {"glosa": r["GlosaID"], "titulo": i.get("title"), "fecha": i.get("upload_date"),
                                      "descripcion": i.get("description"), "etiquetas": i.get("tags")}
    guardar("metadatos_12.json", meta)


if __name__ == "__main__":
    main()
