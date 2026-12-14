"""Comandi rapidi da terminale per TikTok Shop Studio v2."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import List, Optional

from .catalogo_prodotti import (
    cerca_opportunita_mercato_italia,
    ottieni_classifica_prodotti,
    pulisci_residui_orfani,
)
from .consegna_e_risultati import stato_connettori
from .gemini_api import ErroreGemini, fase_calendario, pulisci_file_temporanei, verifica_connessione_gemini
from .libreria_avatar import carica_libreria_avatar


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="tiktok_shop", description="TikTok Shop Studio v2")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("stato", help="Mostra stato sistema, catalogo e collegamenti.")
    sub.add_parser("verifica-gemini", help="Verifica velocità e funzionamento della chiave Gemini.")
    sub.add_parser("classifica", help="Mostra la classifica dei prodotti dal più conveniente.")

    p_shot = sub.add_parser("analizza-screenshot", help="Analizza 1 o più screenshot dello stesso prodotto.")
    p_shot.add_argument("percorsi", nargs="+", help="Uno o più file immagine del prodotto.")

    p_mkt = sub.add_parser("cerca-mercato", help="Trova nuovi prodotti solidi ad alta conversione in Italia.")
    p_mkt.add_argument("--quanti", type=int, default=4)

    sub.add_parser("pulisci", help="Rimuove file temporanei ed eventuali residui orfani non più nel catalogo.")

    args = parser.parse_args(argv)
    try:
        if args.cmd == "stato":
            cls = ottieni_classifica_prodotti()
            print(
                json.dumps(
                    {
                        "calendario": fase_calendario(),
                        "connettori": stato_connettori(),
                        "prodotti_in_catalogo": cls["totale"],
                        "prodotto_consigliato": (cls["vincitore"] or {}).get("nome_prodotto"),
                        "avatar_disponibili": len(carica_libreria_avatar()),
                    },
                    indent=2,
                    ensure_ascii=False,
                )
            )
            return 0

        if args.cmd == "verifica-gemini":
            ris = verifica_connessione_gemini()
            print(json.dumps(ris, indent=2, ensure_ascii=False))
            return 0 if ris.get("ok") else 1

        if args.cmd == "classifica":
            print(json.dumps(ottieni_classifica_prodotti(), indent=2, ensure_ascii=False))
            return 0

        if args.cmd == "analizza-screenshot":
            from .catalogo_prodotti import aggiungi_prodotto_multifoto
            from .generatore import genera_piano_studio

            files = [Path(p).expanduser() for p in args.percorsi]
            prod = aggiungi_prodotto_multifoto(files)
            piano = genera_piano_studio(prod["id_prodotto"]) if prod.get("semaforo") != "ROSSO" else None
            print(json.dumps({"prodotto": prod, "piano": piano}, indent=2, ensure_ascii=False))
            return 0

        if args.cmd == "cerca-mercato":
            print(json.dumps(cerca_opportunita_mercato_italia(quanti=args.quanti), indent=2, ensure_ascii=False))
            return 0

        if args.cmd == "pulisci":
            tmp_n = pulisci_file_temporanei()
            orf = pulisci_residui_orfani()
            print(json.dumps({"file_temp_rimossi": tmp_n, **orf}, indent=2, ensure_ascii=False))
            return 0

    except ErroreGemini as exc:
        print(json.dumps({"errore_gemini": str(exc)}, indent=2, ensure_ascii=False), file=sys.stderr)
        return 1
    except Exception as exc:
        print(json.dumps({"errore": str(exc)}, indent=2, ensure_ascii=False), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
