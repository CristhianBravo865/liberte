"""Origen: CSV exportado con Exportify (exportify.net). No necesita cuenta Premium."""
from __future__ import annotations

import csv
import io
import re

from ..models import Track
from .base import ImportErrorFriendly

key = "exportify"
label = "CSV de Exportify"


def _pick(row: dict, *names: str) -> str:
    for n in names:
        if row.get(n) not in (None, ""):
            return str(row[n]).strip()
    return ""


def _split_artists(raw: str) -> list[str]:
    # Exportify separa con ";" (versiones antiguas con ","). Con ";" no se parten
    # nombres que llevan coma, como "Tyler, The Creator".
    parts = raw.split(";") if ";" in raw else re.split(r",(?!\s)", raw) if "," in raw else [raw]
    return [p.strip() for p in parts if p.strip()]


def parse(text: str) -> list[Track]:
    text = text.lstrip("﻿")
    reader = csv.DictReader(io.StringIO(text))
    fields = set(reader.fieldnames or [])
    if not fields & {"Track Name", "Track name"}:
        raise ImportErrorFriendly(
            "Este archivo no parece un CSV de Exportify: falta la columna «Track Name».")
    tracks: list[Track] = []
    for row in reader:
        title = _pick(row, "Track Name", "Track name")
        if not title:
            continue
        ms = _pick(row, "Duration (ms)", "Track Duration (ms)")
        explicit = _pick(row, "Explicit").lower()
        tracks.append(Track(
            title=title,
            artists=_split_artists(_pick(row, "Artist Name(s)", "Artist name")),
            album=_pick(row, "Album Name", "Album name"),
            duration_s=(float(ms) / 1000) if ms.replace(".", "", 1).isdigit() else 0.0,
            isrc=_pick(row, "ISRC").upper().replace("-", ""),
            explicit={"true": True, "false": False}.get(explicit),
            uri=_pick(row, "Track URI", "Spotify URI"),
        ))
    if not tracks:
        raise ImportErrorFriendly("El CSV no contiene canciones.")
    return tracks
