"""Importación de CSV, normalización de texto y parseo de la sesión pegada."""
import pytest

from liberte import textnorm as tn
from liberte.services import exportify, ytauth
from liberte.services.base import ImportErrorFriendly

CSV = (
    "﻿Track URI,ISRC,Track Name,Album Name,Artist Name(s),Release Date,Duration (ms),Popularity,Explicit\n"
    'spotify:track:1,GBAYE0001408,"Clint Eastwood","Gorillaz","Gorillaz;Del The Funky Homosapien",2001,340920,80,true\n'
    'spotify:track:2,usqx91300108,"EARFQUAKE","IGOR","Tyler, The Creator",2019,190000,80,false\n'
    'spotify:local:3,,"Thick Of It Ft John Marston ","","",,100000,0,false\n'
)


def test_exportify_separa_artistas_por_punto_y_coma():
    tracks = exportify.parse(CSV)
    assert tracks[0].artists == ["Gorillaz", "Del The Funky Homosapien"]
    assert tracks[0].isrc == "GBAYE0001408" and tracks[0].duration_s == pytest.approx(340.92)
    assert tracks[0].explicit is True


def test_exportify_no_parte_nombres_con_coma_y_marca_locales():
    tracks = exportify.parse(CSV)
    assert tracks[1].artists == ["Tyler, The Creator"] and tracks[1].isrc == "USQX91300108"
    assert tracks[2].is_local and not tracks[0].is_local


def test_exportify_rechaza_otros_csv():
    with pytest.raises(ImportErrorFriendly):
        exportify.parse("a,b\n1,2\n")


@pytest.mark.parametrize("raw,clean", [
    ("Nada Personal - Remasterizado 2007", "Nada Personal"),
    ("Punkrocker (feat. Iggy Pop) - As featured in Superman", "Punkrocker"),
    ("De Música Ligera - Edit Version", "De Música Ligera"),
    ("(I Can't Get No) Satisfaction - Mono Version", "(I Can't Get No) Satisfaction"),
    ("Heroes - 2017 Remaster", "Heroes"),
    ("Song 2 (2012 Remaster)", "Song 2"),
])
def test_clean_title(raw, clean):
    assert tn.clean_title(raw) == clean


def test_title_match_laxo_y_distinto():
    assert tn.title_match("Satisfaction", "(I Can't Get No) Satisfaction") == "loose"
    assert tn.title_match("Animals", "Animals - Maroon 5 | Hindi Tamil Telugu Mashup") == "exact"
    assert tn.title_match("Iron Man", "Black Sabbath - Iron Man (Official Audio)", ["Black Sabbath"]) == "exact"
    assert tn.title_match("Un Día Sin Sexo", "Corazón de Acero") == ""
    assert tn.title_match("夜に駆ける", "夜に駆ける") == "exact"


def test_version_tags():
    assert tn.version_tags("Song (Versión Demo Inédita)") == {"demo", "version"}
    assert tn.version_tags("Paranoid (2009 Remastered Version)") == set()
    assert tn.version_tags("Song (Album Version)") == set()
    assert tn.version_tags("Song (Taylor's Version)") >= {"rerecorded"}
    assert tn.version_tags("Song - Sped Up") == {"speed"}
    assert tn.version_tags("Remix") == {"remix"} and "mix" not in tn.version_tags("Song (Remix)")


def test_album():
    assert tn.album_match("Nada Personal (Remastered)", "Nada Personal") == "same"
    assert tn.album_match("V", "V (Deluxe)") == "same"
    assert tn.album_match("Use Your Illusion I", "Greatest Hits") == ""
    assert tn.is_compilation("Celebrate (Greatest Hits / Expanded Edition)")
    assert tn.is_compilation("Todos los Singles 1993-2006") and not tn.is_compilation("Lado B")


# --- Sesión pegada (respaldo del inicio de sesión guiado) -----------------------

COOKIE = "SID=abc; __Secure-3PAPISID=xyz/123; OTHER=1"


def test_parse_curl_bash():
    text = f"curl 'https://music.youtube.com/youtubei/v1/browse' \\\n  -H 'accept: */*' \\\n  -H 'cookie: {COOKIE}' \\\n  -H 'x-goog-authuser: 1' --data-raw '{{}}'"
    assert ytauth.parse_pasted(text) == COOKIE


def test_parse_curl_con_b():
    assert ytauth.parse_pasted(f"curl 'https://x' -b '{COOKIE}' -H 'accept: */*'") == COOKIE


def test_parse_cabeceras_normales():
    assert ytauth.parse_pasted(f"accept: */*\ncookie: {COOKIE}\nx-goog-authuser: 0\n") == COOKIE


def test_parse_chrome_lineas_alternas_con_pseudocabeceras():
    text = f":authority\nmusic.youtube.com\n:method\nPOST\naccept\n*/*\ncookie\n{COOKIE}\nx-goog-authuser\n1\n"
    assert ytauth.parse_pasted(text) == COOKIE
    text2 = f":authority:\nmusic.youtube.com\naccept:\n*/*\ncookie:\n{COOKIE}\n"
    assert ytauth.parse_pasted(text2) == COOKIE


def test_parse_json_y_errores():
    assert ytauth.parse_pasted('{"Cookie": "%s", "X-Goog-AuthUser": "1"}' % COOKIE) == COOKIE
    with pytest.raises(ytauth.AuthError):
        ytauth.parse_pasted("accept: */*\n")
    with pytest.raises(ytauth.AuthError):
        ytauth.save_cookie("SID=abc")       # sin sesión iniciada


def test_lista_todas_las_cuentas_y_no_se_fia_de_authuser():
    people = [{"accountName": "Principal", "channelHandle": "@uno", "accountPhotoUrl": "p0"},
              {"accountName": "Segunda", "channelHandle": "@dos", "accountPhotoUrl": "p1"}]

    class Fake:
        def __init__(self, i):
            self.i = i

        def get_account_info(self):
            if self.i >= len(people):
                raise RuntimeError("sin más cuentas")
            return people[self.i]

    accounts = ytauth.list_accounts(make_client=Fake)
    assert [(a["index"], a["name"]) for a in accounts] == [(0, "Principal"), (1, "Segunda")]


def test_cookie_header_solo_dominios_de_google():
    cookies = [{"name": "a", "value": "1", "domain": ".youtube.com"},
               {"name": "b", "value": "2", "domain": ".google.com"},
               {"name": "c", "value": "3", "domain": "otro.com"}]
    assert ytauth.cookie_header(cookies) == "a=1; b=2"
