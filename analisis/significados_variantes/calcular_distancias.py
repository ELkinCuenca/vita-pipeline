"""
Contexto: docs/ANALISIS_significados_variantes.md (2026-09-27).

calcular_distancias.py
Distancias entre las variantes de cada glosa del corpus v5.7.7 con más de un
archivo, más dos referencias:
  - azar: 400 pares de glosas distintas elegidas al azar (semilla 1);
  - mismo_video: los 33 duplicados que quitó la migración v5.7.7, cada uno
    frente al archivo que se conservó (el mismo video, dos procesados). Usa las
    copias de Unity, donde siguen los dos.

Escribe datos/distancias.json.

    python calcular_distancias.py
"""
import gzip
import json
import random
from pathlib import Path

from similitud import DIR_JSON, distancia

AQUI = Path(__file__).resolve().parent
INDICE = DIR_JSON.parent / "_indice.json.gz"
UNITY = Path(r"C:/Users/Elkin/vitaanimacion/Assets/Resources/JSON_VITA")
DUPLICADOS = AQUI.parents[1] / "migraciones" / "v5_7_7" / "duplicados_quitados.json"


def main():
    glosas = json.loads(gzip.decompress(INDICE.read_bytes()))["glosas"]
    archivos = {b: [e["f"][: -len(".json.gz")] for e in v] for b, v in glosas.items()}

    variantes = {}
    for base, fs in archivos.items():
        if len(fs) < 2:
            continue
        pares = {f"{a}~{b}": distancia(a, b) for i, a in enumerate(fs) for b in fs[i + 1:]}
        variantes[base] = {k: round(d, 4) for k, d in pares.items() if d is not None}

    random.seed(1)
    todos = [f for fs in archivos.values() for f in fs]
    azar = []
    while len(azar) < 400:
        a, b = random.sample(todos, 2)
        if a.split("_VAR")[0] != b.split("_VAR")[0] and (d := distancia(a, b)) is not None:
            azar.append(round(d, 4))

    quitados = json.load(open(DUPLICADOS, encoding="utf-8"))["quitados"]
    mismo_video = {q: round(distancia(q, x["se_conserva"], UNITY), 4) for q, x in quitados.items()}

    json.dump({"variantes": variantes, "azar": azar, "mismo_video": mismo_video},
              open(AQUI / "datos" / "distancias.json", "w", encoding="utf-8"), indent=0)
    print(f"{len(variantes)} glosas con variantes, {len(azar)} pares al azar, {len(mismo_video)} duplicados")


if __name__ == "__main__":
    main()
