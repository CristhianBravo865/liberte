"""Estrategia de búsqueda: qué consultas lanzar y cuándo parar.

`search(query, kind)` lo aporta el adaptador de destino; `kind` es "songs" o "videos".
"""
from __future__ import annotations

from typing import Callable

from . import textnorm as tn
from .matching import HIGH, MEDIUM, MatchResult, choose
from .models import Candidate, Track

SearchFn = Callable[[str, str], list[Candidate]]


def find(track: Track, search: SearchFn) -> MatchResult:
    if track.is_local:
        return MatchResult(None, "none", [])
    artist = next(a for a in track.artists if a.strip())
    title = tn.clean_title(track.title)
    pool: list[Candidate] = []

    def settled(res: MatchResult) -> bool:
        """Confianza alta y ya en el álbum original: no hace falta buscar más."""
        return (res.confidence == HIGH and res.chosen is not None
                and any(r in res.chosen.reasons for r in ("album_same", "album_similar")))

    # 1. ISRC: identifica la grabación, no el texto. Solo el primer resultado es fiable.
    if track.isrc:
        hits = search(track.isrc, "songs")
        for i, c in enumerate(hits[:3]):
            c.isrc_hit = i == 0
            pool.append(c)
        res = choose(track, pool)
        if settled(res):
            return res

    # 2. Artista + título
    pool += search(f"{artist} {title}", "songs")
    res = choose(track, pool)
    if settled(res):
        return res

    # 3. Con el álbum, para sacar la edición original en vez de un recopilatorio
    if track.album:
        pool += search(f"{title} {artist} {track.album}", "songs")
        res = choose(track, pool)
    if res.confidence in (HIGH, MEDIUM):
        return res

    # 4. Último recurso: vídeos. Nunca pasan de confianza baja.
    pool += search(f"{artist} {title}", "videos")
    return choose(track, pool)
