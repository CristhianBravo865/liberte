"""Contratos de los adaptadores. Para añadir un servicio nuevo basta con implementar uno
de estos y registrarlo en `liberte/services/__init__.py`."""
from __future__ import annotations

from typing import Protocol

from ..models import Candidate, Track


class Source(Protocol):
    """Servicio de origen: de aquí salen las canciones."""

    key: str
    label: str


class Destination(Protocol):
    """Servicio de destino: aquí se buscan las canciones y se crea la playlist."""

    key: str
    label: str

    def search(self, query: str, kind: str) -> list[Candidate]:
        """Busca sin autenticación. `kind`: "songs" (audio de álbum) o "videos"."""

    def lookup(self, item_id: str) -> Candidate | None:
        """Datos de un elemento concreto (para cuando el usuario pega un enlace)."""

    def accounts(self) -> list[dict]:
        """Cuentas disponibles en la sesión guardada: [{index, name, handle, photo}]."""

    def create_playlist(self, account_index: int, name: str, description: str) -> str:
        """Crea una playlist privada y devuelve su id."""

    def add_items(self, account_index: int, playlist_id: str, item_ids: list[str]) -> None:
        """Añade elementos conservando el orden y los duplicados."""

    def playlist_url(self, playlist_id: str) -> str: ...

    def item_url(self, item_id: str) -> str: ...


class ImportErrorFriendly(Exception):
    """Error de importación con un mensaje pensado para mostrar al usuario."""


def tracks_from_dicts(rows: list[dict]) -> list[Track]:
    return [Track(**r) for r in rows]
