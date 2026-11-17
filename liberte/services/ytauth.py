"""Sesión de YouTube Music para usuarios no técnicos.

Vía principal: `start_browser_login()` abre una ventana de navegador, el usuario
inicia sesión como siempre y la app captura las cookies sola.
Respaldo: `save_pasted()` acepta un "Copiar como cURL" o cabeceras en cualquier formato.

La sesión se guarda solo en local (data/, fuera de git) y nunca se escribe en logs.
La cuenta no se deduce de `x-goog-authuser`: se enumeran todas y el usuario elige.
"""
from __future__ import annotations

import json
import re
import shutil
import threading
import time

from ytmusicapi import YTMusic

from .. import config

ORIGIN = "https://music.youtube.com"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/130.0.0.0 Safari/537.36")
REQUIRED_COOKIE = "__Secure-3PAPISID"
MAX_ACCOUNTS = 8


class AuthError(Exception):
    """Mensaje pensado para mostrar al usuario."""


# --- Sesión guardada -----------------------------------------------------------

def _load_cookie() -> str:
    try:
        return json.loads(config.YT_SESSION.read_text(encoding="utf-8"))["cookie"]
    except (OSError, ValueError, KeyError):
        raise AuthError("Todavía no has conectado tu cuenta de YouTube Music.") from None


def has_session() -> bool:
    return config.YT_SESSION.is_file()


def save_cookie(cookie: str) -> None:
    cookie = cookie.strip()
    if REQUIRED_COOKIE not in cookie:
        raise AuthError("No hay una sesión iniciada de YouTube Music en esos datos "
                        f"(falta la cookie {REQUIRED_COOKIE}). Inicia sesión y vuelve a intentarlo.")
    config.write_private(config.YT_SESSION, json.dumps({"cookie": cookie, "saved_at": time.time()}))


def forget() -> None:
    config.YT_SESSION.unlink(missing_ok=True)
    shutil.rmtree(config.BROWSER_PROFILE, ignore_errors=True)


def headers(cookie: str, account_index: int) -> dict:
    return {
        "cookie": cookie, "x-goog-authuser": str(account_index), "origin": ORIGIN, "x-origin": ORIGIN,
        "authorization": "SAPISIDHASH placeholder",   # ytmusicapi la recalcula en cada petición
        "user-agent": UA, "accept": "*/*", "content-type": "application/json",
    }


def client(account_index: int) -> YTMusic:
    return YTMusic(headers(_load_cookie(), account_index))


def list_accounts(make_client=client) -> list[dict]:
    """Todas las cuentas de Google de la sesión, para que el usuario elija destino."""
    accounts, seen = [], set()
    for i in range(MAX_ACCOUNTS):
        try:
            info = make_client(i).get_account_info()
        except AuthError:
            raise
        except Exception:
            break
        ident = (info.get("accountName"), info.get("channelHandle"))
        if not info.get("accountName") or ident in seen:
            break
        seen.add(ident)
        accounts.append({"index": i, "name": info.get("accountName"),
                         "handle": info.get("channelHandle") or "", "photo": info.get("accountPhotoUrl") or ""})
    if not accounts:
        raise AuthError("La sesión de YouTube Music ha caducado o no es válida. Vuelve a conectar la cuenta.")
    return accounts


# --- Respaldo: pegar cURL o cabeceras -----------------------------------------

_CURL_H = re.compile(r"""(?:-H|--header)\s+\$?(['"])(.*?)(?<!\\)\1""", re.S)
_CURL_B = re.compile(r"""(?:-b|--cookie)\s+\$?(['"])(.*?)(?<!\\)\1""", re.S)
_HEADER_NAME = re.compile(r"^:?[A-Za-z0-9-]+:?$")


def parse_pasted(text: str) -> str:
    """Extrae la cookie de un cURL, de cabeceras «nombre: valor», del formato de
    líneas alternas de Chrome DevTools o de un JSON de cabeceras."""
    text = (text or "").strip()
    if not text:
        raise AuthError("No has pegado nada.")
    found: dict[str, str] = {}
    if text.startswith("{"):
        try:
            found = {str(k).lower(): str(v) for k, v in json.loads(text).items()}
        except ValueError:
            pass
    elif re.match(r"curl(\.exe)?\s", text, re.I):
        text = text.replace('^"', '"').replace("^\n", "\n").replace("^%", "%")   # curl de cmd.exe
        for _, h in _CURL_H.findall(text):
            if ":" in h:
                k, v = h.split(":", 1)
                found[k.strip().lower()] = v.strip()
        m = _CURL_B.search(text)
        if m:
            found["cookie"] = m.group(2).strip()
    else:
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        i = 0
        while i < len(lines):
            ln = lines[i]
            if _HEADER_NAME.match(ln) and i + 1 < len(lines):      # Chrome: nombre y valor en líneas alternas
                found[ln.strip(":").lower()] = lines[i + 1]
                i += 2
                continue
            m = re.match(r"^:?([A-Za-z0-9-]+):\s*(.*)$", ln)
            if m:
                found[m.group(1).lower()] = m.group(2)
            i += 1
    cookie = found.get("cookie", "")
    if not cookie and REQUIRED_COOKIE in text and "\n" not in text:
        cookie = text       # han pegado solo el valor de la cookie
    if not cookie:
        raise AuthError("No he encontrado la cabecera «cookie» en lo que has pegado.")
    return cookie


def save_pasted(text: str) -> None:
    save_cookie(parse_pasted(text))


# --- Vía principal: ventana de inicio de sesión ---------------------------------

_login = {"state": "idle", "message": ""}
_login_lock = threading.Lock()


def login_status() -> dict:
    return dict(_login)


def cookie_header(cookies: list[dict]) -> str:
    """Cabecera cookie a partir de las cookies del navegador para music.youtube.com."""
    return "; ".join(f"{c['name']}={c['value']}" for c in cookies
                     if c.get("domain", "").lstrip(".").endswith(("youtube.com", "google.com")))


def _run_login(timeout_s: int) -> None:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        _login.update(state="error", message="Falta el componente de inicio de sesión. Instálalo con: "
                                             "pip install playwright  (o usa «Pegar datos de sesión»).")
        return
    try:
        with sync_playwright() as p:
            ctx = None
            errors = []
            for channel in ("chrome", "msedge", None):     # navegador del sistema antes que el incluido
                try:
                    ctx = p.chromium.launch_persistent_context(
                        str(config.BROWSER_PROFILE), headless=False, channel=channel,
                        args=["--disable-blink-features=AutomationControlled"],
                        ignore_default_args=["--enable-automation"], no_viewport=True)
                    break
                except Exception as e:      # ese navegador no está instalado
                    errors.append(str(e).splitlines()[0])
            if ctx is None:
                _login.update(state="error", message="No he podido abrir un navegador. Instala Chrome o ejecuta "
                                                     "«playwright install chromium».")
                return
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.goto(ORIGIN)
            _login.update(state="waiting", message="Inicia sesión en la ventana que se ha abierto.")
            deadline = time.time() + timeout_s
            while time.time() < deadline and _login["state"] == "waiting":
                try:
                    cookies = ctx.cookies([ORIGIN])
                except Exception:
                    _login.update(state="error", message="Se cerró la ventana antes de terminar.")
                    return
                if any(c["name"] == REQUIRED_COOKIE for c in cookies) and "music.youtube.com" in page.url:
                    time.sleep(2)       # deja que terminen de escribirse las cookies
                    save_cookie(cookie_header(ctx.cookies([ORIGIN])))
                    ctx.close()
                    _login.update(state="done", message="Cuenta conectada.")
                    return
                time.sleep(1)
            ctx.close()
            if _login["state"] == "waiting":
                _login.update(state="error", message="Se agotó el tiempo de espera del inicio de sesión.")
    except Exception as e:
        _login.update(state="error", message=f"No se pudo completar el inicio de sesión ({type(e).__name__}).")
    finally:
        # El perfil temporal contiene la sesión del navegador: no se conserva.
        shutil.rmtree(config.BROWSER_PROFILE, ignore_errors=True)


def start_browser_login(timeout_s: int = 300) -> dict:
    with _login_lock:
        if _login["state"] in ("starting", "waiting"):
            return login_status()
        _login.update(state="starting", message="Abriendo el navegador…")
        threading.Thread(target=_run_login, args=(timeout_s,), daemon=True).start()
    return login_status()


def cancel_login() -> None:
    if _login["state"] in ("starting", "waiting"):
        _login.update(state="idle", message="")
