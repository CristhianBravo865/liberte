# Contribuir

Gracias por tu interés en mejorar Liberté.

## Preparar el entorno

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
make test
```

## Normas

- **Un test por cada regla de matching.** Si corriges un caso real (otra versión, otro
  artista, un falso negativo), añádelo primero a `tests/test_regression.py`.
- **Mide antes y después.** Los cambios en `matching.py`, `textnorm.py` o `finder.py` deben
  acompañarse del resultado de `make eval` (ver [docs/evaluacion.md](docs/evaluacion.md)).
- **Ante la duda, a revisión.** Es preferible que una canción quede como dudosa a que se
  elija una versión equivocada.
- **Nada de credenciales ni datos personales** en commits, tests o capturas. La sesión y
  las playlists de evaluación están en `.gitignore`; no las fuerces con `git add -f`.
- **Textos de la interfaz en español**, claros y sin jerga técnica.
- **Sin dependencias nuevas en la interfaz.** `liberte/web/` es HTML, CSS y JS sin build.

## Estilo de código

- Python 3.10 o superior, con anotaciones de tipo en las funciones públicas.
- Los comentarios explican el porqué, no el qué.
- El motor (`matching.py`, `textnorm.py`) no hace red ni accede a disco.

## Commits y cambios

Mensajes en imperativo y con contexto («Rechazar covers por el nombre del intérprete»).
Anota los cambios visibles para el usuario en [CHANGELOG.md](CHANGELOG.md).
