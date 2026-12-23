import pandas as pd
import re

archivo_entrada = "corpus_conadis_clasificado.csv"
archivo_salida = "corpus_conadis_LIMPIO.csv"

print("Cargando y limpiando el corpus...")
# Leer el CSV asegurando que usa el delimitador correcto
df = pd.read_csv(archivo_entrada, sep=';', dtype=str)

def limpiar_glosa(texto):
    if pd.isna(texto) or texto == "":
        return ""
    
    # 1. Convertir a MAYÚSCULAS
    t = texto.upper()
    
    # 2. Quitar números al inicio (Ej: "010 BUENOS DIAS" -> "BUENOS DIAS")
    t = re.sub(r'^\d+\s*', '', t)
    
    # 3. Quitar números al final (Ej: "FLAUTA 1" -> "FLAUTA")
    t = re.sub(r'\s*\d+$', '', t)
    
    # 4. Quitar la " A" o " O" suelta al final que indicaba género (Ej: "ARQUITECTO A" -> "ARQUITECTO")
    t = re.sub(r'\s+[AO]$', '', t)
    
    return t.strip()

# Aplicar la limpieza solo a la columna Glosa
df['Glosa'] = df['Glosa'].apply(limpiar_glosa)

# Guardar el nuevo archivo limpio
df.to_csv(archivo_salida, sep=';', index=False, encoding='utf-8-sig')

print(f"¡Limpieza terminada! Se ha generado el archivo: {archivo_salida}")