"""Normalización de títulos, artistas y álbumes, y detección de palabras de versión."""
from __future__ import annotations

import re
import unicodedata


def norm(s: str | None) -> str:
    """Minúsculas, sin acentos ni puntuación. Conserva letras no latinas."""
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(ch for ch in s if not unicodedata.combining(ch)).casefold()
    s = s.replace("&", " and ")
    s = re.sub(r"['’`´]", "", s)  # Guns N' Roses == Guns N Roses
    s = re.sub(r"[\W_]+", " ", s, flags=re.UNICODE)
    return " ".join(s.split())


def artist_key(name: str) -> str:
    n = norm(name)
    return re.sub(r"^(?:the|los|las|el|la) (?=\S)", "", n)     # "Los Enanitos Verdes" == "Enanitos Verdes"


def artists_partial(source: list[str], candidate: list[str]) -> bool:
    """Un nombre es el comienzo del otro ("Cristian" / "Cristian Castro").

    Por sí solo no prueba nada ("Queen" / "Queen Latifah"): quien llama debe exigir
    además el mismo álbum o el ISRC.
    """
    for a in (artist_key(x) for x in source if x.strip()):
        for c in (artist_key(x) for x in candidate if x and x.strip()):
            short, long_ = (a, c) if len(a) <= len(c) else (c, a)
            if short and long_.startswith(short + " "):
                return True
    return False


def _contains(haystack: str, needle: str) -> bool:
    return bool(needle) and f" {needle} " in f" {haystack} "


_ARTIST_SEP = re.compile(r"\s*(?:,|;|/|&|\+|\s-\s|\bfeat\.?|\bft\.?|\bfeaturing\b|\bwith\b|\bcon\b|\band\b|\bx\b|\by\b|\be\b)\s*", re.I)


def _artist_forms(name: str) -> set[str]:
    """El nombre completo y cada nombre de una lista ("A & B", "A feat. B"), sin espacios."""
    forms = {artist_key(name)} | {artist_key(p) for p in _ARTIST_SEP.split(name) if p and p.strip()}
    return {f.replace(" ", "") for f in forms if f}


def artists_match(source: list[str], candidate: list[str]) -> tuple[bool, bool]:
    """Devuelve (coincide alguno, coincide el principal).

    Se exige el nombre entero: "Queen" no coincide con "Lullaby Versions of Queen"
    ni con "Queen Latifah". Solo se parte por separadores de lista ("A & B", "A feat. B").
    """
    src = [_artist_forms(a) for a in source if a.strip()]
    cand: set[str] = set()
    for c in candidate:
        if c and c.strip():
            cand |= _artist_forms(c)
    if not src or not cand:
        return False, False
    primary = bool(src[0] & cand)
    return primary or any(f & cand for f in src[1:]), primary


# --- Palabras de versión -----------------------------------------------------

# Frases que describen la grabación normal y no una versión distinta.
_BENIGN = re.compile(
    r"\b(?:album|original|studio|estudio|lp|single|remaster|remastered|remasterizado|remasterizada|"
    r"stereo|mono|explicit|clean|main|standard|digital|deluxe|expanded|special|anniversary|bonus|"
    r"international|(?:19|20)\d\d)\s+(?:version|mix|edit)\b"
    r"|\bversion\s+(?:original|album|de estudio|estudio|remasterizada)\b"
)

_VERSION_WORDS = {
    "live": r"live|en vivo|ao vivo|vivo|en directo|directo|en concierto|concert|unplugged",
    "karaoke": r"karaoke|backing tracks?|playback|sing along|singalong|accompaniment|minus one",
    "instrumental": r"instrumental|instrumentals",
    "cover": r"cover|covers|coverband|tribute|tributo|homenaje|made famous|originally performed|in the style of|"
             r"al estilo de|sound a like|soundalike|sound alike|versions of|versiones de|renditions?|performed by|"
             r"interpretado por|salute to|plays the|string quartet|cuarteto de cuerdas|hits doctor|allstars|all stars|"
             r"studio group|studio band|session band|cover band|party band",
    "acoustic": r"acoustic|acustico|acustica|acoustique|stripped",
    "demo": r"demo|demos|maqueta|outtake|rehearsal|ensayo",
    "remix": r"remix|remixes|remixed|rmx|rework|reworked|bootleg|refix",
    "mix": r"mix|mixed|dub",
    "mashup": r"mashup|mash up|medley|megamix|popurri",
    "speed": r"sped up|spedup|speed up|slowed|nightcore|daycore|reverb|8d|bass boosted|workout|tiktok",
    "video": r"lyric|lyrics|letra|letras|video|videoclip|clip|visualizer|visualiser|subtitulado|subtitulada|traducida",
    "version": r"version|versao",
    "edit": r"edit|edited",
    "extended": r"extended|extendida|long version|12 inch|maxi",
    "rerecorded": r"re recorded|rerecorded|re recording|rerecording|re record|regrabado|regrabada|"
                  r"taylors version|new recording|new version|nueva version",
    "orchestral": r"orchestral|orquestal|symphonic|sinfonico|sinfonica|philharmonic",
    "piano": r"piano version|piano solo|version piano",
    "8bit": r"8 bit|8bit|16 bit|chiptune|lullaby|lullabies|music box|caja de musica|nana|nanas|rockabye|"
            r"canciones de cuna|para bebes|for babies|ringtone|lofi|lo fi",
    "session": r"session|sessions|sesion|sesiones",
    "commentary": r"commentary|comentario|interview|entrevista",
}
_VERSION_RE = {k: re.compile(rf"\b(?:{v})\b") for k, v in _VERSION_WORDS.items()}

# Categorías genéricas: que el original las tenga no obliga al candidato a tenerlas.
WEAK_VERSIONS = {"version", "edit", "video", "mix"}

VERSION_LABELS = {
    "live": "en vivo", "karaoke": "karaoke", "instrumental": "instrumental", "cover": "cover o tributo",
    "acoustic": "acústico", "demo": "demo", "remix": "remix", "mix": "otra mezcla", "mashup": "mashup",
    "speed": "acelerada o ralentizada", "video": "vídeo o lyric", "version": "otra versión",
    "edit": "otra edición", "extended": "versión extendida", "rerecorded": "regrabación",
    "orchestral": "orquestal", "piano": "versión de piano", "8bit": "8-bit o nana",
    "session": "sesión", "commentary": "comentario",
}


def version_tags(*texts: str) -> set[str]:
    """Categorías de versión presentes en los textos (título, álbum...)."""
    joined = _BENIGN.sub(" ", norm(" | ".join(t for t in texts if t)))
    return {k for k, rx in _VERSION_RE.items() if rx.search(joined)}


# --- Título base --------------------------------------------------------------

_TAGGY = re.compile(
    r"\b(?:feat|ft|featuring|version|versao|remaster\w*|remasterizad\w*|edit|mix|remix|live|vivo|directo|"
    r"demo|acoustic|acustic\w*|bonus|mono|stereo|from|de la pelicula|banda sonora|explicit|clean|deluxe|"
    r"single|original|album|(?:19|20)\d\d|as featured|soundtrack|ost|instrumental|karaoke|cover|official|"
    r"oficial|audio|video|lyrics?|letra|hd|hq|4k|visualizer|extended|radio|session|sessions)\b"
)
_PAREN = re.compile(r"\s*[\(\[\{【]([^\)\]\}】]*)[\)\]\}】]")
_DASH = re.compile(r"\s+[-–—|]\s+")
_ARTICLE = re.compile(r"^(?:the|a|an|el|la|los|las|un|una|le|les) (?=\S)")
_FEAT_TAIL = re.compile(r"\s+(?:feat|ft|featuring)\.?\s.*$", re.I)


def clean_title(title: str, artists: list[str] | None = None) -> str:
    """Título sin sufijos de versión, remasterización o colaboraciones (para buscar y comparar).

    "Nada Personal - Remasterizado 2007" -> "Nada Personal"
    "Punkrocker (feat. Iggy Pop) - As featured in Superman" -> "Punkrocker"
    """
    title = unicodedata.normalize("NFKC", title or "")      # paréntesis de ancho completo, etc.
    parts = [p for p in _DASH.split(title) if p.strip()]
    if not parts:
        return ""
    # Vídeos subidos como "Artista - Título (Official Audio)"
    if len(parts) > 1 and artists:
        keys = {artist_key(a) for a in artists}
        if artist_key(parts[0]) in keys:
            parts = parts[1:]
    core = parts[0]
    core = _PAREN.sub(lambda m: "" if _TAGGY.search(norm(m.group(1))) else m.group(0), core)
    core = _FEAT_TAIL.sub("", core)
    return " ".join(core.split()) or parts[0].strip()


def title_keys(title: str, artists: list[str] | None = None) -> tuple[str, str]:
    """(clave estricta, clave laxa sin ningún paréntesis)."""
    core = clean_title(title, artists)
    strict = norm(core)
    loose = norm(_PAREN.sub("", core)) or strict
    return strict, loose


def title_match(source: str, candidate: str, cand_artists: list[str] | None = None) -> str:
    """'exact', 'loose' o '' si son canciones distintas."""
    s_strict, s_loose = title_keys(source)
    c_strict, c_loose = title_keys(candidate, cand_artists)
    if not s_strict or not c_strict:
        return ""
    if s_strict == c_strict:
        return "exact"
    if s_loose in (c_strict, c_loose) or c_loose == s_strict:
        return "loose"
    if _ARTICLE.sub("", s_loose) == _ARTICLE.sub("", c_loose):      # "El Señor de la Noche" == "Señor De La Noche"
        return "loose"
    # "ばかみたい - Bakamitai": el título original puede ir en cualquiera de las partes
    for part in _DASH.split(unicodedata.normalize("NFKC", candidate))[1:]:
        if s_strict in title_keys(part):
            return "loose"
    return ""


# --- Álbum --------------------------------------------------------------------

_EDITION = re.compile(
    r"\b(?:remaster\w*|remasterizad\w*|deluxe|expanded|edition|edicion|version|anniversary|aniversario|"
    r"bonus|explicit|special|especial|reissue|mono|stereo|legacy|collectors?|super|digital|(?:19|20)\d\d)\b"
)
_COMPILATION = re.compile(
    r"\b(?:greatest hits|best of|the best|very best|lo mejor|grandes exitos|exitos|hits|collection|coleccion|"
    r"anthology|antologia|essentials?|esenciales|singles|pop \d0s|\d0s|now thats what|top \d+|ultimate|"
    r"gold|sus mejores|mejores canciones|retrospective|definitive|compilation|recopilatorio|grandes temas|"
    r"karaoke|playlist|seleccion|selection)\b"
)


def album_key(album: str) -> str:
    a = _PAREN.sub(lambda m: "" if _EDITION.search(norm(m.group(1))) else m.group(0), album or "")
    parts = re.split(r"\s+[-–—]\s+", a)
    while len(parts) > 1 and _EDITION.search(norm(parts[-1])):     # solo sufijos de edición al final
        parts.pop()
    return norm(" - ".join(parts)) or norm(album)


def is_compilation(album: str) -> bool:
    return bool(_COMPILATION.search(norm(album)))


def album_match(source: str, candidate: str) -> str:
    """'same', 'similar' o ''."""
    s, c = album_key(source), album_key(candidate)
    if not s or not c:
        return ""
    if s == c:
        return "same"
    short, long_ = (s, c) if len(s) <= len(c) else (c, s)
    # Un álbum homónimo ("Dire Straits") no es "similar" a "The Best Of Dire Straits".
    if len(short) >= 4 and _contains(long_, short) and is_compilation(source) == is_compilation(candidate):
        return "similar"
    return ""
