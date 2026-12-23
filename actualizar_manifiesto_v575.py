"""
Actualiza CalidadUnity y MotivoCalidad del manifiesto oficial con las notas del
re-scoring V5.7.5. No toca ninguna otra columna ni el orden de las filas.
Guarda copia del original antes de escribir.
"""
import csv
import os
import shutil
import sys
from collections import Counter
from datetime import datetime

BASE = os.path.dirname(os.path.abspath(__file__))
MANIFIESTO = os.path.join(
    BASE, "VITA_KEYPOINTS_V5.7.1_GLOBAL_CONTACT_PAIR_PRESERVING_FULL_FINAL",
    "manifest_procesamiento_v5_7_1_global_contact_pair_preserving_full.csv")
RESCORING = os.path.join(BASE, sys.argv[1] if len(sys.argv) > 1
                         else "rescoring_v575_resultado.csv")

# --- notas nuevas, indexadas por ArchivoJSON ---
nuevas = {}
with open(RESCORING, encoding="utf-8") as f:
    for r in csv.DictReader(f, delimiter=";"):
        nuevas[r["archivo"]] = (r["calidad_despues"], r["motivo_despues"])
print(f"Notas de re-scoring cargadas: {len(nuevas)}")

with open(MANIFIESTO, encoding="utf-8-sig", newline="") as f:
    lector = csv.DictReader(f, delimiter=";")
    campos = lector.fieldnames
    filas = list(lector)
print(f"Manifiesto: {len(filas)} filas, {len(campos)} columnas")

backup = MANIFIESTO.replace(".csv", f"_PRE_RESCORING_{datetime.now():%Y%m%d_%H%M%S}.csv")
shutil.copy2(MANIFIESTO, backup)
print(f"Backup -> {os.path.basename(backup)}")

antes, despues = Counter(), Counter()
actualizadas = sin_nota = 0
for fila in filas:
    antes[fila.get("CalidadUnity", "")] += 1
    par = nuevas.get(fila.get("ArchivoJSON", ""))
    if par and fila.get("EstadoProceso") == "EXITO":
        fila["CalidadUnity"], fila["MotivoCalidad"] = par
        actualizadas += 1
    else:
        sin_nota += 1
    despues[fila.get("CalidadUnity", "")] += 1

tmp = MANIFIESTO + ".tmp"
with open(tmp, "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, fieldnames=campos, delimiter=";")
    w.writeheader()
    w.writerows(filas)
os.replace(tmp, MANIFIESTO)

print(f"\nFilas actualizadas: {actualizadas}   sin nota nueva (no EXITO o sin JSON): {sin_nota}")
print("\n{:<12}{:>9}{:>10}{:>9}".format("Calidad", "ANTES", "DESPUES", "delta"))
for k in ["ALTA", "MEDIA", "BAJA", "RECHAZAR", ""]:
    a, d = antes.get(k, 0), despues.get(k, 0)
    if a or d:
        print("{:<12}{:>9}{:>10}{:>+9}".format(k or "(vacio)", a, d, d - a))
print(f"\nManifiesto actualizado: {os.path.basename(MANIFIESTO)}")
