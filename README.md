# V.I.T.A. — corpus pipeline (MediaPipe)

Corpus-processing component of **V.I.T.A.**, a prototype that turns Spanish text or
transcribed speech into Ecuadorian Sign Language (LSEC) glosses and plays them on a 3D
avatar. This repository contains the scripts that build the kinematic corpus the avatar
plays: they extract MediaPipe landmarks from the reference videos, clean and normalise
them, score their quality and publish the result for the app.

Related repositories: [vita-pln-api](https://github.com/ELkinCuenca/vita-pln-api) (Spanish → gloss
rules and BLEU evaluation) and [vita-app](https://github.com/ELkinCuenca/vita-app) (Flutter app).

This repository is a clean snapshot of the development repository. It has a single commit
and no development history. **It contains code and metadata only: no videos and no motion
records** (see **Data**).

## Contents

| Path | What it is |
|---|---|
| `generador_dataset_vita_v5_7_1_global_contact_pair_preserving_FULL.py` | Generator used for the corpus of the article (V5.7.x): video → per-frame JSON with pose, hands, anchors, contact and quality metrics (`VITA_KEYPOINTS_V5.7.1`). |
| `generador_dataset_vita_v*.py`, `build_*.py` | Earlier generator versions, kept for traceability. |
| `rescoring_calidad_v575.py`, `actualizar_manifiesto_v575.py`, `audit_*.py`, `auditoria_*.py` | Quality re-scoring and audits over already generated records. |
| `ids_glosa.py`, `migrar_corpus.py`, `limpiar_corpus.py` | Gloss ids (one file per video, `Ñ → NY`) and corpus migrations. |
| `subir_corpus_supabase.py`, `generar_indice_corpus.py`, `generar_vocabulario_pln.py` | Publish the corpus (gzip) to Supabase Storage, build its index, and derive `vocabulario.json` for the PLN. |
| `procesar_video_usuario.py`, `worker_local.py`, `encolar_video.py`, `promover_glosa.py`, `probar_lote.py` | Processing of the videos users record in the app (personal signs). |
| `minero_youtube.py`, `tools/descargar_referencias_vita.py` | Catalogue of the public reference videos. |
| `corpus_conadis_*.csv`, `corpus_pair_mode_only.csv`, `enlaces_videos_referencia.csv` | Catalogue of the reference videos: title, gloss, public video id/URL, duration, classification. Metadata only. |
| `analisis/` | Corpus analyses (variant meanings, alphabet orientation, fidelity). Aggregated values and metadata only. |
| `docs/`, `REPORTE_CALIDAD_CORPUS_VITA.*` | Design notes, recording protocol and corpus quality report. Mostly in Spanish. |
| `tools/generar_pausa_deletreo.py` | Builds the `pausa_deletreo.json` asset of the app (see vita-app's README). |

## Requirements

Python 3.11 with `mediapipe`, `opencv-python`, `numpy` and `pandas`; `supabase` and
`python-dotenv` for the publishing scripts; `yt-dlp` for the catalogue tools.

## Configuration

The publishing and processing scripts read a `.env` file. Copy the template and fill in
your own Supabase project:

```bash
cp .env.example .env
```

`.env.example` defines `SUPABASE_URL`, `SUPABASE_BUCKET_CORPUS` (public Storage bucket for
the gloss corpus) and `SUPABASE_SERVICE_KEY` (service-role key: local scripts only, never in
the app). `.env` is ignored by git. Nothing project-specific is hard-coded in the sources;
some scripts keep the original local paths as defaults, which can be overridden with
their command-line options.

## Data

The kinematic corpus (MediaPipe motion records used to animate the avatar) and the videos
of the *Diccionario de Lengua de Señas Ecuatoriana "Gabriel Román"* (CONADIS, 2014) are
**not included** in this or any of the V.I.T.A. repositories, because their redistribution
terms have not been confirmed. They can be requested from the corresponding author
(dcapa4@utmachala.edu.ec).

## License

MIT (see `LICENSE`).

## Citation

Capa Arcentales, D. A., Cuenca Yunga, E. F., Valarezo Pardo, M. R., & Honores Tapia, J. A.
(2027). Design and implementation of V.I.T.A.: A prototype for Ecuadorian Sign Language
gloss generation and 3D avatar playback from text and transcribed speech.
*Informática y Sistemas* (in press).
