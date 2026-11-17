#!/usr/bin/env bash
# Arranca Liberté. La primera vez prepara el entorno (tarda un par de minutos).
set -e
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  echo "Preparando Liberté por primera vez…"
  python3 -m venv .venv
fi
if ! .venv/bin/python -c "import fastapi, uvicorn, ytmusicapi, playwright" 2>/dev/null; then
  .venv/bin/pip install -q -r requirements.txt
  .venv/bin/python -m playwright install chromium || echo "Aviso: sin navegador para el inicio de sesión guiado; podrás conectar pegando los datos de sesión."
fi
exec .venv/bin/python -m liberte "$@"
