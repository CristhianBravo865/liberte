"""Tests de regresión: cada caso de la tabla de errores del HANDOFF (sección 4).

Los datos de las canciones (duraciones, álbumes) salen de Playlist.csv y matches.json.
"""
from liberte.finder import find
from liberte.matching import HIGH, LOW, MEDIUM, NONE, choose, evaluate
from liberte.models import Candidate, Track


def T(title, artists, album="", dur=200.0, isrc="", **kw):
    return Track(title=title, artists=artists if isinstance(artists, list) else [artists],
                 album=album, duration_s=dur, isrc=isrc, **kw)


def C(id, title, artists, album="", dur=200.0, album_audio=True, **kw):
    return Candidate(id=id, title=title, artists=artists if isinstance(artists, list) else [artists],
                     album=album, duration_s=dur, album_audio=album_audio, **kw)


def reasons(track, cand):
    return evaluate(track, cand).reasons


# --- Otra canción del mismo artista -------------------------------------------

def test_otra_cancion_del_mismo_artista_se_rechaza():
    t = T("Un Día Sin Sexo", "Mar de Copas", "Lado B", 397)
    bad = C("x", "Corazón de Acero", "Mar de Copas", "Lado B", 396)
    assert "title_mismatch" in reasons(t, bad)
    assert choose(t, [bad]).chosen is None

    t2 = T("Estrechez De Corazón", "Los Prisioneros", "Coleccion Suprema", 298)
    assert choose(t2, [C("y", "Te Amo", "Los Prisioneros", "Coleccion Suprema", 298)]).chosen is None


def test_punkrocker_no_elige_otra_cancion():
    t = T("Punkrocker (feat. Iggy Pop) - As featured in Superman", ["Teddybears", "Iggy Pop"], "Soft Machine", 246)
    wrong = C("w", "Yours To Keep", "Teddybears", "Soft Machine", 245)
    right = C("r", "Punkrocker (As featured in Superman) (feat. Iggy Pop)", "Teddybears", "Soft Machine", 247)
    res = choose(t, [wrong, right])
    assert res.chosen.candidate.id == "r" and res.confidence == HIGH


# --- Versiones: en vivo, karaoke, demo -----------------------------------------

def test_version_en_vivo_no_se_cuela_aunque_el_original_diga_version():
    # Antes, la palabra "version" del original desactivaba todo el filtro.
    t = T("De Música Ligera - Edit Version", "Soda Stereo", "Canción Animal", 241)
    live = C("l", "De Música Ligera (En vivo)", "Soda Stereo", "El Último Concierto", 241)
    assert "version_new:live" in reasons(t, live)
    assert choose(t, [live]).chosen is None


def test_caso_real_de_musica_ligera_edit_version_no_es_automatico():
    # Caso real: el álbum de origen se llama "En Vivo-Grandes Temas..." y dura 241 s.
    t = T("De Música Ligera - Edit Version", "Soda Stereo", "En Vivo-Grandes Temas Del Rock Nacional", 241)
    live = C("l", "De Música Ligera (En vivo)", "Soda Stereo",
             "Lo Mejor de la Música de Soda Stereo por Será Cero", 250)
    assert choose(t, [live]).confidence in (LOW, NONE)


def test_karaoke_en_el_nombre_del_album():
    t = T("De Música Ligera - Remasterizado 2007", "Soda Stereo", "Canción Animal (Remastered)", 212)
    karaoke = C("k", "De Música Ligera", "Soda Stereo", "Instrumental Karaoke Series: Soda Stereo", 212)
    r = reasons(t, karaoke)
    assert "version_new:karaoke" in r and "version_new:instrumental" in r
    assert choose(t, [karaoke]).chosen is None


def test_demo_con_tilde():
    t = T("Estrechez De Corazón", "Los Prisioneros", "Corazones", 298)
    demo = C("d", "Estrechez de Corazón (Versión Demo Inédita)", "Los Prisioneros", "Corazones", 300)
    assert "version_new:demo" in reasons(t, demo)
    assert choose(t, [demo]).chosen is None


def test_si_el_original_es_en_vivo_se_exige_en_vivo():
    t = T("Wonderwall - Live at Knebworth", "Oasis", "Knebworth 1996", 260)
    studio = C("s", "Wonderwall", "Oasis", "(What's the Story) Morning Glory?", 259)
    live = C("l", "Wonderwall (Live at Knebworth)", "Oasis", "Knebworth 1996 (Live)", 260)
    assert "version_missing:live" in reasons(t, studio)
    assert choose(t, [studio, live]).chosen.candidate.id == "l"


def test_remasterizado_es_la_misma_pieza():
    t = T("Nada Personal - Remasterizado 2007", "Soda Stereo", "Nada Personal (Remastered)", 292.6)
    c = C("n", "Nada Personal (Remasterizado 2007)", "Soda Stereo", "Nada Personal", 293)
    res = choose(t, [c])
    assert res.confidence == HIGH and "album_same" in res.chosen.reasons


# --- Artista distinto ----------------------------------------------------------

def test_mashup_de_otro_artista():
    t = T("Animals", "Maroon 5", "V", 231)
    mash = C("m", "Animals - Maroon 5 | Hindi Tamil Telugu Mashup", "DJ Desconocido", "", 229)
    r = reasons(t, mash)
    assert "artist_mismatch" in r and "version_new:mashup" in r
    good = C("g", "Animals", "Maroon 5", "V (Deluxe)", 232)
    res = choose(t, [mash, good])
    assert res.chosen.candidate.id == "g" and res.confidence == HIGH


def test_mismo_titulo_de_otro_artista():
    t = T("Intermission", "Blur", "Intermission", 150)
    other = C("o", "Intermission", "Scatter Souled Band", "Scatter Souled", 163)
    assert "artist_mismatch" in reasons(t, other)
    assert choose(t, [other]).chosen is None


def test_subida_rara_de_un_usuario_no_gana_al_audio_del_album():
    t = T("Iron Man", "Black Sabbath", "Paranoid (2009 Remastered Version)", 354)
    weird = C("w", "Black Sabbath - Iron Man (Left Minus Right Audio Channel Mix)", "unusuario", "", 355,
              album_audio=False)
    assert choose(t, [weird]).chosen is None
    album = C("a", "Iron Man", "Black Sabbath", "Paranoid (2009 Remaster)", 356)
    res = choose(t, [weird, album])
    assert res.chosen.candidate.id == "a" and res.confidence == HIGH


def test_un_video_nunca_es_confianza_alta():
    t = T("Iron Man", "Black Sabbath", "Paranoid", 354)
    video = C("v", "Black Sabbath - Iron Man (Official Audio)", "Black Sabbath", "", 354, album_audio=False)
    res = choose(t, [video])
    assert res.confidence == LOW and "not_album_audio" in res.chosen.reasons


# --- Edición o mezcla distinta: no existe la exacta ------------------------------

def test_otra_mezcla_no_se_elige_sola():
    t = T("All The Things She Said", "Simple Minds", "Celebrate (Greatest Hits / Expanded Edition)", 258)
    mix = C("w", "All The Things She Said (Waiwan Mix)", "Simple Minds", "War Babies", 272)
    res = choose(t, [mix])
    assert "version_new:mix" in res.alternatives[0].reasons
    assert res.chosen is None and res.alternatives      # queda como alternativa para revisar

    t2 = T("DEJA VU", "dave rodgers", "SUPER EUROBEAT presents INITIAL D DAVE RODGERS SELECTION", 260)
    assert choose(t2, [C("d", "Deja Vu (1: 04 Mix)", "Dave Rodgers", "Deja Vu (1: 04 Mix)", 277)]).chosen is None


def test_duracion_muy_distinta_queda_en_duda():
    t = T("Dancing With Myself", "Billy Idol", "Vital Idol", 359)
    comp = C("c", "Dancing with Myself", "Billy Idol", "Pop 80's", 307)
    res = choose(t, [comp])
    assert res.confidence == LOW and "duration_off" in res.chosen.reasons


def test_duracion_dentro_de_5s_pero_fuera_de_3s_es_media():
    t = T("Peace of Mind", "Boston", "Boston", 303)
    assert choose(t, [C("b", "Peace of Mind", "Boston", "Boston", 307.5)]).confidence == MEDIUM


# --- Álbum original antes que recopilatorios -------------------------------------

def test_prefiere_album_original_a_recopilatorio():
    t = T("November Rain", "Guns N' Roses", "Use Your Illusion I", 536, isrc="USGF19141510")
    comp = C("c", "November Rain", "Guns N' Roses", "Greatest Hits", 537, isrc_hit=True)
    orig = C("o", "November Rain", "Guns N' Roses", "Use Your Illusion I", 537)
    res = choose(t, [comp, orig])
    assert res.chosen.candidate.id == "o"
    assert "compilation" in next(v for v in res.alternatives if v.candidate.id == "c").reasons


def test_si_el_original_es_el_recopilatorio_no_se_penaliza():
    t = T("Un Día Sin Sexo", "Mar de Copas", "Todos los Singles 1993-2006", 249)
    c = C("c", "Un Día Sin Sexo", "Mar de Copas", "Todos los Singles 1993-2006", 249)
    res = choose(t, [c])
    assert res.confidence == HIGH and "compilation" not in res.chosen.reasons


def test_misma_cancion_dos_duraciones_elige_la_del_usuario():
    # Caso real: el usuario tenía la versión de 397 s de "Lado B", no la de 249 s de los singles.
    t = T("Un Día Sin Sexo", "Mar de Copas", "Lado B", 397)
    single = C("s", "Un Día Sin Sexo", "Mar de Copas", "Todos los Singles 1993-2006", 249)
    album = C("a", "Un Día Sin Sexo", "Mar de Copas", "Lado B", 397)
    res = choose(t, [single, album])
    assert res.chosen.candidate.id == "a" and res.confidence == HIGH


# --- Normalización de artistas ----------------------------------------------------

def test_alias_de_artista():
    for src, cand in [("Guns N' Roses", "Guns N Roses"), ("The Beatles", "Beatles"),
                      ("Simon & Garfunkel", "Simon and Garfunkel"), ("Café Tacvba", "Cafe Tacvba"),
                      ("Gorillaz", "Gorillaz & Del The Funky Homosapien")]:
        assert "artist_mismatch" not in reasons(T("Song", src), C("i", "Song", cand)), (src, cand)


def test_colaborador_secundario_coincide():
    t = T("Clint Eastwood", ["Gorillaz", "Del The Funky Homosapien"], "Gorillaz", 340)
    res = choose(t, [C("c", "Clint Eastwood", "Gorillaz", "Gorillaz", 341)])
    assert res.confidence == HIGH


# --- Estrategia de búsqueda --------------------------------------------------------

def test_busca_primero_por_isrc_y_no_repite_si_basta():
    calls = []

    def search(q, kind):
        calls.append((q, kind))
        return [C("o", "November Rain", "Guns N' Roses", "Use Your Illusion I", 537)]

    res = find(T("November Rain", "Guns N' Roses", "Use Your Illusion I", 536, isrc="USGF19141510"), search)
    assert calls == [("USGF19141510", "songs")]
    assert res.confidence == HIGH and "isrc" in res.chosen.reasons


def test_falso_negativo_se_recupera_con_mas_consultas():
    # Boston - Peace of Mind: la primera consulta no lo traía.
    def search(q, kind):
        if "Boston" in q and q.endswith("Boston"):      # consulta con álbum
            return [C("p", "Peace of Mind", "Boston", "Boston", 304)]
        return [C("x", "More Than a Feeling", "Boston", "Boston", 285)]

    res = find(T("Peace of Mind", "Boston", "Boston", 303, isrc="USSM17600644"), search)
    assert res.chosen.candidate.id == "p" and res.confidence == HIGH


def test_basura_de_la_busqueda_por_isrc_no_se_acepta():
    def search(q, kind):
        return [C("j", "sh3 fw m3", "Grotesqq", "exe tape.zip", 128)] if q == "XX0000000000" else []

    res = find(T("Canción Rara", "Nadie", "Nada", 128, isrc="XX0000000000"), search)
    assert res.chosen is None and res.confidence == NONE


def test_pista_local_sin_artista_no_se_busca():
    def search(q, kind):
        raise AssertionError("no debería buscar")

    res = find(T("Thick Of It Ft John Marston ", [""], "", 100), search)
    assert res.chosen is None


# --- Casos hallados al medir contra las 813 canciones reales ---------------------

def test_artista_escrito_con_espacios_distintos():
    t = T("Obscurity Knocks", "Trashcan Sinatras", "Cake", 253)
    assert choose(t, [C("o", "Obscurity Knocks", "The Trash Can Sinatras", "Cake", 254)]).confidence == HIGH


def test_articulo_inicial_en_el_titulo():
    t = T("El Señor de la Noche", "Don Omar", "El Señor de la Noche", 204)
    assert choose(t, [C("s", "Señor De La Noche", "Don Omar", "Señor De La Noche", 203)]).chosen is not None


def test_album_homonimo_no_es_similar_a_un_recopilatorio():
    t = T("Sultans Of Swing", "Dire Straits", "Dire Straits", 348)
    comp = C("c", "Sultans Of Swing", "Dire Straits", "The Best Of Dire Straits & Mark Knopfler - Private Investigations", 349)
    orig = C("o", "Sultans Of Swing", "Dire Straits", "Dire Straits", 348)
    assert "compilation" in reasons(t, comp)
    assert choose(t, [comp, orig]).chosen.candidate.id == "o"


def test_covers_y_versiones_infantiles_del_prototipo():
    # El prototipo eligió estas tres para canciones originales.
    for title, artist, bad_title, bad_artist, bad_album in [
        ("Radio Ga Ga", "Queen", "Radio Ga Ga", "Lullaby Players", "Lullaby Versions of Queen"),
        ("Otherside", "Red Hot Chili Peppers", "Otherside", "8-Bit Arcade", "8-Bit Versions of Red Hot Chili Peppers"),
        ("Maria", "Blondie", "Maria - Sound-A-Like As Made Famous By: Blondie", "Almost Pop", "Almost Pop: Maria"),
    ]:
        assert choose(T(title, artist, "X", 240), [C("b", bad_title, bad_artist, bad_album, 240)]).chosen is None


def test_video_oficial_queda_en_duda_y_gana_al_de_un_usuario():
    t = T("Summer Of '69", "Bryan Adams", "Reckless", 216)
    official = C("o", "Bryan Adams - Summer Of 69 (Official Music Video)", "Bryan Adams", "", 215,
                 album_audio=False, official=True)
    user = C("u", "Bryan Adams - Summer Of 69", "Bryan Adams", "", 216, album_audio=False)
    res = choose(t, [user, official])
    assert res.confidence == LOW and res.chosen.candidate.id == "o"
    assert "official_video" in res.chosen.reasons


def test_etiqueta_de_version_ausente_pero_duracion_exacta_va_a_revision():
    t = T("GAS GAS GAS - EXTENDED MIX", "Manuel", "GAS GAS GAS", 261)
    res = choose(t, [C("g", "GAS GAS GAS", "Manuel", "SUPER EUROBEAT VOL.181", 262)])
    assert res.confidence == LOW and "version_missing:extended" in res.chosen.reasons


def test_isrc_y_mismo_album_toleran_mas_silencio_pero_no_dan_confianza_alta():
    t = T("Loco", "Andrés Calamaro", "Alta Suciedad", 217)
    assert choose(t, [C("l", "Loco", "Andrés Calamaro", "Alta Suciedad", 223, isrc_hit=True)]).confidence == MEDIUM
    assert choose(t, [C("l", "Loco", "Andrés Calamaro", "Alta Suciedad", 223)]).confidence == LOW


def test_parentesis_de_ancho_completo_y_titulo_en_dos_idiomas():
    t = T("TELL ME WHY (TV version）", "PENPALS", "BERSERK Original Soundtrack", 76)
    assert choose(t, [C("p", "TELL ME WHY (TV version)", "PENPALS", "BERSERK Original Soundtrack", 76)]).confidence == HIGH
    t2 = T("Bakamitai - Taxi Driver Edition", "桐生一馬(黒田崇矢)", "Karaoke hit song collection", 291)
    c2 = C("b", "ばかみたい【Taxi Driver Edition】 - Bakamitai【Taxi Driver Edition】", "桐生一馬(黒田崇矢)",
           "Karaoke hit song collection", 292)
    assert choose(t2, [c2]).chosen is not None


def test_album_alternativo_resuelto_por_isrc():
    t = T("Hey Jude - 2015 Mix", "The Beatles", "The Beatles 1967 – 1970 (2023 Edition)", 426, alt_albums=["1"])
    assert "album_same" in choose(t, [C("h", "Hey Jude", "The Beatles", "1", 426)]).chosen.reasons


def test_deluxe_version_en_el_album_no_es_otra_version():
    t = T("Californication", "Red Hot Chili Peppers", "Californication (Deluxe Edition)", 330)
    c = C("c", "Californication", "Red Hot Chili Peppers", "Californication (Deluxe Version)", 330, isrc_hit=True)
    assert choose(t, [c]).confidence == HIGH


# --- Mismo nombre, pero no es la grabación original --------------------------------

def test_hooked_on_a_feeling_8_bits():
    t = T("Hooked On A Feeling", ["Blue Swede", "Björn Skifs"], "Hooked on a Feeling - Remixes", 172)
    for artist, album in [("8-Bit Arcade", "8-Bit Versions of Blue Swede"),
                          ("Blue Swede 8-Bit Tribute", "Hooked On A Feeling"),
                          ("Blue Swede", "8-Bit Versions of Blue Swede"),
                          ("Lullaby Versions of Blue Swede", "Hooked On A Feeling")]:
        res = choose(t, [C("b", "Hooked On A Feeling", artist, album, 172)])
        assert res.chosen is None, (artist, album)
    original = C("o", "Hooked On A Feeling", ["Blue Swede", "Björn Skifs"], "Pinewood Rally", 173, isrc_hit=True)
    assert choose(t, [C("b", "Hooked On A Feeling", "8-Bit Arcade", "8-Bit Versions", 172), original]).chosen.candidate.id == "o"


def test_cover_con_el_mismo_titulo_y_duracion():
    t = T("All The Things She Said", "t.A.T.u.", "200 KM/H In The Wrong Lane", 214)
    for artist, album in [("Vitamin String Quartet", "VSQ Performs t.A.T.u."), ("Pop Hits Allstars", "2000s Hits"),
                          ("Studio Group", "Almost Pop"), ("Poppy", "All The Things She Said"),
                          ("t.A.T.u. Tribute Band", "A Tribute to t.A.T.u.")]:
        assert choose(t, [C("c", "All The Things She Said", artist, album, 214)]).chosen is None, artist


def test_el_nombre_del_artista_debe_coincidir_entero():
    assert "artist_mismatch" in reasons(T("Song", "Queen"), C("i", "Song", "Queen Latifah"))
    assert "artist_mismatch" in reasons(T("Song", "Queen"), C("i", "Song", "The Queen Experience"))
    assert "artist_mismatch" not in reasons(T("Song", "Queen"), C("i", "Song", "Queen & David Bowie"))
    assert "artist_mismatch" not in reasons(T("Song", "Earth, Wind & Fire"), C("i", "Song", "Earth, Wind & Fire"))
    assert "artist_mismatch" not in reasons(T("Song", ["Miguel Mateos - Zas"]), C("i", "Song", "Miguel Mateos"))


def test_nombre_artistico_abreviado_solo_con_mismo_album_o_isrc():
    t = T("No Podras", "Cristian Castro", "Agua Nueva", 240)
    assert choose(t, [C("c", "No Podras", "Cristian", "Agua Nueva", 241)]).chosen is not None
    assert choose(t, [C("c", "No Podras", "Cristian", "Otro Disco", 241)]).chosen is None
    t2 = T("Frances Limon", "Los Enanitos Verdes", "Lo que el ROCK nos dejó", 317)
    assert choose(t2, [C("f", "Frances Limon", "Enanitos Verdes", "Mates & Charlas", 318)]).chosen is not None
