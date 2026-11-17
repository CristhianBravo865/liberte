<h1 align="center">Liberté</h1>

<p align="center">
  <strong>Libera tu música. La pieza exacta, sin malas copias.</strong><br>
  Transfiere tus playlists entre servicios eligiendo la misma grabación que tú tenías.
</p>

<p align="center">
  <a href="https://github.com/CristhianBravo865/liberte/actions/workflows/tests.yml"><img alt="Tests" src="https://github.com/CristhianBravo865/liberte/actions/workflows/tests.yml/badge.svg"></a>
  <img alt="Python 3.10+" src="https://img.shields.io/badge/python-3.10%2B-19d3c5">
  <img alt="Ruta disponible: Spotify a YouTube Music" src="https://img.shields.io/badge/ruta-Spotify%20%E2%86%92%20YouTube%20Music-19d3c5">
  <a href="LICENSE.md"><img alt="Licencia: PolyForm Noncommercial 1.0.0" src="https://img.shields.io/badge/licencia-no%20comercial-19d3c5"></a>
  <img alt="Funciona en local" src="https://img.shields.io/badge/datos-solo%20en%20tu%20equipo-19d3c5">
</p>

![Portada de Liberté](docs/img/portada.png)

Las herramientas habituales buscan por texto y se quedan con el primer resultado: un
videoclip, un karaoke, una versión en vivo, un cover o un remix. Liberté identifica cada
canción por su **ISRC**, comprueba artista, título, álbum y duración, y solo acepta sola
la grabación que supera todos los filtros. Lo que no es seguro te lo enseña para que decidas.

> Proyecto independiente. No está afiliado a Spotify ni a YouTube.

## Contenido

- [Características](#características)
- [Instalación y uso](#instalación-y-uso)
- [Cómo decide](#cómo-decide)
- [Precisión medida](#precisión-medida)
- [Estructura del proyecto](#estructura-del-proyecto)
- [Desarrollo](#desarrollo)
- [Privacidad y seguridad](#privacidad-y-seguridad)
- [Limitaciones conocidas](#limitaciones-conocidas)
- [Documentación](#documentación)
- [Licencia](#licencia)

## Características

- **Grabación exacta.** Búsqueda por ISRC y filtros duros de artista, título, versión y duración.
- **Prefiere el álbum original** frente a recopilatorios, salvo que tu canción viniera de uno.
- **Niveles de confianza.** Exacta, probable, dudosa y no encontrada, con el motivo a la vista.
- **Revisión asistida.** Escucha un fragmento del original junto a cada candidata, elige otra,
  pega un enlace o decide en lote.
- **Reanudable.** La búsqueda y la creación guardan el estado canción a canción; aguanta
  playlists de más de 1000 canciones.
- **Cuenta de destino explícita.** Lista todas las cuentas de la sesión y no crea nada sin
  que elijas una y confirmes.
- **Informe exportable** en CSV y JSON con lo transferido, lo dudoso y lo no encontrado.
- **Local.** Sin servidores propios ni telemetría.

| Búsqueda en directo | Revisión de dudosas |
|---|---|
| ![Búsqueda](docs/img/busqueda.png) | ![Revisión](docs/img/revision.png) |

## Instalación y uso

Requisitos: Python 3.10 o superior.

```bash
git clone https://github.com/CristhianBravo865/liberte.git
cd liberte
./iniciar.sh
```

`iniciar.sh` crea el entorno la primera vez, instala las dependencias y abre
`http://127.0.0.1:8765`. En Windows sin WSL, usa `Iniciar Liberte.bat`.

Instalación manual, si la prefieres:

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m playwright install chromium   # ventana de inicio de sesión guiado
.venv/bin/python -m liberte
```

### Flujo

1. **Importar.** Exporta tu playlist en [exportify.net](https://exportify.net) y arrastra el CSV.
   Con Spotify Premium también puedes usar la API desde la misma pantalla.
2. **Buscar.** Progreso en directo. Puedes pausar o cerrar; lo ya buscado no se repite.
3. **Revisar.** Solo las dudosas y las no encontradas.
4. **Crear.** Inicia sesión en una ventana, elige la cuenta y confirma. La playlist es privada.
5. **Informe.** Resumen descargable.

Opciones de arranque: `--port 9000` cambia el puerto y `--no-browser` evita abrir el navegador.
La variable `LIBERTE_HOME` cambia la carpeta de datos (por defecto, `data/`).

## Cómo decide

| Etapa | Qué hace |
|---|---|
| Candidatas | Búsqueda por ISRC, por artista y título, y con el álbum. Los vídeos, solo como último recurso |
| Filtros duros | Artista (nombre completo), título base, palabras de versión en título, álbum e intérprete, y duración de ±5 s |
| Orden | Mismo álbum, ISRC, no recopilatorio y menor diferencia de duración |
| Confianza | **Exacta** y **probable** entran solas. **Dudosa**, solo si la confirmas. El resto queda como alternativa |

El detalle de reglas, umbrales y códigos de motivo está en [docs/matching.md](docs/matching.md).

## Precisión medida

Medido sobre una playlist real de 813 canciones, comparando el prototipo original con el
motor actual. Las violaciones son comprobaciones objetivas sobre la canción elegida.

| | Prototipo | Liberté |
|---|---:|---:|
| Elecciones con otro artista | 24 | 0 |
| Elecciones con otra versión (vivo, karaoke, cover, 8-bit…) | 16 | 1 ¹ |
| Elecciones con duración fuera de ±5 s | 27 | 17 ² |
| Elecciones sin ninguna violación | 762 | 786 |

¹ Queda como dudosa: no entra sin confirmación.
² 13 son dudosas. Las otras 4 son probables: se aceptan hasta 10 s cuando coinciden ISRC y álbum.

Reparto de confianza: 768 exactas (ninguna con violaciones), 22 probables, 16 dudosas y
7 no encontradas. Cómo se mide y cómo repetirlo: [docs/evaluacion.md](docs/evaluacion.md).

## Estructura del proyecto

```
liberte/
  matching.py      Motor puro: filtros, orden y confianza
  textnorm.py      Normalización de texto y palabras de versión
  finder.py        Qué consultas lanzar y cuándo parar
  canonical.py     ISRC -> grabación canónica (Deezer, MusicBrainz)
  pipeline.py      Búsqueda y creación en segundo plano, reanudables
  store.py         SQLite: transferencias, canciones y caché
  server.py        API local (FastAPI)
  services/        Adaptadores de origen y destino
  web/             Interfaz (HTML, CSS y JS sin dependencias)
tests/             Regresión del motor y flujo completo
eval/              Medición de precisión sobre datos reales
prototype/         Script original y notas de la primera transferencia
docs/              Documentación
```

## Desarrollo

```bash
make test      # 64 tests, sin red
make eval      # medición offline (necesita eval/data, ver docs/evaluacion.md)
make run       # arranca la app
```

Para añadir un servicio nuevo basta un módulo en `liberte/services/`:
[docs/anadir-servicio.md](docs/anadir-servicio.md). Normas de contribución en
[CONTRIBUTING.md](CONTRIBUTING.md).

## Privacidad y seguridad

- El servidor solo escucha en `127.0.0.1` y rechaza peticiones de otros orígenes.
- La sesión de YouTube Music se guarda en `data/` con permisos `600` y nunca se escribe en logs.
- A Deezer y MusicBrainz solo se envía el ISRC de cada canción.
- `.gitignore` excluye credenciales, bases de datos y datos personales de evaluación.

Más detalle en [docs/arquitectura.md](docs/arquitectura.md#seguridad).

## Limitaciones conocidas

- **YouTube Music no tiene API pública para esto.** Se usa
  [ytmusicapi](https://github.com/sigma67/ytmusicapi), que depende de la sesión del navegador.
  Si Google bloquea el inicio de sesión en la ventana guiada, queda el respaldo de pegar un
  «Copiar como cURL».
- **Spotify exige Premium** al dueño de la app para usar su API; por eso el CSV es la vía principal.
- **Hay grabaciones que no existen en el destino.** En ese caso Liberté no elige: lo indica.
- **Un cover publicado con el nombre del artista original**, el mismo título y la misma
  duración es indistinguible por metadatos. Para eso está «Escuchar y comparar».

## Documentación

| Documento | Contenido |
|---|---|
| [docs/arquitectura.md](docs/arquitectura.md) | Componentes, flujo de datos, modelo de datos y seguridad |
| [docs/matching.md](docs/matching.md) | Algoritmo de pieza exacta, umbrales y motivos |
| [docs/evaluacion.md](docs/evaluacion.md) | Cómo se mide la precisión y cómo repetirlo |
| [docs/api.md](docs/api.md) | Referencia de la API local |
| [docs/anadir-servicio.md](docs/anadir-servicio.md) | Guía para añadir un origen o un destino |
| [CHANGELOG.md](CHANGELOG.md) | Historial de cambios |

## Licencia

[PolyForm Noncommercial 1.0.0](LICENSE.md). Puedes usar, copiar, modificar y compartir
Liberté con fines educativos, de estudio, de investigación o personales. **No se permite
el uso comercial.** Al redistribuirlo, conserva el aviso de copyright y el texto de la licencia.

Copyright © 2026 Cristhian Bravo.
