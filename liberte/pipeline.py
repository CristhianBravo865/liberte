"""Fases largas en segundo plano: buscar y crear la playlist. Ambas son reanudables:
cada canción (o lote) se guarda al terminar y al relanzar solo se hace lo pendiente."""
from __future__ import annotations

import threading
import time
from concurrent.futures import ThreadPoolExecutor

from . import canonical
from .finder import find
from .matching import NONE
from .models import Candidate, Track
from .store import Store, included

BATCH = 100
MAX_ALTERNATIVES = 12


class Pipeline:
    def __init__(self, store: Store, destinations: dict, workers: int = 4, use_canonical: bool = True):
        self.store = store
        self.destinations = destinations
        self.workers = workers
        self.use_canonical = use_canonical
        self._threads: dict[tuple[str, int], threading.Thread] = {}
        self._stop: dict[int, threading.Event] = {}
        self._lock = threading.Lock()

    # -- control
    def running(self, phase: str, tid: int) -> bool:
        t = self._threads.get((phase, tid))
        return bool(t and t.is_alive())

    def _start(self, phase: str, tid: int, target, *args) -> bool:
        with self._lock:
            if self.running(phase, tid):
                return False
            self._stop[tid] = threading.Event()
            t = threading.Thread(target=self._guard, args=(tid, target, *args), daemon=True)
            self._threads[(phase, tid)] = t
            t.start()
            return True

    def _guard(self, tid: int, target, *args) -> None:
        try:
            target(tid, *args)
        except Exception as e:
            self.store.update_transfer(tid, status="error", error=str(e)[:500])

    def pause(self, tid: int) -> None:
        if tid in self._stop:
            self._stop[tid].set()

    def wait(self, phase: str, tid: int, timeout: float = 60) -> None:
        t = self._threads.get((phase, tid))
        if t:
            t.join(timeout)

    # -- fase 2: buscar
    def cached_search(self, dest):
        def search(query: str, kind: str) -> list[Candidate]:
            key = f"{dest.key}:{kind}:{query}"
            hit = self.store.cache_get(key)
            if hit is None:
                hit = [c.to_dict() for c in dest.search(query, kind)]
                self.store.cache_set(key, hit)
            return [Candidate.from_dict(d) for d in hit]
        return search

    def match_one(self, row: dict, search) -> None:
        track = Track(**row["track"])
        try:
            canon = {}
            if self.use_canonical and not track.is_local:
                canon = canonical.resolve(track.isrc, track.album, self.store.cache_get, self.store.cache_set)
                track.alt_albums = canon.get("alt_albums") or []
            res = find(track, search)
            self.store.update_track(
                row["id"], state="done", confidence=res.confidence, error=None, done_at=time.time(),
                canonical=canon or None,
                chosen=res.chosen.to_dict() if res.chosen else None,
                alternatives=[v.to_dict() for v in res.alternatives[:MAX_ALTERNATIVES]])
        except Exception as e:
            # Fallo de red u otro: queda marcada y se reintenta al reanudar.
            self.store.update_track(row["id"], state="error", confidence=NONE, error=str(e)[:300])

    def start_search(self, tid: int) -> bool:
        return self._start("search", tid, self._search)

    def _search(self, tid: int) -> None:
        transfer = self.store.get_transfer(tid)
        search = self.cached_search(self.destinations[transfer["dest"]])
        stop = self._stop[tid]
        self.store.update_transfer(tid, status="searching", error=None)
        pending = self.store.tracks(tid, "state IN ('pending','error')")

        def work(row):
            if not stop.is_set():
                self.match_one(row, search)

        with ThreadPoolExecutor(self.workers) as ex:
            list(ex.map(work, pending))
        left = self.store.tracks(tid, "state='pending'")
        self.store.update_transfer(tid, status="imported" if left else "review")

    # -- fase 4: crear la playlist
    def start_create(self, tid: int, account: dict, name: str, include_low: bool) -> bool:
        return self._start("create", tid, self._create, account, name, include_low)

    def _create(self, tid: int, account: dict, name: str, include_low: bool) -> None:
        transfer = self.store.get_transfer(tid)
        dest = self.destinations[transfer["dest"]]
        stop = self._stop[tid]
        self.store.update_transfer(tid, status="creating", error=None, account=account)
        playlist_id = transfer["playlist_id"]
        if not playlist_id:
            playlist_id = dest.create_playlist(account["index"], name, "Transferida con Liberté")
            # Se guarda antes de añadir nada: si se corta, se continúa en la misma playlist.
            self.store.update_transfer(tid, playlist_id=playlist_id, playlist_url=dest.playlist_url(playlist_id))
        todo = [r for r in self.store.tracks(tid, "added=0") if included(r, include_low)]
        for i in range(0, len(todo), BATCH):
            if stop.is_set():
                self.store.update_transfer(tid, status="review")
                return
            batch = todo[i:i + BATCH]
            self._add_with_retry(dest, account["index"], playlist_id, [r["chosen"]["id"] for r in batch])
            self.store.mark_added([r["id"] for r in batch])
        self.store.update_transfer(tid, status="done")

    @staticmethod
    def _add_with_retry(dest, account_index: int, playlist_id: str, ids: list[str], retries: int = 3) -> None:
        for attempt in range(retries):
            try:
                dest.add_items(account_index, playlist_id, ids)
                return
            except Exception:
                if attempt == retries - 1:
                    raise
                time.sleep(2 * (attempt + 1))
