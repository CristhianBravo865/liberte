"""Tipos comunes a todos los servicios (origen y destino)."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field


@dataclass
class Track:
    """Una canción tal como la tenía el usuario en el servicio de origen."""

    title: str
    artists: list[str]
    album: str = ""
    duration_s: float = 0.0
    isrc: str = ""
    explicit: bool | None = None
    uri: str = ""
    # Álbumes adicionales donde aparece la misma grabación (resueltos por ISRC).
    alt_albums: list[str] = field(default_factory=list)

    @property
    def is_local(self) -> bool:
        """Las pistas locales de Spotify vienen sin artista: no se pueden buscar."""
        return not any(a.strip() for a in self.artists)

    @property
    def label(self) -> str:
        return f'{", ".join(self.artists)} - {self.title}'

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Candidate:
    """Un resultado del servicio de destino."""

    id: str
    title: str
    artists: list[str]
    album: str = ""
    duration_s: float | None = None
    # True si es el audio del álbum (en YouTube Music: Art Track del canal "Topic").
    album_audio: bool = True
    # Si no es audio de álbum: True si es un vídeo oficial, False si lo subió un usuario.
    official: bool = False
    explicit: bool | None = None
    thumb: str = ""
    # True si salió como primer resultado de buscar el ISRC.
    isrc_hit: bool = False

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Candidate":
        return cls(**{k: d.get(k) for k in cls.__dataclass_fields__ if k in d})
