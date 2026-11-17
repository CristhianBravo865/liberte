# Historial de cambios

## Sin publicar

- Licencia PolyForm Noncommercial 1.0.0: uso educativo y personal, sin uso comercial.

## 0.2.0

### Añadido
- Rediseño completo de la interfaz: portada, indicador de pasos, iconos, diálogos de
  confirmación y estados de carga, vacío y error.
- Búsqueda en directo con las últimas canciones encontradas y tiempo restante estimado.
- Acciones en lote en la revisión: incluir dudosas, omitir pendientes y deshacer decisiones.
- Resumen y confirmación final antes de crear la playlist.
- Filtros por estado en el informe.
- Lanzadores `iniciar.sh` e `Iniciar Liberte.bat`.

### Cambiado
- El artista debe coincidir con el nombre completo; ya no basta con que esté contenido.
- Las señales de cover, tributo, 8-bit o karaoke se buscan también en el nombre del intérprete.
- Los nombres artísticos abreviados solo se aceptan si coincide el álbum o el ISRC.

## 0.1.0

- Primera versión: importación de CSV de Exportify, búsqueda por ISRC, filtros duros,
  niveles de confianza, pantalla de revisión, elección explícita de cuenta, creación
  reanudable e informe exportable.
- Motor medido contra una playlist real de 813 canciones y tests de regresión con los
  errores del prototipo.
