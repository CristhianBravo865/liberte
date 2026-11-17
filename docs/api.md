# API local

La interfaz habla con el servidor por HTTP en `http://127.0.0.1:8765`. Todas las respuestas
son JSON salvo las descargas. Los errores devuelven `{"detail": "mensaje para el usuario"}`.

Las peticiones que no son `GET` y traen una cabecera `Origin` distinta del propio servidor
se rechazan con `403`.

## Transferencias

| Método y ruta | Cuerpo | Descripción |
|---|---|---|
| `GET /api/transfers` | | Lista de transferencias, la más reciente primero |
| `POST /api/transfers` | `{name, source, csv, playlist_url, dest}` | Crea una transferencia. `source`: `exportify` (con `csv`) o `spotify` (con `playlist_url`) |
| `GET /api/transfers/{id}` | | Estado, contadores y portadas |
| `PATCH /api/transfers/{id}` | `{name}` | Cambia el nombre |
| `DELETE /api/transfers/{id}` | | Elimina la transferencia local. No borra la playlist del destino |

Una transferencia incluye `status` (`imported`, `searching`, `review`, `creating`, `done`,
`error`), `searching` y `creating` (si hay un hilo activo), `covers` y `counts`:

| Contador | Significado |
|---|---|
| `total`, `searched` | Canciones y cuántas se han buscado ya |
| `high`, `medium`, `low`, `none` | Reparto por confianza |
| `errors` | Búsquedas fallidas por red, reintentables |
| `ready` | Las que entrarían ahora en la playlist |
| `to_review` | Dudosas, no encontradas o con error, sin decisión |
| `low_pending` | Dudosas con propuesta y sin decisión |
| `skipped`, `added` | Omitidas por el usuario y ya añadidas al destino |

## Búsqueda

| Método y ruta | Descripción |
|---|---|
| `POST /api/transfers/{id}/search` | Inicia o reanuda la búsqueda |
| `POST /api/transfers/{id}/pause` | Pide una pausa; las canciones en curso terminan |
| `GET /api/transfers/{id}/recent` | Últimas 8 canciones resueltas |

## Revisión

| Método y ruta | Parámetros o cuerpo | Descripción |
|---|---|---|
| `GET /api/transfers/{id}/tracks` | `filter`, `q`, `offset`, `limit` | Canciones paginadas. `filter`: `pending`, `review`, `low`, `none`, `medium`, `high`, `all` |
| `POST /api/tracks/{id}/decision` | `{action, candidate_id, url}` | `action`: `confirm`, `skip`, `reset` o `choose` (con `candidate_id` o con `url`) |
| `POST /api/transfers/{id}/bulk` | `{action}` | `confirm_low`, `skip_pending` o `reset`. Devuelve `{changed}` |
| `GET /api/tracks/{id}/preview` | | `{url}` con un fragmento de 30 s del original, o vacío |

## Cuenta de destino

| Método y ruta | Cuerpo | Descripción |
|---|---|---|
| `GET /api/yt/status` | | `{connected, login: {state, message}}` |
| `POST /api/yt/login` | | Abre la ventana de inicio de sesión guiado |
| `POST /api/yt/login/cancel` | | Cancela el inicio de sesión en curso |
| `POST /api/yt/paste` | `{text}` | Conecta a partir de un cURL o unas cabeceras pegadas |
| `POST /api/yt/logout` | | Olvida la sesión guardada |
| `GET /api/transfers/{id}/accounts` | | Cuentas de la sesión: `[{index, name, handle, photo}]` |

## Creación e informe

| Método y ruta | Parámetros o cuerpo | Descripción |
|---|---|---|
| `POST /api/transfers/{id}/create` | `{account_index, name, include_low}` | Crea la playlist o continúa una creación interrumpida |
| `GET /api/transfers/{id}/report` | `format`: `json`, `csv` o `download` | Informe en JSON, CSV descargable o JSON descargable |

## Spotify (opcional)

| Método y ruta | Cuerpo | Descripción |
|---|---|---|
| `GET /api/spotify/status` | | `{connected}` |
| `POST /api/spotify/login` | `{client_id}` | Devuelve la URL de autorización (OAuth con PKCE) |
| `GET /spotify/callback` | | Destino de la redirección de Spotify |
