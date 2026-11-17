"""Estado en SQLite: transferencias, canciones y caché de búsquedas.

Cada canción se guarda en cuanto se resuelve, así que cualquier fase se puede
reanudar si se corta.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS transfers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    source TEXT NOT NULL,
    dest TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'imported',   -- imported|searching|review|creating|done|error
    error TEXT,
    playlist_id TEXT,
    playlist_url TEXT,
    account TEXT,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS tracks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    transfer_id INTEGER NOT NULL REFERENCES transfers(id) ON DELETE CASCADE,
    pos INTEGER NOT NULL,
    track TEXT NOT NULL,            -- JSON de models.Track
    canonical TEXT,                 -- JSON de la grabación canónica (portada, preview...)
    state TEXT NOT NULL DEFAULT 'pending',     -- pending|done|error
    confidence TEXT,                -- high|medium|low|none
    chosen TEXT,                    -- JSON del candidato elegido
    alternatives TEXT,              -- JSON con la lista de candidatos
    decision TEXT,                  -- NULL (automática)|confirmed|changed|skipped
    added INTEGER NOT NULL DEFAULT 0,
    error TEXT
);
CREATE INDEX IF NOT EXISTS tracks_transfer ON tracks(transfer_id, pos);
CREATE TABLE IF NOT EXISTS cache (key TEXT PRIMARY KEY, value TEXT NOT NULL, ts REAL NOT NULL);
"""

_JSON_COLS = ("track", "canonical", "chosen", "alternatives")


class Store:
    def __init__(self, path: str | Path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(str(path), check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._lock = threading.RLock()
        with self._lock:
            self._db.execute("PRAGMA journal_mode=WAL")
            self._db.execute("PRAGMA foreign_keys=ON")
            self._db.executescript(SCHEMA)
            cols = {r["name"] for r in self._db.execute("PRAGMA table_info(tracks)")}
            if "done_at" not in cols:       # bases creadas con una versión anterior
                self._db.execute("ALTER TABLE tracks ADD COLUMN done_at REAL")
            self._db.commit()

    # -- utilidades
    def _exec(self, sql: str, args: tuple = ()) -> sqlite3.Cursor:
        with self._lock:
            cur = self._db.execute(sql, args)
            self._db.commit()
            return cur

    def _rows(self, sql: str, args: tuple = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self._db.execute(sql, args).fetchall()

    @staticmethod
    def _track_row(r: sqlite3.Row) -> dict:
        d = dict(r)
        for k in _JSON_COLS:
            d[k] = json.loads(d[k]) if d.get(k) else None
        d["added"] = bool(d["added"])
        return d

    # -- caché
    def cache_get(self, key: str):
        rows = self._rows("SELECT value FROM cache WHERE key=?", (key,))
        return json.loads(rows[0]["value"]) if rows else None

    def cache_set(self, key: str, value) -> None:
        self._exec("INSERT OR REPLACE INTO cache(key, value, ts) VALUES (?,?,?)",
                   (key, json.dumps(value, ensure_ascii=False), time.time()))

    # -- transferencias
    def create_transfer(self, name: str, source: str, dest: str, tracks: list[dict]) -> int:
        with self._lock:
            cur = self._db.execute("INSERT INTO transfers(name, source, dest, created_at) VALUES (?,?,?,?)",
                                   (name, source, dest, time.time()))
            tid = cur.lastrowid
            self._db.executemany("INSERT INTO tracks(transfer_id, pos, track) VALUES (?,?,?)",
                                 [(tid, i, json.dumps(t, ensure_ascii=False)) for i, t in enumerate(tracks)])
            self._db.commit()
        return tid

    def get_transfer(self, tid: int) -> dict | None:
        rows = self._rows("SELECT * FROM transfers WHERE id=?", (tid,))
        if not rows:
            return None
        t = dict(rows[0])
        t["account"] = json.loads(t["account"]) if t["account"] else None
        t["counts"] = self.counts(tid)
        return t

    def list_transfers(self) -> list[dict]:
        return [self.get_transfer(r["id"]) for r in self._rows("SELECT id FROM transfers ORDER BY id DESC")]

    def update_transfer(self, tid: int, **fields) -> None:
        if "account" in fields and fields["account"] is not None:
            fields["account"] = json.dumps(fields["account"], ensure_ascii=False)
        sets = ", ".join(f"{k}=?" for k in fields)
        self._exec(f"UPDATE transfers SET {sets} WHERE id=?", (*fields.values(), tid))

    def delete_transfer(self, tid: int) -> None:
        self._exec("DELETE FROM transfers WHERE id=?", (tid,))

    def counts(self, tid: int) -> dict:
        r = self._rows(
            """SELECT COUNT(*) total,
                      SUM(state!='pending') searched,
                      SUM(confidence='high') high, SUM(confidence='medium') medium,
                      SUM(confidence='low') low, SUM(confidence='none') none,
                      SUM(state='error') errors,
                      SUM(decision='skipped') skipped,
                      SUM(confidence='low' AND decision IS NULL AND chosen IS NOT NULL) low_pending,
                      SUM(chosen IS NOT NULL AND (decision IN ('confirmed','changed')
                          OR (decision IS NULL AND confidence IN ('high','medium')))) ready,
                      SUM(state!='pending' AND decision IS NULL
                          AND (confidence IN ('low','none') OR state='error')) to_review,
                      SUM(added) added
               FROM tracks WHERE transfer_id=?""", (tid,))[0]
        return {k: r[k] or 0 for k in r.keys()}

    # -- canciones
    def tracks(self, tid: int, where: str = "", args: tuple = ()) -> list[dict]:
        sql = "SELECT * FROM tracks WHERE transfer_id=?" + (f" AND ({where})" if where else "") + " ORDER BY pos"
        return [self._track_row(r) for r in self._rows(sql, (tid, *args))]

    def get_track(self, track_id: int) -> dict | None:
        rows = self._rows("SELECT * FROM tracks WHERE id=?", (track_id,))
        return self._track_row(rows[0]) if rows else None

    def update_track(self, track_id: int, **fields) -> None:
        for k in _JSON_COLS:
            if k in fields and fields[k] is not None:
                fields[k] = json.dumps(fields[k], ensure_ascii=False)
        sets = ", ".join(f"{k}=?" for k in fields)
        self._exec(f"UPDATE tracks SET {sets} WHERE id=?", (*fields.values(), track_id))

    def recent(self, tid: int, n: int = 8) -> list[dict]:
        """Últimas canciones resueltas, para el progreso en vivo."""
        rows = self._rows("SELECT * FROM tracks WHERE transfer_id=? AND done_at IS NOT NULL "
                          "ORDER BY done_at DESC LIMIT ?", (tid, n))
        return [self._track_row(r) for r in rows]

    def covers(self, tid: int, n: int = 4) -> list[str]:
        """Algunas portadas distintas de la playlist, para identificarla de un vistazo."""
        out: list[str] = []
        for r in self._rows("SELECT canonical, chosen FROM tracks WHERE transfer_id=? AND "
                            "(canonical IS NOT NULL OR chosen IS NOT NULL) ORDER BY pos LIMIT 60", (tid,)):
            url = (json.loads(r["canonical"]) if r["canonical"] else {}).get("cover") or \
                  (json.loads(r["chosen"]) if r["chosen"] else {}).get("thumb")
            if url and url not in out:
                out.append(url)
            if len(out) >= n:
                break
        return out

    def bulk_decide(self, tid: int, action: str) -> int:
        """Decisiones en lote desde la pantalla de revisión. Devuelve cuántas canciones cambió."""
        sql = {
            "confirm_low": "UPDATE tracks SET decision='confirmed' WHERE transfer_id=? AND added=0 "
                           "AND decision IS NULL AND confidence='low' AND chosen IS NOT NULL",
            "skip_pending": "UPDATE tracks SET decision='skipped' WHERE transfer_id=? AND added=0 AND decision IS NULL "
                            "AND state!='pending' AND (confidence IN ('low','none') OR state='error')",
            "reset": "UPDATE tracks SET decision=NULL WHERE transfer_id=? AND added=0 AND decision IS NOT NULL",
        }[action]
        return self._exec(sql, (tid,)).rowcount

    def mark_added(self, track_ids: list[int]) -> None:
        with self._lock:
            self._db.executemany("UPDATE tracks SET added=1 WHERE id=?", [(i,) for i in track_ids])
            self._db.commit()


def included(row: dict, include_low: bool = False) -> bool:
    """¿Esta canción entra en la playlist?"""
    if not row.get("chosen") or row.get("decision") == "skipped":
        return False
    if row.get("decision") in ("confirmed", "changed"):
        return True
    return row.get("confidence") in ("high", "medium") or (include_low and row.get("confidence") == "low")
