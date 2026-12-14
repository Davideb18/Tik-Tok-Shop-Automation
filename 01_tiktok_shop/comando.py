#!/usr/bin/env python3
"""Punto di ingresso unico da terminale per TikTok Shop Italia.

Comandi:
  python3 01_tiktok_shop/comando.py pannello
  python3 01_tiktok_shop/comando.py verifica-gemini
  python3 01_tiktok_shop/comando.py stato
  python3 01_tiktok_shop/comando.py analizza-screenshot "/percorso/screenshot.jpg"
  python3 01_tiktok_shop/comando.py cerca-mercato --quanti 4
  python3 01_tiktok_shop/comando.py pulisci
  python3 01_tiktok_shop/comando.py test
"""

from pathlib import Path
import sys
import unittest

CARTELLA_SHOP = Path(__file__).resolve().parent
if str(CARTELLA_SHOP) not in sys.path:
    sys.path.insert(0, str(CARTELLA_SHOP))


def main() -> int:
    args = sys.argv[1:]
    if not args or args[0] == "pannello":
        from motore.pannello_web import avvia_pannello
        porta = int(args[1]) if len(args) > 1 else 8080
        avvia_pannello(porta)
        return 0
    if args[0] == "test":
        suite = unittest.defaultTestLoader.discover(str(CARTELLA_SHOP / "motore"), pattern="test_*.py")
        ris = unittest.TextTestRunner(verbosity=2).run(suite)
        return 0 if ris.wasSuccessful() else 1

    from motore.cli import main as cli_main
    return cli_main(args)


if __name__ == "__main__":
    sys.exit(main())
