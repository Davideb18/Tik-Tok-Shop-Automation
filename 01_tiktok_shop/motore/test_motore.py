"""Suite completa di test automatici per TikTok Shop Studio v2 (isolata dai dati reali dell'utente)."""

from __future__ import annotations

import base64
from datetime import date
import json
from pathlib import Path
import shutil
import socket
import tempfile
import threading
import unittest
from unittest.mock import patch

from motore.catalogo_prodotti import (
    CARTELLA_PRODOTTI_MEDIA,
    FILE_CATALOGO,
    FILE_LEZIONI,
    aggiungi_prodotto_multifoto,
    calcola_punteggio_e_strategia,
    elimina_prodotto,
    ottieni_classifica_prodotti,
)
from motore.consegna_e_risultati import (
    importa_screenshot_statistiche,
    salva_slide_pronte_1080x1920,
)
from motore.gemini_api import CARTELLA_PACCHETTI, config, contesto_ssl
from motore.generatore import genera_piano_studio, sanifica_prompt_visivo
from motore.libreria_avatar import (
    FILE_LIBRERIA_AVATAR,
    aggiungi_avatar_da_foto,
    carica_libreria_avatar,
    elimina_avatar,
    scegli_casting_per_prodotto,
)
from motore.pannello_web import GestorePannello


class TestTikTokShopStudioV2(unittest.TestCase):
    def setUp(self) -> None:
        self._bk_cat = FILE_CATALOGO.read_bytes() if FILE_CATALOGO.exists() else None
        self._bk_lez = FILE_LEZIONI.read_bytes() if FILE_LEZIONI.exists() else None
        self._bk_av = FILE_LIBRERIA_AVATAR.read_bytes() if FILE_LIBRERIA_AVATAR.exists() else None
        FILE_CATALOGO.write_text("[]", encoding="utf-8")
        self._prod_creati: list[str] = []
        self._av_creati: list[str] = []

    def tearDown(self) -> None:
        for pid in self._prod_creati:
            elimina_prodotto(pid)
            shutil.rmtree(CARTELLA_PACCHETTI / f"slide_pronte_{pid}", ignore_errors=True)
        for aid in self._av_creati:
            elimina_avatar(aid)
        if self._bk_cat is not None:
            FILE_CATALOGO.write_bytes(self._bk_cat)
        elif FILE_CATALOGO.exists():
            FILE_CATALOGO.write_text("[]", encoding="utf-8")
        if self._bk_lez is not None:
            FILE_LEZIONI.write_bytes(self._bk_lez)
        elif FILE_LEZIONI.exists():
            FILE_LEZIONI.unlink()
        if self._bk_av is not None:
            FILE_LIBRERIA_AVATAR.write_bytes(self._bk_av)
        elif FILE_LIBRERIA_AVATAR.exists():
            FILE_LIBRERIA_AVATAR.write_text("[]", encoding="utf-8")

    def _crea_jpeg_temp(self) -> Path:
        shot = Path(
            "/Users/davide/.gemini/antigravity/brain/1e6deb48-213b-4dc2-80da-63537b7d1986/"
            ".user_uploaded/media_1796044034074_eb4d55af.jpg"
        )
        fd, nome = tempfile.mkstemp(suffix=".jpg")
        import os
        os.close(fd)
        p = Path(nome)
        if shot.exists():
            shutil.copy2(shot, p)
        else:
            # 1x1 JPEG minimo valido
            p.write_bytes(
                base64.b64decode(
                    "/9j/4AAQSkZJRgABAQEASABIAAD/2wBDAP//////////////////////////////////////////////////////////////////////////////////////wgALCAABAAEBAREA/8QAFBABAAAAAAAAAAAAAAAAAAAAAP/aAAgBAQABPxA="
                )
            )
        return p

    def test_01_oggetto_visivo_batte_crema_viso_senza_campione(self) -> None:
        oggetto = calcola_punteggio_e_strategia(
            {
                "nome_prodotto": "Spazzola Termica Volumizzante Piega Rapida",
                "categoria": "Beauty Tools",
                "prezzo_visibile_eur": 22.90,
                "commissione_eur": 3.80,
                "numero_pezzi": 1,
                "voto_estetica_1_10": 8.6,
                "tipo_dimostrazione": "OGGETTO_AUTOESPLICATIVO",
            },
            data_rif=date(2026, 12, 13),
        )
        crema_viso = calcola_punteggio_e_strategia(
            {
                "nome_prodotto": "Siero Viso Acido Ialuronico Idratante",
                "categoria": "Skincare Viso",
                "prezzo_visibile_eur": 19.90,
                "commissione_eur": 3.40,
                "numero_pezzi": 1,
                "voto_estetica_1_10": 8.5,
            },
            ha_campione_fisico=False,
            data_rif=date(2026, 12, 13),
        )
        self.assertEqual(oggetto["semaforo"], "VERDE")
        self.assertGreater(oggetto["punteggio_profitto"], crema_viso["punteggio_profitto"] + 15)
        self.assertIn(crema_viso["semaforo"], ("ROSSO", "GIALLO"))

    def test_02_smascheramento_prezzo_coupon_benvenuto(self) -> None:
        scaldamani = calcola_punteggio_e_strategia(
            {
                "nome_prodotto": "Scaldamani Elettrico Morbido da Scrivania",
                "categoria": "Accessori & Cozy",
                "prezzo_visibile_eur": 0.70,
                "prezzo_listino_eur": 8.90,
                "commissione_eur": 0.25,
                "commissione_pct": 15.0,
                "numero_pezzi": 1,
                "voto_estetica_1_10": 8.2,
                "tipo_dimostrazione": "OGGETTO_AUTOESPLICATIVO",
            }
        )
        self.assertTrue(scaldamani["era_coupon_benvenuto"])
        self.assertEqual(scaldamani["prezzo_reale_eur"], 8.90)
        self.assertGreaterEqual(scaldamani["commissione_eur"], 1.20)
        self.assertNotEqual(scaldamani["semaforo"], "ROSSO")

    def test_03_ingestione_multifoto_e_classifica_comparativa(self) -> None:
        img1 = self._crea_jpeg_temp()
        img2 = self._crea_jpeg_temp()
        try:
            finta_ai = {
                "nome_prodotto": "Lampada Specchio Trucco Portatile",
                "venditore": "GlowHome",
                "categoria": "Beauty Tools",
                "prezzo_visibile_eur": 18.90,
                "prezzo_listino_eur": None,
                "commissione_eur": 3.10,
                "commissione_pct": 16.4,
                "numero_pezzi": 1,
                "vendite_lette": "940 venduti",
                "views_video_top": "120K views",
                "finestra_consegna": "17 - 21 dic",
                "campione_disponibile": True,
                "spedizione_gratuita": True,
                "voto_estetica_1_10": 8.8,
                "tipo_dimostrazione": "OGGETTO_AUTOESPLICATIVO",
                "indice_foto_migliore": 1,
                "foto_ha_grafiche_o_varianti": False,
                "difetto_o_trappola": "",
                "variante_singola_bloccata_en": "a sleek pearl-white folding LED vanity mirror",
            }
            with patch("motore.catalogo_prodotti.chiama_gemini_json", return_value=(finta_ai, {"modello_usato": "test", "durata_sec": 1.1})):
                rec = aggiungi_prodotto_multifoto([img1, img2], note_utente="ottime recensioni")
                self._prod_creati.append(rec["id_prodotto"])
                self.assertEqual(len(rec["galleria_immagini"]), 2)
                self.assertEqual(rec["indice_foto_riferimento"], 1)
                self.assertTrue(Path(rec["percorso_foto_riferimento"]).exists())

            cls = ottieni_classifica_prodotti()
            self.assertEqual(cls["totale"], 1)
            self.assertEqual(cls["vincitore"]["id_prodotto"], rec["id_prodotto"])
        finally:
            img1.unlink(missing_ok=True)
            img2.unlink(missing_ok=True)

    def test_04_libreria_avatar_e_casting_automatico(self) -> None:
        # Su scaldamani/scrivania deve preferire POV Mani senza volto
        casting_pov = scegli_casting_per_prodotto({"nome_prodotto": "Scaldamani da Scrivania", "categoria": "Accessori & Cozy"})
        self.assertEqual(casting_pov["id_avatar_scelto"], "pov_mani_casa")

        img_av = self._crea_jpeg_temp()
        try:
            finta_av = {
                "nome_ruolo_suggerito": "Ragazza Haircare 25 anni",
                "fascia_eta": "24-27 anni",
                "genere": "Donna",
                "categorie_ideali": ["Beauty Tools", "Moda & Borse"],
                "spiegazione_it": "Ideale per accessori capelli e borse.",
                "descrizione_visiva_en": "25-year-old Italian woman with wavy brown hair in a bright apartment",
            }
            with patch("motore.libreria_avatar.chiama_gemini_json", return_value=(finta_av, {"modello_usato": "test"})):
                av = aggiungi_avatar_da_foto(img_av, nome="Giulia Hair Tools")
                self._av_creati.append(av["id_avatar"])
                self.assertEqual(len(carica_libreria_avatar()), 2)

                casting_match = scegli_casting_per_prodotto({"nome_prodotto": "Spazzola Volumizzante Capelli", "categoria": "Beauty Tools"})
                self.assertEqual(casting_match["id_avatar_scelto"], av["id_avatar"])
        finally:
            img_av.unlink(missing_ok=True)

    def test_05_generatore_4_slide_rifatte_pulite_e_idea_video(self) -> None:
        img = self._crea_jpeg_temp()
        try:
            finta_prod = {
                "nome_prodotto": "Organizer Trucco Girevole Trasparente",
                "categoria": "Casa & Scrivania",
                "prezzo_visibile_eur": 16.90,
                "commissione_eur": 2.90,
                "numero_pezzi": 1,
                "voto_estetica_1_10": 8.7,
                "tipo_dimostrazione": "OGGETTO_AUTOESPLICATIVO",
                "indice_foto_migliore": 0,
                "variante_singola_bloccata_en": "a clear ribbed acrylic 360-degree rotating makeup organizer",
            }
            with patch("motore.catalogo_prodotti.chiama_gemini_json", return_value=(finta_prod, {"modello_usato": "test", "durata_sec": 1.0})):
                prod = aggiungi_prodotto_multifoto([img])
                self._prod_creati.append(prod["id_prodotto"])

            finto_piano = {
                "strategia_in_breve": "Mostra il prima disordinato e il dopo ordinato in 3 secondi.",
                "idea_video_particolare": {
                    "titolo_format": "POV: Dal caos sul lavandino all'ordine in 5 secondi",
                    "perche_spacca": "Soddisfazione visiva immediata.",
                    "come_funziona_in_3_passi": ["Inquadra tavolo pieno", "Gira l'organizer", "Mostra spazio libero"],
                },
                "carosello_4_slide": [
                    {"numero": 1, "titolo_slide": "1. Problema", "mostra_prodotto": False, "prompt_inglese": "Subject: messy bathroom counter, no text. Lighting: morning. Camera: 9:16. Technical: iPhone 16 Pro.", "testo_sulla_foto_it": "Ogni mattina perdi 10 minuti a cercare tutto?"},
                    {"numero": 2, "titolo_slide": "2. Soluzione", "mostra_prodotto": True, "prompt_inglese": "Subject: organizer on counter. Lighting: daylight. Camera: 9:16. Technical: iPhone.", "testo_sulla_foto_it": "Con questo gira tutto a portata di mano"},
                    {"numero": 3, "titolo_slide": "3. Dettaglio", "mostra_prodotto": True, "prompt_inglese": "Subject: close up texture. Lighting: soft. Camera: macro. Technical: crisp.", "testo_sulla_foto_it": "Capiente e solido anche con flaconi alti"},
                    {"numero": 4, "titolo_slide": "4. Carrello", "mostra_prodotto": True, "prompt_inglese": "Subject: tidy vanity. Lighting: warm. Camera: 9:16. Technical: iPhone.", "testo_sulla_foto_it": "Lo trovi sotto i 20 euro nel carrello qui sotto"},
                ],
                "video_10_secondi": {
                    "prompt_foto_iniziale": "Subject: organizer on white vanity.",
                    "prompt_movimento_10s": "Subject: hand gently spins the organizer, no sudden jumps.",
                    "testo_0_4s": "Addio disordine in bagno",
                    "testo_5_10s": "Nel carrello arancione qui sotto",
                },
                "caption_pronta_it": "Ordine immediato in 30 secondi.",
                "hashtag_italia": ["#tiktokshopitalia", "#casaitalia"],
            }
            with patch("motore.generatore.chiama_gemini_json", return_value=(finto_piano, {"modello_usato": "test", "durata_sec": 1.4})):
                piano = genera_piano_studio(prod["id_prodotto"])
                self.assertEqual(len(piano["carosello_4_slide"]), 4)
                self.assertFalse(piano["carosello_4_slide"][0]["mostra_prodotto"])
                self.assertNotIn("no text", piano["carosello_4_slide"][0]["prompt_inglese"].lower())
                for sl in piano["carosello_4_slide"][1:]:
                    self.assertIn("attached product reference image", sl["prompt_inglese"].lower())
                self.assertNotIn("no sudden jumps", piano["video_10_secondi"]["prompt_movimento_10s"].lower())
                Path(piano["percorso_markdown"]).unlink(missing_ok=True)
                Path(piano["percorso_markdown"].replace(".md", ".json")).unlink(missing_ok=True)
        finally:
            img.unlink(missing_ok=True)

    def test_06_salvataggio_slide_1080x1920_e_statistiche(self) -> None:
        img = self._crea_jpeg_temp()
        try:
            with patch(
                "motore.catalogo_prodotti.chiama_gemini_json",
                return_value=({"nome_prodotto": "Borsa Inverno", "prezzo_visibile_eur": 24.0, "commissione_eur": 4.0}, {}),
            ):
                prod = aggiungi_prodotto_multifoto([img])
                self._prod_creati.append(prod["id_prodotto"])

            b64 = "data:image/jpeg;base64," + base64.b64encode(img.read_bytes()).decode("ascii")
            salvate = salva_slide_pronte_1080x1920(prod["id_prodotto"], [b64, b64])
            self.assertEqual(len(salvate), 2)
            self.assertTrue(Path(salvate[0]).exists())

            finta_stat = {
                "visualizzazioni": 14200,
                "click_prodotto": 310,
                "ordini_venduti": 11,
                "incasso_eur": 44.0,
                "quota_italia_pct": 88.0,
                "diagnosi_chiara_it": "Ottimo tasso di click sul carrello.",
                "prossima_mossa_consigliata_it": "Fai una seconda variante video.",
                "regola_da_ricordare": "Gli hook sul disordine convertono bene.",
            }
            with patch("motore.consegna_e_risultati.chiama_gemini_json", return_value=(finta_stat, {"modello_usato": "test"})):
                esito = importa_screenshot_statistiche(img, id_prodotto=prod["id_prodotto"])
                self.assertEqual(esito["ordini_venduti"], 11)
        finally:
            img.unlink(missing_ok=True)

    def test_07_dashboard_chiara_bianca_azzurra_e_sicurezza(self) -> None:
        def chiama_http(raw: bytes):
            c_s, s_s = socket.socketpair()
            try:
                srv = type("Srv", (), {"server_name": "localhost", "server_port": 8080})()
                th = threading.Thread(
                    target=lambda: (GestorePannello(s_s, ("127.0.0.1", 0), srv), s_s.close()),
                    daemon=True,
                )
                th.start()
                c_s.sendall(raw)
                c_s.shutdown(socket.SHUT_WR)
                buf = []
                while True:
                    b = c_s.recv(65536)
                    if not b:
                        break
                    buf.append(b)
                th.join(timeout=3)
                txt = b"".join(buf).decode("utf-8", errors="replace")
                head, _, body = txt.partition("\r\n\r\n")
                return int(head.splitlines()[0].split()[1]), body
            finally:
                c_s.close()

        c_html, html = chiama_http(b"GET / HTTP/1.0\r\nHost: localhost\r\n\r\n")
        self.assertEqual(c_html, 200)
        self.assertIn("--primary: #0284c7", html)
        self.assertIn("--bg: #f2f7fc", html)
        self.assertNotIn("Zero Dati Finti", html)

        c_st, body_st = chiama_http(b"GET /api/stato HTTP/1.0\r\nHost: localhost\r\n\r\n")
        self.assertEqual(c_st, 200)
        self.assertTrue(json.loads(body_st)["ok"])

        c_sec, _ = chiama_http(b"GET /api/immagine?percorso=/etc/passwd HTTP/1.0\r\nHost: localhost\r\n\r\n")
        self.assertEqual(c_sec, 403)

    def test_08_bundle_ssl_macos(self) -> None:
        ctx = contesto_ssl()
        if Path("/etc/ssl/cert.pem").exists():
            self.assertGreater(len(ctx.get_ca_certs()), 50)


if __name__ == "__main__":
    unittest.main()
