# Handoff: de prototipo spotify2yt a app completa de transferencia de música

> Resumen de la sesión del 2026-11-14 para continuar con otro modelo.
> **Objetivo nuevo:** convertir este prototipo en una app que **cualquiera** pueda usar para transferir su música entre servicios. Lo prioritario es que se elija **la pieza exacta**: la versión de estudio o del álbum que tenía el usuario, nunca un videoclip, karaoke, en vivo, cover, remix, demo, sped up, etc.

---

## 1. Qué se hizo y resultado

- Prototipo CLI en Python: `~/spotify2yt/s2y.py` (~140 líneas).
- Caso real: playlist de Spotify con **813 canciones**, transferida a YouTube Music como la playlist privada "Matts Music". Resultado: **811/813**. Las 2 que faltan son pistas locales de Spotify sin artista (una canción meme) y se descartaron a propósito.
- Para llegar ahí hubo varias iteraciones de matching y algunas correcciones manuales. Está todo en la sección 4; es lo más valioso de este documento.

### Archivos en `~/spotify2yt/`
| Archivo | Qué es |
|---|---|
| `s2y.py` | Script principal: lectura de Spotify (API o CSV), scoring y búsqueda, creación de la playlist |
| `match.py` | Runner por lotes: busca todo y guarda `matches.json` (separa la búsqueda de la creación) |
| `matches.json` | 813 resultados reales con `label, id, yt, album, dur, sdur, salbum`. **Sirve como dataset de evaluación** |
| `match.log` | Log de la última pasada completa |
| `Playlist.csv` | Export de Exportify (813 filas, incluye **ISRC**) |
| `.env`, `.cache`, `browser.json` | **Credenciales del usuario. NO leer, NO copiar, NO subir a git.** |

---

## 2. Hallazgos sobre las plataformas (críticos para el diseño)

### Spotify
- **La Web API en Development Mode exige que el dueño de la app tenga Premium.** Error literal: `403 Active premium subscription required for the owner of the app`. El OAuth funciona, pero luego cualquier llamada a playlists falla.
- Además, las apps en dev mode están limitadas a pocos usuarios de prueba. Para una app pública hace falta **Extended Quota Mode**, cuyos requisitos son difíciles de cumplir para un proyecto personal. Hay que planificarlo o evitarlo.
- **Lo que sí funcionó:** exportar con **Exportify** (exportify.net) a CSV. Formato:
  - Columnas: `Track URI, ISRC, Track Name, Album Name, Artist Name(s), Release Date, Duration (ms), Popularity, Explicit, ...`
  - **Los artistas van separados por `;`**, no por coma. Esto causó un bug: se buscaba con "Gorillaz;Del The Funky Homosapien" como artista.
  - Trae **ISRC**, el identificador único de la grabación y la mejor señal de "pieza exacta" disponible. **No se usó todavía.**
- Los títulos de Spotify traen sufijos que hay que limpiar para buscar: `" - Remastered 2011"`, `" - Remasterizado 2007"`, `" (feat. X)"`, `" - Edit Version"`, `" - As featured in Superman"`.
- Las pistas locales vienen con artista vacío: hay que saltarlas o marcarlas.
- Redirect URI: Spotify ya no acepta `localhost`, hay que usar `http://127.0.0.1:PORT/callback`.

### YouTube / YouTube Music
- **No usar la YouTube Data API v3 para buscar:** la cuota es de 10.000 unidades al día y cada búsqueda cuesta 100, así que solo da para unas 100 canciones diarias.
- Se usó **ytmusicapi**, la API interna de YouTube Music:
  - `search(q, filter="songs")` devuelve sobre todo pistas `videoType == "MUSIC_VIDEO_TYPE_ATV"`. Son los "Art Tracks" de los canales "Artista - Topic", es decir, **el audio del álbum**. Esta es la clave para evitar videoclips.
  - Cada resultado trae `title, artists[], album{name,id}, duration_seconds, videoId, videoType`.
  - **La búsqueda funciona sin autenticación**; solo crear o editar playlists la requiere.
  - `create_playlist(...)` + `add_playlist_items(pl, ids, duplicates=True)` en lotes de 100 funcionó para 811 canciones. Ojo: el orden de los resultados de búsqueda varía con la región y el idioma.
- **Autenticación:** se usó "browser auth" (cabeceras de una petición POST `browse` copiadas de DevTools y pasadas a `browser.json`). Funciona, pero:
  - Es frágil, caduca y no sirve para usuarios normales. Una app pública necesita OAuth (ytmusicapi soporta OAuth con un cliente de Google Cloud de tipo "TVs and Limited Input devices") o un flujo de login guiado.
  - **Problema real que tuvo el usuario:** las cabeceras incluían `x-goog-authuser: 1`, así que la playlist se creó en su **segunda cuenta de Google** y no la encontraba. La app debe **mostrar en qué cuenta o canal se va a crear la playlist** (`get_account_info()`) y pedir confirmación.
  - Chrome DevTools copia las cabeceras en líneas alternas (nombre y valor en líneas separadas, con pseudo-cabeceras `:authority` etc.). Hay que saber parsear ese formato.

---

## 3. Algoritmo de matching actual (en `s2y.py`)

1. **Consulta:** `"{artista_principal} {título_limpio}"`, con `filter="songs"`, top 10.
2. **Respaldos** si ningún resultado supera el umbral:
   - `"{título} {artista} {álbum}"` (songs)
   - `"{artista} {título} audio"` (videos)
3. **Score** de cada candidato:
   - **−100** si el título o el álbum del candidato contienen palabras "malas" que **no** están en el título o álbum original. La comparación es por conjunto de palabras, no un sí/no. Regex con `\b`: `karaoke, instrumental, cover, tribut*, live, en vivo, ao vivo, directo, acoustic, acústico, demo, remix, sped up, slowed, nightcore, 8d, lyric(s), letra, video, clip, version, edit`.
   - **Duración:** −diff si diff ≤ 10 s; −(30+diff) si es mayor.
   - **Artista principal** contenido en los artistas del candidato: +25.
   - **Título:** igual +25, contenido +10, distinto **−80**.
   - **Álbum:** igual +15, contenido +8.
   - **ATV (audio del álbum):** +10.
4. Se acepta el mejor si score > −50.
5. **Normalización:** NFKD sin acentos, minúsculas, solo `[a-z0-9 ]`.

---

## 4. Errores encontrados en el caso real (casos de prueba)

Cada uno se corrigió con una regla. **La app completa debe tener tests de regresión con estos casos.**

| Caso | Qué salió mal | Causa | Arreglo aplicado |
|---|---|---|---|
| Mar de Copas - Un Día Sin Sexo → "Corazón de Acero"; Los Prisioneros - Estrechez de Corazón → "Te Amo"; ~15 casos | **Otra canción del mismo artista** | El título no penalizaba lo suficiente; la duración y el artista compensaban | Título distinto → −80 |
| Soda Stereo - De Música Ligera - **Edit Version** → versión **En vivo** | Se aceptó una versión en vivo | La palabra "version" del original desactivaba todo el filtro (antes era un sí/no) | Comparar **conjuntos** de palabras malas |
| Misma canción → álbum **"Instrumental Karaoke Series: Soda Stereo"** | Karaoke | La palabra estaba en el **álbum**, no en el título | Filtrar también por nombre de álbum |
| Estrechez de Corazón → "(Versión Demo Inédita)" | Demo | "demo" no estaba en la lista; además, "Versión" con tilde no casaba con "version" | Añadir "demo" y normalizar antes del regex |
| Maroon 5 - Animals → "Animals - Maroon 5 \| Hindi Tamil Telugu Mashup" | Mashup de otro artista | Título "contenido" + duración parecida | Se forzó a mano: exigir artista coincidente. **Falta en el código general** |
| Black Sabbath - Iron Man → vídeo "Left Minus Right Audio Channel Mix" | Subida rara de un usuario | Caía en el respaldo de vídeos | Se forzó a mano |
| Blur - Intermission → álbum "Scatter Souled" de otro artista | Mismo título, otro artista | No se exigía artista | Se forzó a mano |
| Boston - Peace of Mind → no encontrada | Falso negativo | Desconocida | Encontrada con consultas extra |
| Teddybears - Punkrocker → "Yours To Keep" | Otra canción | Regresión al cambiar el separador de artistas | Se forzó a mano |
| Gorillaz;Del... - Clint Eastwood → no encontrada | Separador `;` | Parser del CSV | Separar por `;` |
| Simple Minds - All The Things She Said → "Waiwan Mix"; Dave Rodgers - Deja Vu → "1:04 Mix"; Billy Idol - Dancing With Myself → 359 s vs 307 s (recopilatorio) | Edición o mezcla distinta | **La versión exacta no existe en YTM** | Aceptado por el usuario. "mix" no está en la lista negra |

Las correcciones forzadas usaron esta lógica, que debería pasar al algoritmo general:
- Candidatos de 3 consultas × 20 resultados.
- Filtro duro: el artista coincide, el título está contenido y no hay palabras malas nuevas.
- Orden: primero el mismo álbum, después la menor diferencia de duración.

---

## 5. Recomendaciones para la app completa

### Matching de "pieza exacta" (prioridad máxima)
1. **Usar ISRC** (lo trae el CSV de Exportify y también la API de Spotify):
   - Resolver ISRC → grabación canónica (título, artistas, álbum original, duración exacta) con **MusicBrainz** (`/ws/2/isrc/{isrc}`) o **Deezer** (`api.deezer.com/track/isrc:{ISRC}`, sin auth).
   - Usar esa grabación canónica como referencia.
   - Comprobar si YouTube Music expone el ISRC de alguna forma (búsqueda directa por ISRC, metadatos del Art Track). **No verificado.**
2. **Filtros duros antes de puntuar:**
   - El artista principal coincide (con alias y normalización: "The", "&" / "and", acentos, "Guns N' Roses" vs "Guns N Roses").
   - El título base coincide.
   - No hay palabras de versión nuevas.
   - Ampliar la lista negra: `mix` (cuando el original no la tenga), `mashup`, `reverb`, `bass boosted`, `extended`, `radio edit` vs `album version`, `re-recorded`, `(Taylor's Version)`, `orchestral`, `piano version`, `8-bit`, `ft.` falsos.
3. **Duración como verificación fuerte:** tolerancia ±3–5 s para ATV; si la diferencia es mayor, marcar "revisar".
4. **Preferir el álbum original sobre recopilatorios** ("Greatest Hits", "Pop 80's", "Best Of", "Todos los Singles"), salvo que el original sea ese recopilatorio.
5. **Nivel de confianza por canción** (alta / media / baja / no encontrada) y una **pantalla de revisión** donde el usuario vea las dudosas con alternativas y las cambie. En esta sesión, esa revisión fue imprescindible.
6. **Dataset de evaluación:** `matches.json` (813 casos reales con duraciones de ambos lados) más los casos de la tabla anterior. Medir la precisión antes y después de cada cambio de algoritmo.

### Producto
- **Origen:** importar CSV (Exportify, y luego otros) es lo más robusto dado el muro Premium/Extended Quota de Spotify. Se puede añadir la API de Spotify cuando haya cuota.
- **Destino:** YouTube Music primero. Diseñar con adaptadores para añadir Spotify, Deezer, Apple Music, Tidal y otros (origen ↔ destino).
- **Fases separadas y reanudables:**
  1. Importar
  2. Buscar, guardando caché/estado en disco o base de datos para no repetir búsquedas si se corta
  3. Revisar
  4. Crear la playlist
- Hasta 1000 canciones por playlist o más, con progreso visible. Tiempo de referencia: ~10 min por 813 búsquedas secuenciales.
- Mostrar la cuenta de destino antes de crear nada (por el problema de `x-goog-authuser`).
- Respetar rate limits y reintentos. Exportar un informe de no encontradas y dudosas.
- Seguridad: guardar tokens y cookies solo en local, nunca en logs ni en el repo, y añadir `.gitignore` para `.env`, `.cache`, `browser.json`.

---

## 6. Contexto del usuario
- Usa Windows + WSL (descargas en `/mnt/c/Users/<user>/Downloads`), en español, sin Spotify Premium.
- Ya tiene su playlist transferida. El objetivo ahora es un producto para cualquiera.
