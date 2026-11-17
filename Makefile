.PHONY: run test eval eval-live

PY := .venv/bin/python

run:  ## Arranca la aplicación
	$(PY) -m liberte

test:  ## Tests (sin red)
	$(PY) -m pytest -q

eval:  ## Medición offline, antes y después (necesita eval/data)
	$(PY) eval/run_eval.py --offline --baseline

eval-live:  ## Medición que puede ir a la red para completar la caché
	$(PY) eval/run_eval.py --baseline -v
