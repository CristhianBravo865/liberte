# Arquitectura

Liberté es una aplicación web **local**: un servidor Python en `127.0.0.1` que sirve una
interfaz sin dependencias y guarda todo en SQLite.

## Por qué este stack

- `ytmusicapi`, la única vía práctica hacia YouTube Music sin cuota, es Python.
- Al ser local, la sesión del usuario no pasa por ningún servidor ajeno.
- No hay paso de build: la interfaz son tres archivos estáticos.
- Funciona igual en Windows, WSL, macOS y Linux.

## Componentes

```
Navegador (liberte/web)
      │  HTTP en 127.0.0.1
      ▼
server.py ──────────► store.py (SQLite: transferencias, canciones, caché)
      │                    ▲
      ▼                    │
pipeline.py ── finder.py ── matching.py ── textnorm.py
      │            │
      │            └── canonical.py ──► Deezer / MusicBrainz (solo ISRC)
      ▼
services/ytmusic.py ── services/ytauth.py ──► YouTube Music
services/exportify.py, services/spotify_api.py (orígenes)
```

| Módulo | Responsabilidad |
|---|---|
| `models.py` | `Track` (origen) y `Candidate` (destino), comunes a todos los servicios |
| `textnorm.py` | Normalización, título base, categorías de versión, comparación de álbumes y artistas |
| `matching.py` | Filtros duros, orden y confianza. Sin red |
| `finder.py` | Secuencia de consultas y condición de parada |
| `canonical.py` | ISRC a grabación canónica: álbum original, portada y fragmento de 30 s |
| `pipeline.py` | Hilos de búsqueda y de creación, con pausa y reanudación |
| `store.py` | Persistencia y caché de búsquedas |
| `server.py` | API REST local e informe |
| `services/` | Adaptadores de origen y destino |

## Flujo de una transferencia

| Fase | Estado | Qué ocurre |
|---|---|---|
| Importar | `imported` | Se parsea el CSV y se crea una fila por canción. Las pistas locales sin artista se marcan como no encontradas |
| Buscar | `searching` | Un grupo de 4 hilos resuelve las canciones pendientes. Cada resultado se guarda al terminar |
| Revisar | `review` | El usuario confirma, cambia u omite. Sus decisiones se guardan en `decision` |
| Crear | `creating` | Se crea la playlist, se guarda su id y se añaden canciones en lotes de 100, marcando `added` |
| Informe | `done` | Resumen y exportación |

### Reanudación

- **Búsqueda:** al relanzar solo se procesan las canciones en estado `pending` o `error`.
  Las respuestas de búsqueda están en caché, así que repetir una consulta no va a la red.
- **Creación:** el id de la playlist se guarda antes de añadir nada. Al reanudar se continúa
  en la misma playlist y solo con las canciones sin `added`. No se permite reanudar en otra cuenta.

## Modelo de datos

`transfers`: `id`, `name`, `source`, `dest`, `status`, `error`, `playlist_id`,
`playlist_url`, `account` (JSON), `created_at`.

`tracks`: `transfer_id`, `pos`, `track` (JSON), `canonical` (JSON), `state`
(`pending`, `done`, `error`), `confidence`, `chosen` (JSON), `alternatives` (JSON),
`decision` (`confirmed`, `changed`, `skipped` o vacío), `added`, `done_at`, `error`.

`cache`: `key`, `value` (JSON), `ts`. Guarda búsquedas (`ytmusic:songs:<consulta>`) y
resoluciones de ISRC (`canon:<isrc>`).

Una canción entra en la playlist si tiene elegida, no está omitida y además el usuario la
confirmó o cambió, o su confianza es exacta o probable (`store.included`).

## Inicio de sesión en YouTube Music

1. **Ventana guiada** (`ytauth.start_browser_login`): Playwright abre el navegador del
   sistema con un perfil temporal. Cuando aparecen las cookies de sesión en
   `music.youtube.com`, se guardan y el perfil se borra.
2. **Respaldo** (`ytauth.parse_pasted`): acepta un «Copiar como cURL», cabeceras
   `nombre: valor`, el formato de líneas alternas de Chrome DevTools o un JSON.

La cuenta no se deduce de `x-goog-authuser`: `list_accounts` recorre los índices de la
sesión y devuelve nombre, canal y foto de cada cuenta para que el usuario elija.

## Seguridad

- El servidor escucha solo en `127.0.0.1`.
- Un middleware rechaza peticiones que no sean `GET` cuando la cabecera `Origin` no
  coincide con el propio servidor, para que otra web abierta en el navegador no pueda
  dar órdenes a la app.
- La sesión se escribe con permisos `600` en `data/`, que está en `.gitignore`.
- La interfaz inserta todos los datos como texto, nunca como HTML.
- A servicios externos solo se envían consultas de búsqueda e ISRC; el `User-Agent` es genérico.
