#!/usr/bin/env python3
"""Spotify playlist -> YouTube playlist, priorizando la version de disco (audio oficial).

Uso: python s2y.py <url_playlist_spotify> ["Nombre playlist YouTube"]
"""
import re, sys, unicodedata
import spotipy
from spotipy.oauth2 import SpotifyOAuth
from ytmusicapi import YTMusic

MAX = 1000
# Palabras que delatan versiones que NO queremos (salvo que el original de Spotify tambien las tenga)
BAD = re.compile(r"\b(?:karaoke|instrumental|cover|tribut\w*|live|en vivo|ao vivo|directo|acoustic|acustic[oa]?|"
                 r"demo|remix|sped up|slowed|nightcore|8d|lyrics?|letra|video|clip|version|edit)\b", re.I)


def norm(s):
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def clean_title(t):
    # "Song - Remastered 2011" / "Song (feat. X)" -> "Song"
    return re.split(r" - | \(| \[", t)[0].strip()


def csv_tracks(path):
    # CSV exportado con https://exportify.net
    import csv, os
    with open(path, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    tracks = [{"title": r["Track Name"],
               "artists": [a.strip() for a in r["Artist Name(s)"].replace(";", ",").split(",")],
               "album": r.get("Album Name", ""),
               "dur": int(r.get("Duration (ms)") or r.get("Track Duration (ms)") or 0) // 1000}
              for r in rows if r.get("Track Name")]
    return os.path.splitext(os.path.basename(path))[0].replace("_", " "), tracks[:MAX]


def spotify_tracks(url):
    if url.lower().endswith(".csv"):
        return csv_tracks(url)
    sp =spotipy.Spotify(auth_manager=SpotifyOAuth(
        scope="playlist-read-private playlist-read-collaborative",
        redirect_uri="http://127.0.0.1:8888/callback"))
    m = re.search(r"playlist[/:]([A-Za-z0-9]+)", url)
    pid = m.group(1) if m else url
    name = sp.playlist(pid, fields="name")["name"]
    tracks, page = [], sp.playlist_items(pid, limit=100, additional_types=("track",))
    while page and len(tracks) < MAX:
        for it in page["items"]:
            t = it.get("track") or it.get("item")
            if t and t.get("type") == "track" and t.get("name"):
                tracks.append({"title": t["name"],
                               "artists": [a["name"] for a in t["artists"]],
                               "album": t["album"]["name"],
                               "dur": t["duration_ms"] // 1000})
        page = sp.next(page) if page.get("next") else None
    return name, tracks[:MAX]


def score(r, t):
    title = r.get("title") or ""
    s = 0
    # Version "rara" que el original no tiene -> descartar casi seguro
    alb = (r.get("album") or {}).get("name") or ""
    bad = lambda x: {m.lower() for m in BAD.findall(norm(x))}
    if bad(title + " " + alb) - bad(t["title"] + " " + t["album"]):
        s -= 100
    # Duracion: la version de disco dura casi exactamente lo mismo
    d = r.get("duration_seconds")
    if d and t["dur"]:
        diff = abs(d - t["dur"])
        s -= diff if diff <= 10 else 30 + diff
    yt_artists = norm(" ".join(a["name"] for a in r.get("artists") or []))
    if norm(t["artists"][0]) in yt_artists:
        s += 25
    a, b = norm(clean_title(t["title"])), norm(title)
    if a == b:
        s += 25
    elif a in b or b in a:
        s += 10
    else:
        s -= 80  # otra cancion distinta
    album = norm((r.get("album") or {}).get("name") or "")
    if album and album == norm(t["album"]):
        s += 15
    elif t["album"] and norm(t["album"]) in album:
        s += 8
    # Audio oficial del disco (canal "Artista - Topic")
    if r.get("videoType") == "MUSIC_VIDEO_TYPE_ATV":
        s += 10
    return s


def find(yt, t):
    a, ti = t["artists"][0], clean_title(t["title"])
    tries = [(f"{a} {ti}", "songs"), (f"{ti} {a} {t['album']}", "songs"), (f"{a} {ti} audio", "videos")]
    for q, flt in tries:
        try:
            res = [r for r in yt.search(q, filter=flt, limit=10) if r.get("videoId")]
        except Exception as e:
            print("   error buscando:", e)
            continue
        if res:
            best = max(res, key=lambda r: score(r, t))
            if score(best, t) > -50:
                return best
    return None


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    name, tracks = spotify_tracks(sys.argv[1])
    title = sys.argv[2] if len(sys.argv) > 2 else name
    print(f"{len(tracks)} canciones en '{name}'")

    yt = YTMusic("browser.json")
    ids, missing = [], []
    for i, t in enumerate(tracks, 1):
        r = find(yt, t)
        label = f'{", ".join(t["artists"])} - {t["title"]}'
        if r:
            ids.append(r["videoId"])
            print(f"[{i}/{len(tracks)}] OK  {label}  ->  {r['title']}")
        else:
            missing.append(label)
            print(f"[{i}/{len(tracks)}] --  {label}  (no encontrada)")

    pl = yt.create_playlist(title, "Importada desde Spotify", privacy_status="PRIVATE")
    for i in range(0, len(ids), 100):
        yt.add_playlist_items(pl, ids[i:i + 100], duplicates=True)
    print(f"\nListo: {len(ids)}/{len(tracks)} -> https://music.youtube.com/playlist?list={pl}")
    if missing:
        open("no_encontradas.txt", "w", encoding="utf-8").write("\n".join(missing))
        print(f"{len(missing)} no encontradas -> no_encontradas.txt")


if __name__ == "__main__":
    main()
