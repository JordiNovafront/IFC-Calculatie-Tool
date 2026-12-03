#!/usr/bin/env bash
# Start de IFC-hoeveelhedentool op deze computer en open de browser.
# Eerste keer: installeert Python- en webpakketten (internet nodig voor de installatie, daarna niet meer).
set -euo pipefail
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  echo "Python-omgeving aanmaken (eenmalig)…"
  uv venv --python 3.12 .venv
  uv pip install --python .venv/bin/python -r pyproject.toml
fi
if [ ! -f frontend/dist/index.html ]; then
  echo "Webpagina bouwen (eenmalig)…"
  (cd frontend && npm ci && npm run build)
fi
exec .venv/bin/python -m backend.app.main --open
