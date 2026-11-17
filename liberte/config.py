"""Rutas locales. Todo lo sensible vive en DATA_DIR, que está en .gitignore."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.environ.get("LIBERTE_HOME") or ROOT / "data")
DB_PATH = DATA_DIR / "liberte.sqlite"
YT_SESSION = DATA_DIR / "ytmusic_session.json"
SPOTIFY_SESSION = DATA_DIR / "spotify_session.json"
BROWSER_PROFILE = DATA_DIR / "login-profile"


def write_private(path: Path, text: str) -> None:
    """Escribe un archivo legible solo por el usuario."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
