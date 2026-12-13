#!/bin/zsh
# Launcher compatibile: se il vecchio .venv/frontend non è installato, avvia subito il nuovo Pannello Italiano istantaneo
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"

if [[ ! -x "$DIR/.venv/bin/python" ]]; then
  echo "Ambiente legacy (.venv) non presente: avvio diretto del nuovo Pannello TikTok Shop Italia (0 dipendenze)..."
  exec /usr/bin/python3 -m sistema_tiktok_shop.server_pannello "${1:-8080}"
fi

echo "Avvio Backend FastAPI legacy su http://127.0.0.1:8000 ..."
"$DIR/.venv/bin/python" -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 &
BACK_PID=$!

echo "Avvio Dashboard React legacy su http://localhost:5173 ..."
cd "$DIR/frontend"
npm run dev &
FRONT_PID=$!

trap "kill $BACK_PID $FRONT_PID 2>/dev/null" EXIT
wait
