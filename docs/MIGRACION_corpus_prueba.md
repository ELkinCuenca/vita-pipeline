# Migración del corpus: PRUEBA

**Generado:** 2026-09-25T02:18:09+00:00 · **Script:** `vita_pipeline/migrar_corpus.py` (modo prueba: no se ha escrito ni subido nada)

## Resumen

| | Antes | Después | Documento actual |
|---|---:|---:|---:|
| Videos del canal (CSV) | 5,679 | 5,679 | — |
| Videos distintos en el corpus | 4,964 | 4,964 | — |
| Archivos | 4,997 | 4,964 | 4,997 |
| Glosas base | 4,634 | 4,637 | 4,634 |
| Glosas base con variantes | 328 | 298 | — |
| ALTA | 4,171 (83.5 %) | 4,142 (83.4 %) | 83.5 % |
| MEDIA | 748 (15.0 %) | 744 (15.0 %) | — |
| BAJA | 77 (1.5 %) | 77 (1.6 %) | — |
| RECHAZAR | 1 (0.0 %) | 1 (0.0 %) | — |

- Etapa 1 (un archivo por video): **33 archivos salen del índice** en 33 glosas.
- Etapa 2 (Ñ -> NY): **90 archivos** cambian de nombre y de `metadata.glosa`; se separan 3 glosas fusionadas: ANO, CANA, SONAR.
- Mismo video en glosas **distintas** (no se toca, para revisar): 0.
- Archivos sin fila en el CSV del canal: 0.
- Objetos nuevos a subir: 90 (9.2 MB comprimidos). Nombres que dejan de estar en el índice: 123 (sus objetos pueden quedarse en el bucket).

## Etapa 1: un archivo por video

Se conserva el que Unity elegiría (calidad, cobertura de cualquier mano, de ambas, hueco, frames). Si todo empata, como en dos procesamientos idénticos del mismo video, el de nombre menor.

| Glosa | Video | Se conserva | Se quita |
|---|---|---|---|
| `AMAZONAS` | [tfoxst-wt3k](https://www.youtube.com/watch?v=tfoxst-wt3k) | `AMAZONAS` (ALTA, manos 100 %, ambas 88 %) | `AMAZONAS_VAR02` (ALTA, manos 100 %, ambas 88 %) |
| `ANFIBIO` | [SU97hJUBwAs](https://www.youtube.com/watch?v=SU97hJUBwAs) | `ANFIBIO` (ALTA, manos 100 %, ambas 74 %) | `ANFIBIO_VAR02` (ALTA, manos 100 %, ambas 74 %) |
| `BENEFICIO` | [ugv3-qTMWF4](https://www.youtube.com/watch?v=ugv3-qTMWF4) | `BENEFICIO` (ALTA, manos 100 %, ambas 74 %) | `BENEFICIO_VAR02` (ALTA, manos 100 %, ambas 74 %) |
| `BOLIVAR` | [swOav7EzL_g](https://www.youtube.com/watch?v=swOav7EzL_g) | `BOLIVAR` (ALTA, manos 100 %, ambas 80 %) | `BOLIVAR_VAR02` (ALTA, manos 100 %, ambas 80 %) |
| `CAPITAL` | [Opj7IWyU8nw](https://www.youtube.com/watch?v=Opj7IWyU8nw) | `CAPITAL_VAR02` (ALTA, manos 100 %, ambas 90 %) | `CAPITAL_VAR03` (ALTA, manos 100 %, ambas 90 %) |
| `CAPITULO` | [s5kjKI_8IfY](https://www.youtube.com/watch?v=s5kjKI_8IfY) | `CAPITULO` (ALTA, manos 100 %, ambas 79 %) | `CAPITULO_VAR02` (ALTA, manos 100 %, ambas 79 %) |
| `CARPETA` | [PYLMy3DyBXo](https://www.youtube.com/watch?v=PYLMy3DyBXo) | `CARPETA` (ALTA, manos 100 %, ambas 100 %) | `CARPETA_VAR02` (ALTA, manos 100 %, ambas 100 %) |
| `CERTIFICADO_DE_DEPOSITO` | [A-MFD8Mhe1Y](https://www.youtube.com/watch?v=A-MFD8Mhe1Y) | `CERTIFICADO_DE_DEPOSITO` (ALTA, manos 100 %, ambas 83 %) | `CERTIFICADO_DE_DEPOSITO_VAR02` (ALTA, manos 100 %, ambas 83 %) |
| `CUADERNO` | [we_0ixb7kw0](https://www.youtube.com/watch?v=we_0ixb7kw0) | `CUADERNO` (ALTA, manos 100 %, ambas 98 %) | `CUADERNO_VAR02` (ALTA, manos 100 %, ambas 98 %) |
| `DISCIPULO` | [CwefjlTuwrE](https://www.youtube.com/watch?v=CwefjlTuwrE) | `DISCIPULO` (ALTA, manos 100 %, ambas 86 %) | `DISCIPULO_VAR02` (ALTA, manos 100 %, ambas 86 %) |
| `DISTANCIAMIENTO` | [hTUVhSDVKQ0](https://www.youtube.com/watch?v=hTUVhSDVKQ0) | `DISTANCIAMIENTO` (MEDIA, manos 100 %, ambas 60 %) | `DISTANCIAMIENTO_VAR02` (MEDIA, manos 100 %, ambas 60 %) |
| `ESPIRITU` | [xn6sl0dbmGs](https://www.youtube.com/watch?v=xn6sl0dbmGs) | `ESPIRITU_VAR02` (ALTA, manos 100 %, ambas 95 %) | `ESPIRITU_VAR03` (ALTA, manos 100 %, ambas 95 %) |
| `EXAGERAR` | [MKqd7EN5nhk](https://www.youtube.com/watch?v=MKqd7EN5nhk) | `EXAGERAR` (ALTA, manos 100 %, ambas 91 %) | `EXAGERAR_VAR02` (ALTA, manos 100 %, ambas 91 %) |
| `FUERA` | [Ks8OjBiWL-k](https://www.youtube.com/watch?v=Ks8OjBiWL-k) | `FUERA` (ALTA, manos 100 %, ambas 0 %) | `FUERA_VAR03` (ALTA, manos 100 %, ambas 0 %) |
| `GOMA` | [wD94ZQbXHgY](https://www.youtube.com/watch?v=wD94ZQbXHgY) | `GOMA` (ALTA, manos 100 %, ambas 84 %) | `GOMA_VAR03` (ALTA, manos 100 %, ambas 84 %) |
| `HABIL` | [qVrEk6s3bgQ](https://www.youtube.com/watch?v=qVrEk6s3bgQ) | `HABIL` (ALTA, manos 100 %, ambas 87 %) | `HABIL_VAR02` (ALTA, manos 100 %, ambas 87 %) |
| `INCREPAR` | [eYwwFB4myOA](https://www.youtube.com/watch?v=eYwwFB4myOA) | `INCREPAR` (MEDIA, manos 82 %, ambas 51 %) | `INCREPAR_VAR02` (MEDIA, manos 82 %, ambas 51 %) |
| `INGENIERO` | [2s6GujNmbOs](https://www.youtube.com/watch?v=2s6GujNmbOs) | `INGENIERO_VAR02` (ALTA, manos 100 %, ambas 88 %) | `INGENIERO_VAR03` (ALTA, manos 100 %, ambas 88 %) |
| `JEFATURA` | [PY1vlwLKrRQ](https://www.youtube.com/watch?v=PY1vlwLKrRQ) | `JEFATURA` (MEDIA, manos 90 %, ambas 82 %) | `JEFATURA_VAR02` (MEDIA, manos 90 %, ambas 82 %) |
| `JUEGO_DE_DESTREZA` | [s6HiZNIaumI](https://www.youtube.com/watch?v=s6HiZNIaumI) | `JUEGO_DE_DESTREZA` (ALTA, manos 100 %, ambas 95 %) | `JUEGO_DE_DESTREZA_VAR02` (ALTA, manos 100 %, ambas 95 %) |
| `KARATE` | [G8dFJwjWAsc](https://www.youtube.com/watch?v=G8dFJwjWAsc) | `KARATE` (ALTA, manos 100 %, ambas 64 %) | `KARATE_VAR02` (ALTA, manos 100 %, ambas 64 %) |
| `LOJA1` | [xbtTSudrNDk](https://www.youtube.com/watch?v=xbtTSudrNDk) | `LOJA1` (ALTA, manos 100 %, ambas 90 %) | `LOJA1_VAR02` (ALTA, manos 100 %, ambas 90 %) |
| `MADRUGADA` | [1JagW0MsKnA](https://www.youtube.com/watch?v=1JagW0MsKnA) | `MADRUGADA` (MEDIA, manos 98 %, ambas 49 %) | `MADRUGADA_VAR02` (MEDIA, manos 98 %, ambas 49 %) |
| `MATRICULA` | [dxE1pf9I4Sc](https://www.youtube.com/watch?v=dxE1pf9I4Sc) | `MATRICULA` (ALTA, manos 100 %, ambas 60 %) | `MATRICULA_VAR02` (ALTA, manos 100 %, ambas 60 %) |
| `NINA` | [unbYI4TrIYU](https://www.youtube.com/watch?v=unbYI4TrIYU) | `NINA_VAR03` (ALTA, manos 100 %, ambas 0 %) | `NINA_VAR04` (ALTA, manos 100 %, ambas 0 %) |
| `ORACION` | [0uDpcjP24k4](https://www.youtube.com/watch?v=0uDpcjP24k4) | `ORACION` (ALTA, manos 100 %, ambas 82 %) | `ORACION_VAR02` (ALTA, manos 100 %, ambas 82 %) |
| `PERIODICO` | [yfgYLfcq8Zw](https://www.youtube.com/watch?v=yfgYLfcq8Zw) | `PERIODICO` (ALTA, manos 100 %, ambas 97 %) | `PERIODICO_VAR02` (ALTA, manos 100 %, ambas 97 %) |
| `PRODUCIR` | [mIRAIeNUn08](https://www.youtube.com/watch?v=mIRAIeNUn08) | `PRODUCIR` (ALTA, manos 100 %, ambas 79 %) | `PRODUCIR_VAR02` (ALTA, manos 100 %, ambas 79 %) |
| `PROFESORES` | [nMhIR216axQ](https://www.youtube.com/watch?v=nMhIR216axQ) | `PROFESORES` (ALTA, manos 100 %, ambas 100 %) | `PROFESORES_VAR02` (ALTA, manos 100 %, ambas 100 %) |
| `RASPON` | [p_UvbuTg4aI](https://www.youtube.com/watch?v=p_UvbuTg4aI) | `RASPON` (ALTA, manos 100 %, ambas 95 %) | `RASPON_VAR02` (ALTA, manos 100 %, ambas 95 %) |
| `ROTULO` | [3AsLOuqCft8](https://www.youtube.com/watch?v=3AsLOuqCft8) | `ROTULO` (ALTA, manos 100 %, ambas 91 %) | `ROTULO_VAR02` (ALTA, manos 100 %, ambas 91 %) |
| `SECUENCIA` | [gvXMomIKSL0](https://www.youtube.com/watch?v=gvXMomIKSL0) | `SECUENCIA` (ALTA, manos 100 %, ambas 94 %) | `SECUENCIA_VAR02` (ALTA, manos 100 %, ambas 94 %) |
| `VENENOSO` | [GnihCu14Tbc](https://www.youtube.com/watch?v=GnihCu14Tbc) | `VENENOSO` (ALTA, manos 100 %, ambas 88 %) | `VENENOSO_VAR02` (ALTA, manos 100 %, ambas 88 %) |

## Etapa 2: Ñ -> NY

| Archivo actual | Archivo nuevo | Glosa del video | Título | `metadata.glosa` | sha256 nuevo |
|---|---|---|---|---|---|
| `ACOMPANAR` | `ACOMPANYAR` | ACOMPAÑAR | ACOMPAÑAR | `ACOMPANAR` -> `ACOMPANYAR` | `cbeb605e3552aeb1` |
| `ALBANIL` | `ALBANYIL` | ALBAÑIL | ALBAÑIL | `ALBANIL` -> `ALBANYIL` | `cd3cad56502f5d2c` |
| `ALINAR` | `ALINYAR` | ALIÑAR | ALIÑAR | `ALINAR` -> `ALINYAR` | `15f81a1732d154a6` |
| `ALINO` | `ALINYO` | ALIÑO | ALIÑO | `ALINO` -> `ALINYO` | `ded5e39fc196a780` |
| `ANADIR` | `ANYADIR` | AÑADIR | AÑADIR | `ANADIR` -> `ANYADIR` | `98a624d34f56e40b` |
| `ANO_VAR02` | `ANYO` | AÑO | AÑO | `ANO` -> `ANYO` | `cb3b0fceb386e343` |
| `ARANA` | `ARANYA` | ARAÑA | ARAÑA | `ARANA` -> `ARANYA` | `1c5036024979eb44` |
| `BANAR` | `BANYAR` | BAÑAR | BAÑAR | `BANAR` -> `BANYAR` | `b7a7710effb856db` |
| `BANO` | `BANYO` | BAÑO | BAÑO | `BANO` -> `BANYO` | `2562433aa85eb83e` |
| `BANO_VAR02` | `BANYO_VAR02` | BAÑO | BAÑO | `BANO` -> `BANYO_VAR02` | `cab6eab488660c38` |
| `CANAR` | `CANYAR` | CAÑAR | CAÑAR | `CANAR` -> `CANYAR` | `1b56c855f663d635` |
| `CANA_VAR02` | `CANYA` | CAÑA | CAÑA | `CANA` -> `CANYA` | `7715a4057ea3d82c` |
| `CANON_VAR02` | `CANYON` | CAÑÓN | CAÑÓN | `CANON` -> `CANYON` | `1987760830b4c1e6` |
| `CARINOSO` | `CARINYOSO` | CARIÑOSO | Cariñoso, a | `CARINOSO` -> `CARINYOSO` | `a578d6cbff1cbb90` |
| `CASTANO` | `CASTANYO` | CASTAÑO | CASTAÑO | `CASTANO` -> `CASTANYO` | `05691bde399af73f` |
| `CASTANUELA` | `CASTANYUELA` | CASTAÑUELA | CASTAÑUELA | `CASTANUELA` -> `CASTANYUELA` | `1bd72fa219a4453e` |
| `CHAMPINON` | `CHAMPINYON` | CHAMPIÑÓN | CHAMPIÑÓN | `CHAMPINON` -> `CHAMPINYON` | `befe003c998f0029` |
| `CIGUENA` | `CIGUENYA` | CIGÜEÑA | Cigüeña | `CIGUENA` -> `CIGUENYA` | `564ab77a80ff9a18` |
| `COMERSE_LAS_UNAS` | `COMERSE_LAS_UNYAS` | COMERSE LAS UÑAS | COMERSE LAS UÑAS | `COMERSE_LAS_UNAS` -> `COMERSE_LAS_UNYAS` | `8f27fc2c502f84a7` |
| `COMPANERA` | `COMPANYERA` | COMPAÑERA | COMPAÑERA | `COMPANERA` -> `COMPANYERA` | `feb4da4877f1360d` |
| `COMPANERO` | `COMPANYERO` | COMPAÑERO | COMPAÑERO A | `COMPANERO` -> `COMPANYERO` | `3a53517c807b6182` |
| `CUMPLEANOS` | `CUMPLEANYOS` | CUMPLEAÑOS | CUMPLEAÑOS | `CUMPLEANOS` -> `CUMPLEANYOS` | `002f82c564a3f304` |
| `CUNADO` | `CUNYADO` | CUÑADO | CUÑADO | `CUNADO` -> `CUNYADO` | `6f9b37c6ed1f2a8d` |
| `DANADO` | `DANYADO` | DAÑADO | DAÑADO A | `DANADO` -> `DANYADO` | `40bd1b58b214b02d` |
| `DANAR` | `DANYAR` | DAÑAR | DAÑAR | `DANAR` -> `DANYAR` | `1c6ef72823e5dffa` |
| `DISENADOR_A_GRAFICO` | `DISENYADOR_A_GRAFICO` | DISEÑADOR A GRAFICO | DISEÑADOR A GRAFICO A | `DISENADOR_A_GRAFICO` -> `DISENYADOR_A_GRAFICO` | `cc477a4990691928` |
| `DISENAR` | `DISENYAR` | DISEÑAR | Diseñar | `DISENAR` -> `DISENYAR` | `fd07c27131083e60` |
| `DISENO` | `DISENYO` | DISEÑO | Diseño | `DISENO` -> `DISENYO` | `40a0d6e99004832e` |
| `DISENO_GRAFICO` | `DISENYO_GRAFICO` | DISEÑO GRÁFICO | DISEÑO GRÁFICO | `DISENO_GRAFICO` -> `DISENYO_GRAFICO` | `9f1090ad2a4d7012` |
| `DUENO` | `DUENYO` | DUEÑO | DUEÑO A | `DUENO` -> `DUENYO` | `7ceb95f7d70b85df` |
| `ENGANO_ENGANAR_VAR02` | `ENGANYO_ENGANYAR` | ENGAÑO ENGAÑAR | ENGAÑO ENGAÑAR | `ENGANO_ENGANAR` -> `ENGANYO_ENGANYAR` | `ec10c3cf445ecbbe` |
| `ENSENAR_VAR02` | `ENSENYAR` | ENSEÑAR | ENSEÑAR | `ENSENAR` -> `ENSENYAR` | `032ac4557a4ca775` |
| `EN_LA_MANANA` | `EN_LA_MANYANA` | EN LA MAÑANA | EN LA MAÑANA | `EN_LA_MANANA` -> `EN_LA_MANYANA` | `38f3d7ff3c5d3f4d` |
| `ESMALTE_DE_UNAS` | `ESMALTE_DE_UNYAS` | ESMALTE DE UÑAS | ESMALTE DE UÑAS | `ESMALTE_DE_UNAS` -> `ESMALTE_DE_UNYAS` | `2d0b9387a173f7f9` |
| `ESPANA` | `ESPANYA` | ESPAÑA | ESPAÑA | `ESPANA` -> `ESPANYA` | `8744bbaa22e6d049` |
| `ESPANOL` | `ESPANYOL` | ESPAÑOL | Español | `ESPANOL` -> `ESPANYOL` | `7d65353150d196b5` |
| `ESTRENIDO` | `ESTRENYIDO` | ESTREÑIDO | ESTREÑIDO A | `ESTRENIDO` -> `ESTRENYIDO` | `c09180bc2716550a` |
| `ESTRENIMIENTO_VAR02` | `ESTRENYIMIENTO` | ESTREÑIMIENTO | ESTREÑIMIENTO | `ESTRENIMIENTO` -> `ESTRENYIMIENTO` | `ba78406fa241038d` |
| `EXTRANAR_VAR02` | `EXTRANYAR` | EXTRAÑAR | EXTRAÑAR | `EXTRANAR` -> `EXTRANYAR` | `ba806003ec19fd12` |
| `GRAN_BRETANA` | `GRAN_BRETANYA` | GRAN BRETAÑA | GRAN BRETAÑA | `GRAN_BRETANA` -> `GRAN_BRETANYA` | `e613aa03da1fc74c` |
| `GRUNIR` | `GRUNYIR` | GRUÑIR | GRUÑIR | `GRUNIR` -> `GRUNYIR` | `f928068fab72e80d` |
| `GRUNON` | `GRUNYON` | GRUÑON | GRUÑON | `GRUNON` -> `GRUNYON` | `d687a6c68d2e0241` |
| `GRUNONA` | `GRUNYONA` | GRUÑONA | GRUÑONA | `GRUNONA` -> `GRUNYONA` | `0608dcece168fd66` |
| `LIMA_DE_UNAS` | `LIMA_DE_UNYAS` | LIMA DE UÑAS | LIMA DE UÑAS | `LIMA_DE_UNAS` -> `LIMA_DE_UNYAS` | `c0cc45ec92218eb8` |
| `MANANA` | `MANYANA` | MAÑANA | MAÑANA | `MANANA` -> `MANYANA` | `86d2be46dceef07b` |
| `MAQUENO` | `MAQUENYO` | MAQUEÑO | MAQUEÑO | `MAQUENO` -> `MAQUENYO` | `7cb59026702f9c30` |
| `MIGRANA` | `MIGRANYA` | MIGRAÑA | MIGRAÑA | `MIGRANA` -> `MIGRANYA` | `bad6f5944ed6fdaf` |
| `MONO_ARANA` | `MONO_ARANYA` | MONO ARAÑA | MONO ARAÑA | `MONO_ARANA` -> `MONO_ARANYA` | `f38121143100290f` |
| `MUNECA` | `MUNYECA` | MUÑECA | MUÑECA | `MUNECA` -> `MUNYECA` | `f9ddd70ac2172108` |
| `MUNECA_VAR02` | `MUNYECA_VAR02` | MUÑECA | MUÑECA | `MUNECA` -> `MUNYECA_VAR02` | `b5b4c59852bd4c31` |
| `MUNEQUERA_Y_CINTILLO` | `MUNYEQUERA_Y_CINTILLO` | MUÑEQUERA Y CINTILLO | Muñequera y cintillo | `MUNEQUERA_Y_CINTILLO` -> `MUNYEQUERA_Y_CINTILLO` | `f8d2c057c3d645d3` |
| `NAVIDENO` | `NAVIDENYO` | NAVIDEÑO | NAVIDEÑO A | `NAVIDENO` -> `NAVIDENYO` | `f0475c2b8058a596` |
| `NINA` | `NINYA` | NIÑA | 086 NIÑA | `NINA` -> `NINYA` | `1a6a947f653b32f4` |
| `NINA_VAR02` | `NINYA_VAR02` | NIÑA | NIÑA | `NINA` -> `NINYA_VAR02` | `ee2c22913c283c63` |
| `NINA_VAR03` | `NINYA_VAR03` | NIÑA | NIÑA | `NINA` -> `NINYA_VAR03` | `b01ceb330dd195a3` |
| `NINO` | `NINYO` | NIÑO | 087 NIÑO | `NINO` -> `NINYO` | `884343d423c024fa` |
| `NINO_VAR02` | `NINYO_VAR02` | NIÑO | NIÑO | `NINO` -> `NINYO_VAR02` | `3e734b067c39d3ee` |
| `NINO_VAR03` | `NINYO_VAR03` | NIÑO | NIÑO | `NINO` -> `NINYO_VAR03` | `560717a69d3439f1` |
| `OTONO` | `OTONYO` | OTOÑO | OTOÑO | `OTONO` -> `OTONYO` | `392d864d331a4c0c` |
| `PANAL` | `PANYAL` | PAÑAL | PAÑAL | `PANAL` -> `PANYAL` | `7e6ef3b1bf805396` |
| `PANO` | `PANYO` | PAÑO | PAÑO | `PANO` -> `PANYO` | `e2bc36247b7eca3f` |
| `PANOLETA` | `PANYOLETA` | PAÑOLETA | Pañoleta | `PANOLETA` -> `PANYOLETA` | `b50bfbcb2158e938` |
| `PANO_VAR02` | `PANYO_VAR02` | PAÑO | Paño | `PANO` -> `PANYO_VAR02` | `54819f287c1de5db` |
| `PANUELO` | `PANYUELO` | PAÑUELO | PAÑUELO | `PANUELO` -> `PANYUELO` | `0651f8affd528505` |
| `PEQUENO` | `PEQUENYO` | PEQUEÑO | PEQUEÑO A | `PEQUENO` -> `PEQUENYO` | `74f4866785c9f7c2` |
| `PESTANA` | `PESTANYA` | PESTAÑA | Pestaña | `PESTANA` -> `PESTANYA` | `43c7ac559ea606b1` |
| `PESTANAS` | `PESTANYAS` | PESTAÑAS | PESTAÑAS | `PESTANAS` -> `PESTANYAS` | `f816b6a609958a65` |
| `PINA` | `PINYA` | PIÑA | PIÑA | `PINA` -> `PINYA` | `77cb7e3137860114` |
| `PINATA` | `PINYATA` | PIÑATA | PIÑATA | `PINATA` -> `PINYATA` | `beef7f927231ff51` |
| `PINATA_VAR02` | `PINYATA_VAR02` | PIÑATA | PIÑATA | `PINATA` -> `PINYATA_VAR02` | `f7f96c2ae0c60d47` |
| `PIRANA` | `PIRANYA` | PIRAÑA | PIRAÑA | `PIRANA` -> `PIRANYA` | `b6067e3de112f2e0` |
| `POR_LA_MANANA` | `POR_LA_MANYANA` | POR LA MAÑANA | POR LA MAÑANA | `POR_LA_MANANA` -> `POR_LA_MANYANA` | `eeb5602861a96529` |
| `RESENA` | `RESENYA` | RESEÑA | RESEÑA | `RESENA` -> `RESENYA` | `9a68f1c3e8a75e72` |
| `RESENAR` | `RESENYAR` | RESEÑAR | RESEÑAR | `RESENAR` -> `RESENYAR` | `e95c52ec4d1c8934` |
| `RINON` | `RINYON` | RIÑON | RIÑON | `RINON` -> `RINYON` | `bf99cb6e381fba3e` |
| `RISUENA` | `RISUENYA` | RISUEÑA | RISUEÑA | `RISUENA` -> `RISUENYA` | `cbfc64ee54e02ace` |
| `RISUENO_VAR02` | `RISUENYO` | RISUEÑO | RISUEÑO | `RISUENO` -> `RISUENYO` | `02dbceae5e223ea5` |
| `SENOR` | `SENYOR` | SEÑOR | SEÑOR | `SENOR` -> `SENYOR` | `9c96c9e741f476ca` |
| `SENORA` | `SENYORA` | SEÑORA | SEÑORA | `SENORA` -> `SENYORA` | `efb94c21dfe0b004` |
| `SENORITA` | `SENYORITA` | SEÑORITA | SEÑORITA | `SENORITA` -> `SENYORITA` | `d5fcdfc252b655dc` |
| `SONAR_VAR02` | `SONYAR` | SOÑAR | SOÑAR | `SONAR` -> `SONYAR` | `b1fc2f07e3c6d672` |
| `SUENO` | `SUENYO` | SUEÑO | SUEÑO | `SUENO` -> `SUENYO` | `0db0085e63dc249f` |
| `SUENO_VAR02` | `SUENYO_VAR02` | SUEÑO | Sueño | `SUENO` -> `SUENYO_VAR02` | `b6eb1c9ecb872de4` |
| `TACANO` | `TACANYO` | TACAÑO | TACAÑO A | `TACANO` -> `TACANYO` | `e8a69a7422298873` |
| `TAMANO` | `TAMANYO` | TAMAÑO | TAMAÑO | `TAMANO` -> `TAMANYO` | `77ef879055f99c85` |
| `TELARANA` | `TELARANYA` | TELARAÑA | TELARAÑA | `TELARANA` -> `TELARANYA` | `ffc6ddeb91ff6abe` |
| `TENIR` | `TENYIR` | TEÑIR | TEÑIR | `TENIR` -> `TENYIR` | `9c1a9ef5a2a8e861` |
| `TINA_DE_BANO` | `TINA_DE_BANYO` | TINA DE BAÑO | TINA DE BAÑO | `TINA_DE_BANO` -> `TINA_DE_BANYO` | `eb0b5268111b8f51` |
| `TOMATE_RINON` | `TOMATE_RINYON` | TOMATE RIÑON | TOMATE RIÑON | `TOMATE_RINON` -> `TOMATE_RINYON` | `8971400e63e33c1c` |
| `UNA` | `UNYA` | UÑA | UÑA | `UNA` -> `UNYA` | `c189e95634c10690` |

## CSV

| CSV | Filas | Filas cuyo GlosaID cambia |
|---|---:|---:|
| `corpus_conadis_clasificado.csv` | 5,679 | 92 |
| `corpus_conadis_unity_relevantes.csv` | 5,026 | 92 |
| `corpus_pair_mode_only.csv` | 776 | 24 |

Ejemplos: `ACOMPANAR` -> `ACOMPANYAR`, `ALBANIL` -> `ALBANYIL`, `ALINAR` -> `ALINYAR`, `ALINO` -> `ALINYO`, `ANADIR` -> `ANYADIR`, `ANO` -> `ANYO`, `ARANA` -> `ARANYA`, `BANAR` -> `BANYAR`, `BANO` -> `BANYO`, `CANA` -> `CANYA`, `CANAR` -> `CANYAR`, `CANON` -> `CANYON`

## Verificaciones hechas

- Cada archivo tiene exactamente un campo `glosa`, `video_id`, `calidad_unity` y las métricas de calidad.
- Ningún nombre nuevo choca con uno que se queda ni con otro nuevo.
- Cada JSON reescrito sigue siendo JSON válido y su `metadata.glosa` es el nombre nuevo; el resto del archivo no cambia.
- El `.gz` de cada archivo reescrito se comprime igual que en `subir_corpus_supabase.py` (nivel 9, mtime 0).
