#!/bin/zsh
# Avvia il Pannello TikTok Shop Italia (zero installazioni, parte in <0.1s)
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$DIR"

exec /usr/bin/python3 -c "import sys; sys.path.insert(0, '01_tiktok_shop'); from motore.pannello_web import avvia_pannello; avvia_pannello(${1:-8080})"
