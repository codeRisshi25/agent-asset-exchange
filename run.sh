#!/usr/bin/env bash
# Launch the Agent Asset Exchange: build the web app if needed, seed the library, serve on :8765.
#   ./run.sh            library at data/exchange.db
#   PORT=9000 ./run.sh  other port
set -euo pipefail
cd "$(dirname "$0")"
PY=.venv/bin/python
PORT="${PORT:-8765}"
DB="${EXCHANGE_DB:-data/exchange.db}"
if [ ! -f web/dist/index.html ]; then
  (cd web && { [ -d node_modules ] || npm install; } && npm run build)
fi
$PY -m scripts.seed --db "$DB"
echo "Asset Exchange: http://127.0.0.1:$PORT"
exec $PY -m exchange.service --db "$DB" --port "$PORT"
