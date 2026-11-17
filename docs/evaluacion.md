# Evaluación de precisión

Cada cambio en el motor se mide contra una playlist real antes de darlo por bueno.

## Datos

Los datos de evaluación son personales y **no están en el repositorio** (`eval/data/` está
en `.gitignore`). Para medir necesitas dos archivos:

| Archivo | Qué es |
|---|---|
| `eval/data/Playlist.csv` | Export de Exportify de una playlist |
| `eval/data/matches.json` | Resultado de referencia: una entrada por canción con `label`, `id`, `yt`, `album`, `dur`, `sdur`, `salbum` |

`matches.json` se genera con el prototipo:

```bash
cd prototype && ../.venv/bin/python match.py
```

## Ejecución

```bash
.venv/bin/python eval/run_eval.py              # usa la caché; va a la red solo si falta algo
.venv/bin/python eval/run_eval.py --offline    # determinista: falla si falta algo en la caché
.venv/bin/python eval/run_eval.py --baseline   # mide también el prototipo (antes y después)
.venv/bin/python eval/run_eval.py -v           # lista las canciones con diferencias
.venv/bin/python eval/debug.py 454 806         # explica una canción concreta por su índice
```

La primera ejecución graba las respuestas de búsqueda en `eval/search_cache.sqlite`
(unos minutos para 800 canciones). A partir de ahí la medición es offline y repetible.

## Qué se mide

**Contra la referencia.** Mismo vídeo, grabación equivalente (mismo título y duración en
otro álbum) o distinto. La referencia es la salida del prototipo y contiene errores, así
que «distinto» no significa «peor»: por eso existe el segundo grupo.

**Violaciones objetivas.** Se calculan sobre la canción elegida, sin depender de la referencia:

| Métrica | Significado |
|---|---|
| `obj_artista_distinto` | El artista no coincide |
| `obj_titulo_distinto` | Es otra canción |
| `obj_version_distinta` | Tiene o le falta una categoría de versión |
| `obj_duracion_fuera_5s` | Difiere en más de 5 s |
| `obj_no_audio_album` | Es un vídeo, no el audio del álbum |
| `obj_elecciones_limpias` | Elecciones sin ninguna de las anteriores |

**Calibración de la confianza.** Para cada nivel, cuántas elecciones hay y cuántas están
limpias. El objetivo es que todas las exactas lo estén.

## Resultados actuales

Playlist de 813 canciones (811 buscables):

| | Prototipo | Liberté |
|---|---:|---:|
| Con elección automática o propuesta | 811 | 806 |
| Artista distinto | 24 | 0 |
| Versión distinta | 16 | 1 |
| Duración fuera de ±5 s | 27 | 17 |
| No es audio de álbum | 4 | 5 |
| Elecciones limpias | 762 | 786 |

| Confianza | Canciones | Limpias |
|---|---:|---:|
| Exacta | 768 | 768 |
| Probable | 22 | 18 |
| Dudosa | 16 | 0 |
| No encontrada | 7 | – |

Las 4 probables no limpias difieren entre 5 y 10 s, con ISRC y álbum coincidentes.
Las dudosas nunca entran sin confirmación. El resumen numérico está en `eval/results.json`.

## Límites de la medición

- Es una sola playlist, con mucho rock en español e inglés. Otros géneros pueden
  comportarse distinto.
- Las métricas comprueban metadatos, no audio: un cover etiquetado exactamente como el
  original no se detecta.
- El orden de los resultados de búsqueda depende de la región; la caché fija los de una
  ejecución concreta.
