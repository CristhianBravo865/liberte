"""Motor de "pieza exacta": filtros duros, orden y nivel de confianza.

Es código puro (sin red): recibe la canción original y los candidatos del destino
y decide cuál es la misma grabación. Todo lo que no pasa los filtros duros queda
como alternativa para la pantalla de revisión, nunca como elección automática.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import textnorm as tn
from .models import Candidate, Track

DUR_TIGHT = 3.0   # misma grabación casi seguro
DUR_OK = 5.0      # límite del filtro duro
DUR_ISRC_ALBUM = 10.0   # límite cuando coinciden ISRC y álbum
HIGH, MEDIUM, LOW, NONE = "high", "medium", "low", "none"
OK, DOUBT, REJECT = "ok", "doubt", "reject"
_STATUS_RANK = {OK: 0, DOUBT: 1, REJECT: 2}


@dataclass
class Verdict:
    candidate: Candidate
    status: str                 # ok | doubt | reject
    confidence: str             # high | medium | low | none
    score: float
    reasons: list[str] = field(default_factory=list)   # códigos legibles por la interfaz
    dur_diff: float | None = None

    def to_dict(self) -> dict:
        return {**self.candidate.to_dict(), "status": self.status, "confidence": self.confidence,
                "score": round(self.score, 1), "reasons": self.reasons,
                "dur_diff": None if self.dur_diff is None else round(self.dur_diff, 1)}


@dataclass
class MatchResult:
    chosen: Verdict | None
    confidence: str
    alternatives: list[Verdict]     # todos los candidatos, mejor primero (incluye el elegido)

    def to_dict(self) -> dict:
        return {"chosen": self.chosen.to_dict() if self.chosen else None, "confidence": self.confidence,
                "alternatives": [v.to_dict() for v in self.alternatives]}


def evaluate(track: Track, c: Candidate) -> Verdict:
    reasons: list[str] = []
    reject = False

    # 1. Artista
    any_artist, primary = tn.artists_match(track.artists, c.artists)
    if not any_artist:
        reject = True
        reasons.append("artist_mismatch")

    # 2. Título base
    tmatch = tn.title_match(track.title, c.title, c.artists + track.artists)
    if not tmatch:
        reject = True
        reasons.append("title_mismatch")

    # Álbum (también los álbumes alternativos de la misma grabación, resueltos por ISRC)
    rels = [tn.album_match(a, c.album) for a in (track.album, *track.alt_albums) if a]
    album_rel = "same" if "same" in rels else "similar" if "similar" in rels else ""

    # Duración
    dur_diff = None
    if c.duration_s and track.duration_s:
        dur_diff = abs(c.duration_s - track.duration_s)
    doubt = False

    # Nombre artístico abreviado ("Cristian" por "Cristian Castro"): solo vale con otra prueba fuerte.
    if not any_artist and tn.artists_partial(track.artists, c.artists) and (album_rel == "same" or c.isrc_hit):
        any_artist = True
        reject = "title_mismatch" in reasons
        reasons.remove("artist_mismatch")
        reasons.append("artist_alias")

    # 3. Palabras de versión (en título y álbum, comparadas por categorías)
    # También en el nombre del intérprete: "8-Bit Arcade", "Vitamin String Quartet", "X Tribute Band".
    src_all = tn.version_tags(track.title, track.album, *track.alt_albums, *track.artists)
    cand_all = tn.version_tags(c.title, c.album, *c.artists)
    if not c.album_audio:
        cand_all -= {"video"}       # en un vídeo es redundante: ya queda marcado como "no es audio de álbum"
    for tag in sorted(cand_all - src_all):
        reject = True
        reasons.append(f"version_new:{tag}")
    for tag in sorted(tn.version_tags(track.title) - tn.WEAK_VERSIONS - cand_all):
        # Si la duración clava, puede ser la misma grabación etiquetada de otra forma: a revisión.
        if dur_diff is not None and dur_diff <= DUR_TIGHT:
            doubt = True
        else:
            reject = True
        reasons.append(f"version_missing:{tag}")

    # 4. Duración. Con ISRC y mismo álbum la identidad ya está probada: se tolera más silencio.
    tolerance = DUR_ISRC_ALBUM if c.isrc_hit and album_rel == "same" else DUR_OK
    if dur_diff is not None and dur_diff > tolerance:
        doubt = True
        reasons.append("duration_off")
    if not c.album_audio:
        doubt = True
        reasons += ["not_album_audio", "official_video" if c.official else "user_upload"]

    # Orden entre candidatos
    score = 0.0
    if album_rel == "same":
        score += 40
        reasons.append("album_same")
    elif album_rel == "similar":
        score += 30
        reasons.append("album_similar")
    elif c.album and tn.is_compilation(c.album) and not tn.is_compilation(track.album):
        score -= 25
        reasons.append("compilation")
    elif c.album:
        reasons.append("album_diff")
    if c.isrc_hit:
        score += 20
        reasons.append("isrc")
    score += 15 if tmatch == "exact" else 5 if tmatch else -60
    score += 10 if primary else 0 if any_artist else -60
    if c.explicit is not None and track.explicit is not None:
        score += 5 if c.explicit == track.explicit else -5
    if dur_diff is not None:
        score -= 4 * min(dur_diff, 30)
    if not c.album_audio:
        score -= 30 if c.official else 45

    if reject:
        status, conf = REJECT, NONE
    elif doubt:
        status, conf = DOUBT, LOW
    else:
        status = OK
        strong = c.isrc_hit or album_rel or (dur_diff is not None and dur_diff <= 2 and tmatch == "exact" and primary)
        conf = HIGH if dur_diff is not None and dur_diff <= DUR_TIGHT and strong else MEDIUM
    return Verdict(c, status, conf, score, reasons, dur_diff)


def choose(track: Track, candidates: list[Candidate]) -> MatchResult:
    """Elige la grabación exacta entre los candidatos (o ninguna)."""
    merged: dict[str, Candidate] = {}
    for c in candidates:
        if not c.id:
            continue
        if c.id in merged:
            merged[c.id].isrc_hit = merged[c.id].isrc_hit or c.isrc_hit
        else:
            merged[c.id] = c
    verdicts = [evaluate(track, c) for c in merged.values()]
    verdicts.sort(key=lambda v: (_STATUS_RANK[v.status], -v.score))
    best = verdicts[0] if verdicts and verdicts[0].status != REJECT else None
    return MatchResult(best, best.confidence if best else NONE, verdicts)
