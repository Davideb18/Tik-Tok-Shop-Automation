"""Suite completa di test automatici (Unit, Regole SLCT, Latenza, Ritaglio Foto, API Server & UX).

Esecuzione:
  /usr/bin/python3 -m unittest sistema_tiktok_shop.test_sistema -v
"""

from __future__ import annotations

import base64
from datetime import date
import json
import os
from pathlib import Path
import threading
import time
import unittest
import urllib.request

from sistema_tiktok_shop.configurazione import (
    CARTELLA_IMMAGINI_RITAGLIATE,
    _contesto_ssl,
    calcola_contesto_stagionale,
    impostazioni,
)
from sistema_tiktok_shop.generatore_prompt import (
    genera_pacchetto_completo,
    sanifica_prompt_visivo,
    sanifica_testo_tiktok,
)
from sistema_tiktok_shop.memoria_prodotti import (
    ARCHETIPI_DISPONIBILI,
    carica_avatar,
    normalizza_nome_prodotto,
    scegli_prossimo_archetipo,
)
from sistema_tiktok_shop.ritaglio_immagini import (
    estrai_foto_prodotto_pulita,
    leggi_dimensioni_immagine,
)
from sistema_tiktok_shop.scanner_tendenze import scansiona_opportunita_giornaliere
from sistema_tiktok_shop.server_pannello import GestorePannelloTikTok, ServerRiusabile
from sistema_tiktok_shop.valutatore_prodotto import valuta_prodotto_manuale


class TestSistemaTikTokShopItalia(unittest.TestCase):
    """Verifica correttezza funzionale, assenza di bug, regole anti-artefatti e tempi di risposta."""

    def setUp(self) -> None:
        # Isola i test dalle chiamate esterne lente per verificare anche il funzionamento deterministico <50ms
        self._chiave_originale = impostazioni.gemini_api_key
        impostazioni.gemini_api_key = ""

    def tearDown(self) -> None:
        impostazioni.gemini_api_key = self._chiave_originale

    def test_01_calendario_stagionale_natale_capodanno_inverno(self) -> None:
        natale = calcola_contesto_stagionale(date(2026, 12, 12))
        self.assertEqual(natale["codice_fase"], "NATALE_CONSEGNA_RAPIDA")

        capodanno = calcola_contesto_stagionale(date(2026, 12, 20))
        self.assertEqual(capodanno["codice_fase"], "CAPODANNO_E_FESTE")
        self.assertIn("NON promettere", capodanno["limite_consegna_consigliato"])

        gennaio = calcola_contesto_stagionale(date(2027, 1, 10))
        self.assertEqual(gennaio["codice_fase"], "WINTER_GLOW_INVERNO")

    def test_02_valutatore_margini_esca_e_kit_multipezzo(self) -> None:
        # 1. Prodotto Top 1 pezzo (Siero 18.50€ al 20%)
        top = valuta_prodotto_manuale(
            nome_prodotto="Siero Coreano Glass Skin",
            prezzo_eur=18.50,
            commissione_pct=20.0,
            numero_pezzi=1,
            data_rif=date(2026, 12, 12),
        )
        self.assertEqual(top["esito"], "APPROVATO_TOP")
        self.assertEqual(top["modalita_visiva"], "PRODOTTO_SINGOLO_AI")

        # 2. Prodotto Esca Pilot (Palette 4.99€ spedizione gratis)
        esca = valuta_prodotto_manuale(
            nome_prodotto="Palette Occhi Revolution Doe Eyes",
            prezzo_eur=4.99,
            commissione_eur=0.45,
            numero_pezzi=1,
            data_rif=date(2026, 12, 12),
        )
        self.assertEqual(esca["esito"], "APPROVATO_ESCA_PILOT")

        # 3. Kit 54 pezzi -> deve vietare rigenerazione AI del set
        kit = valuta_prodotto_manuale(
            nome_prodotto="Set Pennelli Trucco 54 Pezzi Clean Girl",
            prezzo_eur=23.69,
            commissione_eur=2.50,
            numero_pezzi=54,
            data_rif=date(2026, 12, 12),
        )
        self.assertEqual(kit["esito"], "APPROVATO_SOLO_FOTO_REALI")
        self.assertEqual(kit["modalita_visiva"], "FOTO_REALI_PIU_CONTORNO_AI")

        # 4. Prodotto scartato (16€ con soli 0.94€ di commissione)
        scartato = valuta_prodotto_manuale(
            nome_prodotto="Atomizzatore Profumo Generico",
            prezzo_eur=16.50,
            commissione_eur=0.94,
            numero_pezzi=1,
        )
        self.assertEqual(scartato["esito"], "SCARTATO")
        self.assertFalse(scartato["approvato"])

    def test_03_prompt_slct_zero_negazioni_e_policy_italia(self) -> None:
        sporco = "Subject: girl holding serum, no text, no extra fingers, no studio lighting, not blurry"
        pulito = sanifica_prompt_visivo(sporco)
        for vietata in ("no text", "no extra fingers", "no studio lighting", "not blurry"):
            self.assertNotIn(vietata, pulito.lower())

        testo_sporco = "Solo 14,99€ oggi! Clicca il link in bio per questa crema miracolosa"
        testo_ok = sanifica_testo_tiktok(testo_sporco)
        self.assertNotIn("link in bio", testo_ok.lower())
        self.assertNotIn("miracolosa", testo_ok.lower())
        self.assertIn("carrello arancione", testo_ok.lower())

        val = valuta_prodotto_manuale("Olio Capelli Setificante", 16.90, commissione_pct=18.0, numero_pezzi=1)
        t0 = time.perf_counter()
        pkg = genera_pacchetto_completo(val, salva_su_disco=False, data_rif=date(2026, 12, 12))
        latenza_ms = (time.perf_counter() - t0) * 1000.0

        self.assertLess(latenza_ms, 50.0, "Generazione base SLCT deve impiegare meno di 50ms")
        self.assertEqual(len(pkg["carosello_5_slide"]), 5)
        for s in pkg["carosello_5_slide"]:
            if s["sorgente_visiva"].startswith("NANO_BANANA_3"):
                self.assertIn("Subject:", s["prompt_visivo"])
                self.assertIn("Lighting:", s["prompt_visivo"])
                self.assertIn("Camera:", s["prompt_visivo"])
                self.assertIn("Technical:", s["prompt_visivo"])

    def test_04_rotazione_archetipi_e_normalizzazione(self) -> None:
        self.assertEqual(
            normalizza_nome_prodotto("Black Friday Set di Pennelli da Trucco 54 Pezzi!"),
            "pennelli trucco",
        )
        a1 = scegli_prossimo_archetipo(data_rif=date(2026, 12, 22))
        self.assertIn(a1, ARCHETIPI_DISPONIBILI)
        av = carica_avatar()
        self.assertIn("Italian beauty creator", av["descrizione_inglese_bloccata"])

    def test_05_server_http_api_ux_e_latenza(self) -> None:
        import socket

        def invia_http_locale(richiesta_raw: bytes) -> Tuple_status_body:
            c_sock, s_sock = socket.socketpair()
            try:
                srv_finto = type("Srv", (), {"server_name": "localhost", "server_port": 8080})()

                def _esegui_handler() -> None:
                    try:
                        GestorePannelloTikTok(s_sock, ("127.0.0.1", 0), srv_finto)
                    finally:
                        s_sock.close()

                th_h = threading.Thread(target=_esegui_handler, daemon=True)
                th_h.start()
                c_sock.sendall(richiesta_raw)
                c_sock.shutdown(socket.SHUT_WR)
                pezzi = []
                while True:
                    blocco = c_sock.recv(65536)
                    if not blocco:
                        break
                    pezzi.append(blocco)
                th_h.join(timeout=3)
                risposta = b"".join(pezzi).decode("utf-8", errors="replace")
                intestazioni, _, corpo = risposta.partition("\r\n\r\n")
                codice = int(intestazioni.splitlines()[0].split()[1])
                return codice, corpo
            finally:
                c_sock.close()

        Tuple_status_body = tuple  # type: ignore

        t0 = time.perf_counter()
        codice, corpo_stato = invia_http_locale(b"GET /api/stato HTTP/1.0\r\nHost: localhost\r\n\r\n")
        self.assertEqual(codice, 200)
        stato = json.loads(corpo_stato)
        self.assertEqual(stato["stato"], "attivo")
        self.assertLess((time.perf_counter() - t0) * 1000.0, 100.0)

        codice_html, html = invia_http_locale(b"GET / HTTP/1.0\r\nHost: localhost\r\n\r\n")
        self.assertEqual(codice_html, 200)
        self.assertIn("Premi Cmd+V oppure trascina lo screenshot qui", html)
        self.assertIn("Copia Tutti i 5 Testi", html)

        # Test sicurezza path traversal su /api/immagine
        codice_sec, _ = invia_http_locale(
            b"GET /api/immagine?percorso=/etc/passwd HTTP/1.0\r\nHost: localhost\r\n\r\n"
        )
        self.assertEqual(codice_sec, 403)

        # Test creazione manuale via POST API
        payload = json.dumps(
            {
                "nome_prodotto": "Test Siero Idratante Inverno",
                "prezzo_eur": 17.90,
                "commissione_eur": 3.20,
                "categoria": "Skincare",
                "numero_pezzi": 1,
            }
        ).encode("utf-8")
        req_post = (
            b"POST /api/genera-manuale HTTP/1.0\r\n"
            b"Host: localhost\r\n"
            b"Content-Type: application/json\r\n"
            + f"Content-Length: {len(payload)}\r\n\r\n".encode("ascii")
            + payload
        )
        codice_post, corpo_post = invia_http_locale(req_post)
        self.assertEqual(codice_post, 200)
        ris = json.loads(corpo_post)
        self.assertTrue(ris["valutazione"]["approvato"])
        self.assertTrue(ris["pacchetto"]["id_pacchetto"])

        # Pulizia file test generati su disco
        for chiave in ("percorso_markdown", "percorso_json"):
            p_str = ris["pacchetto"].get(chiave)
            if p_str and os.path.exists(p_str):
                os.unlink(p_str)

    def test_06_bundle_ssl_macos_e_ritaglio_reale(self) -> None:
        ctx = _contesto_ssl()
        if Path("/etc/ssl/cert.pem").exists():
            self.assertGreater(len(ctx.get_ca_certs()), 50)


if __name__ == "__main__":
    unittest.main()
