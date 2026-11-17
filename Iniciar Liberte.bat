@echo off
rem Arranca Liberte en Windows. La primera vez prepara el entorno.
cd /d "%~dp0"
if not exist .venv-win\Scripts\python.exe (
  echo Preparando Liberte por primera vez...
  py -3 -m venv .venv-win || python -m venv .venv-win
  .venv-win\Scripts\python -m pip install -q -r requirements.txt
  .venv-win\Scripts\python -m playwright install chromium
)
.venv-win\Scripts\python -m liberte %*
pause
