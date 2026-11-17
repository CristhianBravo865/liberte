"""Flujo completo con un destino falso: importar -> buscar -> revisar -> crear -> informe,
incluyendo reanudación tras un corte y la elección explícita de cuenta."""
import pytest
from fastapi.testclient import TestClient

from liberte.models import Candidate
from liberte.server import create_app
from liberte.store import Store

CSV = (
    "Track URI,ISRC,Track Name,Album Name,Artist Name(s),Release Date,Duration (ms),Popularity,Explicit\n"
    'u1,ISRC0001,"November Rain","Use Your Illusion I","Guns N\' Roses",1991,536000,80,false\n'
    'u2,ISRC0002,"Dancing With Myself","Vital Idol","Billy Idol",1985,359000,80,false\n'
    'u3,ISRC0003,"All The Things She Said","Once Upon a Time","Simple Minds",1985,258000,80,false\n'
    'u4,,"Thick Of It","","",,100000,0,false\n'
    'u5,ISRC0005,"Peace of Mind","Boston","Boston",1976,303000,80,false\n'
)

CATALOG = [
    Candidate("vidNOVEMBER", "November Rain", ["Guns N' Roses"], "Use Your Illusion I", 537),
    Candidate("vidDANCING1", "Dancing with Myself", ["Billy Idol"], "Pop 80's", 307),
    Candidate("vidWAIWANMX", "All The Things She Said (Waiwan Mix)", ["Simple Minds"], "War Babies", 272),
    Candidate("vidPEACEOFM", "Peace of Mind", ["Boston"], "Boston", 304),
]


class FakeDest:
    key, label = "fake", "Destino falso"

    def __init__(self):
        self.searches = 0
        self.fail_search = False
        self.playlists = {}             # id -> (account_index, name, [ids])
        self.fail_adds = 0

    def search(self, query, kind):
        self.searches += 1
        if self.fail_search:
            raise ConnectionError("sin red")
        if kind != "songs":
            return []
        q = query.lower()
        return [Candidate(**c.to_dict()) for c in CATALOG if c.title.lower().split(" (")[0] in q or c.artists[0].lower() in q]

    def lookup(self, item_id):
        return Candidate(item_id, "All The Things She Said", ["Simple Minds"], "", 258) if item_id == "manualPICK1" else None

    def accounts(self):
        return [{"index": 0, "name": "Principal", "handle": "@uno", "photo": ""},
                {"index": 1, "name": "Segunda", "handle": "@dos", "photo": ""}]

    def create_playlist(self, account_index, name, description):
        pid = f"PL{len(self.playlists) + 1}"
        self.playlists[pid] = (account_index, name, [])
        return pid

    def add_items(self, account_index, playlist_id, item_ids):
        if self.fail_adds:
            self.fail_adds -= 1
            raise ConnectionError("corte")
        assert self.playlists[playlist_id][0] == account_index
        self.playlists[playlist_id][2].extend(item_ids)

    def playlist_url(self, pid):
        return f"https://dest/playlist/{pid}"

    def item_url(self, iid):
        return f"https://dest/watch/{iid}"


@pytest.fixture
def env(tmp_path):
    dest = FakeDest()
    app = create_app(Store(tmp_path / "t.sqlite"), {"fake": dest}, use_canonical=False)
    return TestClient(app), dest, app.state.pipeline


def new(client):
    r = client.post("/api/transfers", json={"name": "Prueba", "source": "exportify", "csv": CSV, "dest": "fake"})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def by_title(client, tid, flt="all"):
    return {t["track"]["title"]: t for t in client.get(f"/api/transfers/{tid}/tracks?filter={flt}&limit=500").json()["items"]}


def test_flujo_completo(env):
    client, dest, pipeline = env
    tid = new(client)
    assert client.get(f"/api/transfers/{tid}").json()["counts"]["total"] == 5

    client.post(f"/api/transfers/{tid}/search")
    pipeline.wait("search", tid)
    t = client.get(f"/api/transfers/{tid}").json()
    assert t["status"] == "review"
    assert (t["counts"]["high"], t["counts"]["low"], t["counts"]["none"]) == (2, 1, 2)

    rows = by_title(client, tid)
    assert rows["November Rain"]["chosen"]["id"] == "vidNOVEMBER"
    assert rows["Dancing With Myself"]["confidence"] == "low"
    assert rows["All The Things She Said"]["chosen"] is None and rows["All The Things She Said"]["alternatives"]
    # La pantalla de revisión solo muestra las dudosas y las no encontradas
    assert set(by_title(client, tid, "review")) == {"Dancing With Myself", "All The Things She Said", "Thick Of It"}

    # Revisión: aceptar una alternativa, pegar un enlace, omitir
    rid = rows["All The Things She Said"]["id"]
    assert client.post(f"/api/tracks/{rid}/decision", json={"action": "choose", "candidate_id": "vidWAIWANMX"}).json()["decision"] == "changed"
    r = client.post(f"/api/tracks/{rid}/decision", json={"action": "choose", "url": "https://music.youtube.com/watch?v=manualPICK1"})
    assert r.json()["chosen"]["id"] == "manualPICK1"
    assert client.post(f"/api/tracks/{rid}/decision", json={"action": "choose", "url": "no es un enlace"}).status_code == 400

    # Crear: en la cuenta elegida, sin la dudosa no confirmada, en el orden original
    assert client.get(f"/api/transfers/{tid}/accounts").json()[1]["name"] == "Segunda"
    client.post(f"/api/transfers/{tid}/create", json={"account_index": 1, "name": "Mi lista"})
    pipeline.wait("create", tid)
    t = client.get(f"/api/transfers/{tid}").json()
    assert t["status"] == "done" and t["account"]["name"] == "Segunda"
    assert dest.playlists == {"PL1": (1, "Mi lista", ["vidNOVEMBER", "manualPICK1", "vidPEACEOFM"])}

    rep = client.get(f"/api/transfers/{tid}/report").json()
    assert rep["resumen"] == {"transferida": 3, "dudosa sin confirmar": 1, "no encontrada": 1}
    csv_text = client.get(f"/api/transfers/{tid}/report?format=csv").text
    assert "dudosa sin confirmar" in csv_text and "https://dest/watch/vidNOVEMBER" in csv_text


def test_la_busqueda_se_reanuda_sin_repetir_lo_hecho(env):
    client, dest, pipeline = env
    tid = new(client)
    dest.fail_search = True
    client.post(f"/api/transfers/{tid}/search")
    pipeline.wait("search", tid)
    c = client.get(f"/api/transfers/{tid}").json()["counts"]
    assert c["errors"] == 4            # las 4 buscables fallaron por red; la local no se busca

    dest.fail_search = False
    client.post(f"/api/transfers/{tid}/search")
    pipeline.wait("search", tid)
    c = client.get(f"/api/transfers/{tid}").json()["counts"]
    assert c["errors"] == 0 and c["high"] == 2
    done = dest.searches

    client.post(f"/api/transfers/{tid}/search")       # relanzar no vuelve a buscar nada
    pipeline.wait("search", tid)
    assert dest.searches == done


def test_la_creacion_se_reanuda_en_la_misma_playlist(env, monkeypatch):
    client, dest, pipeline = env
    monkeypatch.setattr("liberte.pipeline.time.sleep", lambda s: None)
    tid = new(client)
    client.post(f"/api/transfers/{tid}/search")
    pipeline.wait("search", tid)

    dest.fail_adds = 99
    client.post(f"/api/transfers/{tid}/create", json={"account_index": 0, "name": "X"})
    pipeline.wait("create", tid)
    t = client.get(f"/api/transfers/{tid}").json()
    assert t["status"] == "error" and t["playlist_id"] == "PL1" and t["counts"]["added"] == 0

    # No se puede reanudar en otra cuenta por error
    assert client.post(f"/api/transfers/{tid}/create", json={"account_index": 1, "name": "X"}).status_code == 409

    dest.fail_adds = 0
    client.post(f"/api/transfers/{tid}/create", json={"account_index": 0, "name": "X", "include_low": True})
    pipeline.wait("create", tid)
    assert client.get(f"/api/transfers/{tid}").json()["status"] == "done"
    assert list(dest.playlists) == ["PL1"]             # no se creó una segunda playlist
    assert dest.playlists["PL1"][2] == ["vidNOVEMBER", "vidDANCING1", "vidPEACEOFM"]


def test_omitir_y_origen_no_permitido(env):
    client, dest, pipeline = env
    tid = new(client)
    client.post(f"/api/transfers/{tid}/search")
    pipeline.wait("search", tid)
    rid = by_title(client, tid)["November Rain"]["id"]
    client.post(f"/api/tracks/{rid}/decision", json={"action": "skip"})
    client.post(f"/api/transfers/{tid}/create", json={"account_index": 0, "name": "X"})
    pipeline.wait("create", tid)
    assert dest.playlists["PL1"][2] == ["vidPEACEOFM"]
    # Una web externa no puede dar órdenes a la app local
    r = client.post(f"/api/transfers/{tid}/search", headers={"origin": "https://malicioso.example"})
    assert r.status_code == 403


def test_csv_invalido_da_mensaje_claro(env):
    client, _, _ = env
    r = client.post("/api/transfers", json={"source": "exportify", "csv": "a,b\n1,2", "dest": "fake"})
    assert r.status_code == 400 and "Exportify" in r.json()["detail"]


def test_acciones_en_lote_feed_reciente_y_renombrar(env):
    client, dest, pipeline = env
    tid = new(client)
    client.post(f"/api/transfers/{tid}/search")
    pipeline.wait("search", tid)
    assert len(client.get(f"/api/transfers/{tid}/recent").json()) == 4       # la pista local no se busca
    assert client.post(f"/api/transfers/{tid}/bulk", json={"action": "confirm_low"}).json() == {"changed": 1}
    assert client.post(f"/api/transfers/{tid}/bulk", json={"action": "skip_pending"}).json() == {"changed": 2}
    c = client.get(f"/api/transfers/{tid}").json()["counts"]
    assert c["to_review"] == 0 and c["ready"] == 3 and c["skipped"] == 2
    assert client.post(f"/api/transfers/{tid}/bulk", json={"action": "reset"}).json() == {"changed": 3}
    assert client.post(f"/api/transfers/{tid}/bulk", json={"action": "borrar"}).status_code == 400
    assert client.patch(f"/api/transfers/{tid}", json={"name": "  Nuevo nombre "}).json()["name"] == "Nuevo nombre"
    assert client.patch(f"/api/transfers/{tid}", json={"name": " "}).status_code == 400


def test_base_de_una_version_anterior_se_actualiza(tmp_path):
    import sqlite3
    from liberte import store as st
    path = tmp_path / "old.sqlite"
    db = sqlite3.connect(path)
    db.executescript(st.SCHEMA.replace("    added INTEGER", "    added INTEGER"))
    db.commit(); db.close()
    s = Store(path)
    tid = s.create_transfer("x", "exportify", "fake", [{"title": "a", "artists": ["b"]}])
    s.update_track(s.tracks(tid)[0]["id"], state="done", done_at=1.0)
    assert len(s.recent(tid)) == 1
