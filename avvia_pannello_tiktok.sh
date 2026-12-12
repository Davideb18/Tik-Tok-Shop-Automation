#!/bin/zsh
# Avvio istantaneo (<0.1s) del Pannello Italiano TikTok Shop (zero .venv / zero npm)
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"

exec /usr/bin/python3 -m sistema_tiktok_shop.server_pannello "${1:-8080}"
