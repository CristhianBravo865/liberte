#!/usr/bin/env python3
"""Muestra por qué se acepta o rechaza cada candidato de una canción: python eval/debug.py 454 806"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_eval as E
tracks = E.exportify.parse((E.DATA / "Playlist.csv").read_text(encoding="utf-8-sig"))
for i in map(int, sys.argv[1:]):
    t = tracks[i]
    res = E.find(t, E.search)
    print(f"\n[{i}] {t.label} | «{t.album}» | {t.duration_s:.0f}s | {t.isrc} -> {res.confidence}")
    for v in res.alternatives[:7]:
        c = v.candidate
        print(f"   {v.status:6} {v.score:6.1f} {c.title[:45]!r} {c.artists} «{c.album[:40]}» {c.duration_s} {'ATV' if c.album_audio else 'vid'} {v.reasons}")
