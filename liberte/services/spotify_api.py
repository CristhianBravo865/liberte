"""Origen opcional: API de Spotify con OAuth PKCE (sin client secret).

AVISO: Spotify exige que el dueño de la app de desarrollador tenga Premium
(403 «Active premium subscription required for the owner of the app»). Por eso
la vía principal es el CSV de Exportify; esto queda para quien tenga Premium.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import secrets
import time
from urllib.parse import urlencode

import requests

from .. import config
from ..models import Track
from .base import ImportErrorFriendly

key = "spotify"
label = "Spotify (API, requiere Premium)"
SCOPE = "playlist-read-private playlist-read-collaborative"
_pending: dict[str, dict] = {}      # state -> {verifier, client_id, redirect_uri}


def login_url(client_id: str, redirect_uri: str) -> str:
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    state = secrets.token_urlsafe(16)
    _pending[state] = {"verifier": verifier, "client_id": client_id, "redirect_uri": redirect_uri}
    return "https://accounts.spotify.com/authorize?" + urlencode({
        "client_id": client_id, "response_type": "code", "redirect_uri": redirect_uri, "scope": SCOPE,
        "code_challenge_method": "S256", "code_challenge": challenge, "state": state})


def finish_login(code: str, state: str) -> None:
    p = _pending.pop(state, None)
    if not p:
        raise ImportErrorFriendly("La autorización de Spotify no corresponde a esta sesión. Vuelve a intentarlo.")
    r = requests.post("https://accounts.spotify.com/api/token", timeout=20, data={
        "grant_type": "authorization_code", "code": code, "redirect_uri": p["redirect_uri"],
        "client_id": p["client_id"], "code_verifier": p["verifier"]})
    if r.status_code != 200:
        raise ImportErrorFriendly("Spotify rechazó la autorización.")
    tok = r.json()
    config.write_private(config.SPOTIFY_SESSION, json.dumps({
        "access_token": tok["access_token"], "expires_at": time.time() + tok.get("expires_in", 3600)}))


def connected() -> bool:
    try:
        return json.loads(config.SPOTIFY_SESSION.read_text())["expires_at"] > time.time() + 60
    except (OSError, ValueError, KeyError):
        return False


def _api(url: str) -> dict:
    token = json.loads(config.SPOTIFY_SESSION.read_text())["access_token"]
    for _ in range(4):
        r = requests.get(url, headers={"Authorization": f"Bearer {token}"}, timeout=20)
        if r.status_code == 429:
            time.sleep(int(r.headers.get("Retry-After", "2")) + 1)
            continue
        if r.status_code == 403:
            raise ImportErrorFriendly(
                "Spotify bloquea su API si el dueño de la app no tiene Premium. Usa la importación por CSV de Exportify.")
        if r.status_code != 200:
            raise ImportErrorFriendly(f"Spotify respondió con un error ({r.status_code}).")
        return r.json()
    raise ImportErrorFriendly("Spotify está limitando las peticiones. Inténtalo más tarde.")


def fetch(playlist_url: str) -> tuple[str, list[Track]]:
    if not connected():
        raise ImportErrorFriendly("Conecta primero tu cuenta de Spotify.")
    m = re.search(r"playlist[/:]([A-Za-z0-9]+)", playlist_url)
    pid = m.group(1) if m else playlist_url.strip()
    name = _api(f"https://api.spotify.com/v1/playlists/{pid}?fields=name")["name"]
    tracks: list[Track] = []
    url = f"https://api.spotify.com/v1/playlists/{pid}/tracks?limit=100&additional_types=track"
    while url:
        page = _api(url)
        for it in page.get("items", []):
            t = it.get("track")
            if not t or t.get("type") != "track" or not t.get("name"):
                continue
            tracks.append(Track(
                title=t["name"], artists=[a["name"] for a in t.get("artists", []) if a.get("name")] or [""],
                album=(t.get("album") or {}).get("name") or "", duration_s=(t.get("duration_ms") or 0) / 1000,
                isrc=((t.get("external_ids") or {}).get("isrc") or "").upper(),
                explicit=t.get("explicit"), uri=t.get("uri") or ""))
        url = page.get("next")
    return name, tracks
