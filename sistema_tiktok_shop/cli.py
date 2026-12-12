"""Interfaccia a riga di comando (CLI) in italiano per TikTok Shop Italia.

Esempi d'uso:
  python3 -m sistema_tiktok_shop.cli stato
  python3 -m sistema_tiktok_shop.cli analizza-screenshot "/percorso/screenshot.jpg"
  python3 -m sistema_tiktok_shop.cli genera-pacchetto --nome "Siero Coreano" --prezzo 18.50 --commissione-pct 18
  python3 -m sistema_tiktok_shop.cli scansione-giornaliera --quanti 2
  python3 -m sistema_tiktok_shop.cli lista-pacchetti
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path
from typing import List, Optional

from sistema_tiktok_shop.configurazione import (
    CARTELLA_PACCHETTI,
    calcola_contesto_stagionale,
    impostazioni,
)
from sistema_tiktok_shop.generatore_prompt import (
    genera_pacchetto_completo,
    lista_pacchetti_salvati,
)
from sistema_tiktok_shop.memoria_prodotti import carica_avatar, carica_storico
from sistema_tiktok_shop.notifiche_telegram import invia_pacchetto_telegram
from sistema_tiktok_shop.scanner_tendenze import scansiona_opportunita_giornaliere
from sistema_tiktok_shop.valutatore_prodotto import (
    valuta_da_screenshot,
    valuta_prodotto_manuale,
)


def _cmd_stato() -> int:
    contesto = calcola_contesto_stagionale()
    storico = carica_storico()
    avatar = carica_avatar()
    pacchetti = lista_pacchetti_salvati(limite=50)
    riepilogo = {
        "data_oggi": contesto["data_iso"],
        "fase_stagionale": contesto["etichetta"],
        "angolo_attivo": contesto["angolo_copy"],
        "gemini_api_attiva": impostazioni.ha_chiave_gemini,
        "telegram_attivo": impostazioni.ha_telegram,
        "avatar_bloccato": avatar.get("nome"),
        "ultimo_archetipo_usato": storico.get("ultimo_archetipo_usato") or "nessuno",
        "prodotti_in_memoria": len(storico.get("prodotti_valutati", [])),
        "pacchetti_pronti_su_disco": len(pacchetti),
        "cartella_pacchetti": str(CARTELLA_PACCHETTI),
    }
    print(json.dumps(riepilogo, indent=2, ensure_ascii=False))
    return 0


def _cmd_analizza_screenshot(args: argparse.Namespace) -> int:
    percorso = Path(args.percorso).expanduser()
    valutazione = valuta_da_screenshot(percorso)
    risposta = {"valutazione": valutazione, "pacchetto": None, "telegram": None}

    if valutazione["approvato"] or args.forza_pacchetto:
        pacchetto = genera_pacchetto_completo(valutazione=valutazione, salva_su_disco=True)
        risposta["pacchetto"] = {
            "percorso_markdown": pacchetto.get("percorso_markdown"),
            "percorso_foto_pulita": valutazione.get("percorso_foto_pulita"),
            "archetipo": pacchetto.get("archetipo"),
            "hook_principale": pacchetto.get("hook_principale"),
        }
        if args.invia_telegram:
            risposta["telegram"] = invia_pacchetto_telegram(pacchetto)

    print(json.dumps(risposta, indent=2, ensure_ascii=False))
    return 0


def _cmd_genera_pacchetto(args: argparse.Namespace) -> int:
    foto = Path(args.foto).expanduser() if args.foto else None
    valutazione = valuta_prodotto_manuale(
        nome_prodotto=args.nome,
        prezzo_eur=args.prezzo,
        commissione_eur=args.commissione_eur,
        commissione_pct=args.commissione_pct,
        categoria=args.categoria,
        numero_pezzi=args.pezzi,
        finestra_consegna=args.consegna or "",
        descrizione_breve=args.descrizione or "",
        percorso_foto=foto,
    )
    if not valutazione["approvato"] and not args.forza_pacchetto:
        print(
            json.dumps(
                {
                    "esito": valutazione["esito"],
                    "motivo": valutazione["motivo_verdetto"],
                    "suggerimento": "Usa --forza-pacchetto se vuoi generare comunque i prompt.",
                },
                indent=2,
                ensure_ascii=False,
            )
        )
        return 0

    pacchetto = genera_pacchetto_completo(
        valutazione=valutazione,
        archetipo_forzato=args.archetipo,
        salva_su_disco=True,
    )
    esito_tg = invia_pacchetto_telegram(pacchetto) if args.invia_telegram else None
    print(
        json.dumps(
            {
                "esito": valutazione["esito"],
                "nome_prodotto": valutazione["nome_prodotto"],
                "archetipo": pacchetto["archetipo"],
                "hook_principale": pacchetto["hook_principale"],
                "percorso_markdown": pacchetto.get("percorso_markdown"),
                "percorso_foto_pulita": valutazione.get("percorso_foto_pulita"),
                "telegram": esito_tg,
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0


def _cmd_scansione_giornaliera(args: argparse.Namespace) -> int:
    risultato = scansiona_opportunita_giornaliere(quanti=args.quanti, genera_pacchetti=True)
    invii_tg = []
    if args.invia_telegram:
        for pkg in risultato["pacchetti"]:
            invii_tg.append(invia_pacchetto_telegram(pkg))

    # Scrive un file indice giornaliero immediato da aprire
    oggi_iso = date.today().isoformat()
    riepilogo_md = CARTELLA_PACCHETTI / f"RIEPILOGO_{oggi_iso}.md"
    righe = [
        f"# Riepilogo Opportunità TikTok Shop Italia — {oggi_iso}",
        "",
        f"- **Fase Attiva**: {risultato['fase_stagionale']['etichetta']}",
        f"- **Angolo Consigliato**: {risultato['fase_stagionale']['angolo_copy']}",
        f"- **Prodotti Selezionati Oggi**: {risultato['prodotti_trovati']}",
        "",
    ]
    for idx, pkg in enumerate(risultato["pacchetti"], 1):
        val = pkg["valutazione"]
        righe.extend(
            [
                f"## {idx}. {val['nome_prodotto']} (`{val['prezzo_eur']:.2f}€` -> Guadagno `~{val['commissione_eur']:.2f}€`)",
                f"- **Cerca nel Marketplace TikTok Shop**: `{val.get('query_marketplace_tiktok', val['nome_prodotto'])}`",
                f"- **Archetipo**: `{pkg['archetipo']}`",
                f"- **Hook Slide 1**: {pkg['hook_principale']}",
                f"- **Pacchetto Completo**: `{pkg.get('percorso_markdown')}`",
                "",
            ]
        )
    riepilogo_md.write_text("\n".join(righe), encoding="utf-8")

    print(
        json.dumps(
            {
                "data_scansione": risultato["data_scansione"],
                "prodotti_trovati": risultato["prodotti_trovati"],
                "riepilogo_giornaliero_md": str(riepilogo_md),
                "pacchetti_creati": [p.get("percorso_markdown") for p in risultato["pacchetti"]],
                "telegram": invii_tg,
            },
            indent=2,
            ensure_ascii=False,
        )
    )
    return 0


def _cmd_lista_pacchetti() -> int:
    elenco = []
    for p in lista_pacchetti_salvati(limite=20):
        val = p.get("valutazione") or {}
        elenco.append(
            {
                "generato_il": p.get("generato_il"),
                "nome_prodotto": val.get("nome_prodotto"),
                "esito": val.get("esito"),
                "prezzo_eur": val.get("prezzo_eur"),
                "commissione_eur": val.get("commissione_eur"),
                "archetipo": p.get("archetipo"),
                "hook_principale": p.get("hook_principale"),
                "percorso_markdown": p.get("percorso_markdown"),
            }
        )
    print(json.dumps(elenco, indent=2, ensure_ascii=False))
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="sistema_tiktok_shop",
        description="Automazione ricerca, valutazione estetica e prompt Nano Banana 3 / Google Flow per TikTok Shop Italia.",
    )
    sub = parser.add_subparsers(dest="comando", required=True)

    sub.add_parser("stato", help="Mostra stato sistema, calendario stagionale e memoria.")

    p_shot = sub.add_parser("analizza-screenshot", help="Valuta screenshot iPhone TikTok Shop, ritaglia foto e genera prompt.")
    p_shot.add_argument("percorso", help="Percorso dello screenshot JPG/PNG.")
    p_shot.add_argument("--forza-pacchetto", action="store_true", help="Genera i prompt anche se il prodotto è scartato.")
    p_shot.add_argument("--invia-telegram", action="store_true", help="Invia il pacchetto anche su Telegram.")

    p_gen = sub.add_parser("genera-pacchetto", help="Genera pacchetto prompt da dati prodotto.")
    p_gen.add_argument("--nome", required=True, help="Nome del prodotto.")
    p_gen.add_argument("--prezzo", type=float, required=True, help="Prezzo in euro.")
    p_gen.add_argument("--commissione-eur", type=float, default=None, help="Guadagno netto in euro a vendita.")
    p_gen.add_argument("--commissione-pct", type=float, default=None, help="Percentuale commissione (es. 18).")
    p_gen.add_argument("--categoria", default="Skincare & Beauty", help="Categoria prodotto.")
    p_gen.add_argument("--pezzi", type=int, default=1, help="Numero di pezzi fisici.")
    p_gen.add_argument("--consegna", default="", help="Finestra consegna (es. 'Consegna entro 18 dic').")
    p_gen.add_argument("--descrizione", default="", help="Breve descrizione visiva.")
    p_gen.add_argument("--foto", default="", help="Percorso foto/screenshot opzionale.")
    p_gen.add_argument("--archetipo", default=None, help="Forza un archetipo specifico.")
    p_gen.add_argument("--forza-pacchetto", action="store_true", help="Genera anche se sconsigliato.")
    p_gen.add_argument("--invia-telegram", action="store_true", help="Invia su Telegram.")

    p_scan = sub.add_parser("scansione-giornaliera", help="Trova prodotti freschi Italia e genera i pacchetti del giorno.")
    p_scan.add_argument("--quanti", type=int, default=2, help="Numero prodotti da generare (1-5).")
    p_scan.add_argument("--invia-telegram", action="store_true", help="Invia su Telegram.")

    sub.add_parser("lista-pacchetti", help="Elenca gli ultimi pacchetti salvati.")

    args = parser.parse_args(argv)
    if args.comando == "stato":
        return _cmd_stato()
    if args.comando == "analizza-screenshot":
        return _cmd_analizza_screenshot(args)
    if args.comando == "genera-pacchetto":
        return _cmd_genera_pacchetto(args)
    if args.comando == "scansione-giornaliera":
        return _cmd_scansione_giornaliera(args)
    if args.comando == "lista-pacchetti":
        return _cmd_lista_pacchetti()
    return 1


if __name__ == "__main__":
    sys.exit(main())
