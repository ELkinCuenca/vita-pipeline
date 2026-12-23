import os

script_path = r'C:\Users\Elkin\OneDrive\Documentos\titulacion\vita_pipeline\generador_dataset_vita_v5_5_pre_unity_GLOBAL.py'

with open(script_path, 'r', encoding='utf-8') as f:
    content = f.read()

# 1. Registrar descargas fallidas
old_dl = '''    except Exception as e:
        print(f"❌ Error al descargar {video_id}: {e}\\n")
        return False'''
new_dl = '''    except Exception as e:
        print(f"❌ Error al descargar {video_id}: {e}\\n")
        registro_manifiesto.update({"EstadoProceso": "FALLIDO_DESCARGA", "Error": str(e)})
        registrar_manifiesto(registro_manifiesto)
        return False'''
content = content.replace(old_dl, new_dl)

old_cap = '''    cap = cv2.VideoCapture(video_temporal)
    if not cap.isOpened():
        print(f"❌ No se pudo abrir {video_id}\\n")
        return False'''
new_cap = '''    cap = cv2.VideoCapture(video_temporal)
    if not cap.isOpened():
        print(f"❌ No se pudo abrir {video_id}\\n")
        registro_manifiesto.update({"EstadoProceso": "FALLIDO_VIDEO", "Error": "No se pudo abrir video descargado"})
        registrar_manifiesto(registro_manifiesto)
        return False'''
content = content.replace(old_cap, new_cap)

# 2. Evitar que variante fallida altere el nombre base
old_loop = '''    for i, fila in enumerate(videos_pendientes, 1):
        glosa = fila.get("GlosaID")
        variante_num = conteo_glosas.get(glosa, 0) + 1
        
        if procesar_video(fila, variante_num):
            conteo_glosas[glosa] = variante_num
        time.sleep(1)'''
new_loop = '''    for i, fila in enumerate(videos_pendientes, 1):
        glosa = fila.get("GlosaID")
        variante_num = conteo_glosas.get(glosa, 0) + 1
        conteo_glosas[glosa] = variante_num
        
        procesar_video(fila, variante_num)
        time.sleep(1)'''
content = content.replace(old_loop, new_loop)

# 3. Corregir metadata porcentajes
old_pct1 = '"qc_mano_izq_global_pct": round(g_izq/max(1, total_frames_activos), 4),'
new_pct1 = '"qc_mano_izq_global_pct": round((g_izq/max(1, total_frames_activos))*100, 2),'
content = content.replace(old_pct1, new_pct1)

old_pct2 = '"qc_mano_der_global_pct": round(g_der/max(1, total_frames_activos), 4),'
new_pct2 = '"qc_mano_der_global_pct": round((g_der/max(1, total_frames_activos))*100, 2),'
content = content.replace(old_pct2, new_pct2)

old_pct3 = '"qc_ambas_manos_global_pct": round(g_ambas/max(1, total_frames_activos), 4),'
new_pct3 = '"qc_ambas_manos_global_pct": round((g_ambas/max(1, total_frames_activos))*100, 2),'
content = content.replace(old_pct3, new_pct3)

old_pct4 = '"qc_contacto_global_pct": round(g_contacto/max(1, total_frames_activos), 4),'
new_pct4 = '"qc_contacto_global_pct": round((g_contacto/max(1, total_frames_activos))*100, 2),'
content = content.replace(old_pct4, new_pct4)

# 4. Separar contacto
old_cont_s = '"contacto_global_medible": True,'
new_cont_s = '"contacto_global_soportado": True,\n            "contacto_global_medible_en_video": g_ambas > 0,\n            "frames_contacto_global_medible": g_ambas,'
content = content.replace(old_cont_s, new_cont_s)

old_cont_m = 'registro_manifiesto["PctContactoGlobal"] = f"{(g_contacto/total_frames_activos)*100:.1f}%"'
new_cont_m = 'registro_manifiesto["PctContactoGlobal"] = f"{(g_contacto/total_frames_activos)*100:.1f}%"\n        registro_manifiesto["ContactoGlobalMedible"] = "SI" if g_ambas > 0 else "NO"'
content = content.replace(old_cont_m, new_cont_m)

with open(script_path, 'w', encoding='utf-8') as f:
    f.write(content)
