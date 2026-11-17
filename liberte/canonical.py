"""ISRC -> grabación canónica.

Deezer (sin autenticación) da el álbum de la grabación, la portada y un fragmento de
30 s para comparar al revisar. MusicBrainz solo se consulta cuando hace falta
averiguar el álbum original de una canción que el usuario tenía en un recopilatorio.
No se envía ningún dato del usuario: solo el ISRC.
"""
from __future__ import annotations

import threading
import time
from collections import Counter
from typing import Callable

import requests

from . import textnorm as tn

UA = {"User-Agent": "liberte-music-transfer/0.1 (local app)"}
_mb_lock = threading.Lock()
_mb_last = [0.0]


def _get(url: str, **kw) -> dict:
    r = requests.get(url, headers=UA, timeout=15, **kw)
    r.raise_for_status()
    return r.json()


def deezer(isrc: str) -> dict | None:
    for attempt in range(4):
        d = _get(f"https://api.deezer.com/track/isrc:{isrc}")
        err = d.get("error")
        if not err:
            album = d.get("album") or {}
            return {"title": d.get("title"), "artist": (d.get("artist") or {}).get("name"),
                    "album": album.get("title") or "", "duration_s": d.get("duration"),
                    "cover": album.get("cover_medium") or "", "preview": d.get("preview") or "",
                    "explicit": d.get("explicit_lyrics")}
        if err.get("code") == 4:        # límite de peticiones: esperar y reintentar
            time.sleep(1.5 * (attempt + 1))
            continue
        return None                     # ISRC desconocido para Deezer
    return None


def musicbrainz_original_album(isrc: str) -> str:
    """Álbum de estudio más repetido entre los lanzamientos de la grabación."""
    with _mb_lock:                      # MusicBrainz pide como mucho 1 petición por segundo
        wait = 1.1 - (time.time() - _mb_last[0])
        if wait > 0:
            time.sleep(wait)
        try:
            d = _get("https://musicbrainz.org/ws/2/recording", params={"query": f"isrc:{isrc}", "fmt": "json", "limit": 5})
        finally:
            _mb_last[0] = time.time()
    titles = Counter()
    for rec in d.get("recordings", []):
        for rel in rec.get("releases", []):
            rg = rel.get("release-group") or {}
            if rg.get("primary-type") == "Album" and not rg.get("secondary-types"):
                titles[rel.get("title") or ""] += 1
    return titles.most_common(1)[0][0] if titles else ""


def resolve(isrc: str, album: str, cache_get: Callable, cache_set: Callable) -> dict:
    """Devuelve {cover, preview, album, alt_albums, ...}; vacío si no hay ISRC o no se conoce."""
    if not isrc:
        return {}
    key = f"canon:{isrc}"
    hit = cache_get(key)
    if hit is not None:
        return hit
    info: dict = {}
    try:
        info = deezer(isrc) or {}
        alts = []
        if info.get("album") and not tn.is_compilation(info["album"]):
            alts.append(info["album"])
        elif tn.is_compilation(album):
            original = musicbrainz_original_album(isrc)
            if original:
                alts.append(original)
        info["alt_albums"] = [a for a in alts if tn.album_match(a, album) != "same"]
    except (requests.RequestException, ValueError):
        return {}                       # sin red: se sigue sin datos canónicos y no se guarda en caché
    cache_set(key, info)
    return info


def fresh_preview(isrc: str) -> str:
    """Las URL de preview de Deezer caducan: se pide una nueva al reproducir."""
    try:
        return (deezer(isrc) or {}).get("preview") or ""
    except (requests.RequestException, ValueError):
        return ""
