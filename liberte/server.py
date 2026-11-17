"""API local y servidor de la interfaz. Solo escucha en 127.0.0.1."""
from __future__ import annotations

import csv
import io
import json
import re
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import APP_NAME, __version__, canonical, config, textnorm as tn
from .matching import evaluate
from .models import Candidate, Track
from .pipeline import Pipeline
from .services import DESTINATIONS, exportify, spotify_api, ytauth
from .services.base import ImportErrorFriendly
from .store import Store, included

WEB = Path(__file__).parent / "web"
MAX_TRACKS = 10000


class NewTransfer(BaseModel):
    name: str = ""
    source: str = "exportify"
    csv: str = ""
    playlist_url: str = ""
    dest: str = "ytmusic"


class Decision(BaseModel):
    action: str                 # confirm | skip | choose | reset
    candidate_id: str = ""
    url: str = ""


class CreateBody(BaseModel):
    account_index: int
    name: str
    include_low: bool = False


class BulkBody(BaseModel):
    action: str                 # confirm_low | skip_pending | reset


class RenameBody(BaseModel):
    name: str


class PasteBody(BaseModel):
    text: str


class SpotifyLogin(BaseModel):
    client_id: str


def report_rows(store: Store, dest, tid: int) -> list[dict]:
    rows = []
    for r in store.tracks(tid):
        t, ch = r["track"], r["chosen"]
        if r["added"] or included(r):
            status = "transferida" if r["added"] else "lista para transferir"
        elif r["decision"] == "skipped":
            status = "omitida"
        elif ch:
            status = "dudosa sin confirmar"
        else:
            status = "no encontrada"
        rows.append({
            "n": r["pos"] + 1, "estado": status, "confianza": r["confidence"] or "",
            "decision": r["decision"] or "automática",
            "titulo": t["title"], "artistas": ", ".join(t["artists"]), "album": t["album"],
            "duracion_s": round(t["duration_s"]), "isrc": t["isrc"],
            "destino_titulo": ch["title"] if ch else "", "destino_artistas": ", ".join(ch["artists"]) if ch else "",
            "destino_album": ch["album"] if ch else "", "destino_duracion_s": ch["duration_s"] if ch else "",
            "destino_url": dest.item_url(ch["id"]) if ch else "",
            "motivos": " ".join(ch["reasons"]) if ch else (r["error"] or ""),
        })
    return rows


def create_app(store: Store | None = None, destinations: dict | None = None, use_canonical: bool = True) -> FastAPI:
    store = store or Store(config.DB_PATH)
    destinations = destinations or DESTINATIONS
    pipeline = Pipeline(store, destinations, use_canonical=use_canonical)
    app = FastAPI(title=APP_NAME, version=__version__, docs_url=None, redoc_url=None)
    app.state.store, app.state.pipeline = store, pipeline

    @app.middleware("http")
    async def same_origin_only(request: Request, call_next):
        # Otra web abierta en el navegador no debe poder dar órdenes a esta app local.
        origin = request.headers.get("origin")
        if origin and request.method != "GET" and origin.split("//")[-1] != request.headers.get("host"):
            return JSONResponse({"detail": "Origen no permitido."}, status_code=403)
        return await call_next(request)

    @app.exception_handler(ImportErrorFriendly)
    async def _import_error(_, exc):
        return JSONResponse({"detail": str(exc)}, status_code=400)

    @app.exception_handler(ytauth.AuthError)
    async def _auth_error(_, exc):
        return JSONResponse({"detail": str(exc)}, status_code=401)

    def transfer_or_404(tid: int) -> dict:
        t = store.get_transfer(tid)
        if not t:
            raise HTTPException(404, "Esa transferencia no existe.")
        t["searching"] = pipeline.running("search", tid)
        t["creating"] = pipeline.running("create", tid)
        t["covers"] = store.covers(tid)
        return t

    # -- interfaz
    @app.get("/", response_class=HTMLResponse)
    def index():
        return FileResponse(WEB / "index.html", headers={"Cache-Control": "no-store"})

    app.mount("/static", StaticFiles(directory=WEB), name="static")

    # -- transferencias
    @app.get("/api/transfers")
    def list_transfers():
        return [transfer_or_404(t["id"]) for t in store.list_transfers()]

    @app.post("/api/transfers")
    def new_transfer(body: NewTransfer):
        if body.dest not in destinations:
            raise HTTPException(400, "Destino desconocido.")
        if body.source == "exportify":
            tracks, name = exportify.parse(body.csv), body.name
        elif body.source == "spotify":
            name, tracks = spotify_api.fetch(body.playlist_url)
            name = body.name or name
        else:
            raise HTTPException(400, "Origen desconocido.")
        if len(tracks) > MAX_TRACKS:
            raise HTTPException(400, f"La playlist tiene más de {MAX_TRACKS} canciones.")
        name = (name or "Mi playlist").strip()[:150]
        tid = store.create_transfer(name, body.source, body.dest, [t.to_dict() for t in tracks])
        # Las pistas locales (sin artista) no se pueden buscar: se marcan desde el principio.
        for r in store.tracks(tid):
            if Track(**r["track"]).is_local:
                store.update_track(r["id"], state="done", confidence="none",
                                   error="Pista local sin artista: no se puede buscar automáticamente.")
        return transfer_or_404(tid)

    @app.get("/api/transfers/{tid}")
    def get_transfer(tid: int):
        return transfer_or_404(tid)

    @app.delete("/api/transfers/{tid}")
    def delete_transfer(tid: int):
        pipeline.pause(tid)
        store.delete_transfer(tid)
        return {"ok": True}

    @app.post("/api/transfers/{tid}/search")
    def start_search(tid: int):
        transfer_or_404(tid)
        pipeline.start_search(tid)
        return transfer_or_404(tid)

    @app.post("/api/transfers/{tid}/pause")
    def pause(tid: int):
        pipeline.pause(tid)
        return transfer_or_404(tid)

    @app.get("/api/transfers/{tid}/tracks")
    def tracks(tid: int, filter: str = "review", q: str = "", offset: int = 0, limit: int = 60):
        transfer_or_404(tid)
        where = {
            "review": "state!='pending' AND (confidence IN ('low','none') OR state='error')",
            "pending": "state!='pending' AND decision IS NULL AND (confidence IN ('low','none') OR state='error')",
            "medium": "confidence='medium'", "high": "confidence='high'",
            "low": "confidence='low'", "none": "state!='pending' AND confidence='none'", "all": "",
        }.get(filter, "")
        rows = store.tracks(tid, where)
        if q:
            nq = tn.norm(q)
            rows = [r for r in rows if nq in tn.norm(r["track"]["title"] + " " + " ".join(r["track"]["artists"]))]
        return {"total": len(rows), "items": rows[offset:offset + limit]}

    @app.get("/api/transfers/{tid}/recent")
    def recent(tid: int):
        transfer_or_404(tid)
        return store.recent(tid)

    @app.post("/api/transfers/{tid}/bulk")
    def bulk(tid: int, body: BulkBody):
        transfer_or_404(tid)
        if body.action not in ("confirm_low", "skip_pending", "reset"):
            raise HTTPException(400, "Acción desconocida.")
        return {"changed": store.bulk_decide(tid, body.action)}

    @app.patch("/api/transfers/{tid}")
    def rename(tid: int, body: RenameBody):
        transfer_or_404(tid)
        name = body.name.strip()[:150]
        if not name:
            raise HTTPException(400, "El nombre no puede estar vacío.")
        store.update_transfer(tid, name=name)
        return transfer_or_404(tid)

    # -- revisión
    @app.post("/api/tracks/{track_id}/decision")
    def decide(track_id: int, body: Decision):
        row = store.get_track(track_id)
        if not row:
            raise HTTPException(404, "Esa canción no existe.")
        if row["added"]:
            raise HTTPException(409, "Esa canción ya está en la playlist creada.")
        dest = destinations[store.get_transfer(row["transfer_id"])["dest"]]
        if body.action == "confirm":
            if not row["chosen"]:
                raise HTTPException(400, "No hay ninguna canción elegida que confirmar.")
            store.update_track(track_id, decision="confirmed")
        elif body.action == "skip":
            store.update_track(track_id, decision="skipped")
        elif body.action == "reset":
            store.update_track(track_id, decision=None)
        elif body.action == "choose":
            cand = next((a for a in row["alternatives"] or [] if a["id"] == body.candidate_id), None)
            if not cand and body.url:
                m = re.search(r"(?:v=|youtu\.be/|/watch/)([\w-]{11})", body.url) or re.fullmatch(r"\s*([\w-]{11})\s*", body.url)
                if not m:
                    raise HTTPException(400, "No reconozco ese enlace. Pega el enlace de la canción en YouTube Music.")
                found = dest.lookup(m.group(1))
                if not found:
                    raise HTTPException(404, "No he encontrado esa canción en el destino.")
                cand = evaluate(Track(**row["track"]), found).to_dict()
                store.update_track(track_id, alternatives=[cand, *(row["alternatives"] or [])])
            if not cand:
                raise HTTPException(400, "Elige una de las alternativas o pega un enlace.")
            store.update_track(track_id, chosen=cand, decision="changed")
        else:
            raise HTTPException(400, "Acción desconocida.")
        return store.get_track(track_id)

    @app.get("/api/tracks/{track_id}/preview")
    def preview(track_id: int):
        row = store.get_track(track_id)
        if not row:
            raise HTTPException(404)
        return {"url": canonical.fresh_preview(row["track"]["isrc"]) if row["track"]["isrc"] else ""}

    # -- cuenta de destino
    @app.get("/api/yt/status")
    def yt_status():
        return {"connected": ytauth.has_session(), "login": ytauth.login_status()}

    @app.post("/api/yt/login")
    def yt_login():
        return ytauth.start_browser_login()

    @app.post("/api/yt/login/cancel")
    def yt_login_cancel():
        ytauth.cancel_login()
        return ytauth.login_status()

    @app.post("/api/yt/paste")
    def yt_paste(body: PasteBody):
        ytauth.save_pasted(body.text)
        return {"connected": True}

    @app.post("/api/yt/logout")
    def yt_logout():
        ytauth.forget()
        return {"connected": False}

    @app.get("/api/transfers/{tid}/accounts")
    def accounts(tid: int):
        return destinations[transfer_or_404(tid)["dest"]].accounts()

    # -- crear la playlist
    @app.post("/api/transfers/{tid}/create")
    def create(tid: int, body: CreateBody):
        t = transfer_or_404(tid)
        if t["counts"]["searched"] < t["counts"]["total"]:
            raise HTTPException(409, "Termina la búsqueda antes de crear la playlist.")
        dest = destinations[t["dest"]]
        account = next((a for a in dest.accounts() if a["index"] == body.account_index), None)
        if not account:
            raise HTTPException(400, "Esa cuenta ya no está disponible. Vuelve a elegirla.")
        if t["account"] and t["playlist_id"] and t["account"]["index"] != account["index"]:
            raise HTTPException(409, f"Esta playlist ya se empezó a crear en la cuenta «{t['account']['name']}».")
        pipeline.start_create(tid, account, body.name.strip()[:150] or t["name"], body.include_low)
        return transfer_or_404(tid)

    # -- informe
    @app.get("/api/transfers/{tid}/report")
    def report(tid: int, format: str = "json"):
        t = transfer_or_404(tid)
        rows = report_rows(store, destinations[t["dest"]], tid)
        summary = {}
        for r in rows:
            summary[r["estado"]] = summary.get(r["estado"], 0) + 1
        slug = re.sub(r"[^\w-]+", "_", t["name"]).strip("_") or "playlist"
        if format == "csv":
            buf = io.StringIO()
            w = csv.DictWriter(buf, fieldnames=list(rows[0].keys()) if rows else ["n"])
            w.writeheader()
            w.writerows(rows)
            return Response("﻿" + buf.getvalue(), media_type="text/csv; charset=utf-8",
                            headers={"Content-Disposition": f'attachment; filename="informe_{slug}.csv"'})
        payload = {"playlist": t["name"], "cuenta": t["account"], "url": t["playlist_url"],
                   "resumen": summary, "canciones": rows}
        if format == "download":
            return Response(json.dumps(payload, ensure_ascii=False, indent=1), media_type="application/json",
                            headers={"Content-Disposition": f'attachment; filename="informe_{slug}.json"'})
        return payload

    # -- Spotify opcional
    @app.get("/api/spotify/status")
    def spotify_status():
        return {"connected": spotify_api.connected()}

    @app.post("/api/spotify/login")
    def spotify_login(body: SpotifyLogin, request: Request):
        redirect = f"http://127.0.0.1:{request.url.port or 80}/spotify/callback"
        return {"url": spotify_api.login_url(body.client_id.strip(), redirect), "redirect_uri": redirect}

    @app.get("/spotify/callback", response_class=HTMLResponse)
    def spotify_callback(code: str = "", state: str = "", error: str = ""):
        if error or not code:
            return HTMLResponse("<p>Spotify no concedió el acceso. Puedes cerrar esta pestaña.</p>", 400)
        spotify_api.finish_login(code, state)
        return "<p>Spotify conectado. Ya puedes cerrar esta pestaña y volver a Liberté.</p>"

    return app
