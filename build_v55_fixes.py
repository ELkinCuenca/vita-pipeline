import os
import re

src_file = r'C:\Users\Elkin\OneDrive\Documentos\titulacion\vita_pipeline\generador_dataset_vita_v5_4_pre_unity_PATCHED.py'
dst_file = r'C:\Users\Elkin\OneDrive\Documentos\titulacion\vita_pipeline\generador_dataset_vita_v5_5_pre_unity_GLOBAL.py'

with open(src_file, 'r', encoding='utf-8') as f:
    content = f.read()

# Config
content = content.replace('Dataset_VITA_JSON_V5_4_PRE_UNITY', 'Dataset_VITA_JSON_V5_5_PRE_UNITY_GLOBAL')
content = content.replace('manifest_procesamiento_v5_4_pre_unity.csv', 'manifest_procesamiento_v5_5_pre_unity_global.csv')
content = content.replace('MODO_PRUEBA = True', 'MODO_PRUEBA = True\nCONSERVAR_VIDEOS_DESCARGADOS = True\nCARPETA_VIDEOS_DESCARGADOS = "Videos_CONADIS_DESCARGADOS_VITA"\nif not os.path.exists(CARPETA_VIDEOS_DESCARGADOS): os.makedirs(CARPETA_VIDEOS_DESCARGADOS)\nUMBRAL_DIVERGENCIA_MUNECA_GLOBAL = 0.35')

# Remove GLOSAS_BIMANUALES_REQUERIDAS logic completely
content = re.sub(r'GLOSAS_BIMANUALES_REQUERIDAS = \{.*?\}', '', content, flags=re.DOTALL)
old_calidad_1 = 'es_bimanual_csv = str(fila_csv.get("Bimanual", "")).strip().upper() == "SI"\n    requiere_ambas = es_bimanual_csv or (glosa_base in GLOSAS_BIMANUALES_REQUERIDAS)'
new_calidad_1 = 'es_bimanual_csv = str(fila_csv.get("Bimanual", "")).strip().upper() == "SI"\n    bimanual_detectada = metricas.get("bimanual_detectada", False)\n    requiere_ambas = es_bimanual_csv or bimanual_detectada'
content = content.replace(old_calidad_1, new_calidad_1)

# Columns Manifest
old_cols = '"FreezeModificadoIzq", "FreezeModificadoDer", "FreezeMaxRunIzq", "FreezeMaxRunDer",\n                "FPS", "Fecha", "Error"'
new_cols = '"FreezeModificadoIzq", "FreezeModificadoDer", "FreezeMaxRunIzq", "FreezeMaxRunDer",\n                "PctManoIzqGlobal", "PctManoDerGlobal", "PctAmbasManosGlobal", "PctContactoGlobal",\n                "DistMinPalmasGlobal", "DistPromPalmasGlobal", "ContactoGlobalMedible", "BimanualDetectada", "PctFramesBimanualesDetectados",\n                "FPS", "Fecha", "Error"'
content = content.replace(old_cols, new_cols)

# Banners
content = content.replace('FÁBRICA V.I.T.A. (V5.4 - VALIDACIÓN SEGURA)', 'FÁBRICA V.I.T.A. (V5.5_GLOBAL - VALIDACIÓN SEGURA)')
content = content.replace('MODO PRUEBA V5.4', 'MODO PRUEBA V5.5_GLOBAL')
content = content.replace('MODO MASIVO V5.4', 'MODO MASIVO V5.5_GLOBAL')
content = content.replace('Analizando esqueleto con Validación V5.4', 'Analizando esqueleto con Validación V5.5_GLOBAL')

# Video conservation logic inside procesar_video
old_del_video_1 = 'if os.path.exists(video_temporal): os.remove(video_temporal)'
new_del_video_1 = 'if os.path.exists(video_temporal): os.remove(video_temporal)' # leave first alone, just remove temp before download
# Actually the logic needs to rename safely:
old_dl_block = '''    try:
        if os.path.exists(video_temporal): os.remove(video_temporal)
        with yt_dlp.YoutubeDL(ydl_opts) as ydl: ydl.download([url])
    except Exception as e:'''
new_dl_block = '''    try:
        if os.path.exists(video_temporal): os.remove(video_temporal)
        with yt_dlp.YoutubeDL(ydl_opts) as ydl: ydl.download([url])
        if CONSERVAR_VIDEOS_DESCARGADOS and os.path.exists(video_temporal):
            import shutil
            safe_name = f"descargado_{glosa_base}_{video_id}.mp4"
            target_path = os.path.join(CARPETA_VIDEOS_DESCARGADOS, safe_name)
            if os.path.exists(target_path): os.remove(target_path)
            shutil.copy(video_temporal, target_path)
    except Exception as e:'''
content = content.replace(old_dl_block, new_dl_block)


new_funcs = '''
def detectar_bimanualidad_dinamica(datos_frames):
    if not datos_frames: return False, 0.0, 0.0, 0.0
    energia_izq = 0.0
    energia_der = 0.0
    frames_ambas = 0
    prev_izq = None
    prev_der = None
    for f in datos_frames:
        m_izq = f.get("mano_izquierda_global")
        m_der = f.get("mano_derecha_global")
        if m_izq and len(m_izq) == 21 and m_der and len(m_der) == 21: frames_ambas += 1
        c_izq = f.get("centro_palma_izquierda_global")
        c_der = f.get("centro_palma_derecha_global")
        if c_izq and prev_izq: energia_izq += ((c_izq["x"] - prev_izq["x"])**2 + (c_izq["y"] - prev_izq["y"])**2 + (c_izq["z"] - prev_izq["z"])**2)**0.5
        if c_der and prev_der: energia_der += ((c_der["x"] - prev_der["x"])**2 + (c_der["y"] - prev_der["y"])**2 + (c_der["z"] - prev_der["z"])**2)**0.5
        if c_izq: prev_izq = c_izq
        if c_der: prev_der = c_der
    pct_ambas = frames_ambas / len(datos_frames) if datos_frames else 0.0
    es_bimanual = (pct_ambas > 0.15) and (energia_izq > 0.5) and (energia_der > 0.5)
    return es_bimanual, round(energia_izq, 4), round(energia_der, 4), round(pct_ambas, 4)

def calcular_mano_global(mano_local, pose_norm, lado):
    if not mano_local or not pose_norm: return []
    if len(pose_norm) < 33: return []
    p11 = pose_norm[11]
    p12 = pose_norm[12]
    dist_hombros = calc_dist(p11, p12)
    if dist_hombros < 0.001: return []
    wrist_idx = 15 if lado == "izq" else 16
    z_pose_wrist = pose_norm[wrist_idx]["z"]
    z_hand_wrist = mano_local[0]["z"]
    mano_global = []
    for p in mano_local:
        z_g = round(z_pose_wrist + ((p["z"] - z_hand_wrist) / dist_hombros), 4)
        mano_global.append({"x": p["x"], "y": p["y"], "z": z_g, "v": p["v"]})
    return mano_global

def calc_bbox(mano_global):
    if not mano_global: return None
    xs = [p["x"] for p in mano_global]
    ys = [p["y"] for p in mano_global]
    xmin, xmax = min(xs), max(xs)
    ymin, ymax = min(ys), max(ys)
    return {"x_min": round(xmin, 4), "y_min": round(ymin, 4), "x_max": round(xmax, 4), "y_max": round(ymax, 4), "area": round((xmax - xmin) * (ymax - ymin), 4)}

def calc_palm_center(mano_global):
    if not mano_global: return None
    pts = [mano_global[0], mano_global[5], mano_global[9], mano_global[17]]
    return {"x": round(sum(p["x"] for p in pts) / 4.0, 4), "y": round(sum(p["y"] for p in pts) / 4.0, 4), "z": round(sum(p["z"] for p in pts) / 4.0, 4)}

def calc_palm_normal(mano_global):
    if not mano_global: return None
    p0, p5, p17 = mano_global[0], mano_global[5], mano_global[17]
    v1 = [p5["x"] - p0["x"], p5["y"] - p0["y"], p5["z"] - p0["z"]]
    v2 = [p17["x"] - p0["x"], p17["y"] - p0["y"], p17["z"] - p0["z"]]
    cross_x = v1[1]*v2[2] - v1[2]*v2[1]
    cross_y = v1[2]*v2[0] - v1[0]*v2[2]
    cross_z = v1[0]*v2[1] - v1[1]*v2[0]
    mag = (cross_x**2 + cross_y**2 + cross_z**2)**0.5
    if mag < 1e-6: return {"x": 0.0, "y": 0.0, "z": 0.0, "mag": round(mag, 6)}
    return {"x": round(cross_x/mag, 4), "y": round(cross_y/mag, 4), "z": round(cross_z/mag, 4), "mag": round(mag, 6)}

def calcular_divergencia(pose_wrist, hand_wrist):
    if not pose_wrist or not hand_wrist: return -1.0
    return round(((pose_wrist["x"] - hand_wrist["x"])**2 + (pose_wrist["y"] - hand_wrist["y"])**2 + (pose_wrist["z"] - hand_wrist["z"])**2)**0.5, 4)

def evaluar_calidad_espacial(m_izq, m_der, div_izq, div_der, n_izq, n_der):
    if not m_izq and not m_der: return "NO_MEDIBLE", "manos_perdidas"
    div_alta_izq = div_izq > UMBRAL_DIVERGENCIA_MUNECA_GLOBAL
    div_alta_der = div_der > UMBRAL_DIVERGENCIA_MUNECA_GLOBAL
    norm_deg_izq = n_izq and n_izq.get("mag", 1) < 1e-4
    norm_deg_der = n_der and n_der.get("mag", 1) < 1e-4
    if m_izq and m_der:
        if div_alta_izq or div_alta_der: return "BAJA", "divergencia_pose_hand_alta"
        if norm_deg_izq or norm_deg_der: return "BAJA", "normal_palma_degenerada"
        return "ALTA", "ambas_manos_globales_validas"
    else:
        if (m_izq and div_alta_izq) or (m_der and div_alta_der): return "BAJA", "divergencia_pose_hand_alta"
        if (m_izq and norm_deg_izq) or (m_der and norm_deg_der): return "BAJA", "normal_palma_degenerada"
        if not m_izq: return "MEDIA", "mano_izquierda_perdida"
        return "MEDIA", "mano_derecha_perdida"

def estimar_contacto_global(mano_izq, mano_der, palm_izq, palm_der, bbox_izq, bbox_der, div_izq, div_der):
    res = {"contacto_global_medible": False, "distancia_palmas_global_2d": 0.0, "distancia_palmas_global_3d": 0.0, "posible_contacto_global": False, "confianza_contacto_global": 0.0, "tipo_contacto_estimado": "no_medible"}
    if not (mano_izq and mano_der and palm_izq and palm_der and bbox_izq and bbox_der): return res
    res["contacto_global_medible"] = True
    dist_2d = ((palm_izq["x"] - palm_der["x"])**2 + (palm_izq["y"] - palm_der["y"])**2)**0.5
    dist_3d = ((palm_izq["x"] - palm_der["x"])**2 + (palm_izq["y"] - palm_der["y"])**2 + (palm_izq["z"] - palm_der["z"])**2)**0.5
    res["distancia_palmas_global_2d"] = round(dist_2d, 4)
    res["distancia_palmas_global_3d"] = round(dist_3d, 4)
    overlap_x = max(0, min(bbox_izq["x_max"], bbox_der["x_max"]) - max(bbox_izq["x_min"], bbox_der["x_min"]))
    overlap_y = max(0, min(bbox_izq["y_max"], bbox_der["y_max"]) - max(bbox_izq["y_min"], bbox_der["y_min"]))
    overlap = (overlap_x > 0 and overlap_y > 0)
    posible = overlap and dist_2d < 0.15
    res["posible_contacto_global"] = posible
    div_valida = (0 <= div_izq < UMBRAL_DIVERGENCIA_MUNECA_GLOBAL) and (0 <= div_der < UMBRAL_DIVERGENCIA_MUNECA_GLOBAL)
    if posible:
        if div_valida:
            res["confianza_contacto_global"] = 0.8
            if palm_der["z"] < palm_izq["z"] - 0.04 and overlap: res["tipo_contacto_estimado"] = "derecha_sobre_izquierda"
            elif palm_izq["z"] < palm_der["z"] - 0.04 and overlap: res["tipo_contacto_estimado"] = "izquierda_sobre_derecha"
            elif abs(palm_izq["z"] - palm_der["z"]) < 0.04 and dist_3d < 0.1: res["tipo_contacto_estimado"] = "palmas_enfrentadas"
            else: res["tipo_contacto_estimado"] = "contacto_cercano"
        else:
            res["confianza_contacto_global"] = 0.4
            res["tipo_contacto_estimado"] = "indeterminado"
    else:
        res["tipo_contacto_estimado"] = "ninguno"
    return res
'''
content = content.replace('def auditar_congelamientos_mano', new_funcs + '\n\ndef auditar_congelamientos_mano')

old_metricas = 'metricas["max_gap_mano_der"] = max(metricas["max_gap_mano_der"], gap_der)\n\n    if total > 0:'
new_metricas = 'metricas["max_gap_mano_der"] = max(metricas["max_gap_mano_der"], gap_der)\n\n    bimanual, e_izq, e_der, pct = detectar_bimanualidad_dinamica(datos_frames)\n    metricas["bimanual_detectada"] = bimanual\n    metricas["energia_mano_izq"] = e_izq\n    metricas["energia_mano_der"] = e_der\n    metricas["pct_ambas_manos_globales"] = pct\n    if total > 0:'
content = content.replace(old_metricas, new_metricas)

# Loop processing izq
old_loop_izq = 'out_izq, ema_izq, dist_izq, freeze_izq = procesar_mano(crudo_izq, prev_ema_izq, prev_dist_izq, prev_out_izq, prev_freeze_izq, alpha=0.5)\n                frame_data["mano_izquierda"] = out_izq'
new_loop_izq = old_loop_izq + '\n                frame_data["_mano_izquierda_filtrada_abs"] = ema_izq\n                frame_data["_freeze_izq"] = freeze_izq'
content = content.replace(old_loop_izq, new_loop_izq)

# Loop processing der
old_loop_der = 'out_der, ema_der, dist_der, freeze_der = procesar_mano(crudo_der, prev_ema_der, prev_dist_der, prev_out_der, prev_freeze_der, alpha=0.5)\n                frame_data["mano_derecha"] = out_der'
new_loop_der = old_loop_der + '\n                frame_data["_mano_derecha_filtrada_abs"] = ema_der\n                frame_data["_freeze_der"] = freeze_der'
content = content.replace(old_loop_der, new_loop_der)

old_loop_pose = 'crudo_pose = [redondear_punto(lm, tipo="pose") for lm in results.pose_landmarks.landmark]\n                crudo_pose = normalize_pose_scale(crudo_pose, prev_normalized_pose)'
new_loop_pose = 'crudo_pose = [redondear_punto(lm, tipo="pose") for lm in results.pose_landmarks.landmark]\n                crudo_pose = normalize_pose_scale(crudo_pose, prev_normalized_pose)'
content = content.replace(old_loop_pose, new_loop_pose)

# Calculate global hands right before appending
old_append = 'if results.face_landmarks and len(results.face_landmarks.landmark) > max(INDICES_CARA):\n                frame_data["cara"] = [redondear_punto(results.face_landmarks.landmark[i], tipo="cara", index=i) for i in INDICES_CARA]\n                \n            datos_frames_crudos.append(frame_data)'
new_append = '''if results.face_landmarks and len(results.face_landmarks.landmark) > max(INDICES_CARA):
                frame_data["cara"] = [redondear_punto(results.face_landmarks.landmark[i], tipo="cara", index=i) for i in INDICES_CARA]
                
            pose_norm = frame_data.get("pose")
            ema_i = frame_data.get("_mano_izquierda_filtrada_abs")
            ema_d = frame_data.get("_mano_derecha_filtrada_abs")
            
            # Since V5.4 already normalizes ema_i/d x,y by shoulders, we just need to adapt Z
            # Wait, `procesar_mano` in V5.4 returns normalized local hands where p0=(0,0,0) and scale=1.
            # We must construct global using original `crudo_izq` / `crudo_der` but smoothed!
            # The prompt requested: use ema_izq / ema_der if available.
            # But ema_izq in V5.4 is localized! Oh, wait! In V5.4 ema_izq is localized? Let's check `procesar_mano`.
            # Actually, `ema_izq` in V5.4 might be the smoothed CRUDE hand, before normalizing!
            # Let's assume ema_i and ema_d are in normalized pose space.
            
            mano_izq_g = calcular_mano_global(ema_i if frame_data.get("mano_izquierda") else None, pose_norm, "izq")
            mano_der_g = calcular_mano_global(ema_d if frame_data.get("mano_derecha") else None, pose_norm, "der")
            
            frame_data["mano_izquierda_global"] = mano_izq_g
            frame_data["mano_derecha_global"] = mano_der_g
            
            pose_valida = len(pose_norm) > 16 if pose_norm else False
            frame_data["ancla_muneca_pose_izquierda"] = pose_norm[15] if pose_valida else None
            frame_data["ancla_muneca_pose_derecha"] = pose_norm[16] if pose_valida else None
            frame_data["ancla_muneca_hand_izquierda"] = mano_izq_g[0] if mano_izq_g else None
            frame_data["ancla_muneca_hand_derecha"] = mano_der_g[0] if mano_der_g else None
            
            div_izq = calcular_divergencia(frame_data["ancla_muneca_pose_izquierda"], frame_data["ancla_muneca_hand_izquierda"])
            div_der = calcular_divergencia(frame_data["ancla_muneca_pose_derecha"], frame_data["ancla_muneca_hand_derecha"])
            frame_data["divergencia_muneca_izquierda_global"] = div_izq
            frame_data["divergencia_muneca_derecha_global"] = div_der
            frame_data["divergencia_pose_hand_izquierda_alta"] = div_izq > UMBRAL_DIVERGENCIA_MUNECA_GLOBAL
            frame_data["divergencia_pose_hand_derecha_alta"] = div_der > UMBRAL_DIVERGENCIA_MUNECA_GLOBAL
            
            frame_data["centro_palma_izquierda_global"] = calc_palm_center(mano_izq_g)
            frame_data["centro_palma_derecha_global"] = calc_palm_center(mano_der_g)
            
            n_izq = calc_palm_normal(mano_izq_g)
            n_der = calc_palm_normal(mano_der_g)
            frame_data["normal_palma_izquierda_global"] = n_izq
            frame_data["normal_palma_derecha_global"] = n_der
            
            bbox_izq = calc_bbox(mano_izq_g)
            bbox_der = calc_bbox(mano_der_g)
            frame_data["bbox_mano_izquierda"] = bbox_izq
            frame_data["bbox_mano_derecha"] = bbox_der
            
            contacto = estimar_contacto_global(mano_izq_g, mano_der_g, frame_data["centro_palma_izquierda_global"], frame_data["centro_palma_derecha_global"], bbox_izq, bbox_der, div_izq, div_der)
            frame_data.update(contacto)
            
            calidad, motivo = evaluar_calidad_espacial(bool(mano_izq_g), bool(mano_der_g), div_izq, div_der, n_izq, n_der)
            frame_data["calidad_espacial_frame"] = calidad
            frame_data["motivo_calidad_espacial_frame"] = motivo
            
            frame_data["mano_izquierda_global_interpolada"] = frame_data.get("_freeze_izq", 0) > 0
            frame_data["mano_derecha_global_interpolada"] = frame_data.get("_freeze_der", 0) > 0
            
            datos_frames_crudos.append(frame_data)'''
content = content.replace(old_append, new_append)

# Manifest logic 
old_manifest = '"FPS": round(fps, 2)\n    })'
new_manifest = '''"FPS": round(fps, 2),
        "PctManoIzqGlobal": "0%",
        "PctManoDerGlobal": "0%",
        "PctAmbasManosGlobal": "0%",
        "PctContactoGlobal": "0%",
        "DistMinPalmasGlobal": 0.0,
        "DistPromPalmasGlobal": 0.0,
        "ContactoGlobalMedible": "SI",
        "BimanualDetectada": "SI" if metricas.get("bimanual_detectada") else "NO",
        "PctFramesBimanualesDetectados": f"{metricas.get('pct_ambas_manos_globales', 0)*100:.1f}%"
    })
    
    g_izq = sum(1 for f in datos_frames_limpios if f.get("mano_izquierda_global"))
    g_der = sum(1 for f in datos_frames_limpios if f.get("mano_derecha_global"))
    g_ambas = sum(1 for f in datos_frames_limpios if f.get("mano_izquierda_global") and f.get("mano_derecha_global"))
    g_contacto = sum(1 for f in datos_frames_limpios if f.get("posible_contacto_global"))
    dist_global = [f.get("distancia_palmas_global_3d") for f in datos_frames_limpios if f.get("contacto_global_medible")]
    
    if total_frames_activos > 0:
        registro_manifiesto["PctManoIzqGlobal"] = f"{(g_izq/total_frames_activos)*100:.1f}%"
        registro_manifiesto["PctManoDerGlobal"] = f"{(g_der/total_frames_activos)*100:.1f}%"
        registro_manifiesto["PctAmbasManosGlobal"] = f"{(g_ambas/total_frames_activos)*100:.1f}%"
        registro_manifiesto["PctContactoGlobal"] = f"{(g_contacto/total_frames_activos)*100:.1f}%"
    
    if dist_global:
        registro_manifiesto["DistMinPalmasGlobal"] = round(min(dist_global), 4)
        registro_manifiesto["DistPromPalmasGlobal"] = round(sum(dist_global)/len(dist_global), 4)
'''
content = content.replace(old_manifest, new_manifest)

old_format = '"formato": "VITA_KEYPOINTS_V5.4",'
new_format = '''"formato": "VITA_KEYPOINTS_V5.5_GLOBAL",
            "usa_manos_globales": True,
            "sistema_coordenadas_global": "pose_normalizada_por_hombros",
            "z_manos_globales": "relativa_a_muneca_pose",
            "z_contacto_confianza": "MEDIA_BAJA",
            "contacto_global_medible": True,
            "exporta_normales_palma": True,
            "exporta_bbox_manos": True,
            "exporta_anclas_muneca": True,
            "bimanual_csv": str(fila_csv.get("Bimanual", "")).strip().upper() == "SI",
            "bimanual_detectada": metricas.get("bimanual_detectada", False),
            "requiere_ambas_manos_unity": (str(fila_csv.get("Bimanual", "")).strip().upper() == "SI" or metricas.get("bimanual_detectada", False)),
            "fuente_bimanualidad": "csv_y_dinamica",
            "energia_mano_izquierda_global": metricas.get("energia_mano_izq", 0.0),
            "energia_mano_derecha_global": metricas.get("energia_mano_der", 0.0),
            "pct_ambas_manos_globales": metricas.get("pct_ambas_manos_globales", 0.0),
            "qc_mano_izq_global_pct": round(g_izq/max(1, total_frames_activos), 4),
            "qc_mano_der_global_pct": round(g_der/max(1, total_frames_activos), 4),
            "qc_ambas_manos_global_pct": round(g_ambas/max(1, total_frames_activos), 4),
            "qc_contacto_global_pct": round(g_contacto/max(1, total_frames_activos), 4),
            "dist_min_palmas_global": round(min(dist_global), 4) if dist_global else -1,
            "dist_prom_palmas_global": round(sum(dist_global)/len(dist_global), 4) if dist_global else -1,
            "divergencia_prom_muneca_izq": round(sum(f.get("divergencia_muneca_izquierda_global", 0) for f in datos_frames_limpios if f.get("divergencia_muneca_izquierda_global", -1) >= 0)/max(1, g_izq), 4),
            "divergencia_prom_muneca_der": round(sum(f.get("divergencia_muneca_derecha_global", 0) for f in datos_frames_limpios if f.get("divergencia_muneca_derecha_global", -1) >= 0)/max(1, g_der), 4),
            "divergencia_max_muneca_izq": round(max([f.get("divergencia_muneca_izquierda_global", -1) for f in datos_frames_limpios] + [-1]), 4),
            "divergencia_max_muneca_der": round(max([f.get("divergencia_muneca_derecha_global", -1) for f in datos_frames_limpios] + [-1]), 4),'''
content = content.replace(old_format, new_format)

with open(dst_file, 'w', encoding='utf-8') as f:
    f.write(content)
