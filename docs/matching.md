# Algoritmo de pieza exacta

El objetivo es elegir **la misma grabación** que el usuario tenía, no una canción con el
mismo nombre. El motor vive en `liberte/matching.py` y es código puro: recibe la canción de
origen y una lista de candidatas, y devuelve la elegida, su confianza y los motivos.

## 1. Candidatas (`finder.py`)

Las consultas se lanzan en orden y se para en cuanto hay una candidata de confianza alta
en el álbum original:

| Orden | Consulta | Tipo | Notas |
|---|---|---|---|
| 1 | El ISRC | canciones | Solo el primer resultado se marca como acierto de ISRC |
| 2 | `{artista} {título limpio}` | canciones | |
| 3 | `{título} {artista} {álbum}` | canciones | Saca la edición original frente a recopilatorios |
| 4 | `{artista} {título}` | vídeos | Último recurso; nunca pasa de confianza baja |

El **título limpio** quita sufijos como `- Remastered 2011`, `(feat. X)` o
`- As featured in…` (`textnorm.clean_title`).

Antes de buscar, el ISRC se resuelve en Deezer (y en MusicBrainz si el álbum de origen es
un recopilatorio) para conocer el álbum original de la grabación. Ese álbum cuenta como
«mismo álbum» al ordenar.

## 2. Filtros duros

Una candidata que falla cualquiera de los tres primeros se **rechaza**: nunca se elige
sola y solo aparece como alternativa en la revisión.

| Filtro | Regla |
|---|---|
| Artista | Algún artista de origen coincide con el **nombre completo** de alguno de la candidata. Se ignoran acentos, mayúsculas, espacios, `&`/`and` y artículos iniciales. «Queen» no coincide con «Queen Latifah» ni con «Lullaby Versions of Queen». Un nombre abreviado («Cristian» por «Cristian Castro») solo vale si además coincide el álbum o el ISRC |
| Título base | Igual tras limpiar sufijos. Se admite la variante sin paréntesis, sin artículo inicial o como parte de un título bilingüe |
| Versión | La candidata no puede tener categorías de versión que el original no tenga. Se buscan en **título, álbum e intérprete** |
| Duración | Diferencia de hasta 5 s. Si se supera, la candidata queda **en duda** |

### Categorías de versión

Las palabras se agrupan por categorías para que los sinónimos se comparen entre sí:
en vivo, karaoke, instrumental, cover o tributo, acústica, demo, remix, mezcla, mashup,
acelerada o ralentizada, vídeo o lyric, versión, edición, extendida, regrabación, orquestal,
piano, 8-bit o nana, sesión y comentario.

- Las frases neutras se ignoran: «Album Version», «2009 Remastered Version», «Deluxe Version».
- Si el **título de origen** indica una versión fuerte («- Live», «- Acoustic»), la candidata
  debe indicarla también. Si no lo hace pero la duración coincide en 3 s, queda en duda.
- «Remaster» no es una categoría: se considera la misma grabación.

## 3. Orden entre candidatas

| Señal | Puntos |
|---|---:|
| Mismo álbum | +40 |
| Álbum similar | +30 |
| Recopilatorio cuando el original no lo es | −25 |
| Acierto de ISRC | +20 |
| Título exacto / laxo | +15 / +5 |
| Coincide el artista principal | +10 |
| Coincide la marca de explícita | ±5 |
| Diferencia de duración | −4 por segundo |
| Vídeo oficial / subido por un usuario | −30 / −45 |

Primero se ordena por estado (válida, en duda, rechazada) y después por puntos.

## 4. Confianza

| Nivel | Condición | Qué pasa |
|---|---|---|
| **Exacta** | Pasa los filtros, es audio de álbum, la duración difiere en 3 s o menos y hay una prueba fuerte: ISRC, mismo álbum, o título exacto con artista principal y 2 s o menos | Entra sola |
| **Probable** | Pasa los filtros, pero sin esa prueba fuerte o con 3 a 5 s de diferencia. Con ISRC y mismo álbum se tolera hasta 10 s | Entra sola |
| **Dudosa** | Artista, título y versión correctos, pero la duración no cuadra, falta una etiqueta de versión o no es audio de álbum | Solo si el usuario la confirma |
| **No encontrada** | Ninguna candidata pasa artista, título y versión | No se elige; se muestran alternativas |

## 5. Códigos de motivo

Cada candidata lleva una lista de códigos que la interfaz traduce a etiquetas:

| Código | Significado |
|---|---|
| `isrc` | Fue el primer resultado al buscar el ISRC |
| `album_same`, `album_similar`, `album_diff`, `compilation` | Relación con el álbum de origen |
| `artist_mismatch`, `artist_alias` | Artista distinto o nombre abreviado aceptado |
| `title_mismatch` | Otra canción |
| `version_new:<categoría>` | Tiene una versión que el original no tiene |
| `version_missing:<categoría>` | El original indica una versión que la candidata no indica |
| `duration_off` | Duración fuera de tolerancia |
| `not_album_audio` + `official_video` o `user_upload` | No es audio de álbum |

## Cómo añadir una regla

1. Escribe primero un test en `tests/test_regression.py` con el caso real.
2. Cambia `textnorm.py` o `matching.py`.
3. Ejecuta `make eval` y compara con la medición anterior: una regla nueva no debe
   convertir aciertos en dudas sin motivo. Con `eval/debug.py <índice>` se ve por qué se
   acepta o rechaza cada candidata de una canción.
