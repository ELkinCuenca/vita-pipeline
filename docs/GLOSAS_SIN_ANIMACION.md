# Glosas del PLN sin animación en el corpus

**Fecha:** 2026-09-25 (causas corregidas) · **Rama:** `fix/vocabulario-produccion`

El CSV de vocabulario del PLN (`corpus_conadis_unity_relevantes.csv`) tiene 4.688 GlosaID. **54 no tienen ningún archivo en el corpus** (`_indice.json.gz`). El PLN de producción las devolvía y Unity las saltaba sin avisar, porque en Render no existía el manifiesto que las filtraba.

Desde `vocabulario.json` quedan fuera del vocabulario. Una palabra que antes producía una de estas glosas ahora se rescata a su infinitivo si este existe, o se deletrea.

Aparte se excluye **`NO_SABER`**, que sí tiene animación pero con calidad `RECHAZAR`. Con ella son las 55 glosas que salen del vocabulario.

## Causa

Se revisan **todos los intentos** de cada video en los manifiestos de las corridas V5.7.1 y V5.7.4, no solo el último. Un video cuenta como fallo de descarga únicamente si **ningún** intento llegó a descargarlo. Si alguno lo descargó y MediaPipe falló, la causa es MediaPipe aunque un reintento posterior fallara al descargar. Ninguna glosa se borró del corpus de Unity después de generarse: simplemente nunca produjeron un JSON válido.

> **Corrección (2026-09-25).** La primera versión tomaba solo el estado del último intento y daba 50 por MediaPipe y 4 por descarga. `RONCAR` y `SOPLAR` sí se descargaron y fallaron en MediaPipe; su último intento falló al descargar.

| Causa | Glosas |
|---|---:|
| **Fallo de MediaPipe**: se detectaron manos en menos del 50 % de los frames | 51 |
| **Fallo de MediaPipe**: el video dio muy pocos frames útiles | 1 |
| **Fallo de descarga**: ningún intento pudo descargar el video | 2 |
| **Total** | **54** |

Las de MediaPipe se podrían recuperar con otro video de referencia o mejorando la detección cuando las manos salen del cuadro. Las de descarga, reintentando con cookies de YouTube o verificando si el video sigue disponible.

## Lista

| Glosa | Causa | Detalle | Intentos | URL del video |
|---|---|---|---:|---|
| `DISCULPA` | descarga | sin datos | 3 | https://www.youtube.com/watch?v=e6ekDyQ-C7w |
| `VIOLACION` | descarga | verificación anti-bot de YouTube | 3 | https://www.youtube.com/watch?v=TDsZm_HI6M4 |
| `ADJETIVO` | MediaPipe | manos < 50 % | 4 | https://www.youtube.com/watch?v=0L47tB3xEVU |
| `AFEITADORA` | MediaPipe | manos < 50 % | 4 | https://www.youtube.com/watch?v=24Dh3J_a-Y4 |
| `AJI` | MediaPipe | manos < 50 % | 4 | https://www.youtube.com/watch?v=sLhlsN_MNMs |
| `ALMORZAR` | MediaPipe | manos < 50 % | 4 | https://www.youtube.com/watch?v=eKHfFi49TZk |
| `BORRACHERA` | MediaPipe | manos < 50 % | 4 | https://www.youtube.com/watch?v=rn2GJ3jGT3Q |
| `BROMA_PESADA` | MediaPipe | manos < 50 % | 4 | https://www.youtube.com/watch?v=83LCEUJfUzM |
| `BRONQUITIS` | MediaPipe | manos < 50 % | 5 | https://www.youtube.com/watch?v=FM53jHeuiJU |
| `CANTANTE` | MediaPipe | manos < 50 % | 3 | https://www.youtube.com/watch?v=NFBX686rUHg |
| `CAPTAR` | MediaPipe | manos < 50 % | 3 | https://www.youtube.com/watch?v=lfwwp-hoOxM |
| `CARA` | MediaPipe | manos < 50 % | 3 | https://www.youtube.com/watch?v=l40XBn8N4SQ |
| `CHUPAR` | MediaPipe | manos < 50 % | 3 | https://www.youtube.com/watch?v=YrM0jfxAcFI |
| `CHUPON` | MediaPipe | manos < 50 % | 3 | https://www.youtube.com/watch?v=sHz_YyNFYw0 |
| `COMODO` | MediaPipe | manos < 50 % | 3 | https://www.youtube.com/watch?v=gBhGHcOwviU |
| `CUATRO` | MediaPipe | manos < 50 % | 4 | https://www.youtube.com/watch?v=a2EmVH64dm8 |
| `DESCANSO` | MediaPipe | manos < 50 % | 3 | https://www.youtube.com/watch?v=AY-KLx_r1bY |
| `ELOY_ALFARO` | MediaPipe | manos < 50 % | 3 | https://www.youtube.com/watch?v=jW0xW0S5JQ8 |
| `EMBORRACHARSE` | MediaPipe | manos < 50 % | 3 | https://www.youtube.com/watch?v=oLnDD0gY7mU |
| `ESCONDIDAS` | MediaPipe | manos < 50 % | 3 | https://www.youtube.com/watch?v=9nia6dcD-ak |
| `ESCUPIR` | MediaPipe | manos < 50 % | 3 | https://www.youtube.com/watch?v=2xRQzIeqiJU |
| `ESPALDA` | MediaPipe | manos < 50 % | 4 | https://www.youtube.com/watch?v=LCJKyaOI_R0 |
| `FEMINISMO` | MediaPipe | manos < 50 % | 3 | https://www.youtube.com/watch?v=K4MvwoOdvEk |
| `FERIADO1` | MediaPipe | manos < 50 % | 3 | https://www.youtube.com/watch?v=29eWqW5Hw7M |
| `FIEBRE` | MediaPipe | manos < 50 % | 3 | https://www.youtube.com/watch?v=4tAU4PPtH8s |
| `FRENILLO` | MediaPipe | manos < 50 % | 3 | https://www.youtube.com/watch?v=RfhA1edBzTQ |
| `LADRON` | MediaPipe | manos < 50 % | 3 | https://www.youtube.com/watch?v=FMcnExuyrUs |
| `LEAL` | MediaPipe | manos < 50 % | 3 | https://www.youtube.com/watch?v=tUwUx9eSMDk |
| `LIBIA` | MediaPipe | manos < 50 % | 3 | https://www.youtube.com/watch?v=CJlIE9S7E4I |
| `LORO` | MediaPipe | manos < 50 % | 3 | https://www.youtube.com/watch?v=CeZlwHAwECo |
| `NOTARIA` | MediaPipe | manos < 50 % | 3 | https://www.youtube.com/watch?v=JmPEqv_EKoY |
| `NUEVE` | MediaPipe | manos < 50 % | 4 | https://www.youtube.com/watch?v=wrv2MYlA8bc |
| `PACIENTE` | MediaPipe | manos < 50 % | 3 | https://www.youtube.com/watch?v=_ACfOVjZOC8 |
| `PAPAYA` | MediaPipe | pocos frames | 3 | https://www.youtube.com/watch?v=lI7y3lMZ_8k |
| `PENDEJO` | MediaPipe | manos < 50 % | 3 | https://www.youtube.com/watch?v=fBJ3u5Mlf8g |
| `PERFUME` | MediaPipe | manos < 50 % | 3 | https://www.youtube.com/watch?v=hzqUyx7TFx8 |
| `PROHIBICION` | MediaPipe | manos < 50 % | 3 | https://www.youtube.com/watch?v=MJEnYlCavWM |
| `PUNETE` | MediaPipe | manos < 50 % | 3 | https://www.youtube.com/watch?v=4gBnGdwL1ec |
| `RATON` | MediaPipe | manos < 50 % | 6 | https://www.youtube.com/watch?v=FoZsNnoqPmM |
| `REGIO` | MediaPipe | manos < 50 % | 3 | https://www.youtube.com/watch?v=twGk2JAKydA |
| `RESIDENCIA` | MediaPipe | manos < 50 % | 3 | https://www.youtube.com/watch?v=rxxoUOxDSSQ |
| `RESIDENTE` | MediaPipe | manos < 50 % | 3 | https://www.youtube.com/watch?v=A0nu5mXUALU |
| `RONCAR` | MediaPipe | manos < 50 % | 3 | https://www.youtube.com/watch?v=c6576xMvewI |
| `RUMINAHUI` | MediaPipe | manos < 50 % | 3 | https://www.youtube.com/watch?v=TeeyDKXW07k |
| `SEBASTIAN_DE_BENALCAZAR` | MediaPipe | manos < 50 % | 3 | https://www.youtube.com/watch?v=VMrSUupgNjk |
| `SED` | MediaPipe | manos < 50 % | 4 | https://www.youtube.com/watch?v=qN6ynNN71S8 |
| `SHUAR` | MediaPipe | manos < 50 % | 3 | https://www.youtube.com/watch?v=vs-yDiD7JJA |
| `SOPLAR` | MediaPipe | manos < 50 % | 3 | https://www.youtube.com/watch?v=yCNhlIA6zqk |
| `SUCCIONAR` | MediaPipe | manos < 50 % | 3 | https://www.youtube.com/watch?v=HQpVAuu_qZw |
| `SUDAR` | MediaPipe | manos < 50 % | 3 | https://www.youtube.com/watch?v=zKTxF3VT7eo |
| `TEMOR` | MediaPipe | manos < 50 % | 3 | https://www.youtube.com/watch?v=93macW8QLyU |
| `VEINTE` | MediaPipe | manos < 50 % | 3 | https://www.youtube.com/watch?v=Av7zzNTQEuU |
| `YOYO` | MediaPipe | manos < 50 % | 3 | https://www.youtube.com/watch?v=M6UNV50-XFY |
| `YUGULAR` | MediaPipe | manos < 50 % | 3 | https://www.youtube.com/watch?v=EqXzpQUlPuQ |
