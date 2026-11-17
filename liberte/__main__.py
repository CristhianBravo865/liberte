"""Arranque: python -m liberte"""
import argparse
import shutil
import subprocess
import threading
import webbrowser

import uvicorn

from . import APP_NAME
from .server import create_app


def open_browser(url: str) -> None:
    # En WSL, abrir el navegador de Windows; en el resto, el predeterminado.
    for cmd in (["wslview", url], ["cmd.exe", "/c", "start", "", url]):
        if shutil.which(cmd[0]):
            try:
                subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                return
            except OSError:
                pass
    webbrowser.open(url)


def main() -> None:
    ap = argparse.ArgumentParser(prog="liberte", description=f"{APP_NAME}: transfiere tu música exacta.")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true", help="no abrir el navegador al arrancar")
    args = ap.parse_args()
    url = f"http://127.0.0.1:{args.port}"
    print(f"\n  {APP_NAME} está en  {url}\n  (Ctrl+C para salir)\n")
    if not args.no_browser:
        threading.Timer(1.0, open_browser, [url]).start()
    uvicorn.run(create_app(), host="127.0.0.1", port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
