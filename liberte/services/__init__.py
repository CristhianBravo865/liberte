"""Registro de servicios. Añadir uno nuevo = un módulo más y una línea aquí."""
from . import exportify, ytmusic

SOURCES = {exportify.key: exportify}
DESTINATIONS = {ytmusic.key: ytmusic}
