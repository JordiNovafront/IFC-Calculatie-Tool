@echo off
rem Start de IFC-hoeveelhedentool op deze computer en open de browser.
rem Eerste keer: installeert Python- en webpakketten (internet nodig voor de installatie, daarna niet meer).
cd /d "%~dp0"
if not exist .venv\Scripts\python.exe (
  echo Python-omgeving aanmaken (eenmalig^)...
  uv venv --python 3.12 .venv || goto fout
  uv pip install --python .venv\Scripts\python.exe -r pyproject.toml || goto fout
)
if not exist frontend\dist\index.html (
  echo Webpagina bouwen (eenmalig^)...
  pushd frontend
  call npm ci || goto fout
  call npm run build || goto fout
  popd
)
.venv\Scripts\python.exe -m backend.app.main --open
goto :eof
:fout
echo Starten mislukt. Zie de melding hierboven.
pause
