"""Destino: YouTube Music, mediante ytmusicapi.

La búsqueda no necesita sesión. Crear playlists usa la sesión guardada por
`ytauth` y siempre con la cuenta que el usuario eligió de forma explícita.
"""
from __future__ import annotations

import threading
import time

from ytmusicapi import YTMusic

from ..models import Candidate
from . import ytauth

key = "ytmusic"
label = "YouTube Music"

_local = threading.local()


def _anon() -> YTMusic:
    if not hasattr(_local, "yt"):
        _local.yt = YTMusic()
    return _local.yt


def trim(r: dict) -> dict:
    """Se queda solo con lo necesario de un resultado crudo (para caché y evaluación)."""
    thumbs = r.get("thumbnails") or []
    return {
        "videoId": r.get("videoId"), "title": r.get("title"), "resultType": r.get("resultType"),
        "videoType": r.get("videoType"), "isExplicit": r.get("isExplicit"),
        "duration_seconds": r.get("duration_seconds"),
        "artists": [{"name": a.get("name")} for a in (r.get("artists") or []) if a.get("name")],
        "album": {"name": (r.get("album") or {}).get("name")} if r.get("album") else None,
        "thumb": thumbs[-1]["url"] if thumbs else "",
    }


def to_candidate(r: dict) -> Candidate | None:
    if not r.get("videoId"):
        return None
    return Candidate(
        id=r["videoId"], title=r.get("title") or "",
        artists=[a["name"] for a in (r.get("artists") or []) if a.get("name")],
        album=((r.get("album") or {}).get("name") or ""),
        duration_s=r.get("duration_seconds"),
        album_audio=r.get("videoType") == "MUSIC_VIDEO_TYPE_ATV",
        official=r.get("videoType") in ("MUSIC_VIDEO_TYPE_OMV", "MUSIC_VIDEO_TYPE_OFFICIAL_SOURCE_MUSIC"),
        explicit=r.get("isExplicit"), thumb=r.get("thumb") or "",
    )


def raw_search(query: str, kind: str, limit: int = 20, retries: int = 4) -> list[dict]:
    """Resultados crudos recortados, con reintentos y espera creciente."""
    delay = 1.5
    for attempt in range(retries):
        try:
            res = _anon().search(query, filter=kind, limit=limit)
            return [trim(r) for r in res if r.get("videoId")]
        except Exception:
            if attempt == retries - 1:
                raise
            time.sleep(delay)
            delay *= 2
    return []


def search(query: str, kind: str) -> list[Candidate]:
    return [c for c in map(to_candidate, raw_search(query, kind)) if c]


def lookup(item_id: str) -> Candidate | None:
    info = (_anon().get_song(item_id) or {}).get("videoDetails") or {}
    if not info.get("videoId"):
        return None
    thumbs = (info.get("thumbnail") or {}).get("thumbnails") or []
    return Candidate(
        id=info["videoId"], title=info.get("title") or "", artists=[info.get("author") or ""],
        duration_s=float(info.get("lengthSeconds") or 0) or None,
        album_audio=info.get("musicVideoType") == "MUSIC_VIDEO_TYPE_ATV",
        official=info.get("musicVideoType") in ("MUSIC_VIDEO_TYPE_OMV", "MUSIC_VIDEO_TYPE_OFFICIAL_SOURCE_MUSIC"),
        thumb=thumbs[-1]["url"] if thumbs else "",
    )


def accounts() -> list[dict]:
    return ytauth.list_accounts()


def create_playlist(account_index: int, name: str, description: str) -> str:
    pid = ytauth.client(account_index).create_playlist(name, description, privacy_status="PRIVATE")
    if not isinstance(pid, str):
        raise RuntimeError(f"YouTube Music no devolvió un id de playlist: {pid!r}")
    return pid


def add_items(account_index: int, playlist_id: str, item_ids: list[str]) -> None:
    res = ytauth.client(account_index).add_playlist_items(playlist_id, item_ids, duplicates=True)
    status = res.get("status") if isinstance(res, dict) else res
    if "SUCCEEDED" not in str(status):
        raise RuntimeError(f"YouTube Music rechazó el lote: {status}")


def playlist_url(playlist_id: str) -> str:
    return f"https://music.youtube.com/playlist?list={playlist_id}"


def item_url(item_id: str) -> str:
    return f"https://music.youtube.com/watch?v={item_id}"
