"""
Contexto: docs/ANALISIS_significados_variantes.md (2026-09-27).

similitud.py
Distancia entre dos videos de señas a partir de sus keypoints del corpus.

Por frame con mano dominante: posición de su muñeca (x, y en coordenadas
normalizadas por hombros; en espejo si la dominante es la izquierda), forma de
la mano (distancia de las 5 puntas a la muñeca / tamaño de la palma) y posición
de la mano no dominante si aparece. La secuencia se remuestrea a 32 pasos y se
comparan con DTW (distancia euclídea media sobre el camino).

Calibración: el mismo video procesado dos veces da 0,01; dos señas distintas al
azar, mediana 1,86.
"""
import json
import math
from pathlib import Path

DIR_JSON = Path(r"C:/Users/Elkin/vita_corpus/v5_7_7/JSON_VITA")
N = 32
PUNTAS, PALMA = (4, 8, 12, 16, 20), 9
_cache: dict = {}


def _vec(mano, espejo):
    if not mano or len(mano) < 21:
        return None
    p = [(m["x"] * (-1 if espejo else 1), m["y"]) for m in mano]
    w = p[0]
    palma = math.dist(w, p[PALMA]) or 1e-6
    return [w[0], w[1]] + [math.dist(w, p[i]) / palma for i in PUNTAS]


def secuencia(nombre, directorio=None):
    """Secuencia de 32 vectores de un archivo del corpus, o None si casi no hay manos."""
    ruta = (directorio or DIR_JSON) / f"{nombre}.json"
    if ruta in _cache:
        return _cache[ruta]
    fr = json.load(open(ruta, encoding="utf-8"))["frames"]
    izq = [f.get("mano_izquierda_global") or [] for f in fr]
    der = [f.get("mano_derecha_global") or [] for f in fr]
    n_i, n_d = sum(1 for m in izq if m), sum(1 for m in der if m)
    dom, nod, espejo = (der, izq, False) if n_d >= n_i else (izq, der, True)
    filas = []
    for a, b in zip(dom, nod):
        va = _vec(a, espejo)
        if va is None:
            continue
        vb = _vec(b, espejo)
        filas.append(va + ([vb[0], vb[1], 1.0] if vb else [0.0, 0.0, 0.0]))
    s = None
    if len(filas) >= 4:
        s = [filas[round(i * (len(filas) - 1) / (N - 1))] for i in range(N)]
    _cache[ruta] = s
    return s


def dtw(a, b):
    n, m = len(a), len(b)
    D = [[float("inf")] * (m + 1) for _ in range(n + 1)]
    L = [[0] * (m + 1) for _ in range(n + 1)]
    D[0][0] = 0.0
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            c = math.dist(a[i - 1], b[j - 1])
            k = min((D[i - 1][j], L[i - 1][j]), (D[i][j - 1], L[i][j - 1]),
                    (D[i - 1][j - 1], L[i - 1][j - 1]))
            D[i][j], L[i][j] = k[0] + c, k[1] + 1
    return D[n][m] / L[n][m]


def distancia(x, y, directorio=None):
    a, b = secuencia(x, directorio), secuencia(y, directorio)
    return None if a is None or b is None else dtw(a, b)
