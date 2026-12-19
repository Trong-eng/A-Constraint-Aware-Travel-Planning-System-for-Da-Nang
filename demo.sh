#!/bin/sh
# One local origin serves the React build and the Python solver.
set -eu
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  python3 -m venv .venv
fi
if ! .venv/bin/python -c 'import fastapi, uvicorn, httpx, ortools, pydantic; assert pydantic.__version__.startswith("2.") and ortools.__version__ == "9.15.6755"' >/dev/null 2>&1; then
  .venv/bin/python -m pip install -r demo/requirements.txt
fi
if [ ! -x frontend/node_modules/.bin/vite ] || [ frontend/package-lock.json -nt frontend/node_modules/.package-lock.json ]; then
  npm ci --prefix frontend --no-audit --no-fund
fi
npm run build --prefix frontend
exec .venv/bin/python -B -m uvicorn demo.api:app --host 127.0.0.1 --port "${PORT:-8765}"
