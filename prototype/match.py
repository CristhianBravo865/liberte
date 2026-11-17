import json, s2y
from ytmusicapi import YTMusic
_, tracks = s2y.csv_tracks("../eval/data/Playlist.csv")
yt = YTMusic(); out = []
for i, t in enumerate(tracks, 1):
    r = None if not t["artists"][0] else s2y.find(yt, t)
    out.append({"label": f'{", ".join(t["artists"])} - {t["title"]}', "id": r and r["videoId"], "yt": r and r["title"],
                "album": r and (r.get("album") or {}).get("name"), "dur": r and r.get("duration_seconds"), "sdur": t["dur"], "salbum": t["album"]})
    print(i, "OK" if r else "--", out[-1]["label"], "->", out[-1]["yt"], "|", out[-1]["album"], flush=True)
json.dump(out, open("../eval/data/matches.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("FIN")
