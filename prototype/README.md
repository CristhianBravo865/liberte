# Prototipo original

Script de línea de comandos con el que se hizo la primera transferencia real
(813 canciones). Se conserva como referencia y como línea base de la evaluación.

| Archivo | Qué es |
|---|---|
| `s2y.py` | Lectura de Spotify (API o CSV), puntuación y creación de la playlist |
| `match.py` | Busca todas las canciones y guarda `eval/data/matches.json` |
| `HANDOFF.md` | Lo aprendido en esa sesión: hallazgos de las plataformas y tabla de errores |

No uses este script para transferir: elegía covers, versiones en vivo y canciones de otros
artistas. Los casos están recogidos en `tests/test_regression.py`.
