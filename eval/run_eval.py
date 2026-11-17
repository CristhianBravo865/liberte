#!/usr/bin/env python3
"""Mide la precisión del matching sobre la playlist real de 813 canciones.

    python eval/run_eval.py              # usa la caché; solo va a la red si falta algo
    python eval/run_eval.py --offline    # falla si falta algo en la caché (determinista)
    python eval/run_eval.py --baseline   # mide también el algoritmo del prototipo (s2y.py)

Las respuestas de búsqueda se graban en eval/search_cache.sqlite, así que dos
ejecuciones con el mismo código dan el mismo resultado y se pueden comparar cambios.

Qué se mide:
  * Referencia (matches.json): mismo vídeo / grabación equivalente / distinto.
    OJO: la referencia es la salida del prototipo y contiene errores conocidos,
    así que "distinto" no significa "peor"; por eso se listan para inspección.
  * Métricas objetivas, que no dependen de la referencia: duración fuera de ±5 s,
    artista distinto, palabras de versión nuevas, y cuántas elecciones no son audio de álbum.
"""
from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "prototype"))      # s2y.py, el algoritmo original
DATA = ROOT / "eval" / "data"

from liberte import canonical, textnorm as tn           # noqa: E402
from liberte.finder import find                         # noqa: E402
from liberte.matching import evaluate                   # noqa: E402
from liberte.models import Candidate                    # noqa: E402
from liberte.services import exportify, ytmusic         # noqa: E402
from liberte.store import Store                         # noqa: E402

CACHE = Store(ROOT / "eval" / "search_cache.sqlite")
OFFLINE = False
USE_CANONICAL = True


def raw_search(query: str, kind: str, limit: int = 20) -> list[dict]:
    key = f"yt:{kind}:{limit}:{query}"
    hit = CACHE.cache_get(key)
    if hit is None:
        if OFFLINE:
            raise SystemExit(f"Falta en la caché (ejecuta sin --offline): {key}")
        hit = ytmusic.raw_search(query, kind, limit)
        CACHE.cache_set(key, hit)
    return hit


def search(query: str, kind: str) -> list[Candidate]:
    return [c for c in map(ytmusic.to_candidate, raw_search(query, kind)) if c]


class _ProtoYT:
    """Lo que s2y.find espera de ytmusicapi, servido desde la misma caché."""

    def search(self, q, filter=None, limit=10):
        return raw_search(q, filter, limit)


def cache_get(key):
    return CACHE.cache_get(key)


def run_new(track):
    # Igual que la app: álbumes alternativos de la misma grabación, resueltos por ISRC.
    if USE_CANONICAL and not track.is_local:
        hit = CACHE.cache_get(f"canon:{track.isrc}") if OFFLINE else canonical.resolve(
            track.isrc, track.album, CACHE.cache_get, CACHE.cache_set)
        track.alt_albums = (hit or {}).get("alt_albums") or []
    res = find(track, search)
    c = res.chosen.candidate if res.chosen else None
    return {"id": c and c.id, "title": c and c.title, "album": c and c.album, "dur": c and c.duration_s,
            "artists": c.artists if c else [], "album_audio": bool(c and c.album_audio),
            "confidence": res.confidence, "reasons": res.chosen.reasons if res.chosen else []}


def run_baseline(track):
    import s2y
    if track.is_local:
        r = None
    else:
        # Mismo parseo que usó el prototipo (artistas ya separados).
        r = s2y.find(_ProtoYT(), {"title": track.title, "artists": track.artists, "album": track.album,
                                  "dur": int(track.duration_s)})
    return {"id": r and r["videoId"], "title": r and r["title"], "album": r and ((r.get("album") or {}).get("name")),
            "dur": r and r.get("duration_seconds"), "artists": [a["name"] for a in (r or {}).get("artists") or []],
            "album_audio": bool(r and r.get("videoType") == "MUSIC_VIDEO_TYPE_ATV"), "confidence": "-", "reasons": []}


def objective(track, pick) -> list[str]:
    """Violaciones de "pieza exacta" comprobables sin referencia."""
    if not pick["id"]:
        return []
    c = Candidate(id=pick["id"], title=pick["title"] or "", artists=pick["artists"], album=pick["album"] or "",
                  duration_s=pick["dur"], album_audio=pick["album_audio"])
    v = evaluate(track, c)
    out = [r for r in v.reasons if r.split(":")[0] in
            ("artist_mismatch", "title_mismatch", "version_new", "version_missing", "not_album_audio")]
    # Duración medida siempre contra ±5 s, aunque el motor tolere más en algún caso.
    if v.dur_diff is not None and v.dur_diff > 5:
        out.append("duration_off")
    return out


def vs_reference(track, pick, ref) -> str:
    if not pick["id"] and not ref["id"]:
        return "same"
    if not pick["id"]:
        return "lost"           # la referencia tenía algo y ahora no se elige nada automáticamente
    if not ref["id"]:
        return "gained"
    if pick["id"] == ref["id"]:
        return "same"
    same_title = tn.title_match(ref["yt"] or "", pick["title"] or "") != ""
    if same_title and pick["dur"] and ref["dur"] and abs(pick["dur"] - ref["dur"]) <= 2:
        return "equivalent"     # misma grabación publicada en otro álbum
    return "different"


def summarize(name, tracks, picks, refs, verbose):
    n = len(tracks)
    rel = [vs_reference(t, p, r) for t, p, r in zip(tracks, picks, refs)]
    obj = [objective(t, p) for t, p in zip(tracks, picks)]
    chosen = sum(1 for p in picks if p["id"])
    out = {
        "algoritmo": name, "canciones": n, "con_eleccion": chosen,
        "ref_mismo_video": rel.count("same"), "ref_equivalente": rel.count("equivalent"),
        "ref_distinto": rel.count("different"), "ref_sin_eleccion": rel.count("lost"),
        "obj_duracion_fuera_5s": sum(1 for o in obj if "duration_off" in o),
        "obj_artista_distinto": sum(1 for o in obj if "artist_mismatch" in o),
        "obj_titulo_distinto": sum(1 for o in obj if "title_mismatch" in o),
        "obj_version_distinta": sum(1 for o in obj if any(x.startswith("version_") for x in o)),
        "obj_no_audio_album": sum(1 for o in obj if "not_album_audio" in o),
        "obj_elecciones_limpias": sum(1 for p, o in zip(picks, obj) if p["id"] and not o),
    }
    for level in ("high", "medium", "low", "none"):
        idx = [i for i, p in enumerate(picks) if p["confidence"] == level]
        if idx:
            out[f"confianza_{level}"] = len(idx)
            out[f"confianza_{level}_limpias"] = sum(1 for i in idx if picks[i]["id"] and not obj[i])
    print(f"\n=== {name} ===")
    for k, v in out.items():
        if k != "algoritmo":
            print(f"  {k:28} {v}")
    if verbose:
        print("  --- distintos de la referencia / sin elección / con violaciones ---")
        for i, (t, p, r) in enumerate(zip(tracks, picks, refs)):
            if rel[i] in ("different", "lost") or obj[i]:
                print(f"  [{i}] {t.label}  ({t.duration_s:.0f}s, «{t.album}»)\n"
                      f"       ref: {r['yt']} | {r['album']} | {r['dur']}s\n"
                      f"       new: {p['title']} | {p['album']} | {p['dur']}s | {p['confidence']} {p['reasons']} {obj[i]}")
    return out, rel, obj


def main():
    global OFFLINE, USE_CANONICAL
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--baseline", action="store_true")
    ap.add_argument("--no-canonical", action="store_true", help="no resolver el ISRC en Deezer/MusicBrainz")
    ap.add_argument("-v", "--verbose", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--json", help="guarda el resumen en este archivo")
    args = ap.parse_args()
    OFFLINE, USE_CANONICAL = args.offline, not args.no_canonical

    if not (DATA / "Playlist.csv").is_file() or not (DATA / "matches.json").is_file():
        raise SystemExit("Faltan eval/data/Playlist.csv y eval/data/matches.json. Son datos privados y no van en el\n"
                         "repositorio: consulta docs/evaluacion.md para preparar los tuyos.")
    tracks = exportify.parse((DATA / "Playlist.csv").read_text(encoding="utf-8-sig"))
    refs = json.loads((DATA / "matches.json").read_text(encoding="utf-8"))
    assert len(tracks) == len(refs)
    if args.limit:
        tracks, refs = tracks[:args.limit], refs[:args.limit]

    results = {}
    runs = [("Liberté", run_new)] + ([("Prototipo s2y.py", run_baseline)] if args.baseline else [])
    for name, fn in runs:
        with ThreadPoolExecutor(args.workers) as ex:
            picks = list(ex.map(fn, tracks))
        results[name], _, _ = summarize(name, tracks, picks, refs, args.verbose)
    if args.json:
        Path(args.json).write_text(json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
