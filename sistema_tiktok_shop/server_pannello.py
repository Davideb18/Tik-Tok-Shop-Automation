"""Server Web Locale Istantaneo per il Pannello TikTok Shop Italia.

Basato su `ThreadingHTTPServer` della libreria standard Python:
- 0 dipendenze npm / pip esterne
- Avvio < 80ms
- Richieste concorrenti non bloccanti (anteprime immagini veloci anche durante chiamate AI)
- Supporta upload/incolla diretto screenshot iPhone (Cmd+V), valutazione manuale e scansione giornaliera.
"""

from __future__ import annotations

import base64
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
import re
import socket
import sys
import time
import urllib.parse
from pathlib import Path
from typing import Any, Dict, Tuple

from sistema_tiktok_shop.configurazione import (
    CARTELLA_IMMAGINI_RITAGLIATE,
    CARTELLA_PACCHETTI,
    CARTELLA_UPLOAD_TEMP,
    assicura_cartelle,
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

PERCORSO_HTML = Path(__file__).resolve().parent / "interfaccia_pannello.html"
MAX_CORPO_BYTES = 16 * 1024 * 1024  # 16 MB max per screenshot ad alta risoluzione


class ServerRiusabile(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


class GestorePannelloTikTok(BaseHTTPRequestHandler):
    """Gestore API REST + UI statica in italiano."""

    def log_message(self, fmt: str, *args: Any) -> None:
        # Log compatto e sicuro anche prima del completamento di parse_request()
        cmd = getattr(self, "command", "-")
        pth = getattr(self, "path", "-")
        sys.stdout.write(f"[Pannello] {cmd} {pth} -> {fmt % args}\n")

    def _invia_json(self, dati: Any, codice: int = HTTPStatus.OK) -> None:
        corpo = json.dumps(dati, ensure_ascii=False).encode("utf-8")
        self.send_response(codice)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(corpo)

    def _leggi_json_richiesta(self) -> Dict[str, Any]:
        lunghezza = int(self.headers.get("Content-Length") or "0")
        if lunghezza <= 0:
            return {}
        if lunghezza > MAX_CORPO_BYTES:
            raise ValueError("File troppo grande (massimo 16 MB).")
        grezzo = self.rfile.read(lunghezza)
        return json.loads(grezzo.decode("utf-8"))

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        rotta = parsed.path

        if rotta in ("/", "/index.html"):
            contenuto = PERCORSO_HTML.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(contenuto)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(contenuto)
            return

        if rotta == "/api/stato":
            contesto = calcola_contesto_stagionale()
            storico = carica_storico()
            avatar = carica_avatar()
            self._invia_json(
                {
                    "stato": "attivo",
                    "contesto_stagionale": contesto,
                    "gemini_attivo": impostazioni.ha_chiave_gemini,
                    "telegram_attivo": impostazioni.ha_telegram,
                    "avatar": avatar,
                    "prodotti_in_memoria": len(storico.get("prodotti_valutati", [])),
                    "ultimo_archetipo": storico.get("ultimo_archetipo_usato") or "",
                }
            )
            return

        if rotta == "/api/pacchetti":
            self._invia_json({"pacchetti": lista_pacchetti_salvati(limite=30)})
            return

        if rotta == "/api/immagine":
            qs = urllib.parse.parse_qs(parsed.query)
            percorso_str = (qs.get("percorso") or [""])[0]
            if not percorso_str:
                self._invia_json({"errore": "Percorso mancante."}, HTTPStatus.BAD_REQUEST)
                return
            richiesto = Path(percorso_str).resolve()
            radici_consentite = (
                CARTELLA_IMMAGINI_RITAGLIATE.resolve(),
                CARTELLA_UPLOAD_TEMP.resolve(),
                CARTELLA_PACCHETTI.resolve(),
            )
            if not any(str(richiesto).startswith(str(r)) for r in radici_consentite) or not richiesto.is_file():
                self._invia_json({"errore": "Immagine non accessibile."}, HTTPStatus.FORBIDDEN)
                return
            dati_img = richiesto.read_bytes()
            mime, _ = mimetypes.guess_type(str(richiesto))
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", mime or "image/jpeg")
            self.send_header("Content-Length", str(len(dati_img)))
            self.send_header("Content-Disposition", f'inline; filename="{richiesto.name}"')
            self.end_headers()
            self.wfile.write(dati_img)
            return

        self._invia_json({"errore": "Rotta non trovata."}, HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        rotta = parsed.path

        try:
            dati = self._leggi_json_richiesta()
        except Exception as exc:
            self._invia_json({"errore": f"Richiesta non valida: {exc}"}, HTTPStatus.BAD_REQUEST)
            return

        try:
            if rotta == "/api/analizza-screenshot":
                b64_raw = str(dati.get("immagine_base64") or "").strip()
                if not b64_raw:
                    self._invia_json({"errore": "Nessuna immagine ricevuta."}, HTTPStatus.BAD_REQUEST)
                    return
                if "," in b64_raw and b64_raw.startswith("data:"):
                    b64_raw = b64_raw.split(",", 1)[1]

                nome_orig = re.sub(r"[^a-zA-Z0-9._-]+", "_", str(dati.get("nome_file") or "screenshot.jpg"))
                est = Path(nome_orig).suffix.lower()
                if est not in (".jpg", ".jpeg", ".png", ".webp"):
                    est = ".jpg"

                assicura_cartelle()
                salvato = CARTELLA_UPLOAD_TEMP / f"shot_{int(time.time() * 1000)}{est}"
                salvato.write_bytes(base64.b64decode(b64_raw))

                forza = bool(dati.get("forza_pacchetto", False))
                valutazione = valuta_da_screenshot(salvato)
                pacchetto = None
                if valutazione["approvato"] or forza:
                    pacchetto = genera_pacchetto_completo(valutazione=valutazione, salva_su_disco=True)
                    if dati.get("invia_telegram"):
                        invia_pacchetto_telegram(pacchetto)

                self._invia_json({"valutazione": valutazione, "pacchetto": pacchetto})
                return

            if rotta == "/api/genera-manuale":
                nome = str(dati.get("nome_prodotto") or "").strip()
                if not nome:
                    self._invia_json({"errore": "Inserisci il nome del prodotto."}, HTTPStatus.BAD_REQUEST)
                    return
                prezzo = float(dati.get("prezzo_eur") or 19.90)
                comm_eur = float(dati["commissione_eur"]) if dati.get("commissione_eur") else None
                comm_pct = float(dati["commissione_pct"]) if dati.get("commissione_pct") else None
                pezzi = int(dati.get("numero_pezzi") or 1)
                categoria = str(dati.get("categoria") or "Skincare & Beauty")
                consegna = str(dati.get("finestra_consegna") or "")
                forza = bool(dati.get("forza_pacchetto", True))

                valutazione = valuta_prodotto_manuale(
                    nome_prodotto=nome,
                    prezzo_eur=prezzo,
                    commissione_eur=comm_eur,
                    commissione_pct=comm_pct,
                    categoria=categoria,
                    numero_pezzi=pezzi,
                    finestra_consegna=consegna,
                )
                pacchetto = None
                if valutazione["approvato"] or forza:
                    pacchetto = genera_pacchetto_completo(valutazione=valutazione, salva_su_disco=True)
                    if dati.get("invia_telegram"):
                        invia_pacchetto_telegram(pacchetto)
                self._invia_json({"valutazione": valutazione, "pacchetto": pacchetto})
                return

            if rotta == "/api/scansione-giornaliera":
                quanti = int(dati.get("quanti") or 2)
                risultato = scansiona_opportunita_giornaliere(quanti=quanti, genera_pacchetti=True)
                if dati.get("invia_telegram"):
                    for pkg in risultato["pacchetti"]:
                        invia_pacchetto_telegram(pkg)
                self._invia_json(risultato)
                return

            if rotta == "/api/invia-telegram":
                pacchetto = dati.get("pacchetto")
                if not isinstance(pacchetto, dict):
                    self._invia_json({"errore": "Pacchetto mancante."}, HTTPStatus.BAD_REQUEST)
                    return
                esito = invia_pacchetto_telegram(pacchetto)
                self._invia_json(esito)
                return

            self._invia_json({"errore": "Endpoint non trovato."}, HTTPStatus.NOT_FOUND)
        except Exception as exc:
            self._invia_json({"errore": str(exc)}, HTTPStatus.INTERNAL_SERVER_ERROR)


def _trova_porta_libera(porta_iniziale: int = 8080) -> Tuple[int, ServerRiusabile]:
    for scarto in range(0, 10):
        candidata = porta_iniziale + scarto
        try:
            srv = ServerRiusabile(("127.0.0.1", candidata), GestorePannelloTikTok)
            return candidata, srv
        except OSError:
            continue
    srv = ServerRiusabile(("127.0.0.1", 0), GestorePannelloTikTok)
    return srv.server_address[1], srv


def avvia_server(porta: int = 8080) -> None:
    assicura_cartelle()
    porta_attiva, server = _trova_porta_libera(porta)
    url = f"http://127.0.0.1:{porta_attiva}"
    print("==============================================================")
    print(f"  PANNELLO TIKTOK SHOP ITALIA ATTIVO: {url}")
    print("  Incolla uno screenshot iPhone con Cmd+V o lancia lo Scanner!")
    print("  (Premi CTRL+C per chiudere)")
    print("==============================================================", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nChiusura pannello in corso...")
    finally:
        server.server_close()


if __name__ == "__main__":
    porta_arg = int(sys.argv[1]) if len(sys.argv) > 1 else impostazioni.porta_pannello
    avvia_server(porta_arg)
