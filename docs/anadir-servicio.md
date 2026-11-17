# Añadir un servicio

Los servicios son módulos de `liberte/services/`. El motor de matching no sabe nada de
ninguno: solo trabaja con `Track` y `Candidate` (`liberte/models.py`).

## Un origen nuevo

Un origen convierte lo que tenga el usuario en una lista de `Track`.

```python
# liberte/services/mi_origen.py
from ..models import Track
from .base import ImportErrorFriendly

key = "mi_origen"
label = "Mi servicio"

def parse(text: str) -> list[Track]:
    tracks = [...]
    if not tracks:
        raise ImportErrorFriendly("El archivo no contiene canciones.")
    return tracks
```

Cada `Track` debería traer todo lo que se pueda:

| Campo | Importancia |
|---|---|
| `title`, `artists` | Imprescindibles. Una lista de artistas vacía marca la pista como local |
| `duration_s` | Muy importante: es la verificación más fuerte |
| `isrc` | Muy importante: identifica la grabación |
| `album` | Permite preferir el álbum original |
| `explicit`, `uri` | Opcionales |

Después regístralo en `services/__init__.py` (`SOURCES`), añade su rama en
`server.new_transfer` y su formulario en `web/app.js` (`viewNew`).

## Un destino nuevo

Un destino implementa el contrato `Destination` de `services/base.py`:

| Función | Qué hace |
|---|---|
| `search(query, kind)` | Devuelve `Candidate`. `kind` es `"songs"` o `"videos"` |
| `lookup(item_id)` | Datos de un elemento, para cuando el usuario pega un enlace |
| `accounts()` | Cuentas disponibles: `[{index, name, handle, photo}]` |
| `create_playlist(account_index, name, description)` | Crea la playlist y devuelve su id |
| `add_items(account_index, playlist_id, item_ids)` | Añade conservando orden y duplicados |
| `playlist_url(id)`, `item_url(id)` | Enlaces para el informe |

Al construir cada `Candidate`:

- `album_audio=True` solo si es la pista de audio del álbum, no un vídeo.
- `official=True` si es un vídeo del canal oficial.
- `duration_s` en segundos. Sin duración, la candidata no pasa de «probable».

Regístralo en `DESTINATIONS`. La búsqueda debe funcionar sin sesión siempre que el
servicio lo permita, para poder buscar y revisar antes de pedir credenciales.

## Pruebas

`tests/test_flow.py` contiene un `FakeDest` que sirve de plantilla: con él se prueba el
flujo completo sin red. Para medir la precisión del destino nuevo, adapta `eval/run_eval.py`
para que use su búsqueda.
