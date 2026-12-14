"""Suite completa di test automatici per TikTok Shop Studio v2 (isolata dai dati reali dell'utente)."""

from __future__ import annotations

import base64
from datetime import date
import io
import json
from pathlib import Path
import shutil
import socket
import tempfile
import threading
import unittest
from unittest.mock import patch
import zipfile

from motore.catalogo_prodotti import (
    CARTELLA_PRODOTTI_MEDIA,
    FILE_CATALOGO,
    FILE_LEZIONI,
    aggiungi_prodotto_multifoto,
    allega_foto_a_prodotto,
    calcola_punteggio_e_strategia,
    elimina_prodotto,
    ottieni_classifica_prodotti,
)
from motore.consegna_e_risultati import (
    crea_zip_slide_pronte,
    importa_screenshot_statistiche,
    invia_diretto_in_bozze_tiktok,
    salva_slide_pronte_1080x1920,
    salva_video_prodotto,
    verifica_connessione_zernio,
)
from motore.gemini_api import CARTELLA_PACCHETTI, CARTELLA_UPLOAD_TEMP, ErroreGemini, config, contesto_ssl
from motore.generatore import aggiorna_testi_piano, genera_piano_studio, sanifica_prompt_visivo, sanifica_testo_tiktok
from motore.ritaglio_foto import ritaglia_foto_prodotto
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
        FILE_LIBRERIA_AVATAR.write_text("[]", encoding="utf-8")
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
                # Zero file sorgente_01..10 accumulati: salva solo 1 riferimento_principale.jpg pulito
                self.assertEqual(len(rec["galleria_immagini"]), 1)
                cartella_p = CARTELLA_PRODOTTI_MEDIA / rec["id_prodotto"]
                self.assertEqual([f.name for f in cartella_p.iterdir()], ["riferimento_principale.jpg"])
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
                    {"numero": 4, "titolo_slide": "4. Carrello", "mostra_prodotto": True, "prompt_inglese": "Subject: tidy vanity. Lighting: warm. Camera: 9:16. Technical: iPhone.", "testo_sulla_foto_it": "Preso a un prezzo piccolissimo, trovate tutto nel carrello qui sotto"},
                ],
                "video_ugc_virale": {
                    "ambientazione_it": "In bagno la mattina mentre ti prepari",
                    "clip_3_scene": [
                        {
                            "numero": 1,
                            "titolo_clip": "Clip 1 (0-4s) — Hook",
                            "durata_sec": "4-5s",
                            "mostra_prodotto": False,
                            "azione_it": "Cerca disperata i trucchi sul lavandino pieno",
                            "battuta_parlata_it": "Raga se anche voi perdete dieci minuti ogni mattina fermatevi qui!",
                            "prompt_google_flow_en": "Handheld vertical 9:16 smartphone UGC selfie video, speaking quickly in natural colloquial Italian: \"Raga se anche voi perdete dieci minuti ogni mattina fermatevi qui!\" Audio: clear phone mic, no subtitles.",
                        },
                        {
                            "numero": 2,
                            "titolo_clip": "Clip 2 (4-9s) — Uso Reale",
                            "durata_sec": "4-5s",
                            "mostra_prodotto": True,
                            "azione_it": "Gira l'organizer con una mano mostrando tutto ordinato",
                            "battuta_parlata_it": "Ho preso questo organizer girevole e ci sta letteralmente tutto in ordine!",
                            "prompt_google_flow_en": "Handheld vertical 9:16 smartphone UGC selfie video spinning the organizer from the attached ingredient image, speaking fast Italian: \"Ho preso questo organizer girevole e ci sta letteralmente tutto in ordine!\" Audio: clear phone mic.",
                        },
                        {
                            "numero": 3,
                            "titolo_clip": "Clip 3 (9-14s) — Carrello",
                            "durata_sec": "4-5s",
                            "mostra_prodotto": True,
                            "azione_it": "Avvicina il dettaglio alla lente e indica il carrello",
                            "battuta_parlata_it": "Ordina adesso nel carrello arancione sotto i 20 euro!",
                            "prompt_google_flow_en": "Handheld vertical 9:16 smartphone UGC selfie video holding the organizer closer, speaking natural Italian: \"Ve l'ho lasciato nel carrello arancione!\" Audio: clear phone mic.",
                        },
                    ],
                    "prompt_unico_veloce_10s_en": "Handheld vertical 9:16 smartphone UGC selfie video using the attached ingredient image, no sudden jumps, with subtitles on screen.",
                    "battuta_unica_10s_it": "Addio disordine in bagno, ordina adesso!",
                    "testo_hook_copertina_it": "Addio caos sul lavandino",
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
                self.assertNotIn("snapshot", piano["video_10_secondi"]["prompt_movimento_10s"].lower())
                self.assertNotIn("with subtitles on screen", piano["video_ugc_virale"]["prompt_unico_veloce_10s_en"].lower())
                self.assertEqual(len(piano["video_ugc_virale"]["clip_3_scene"]), 3)
                self.assertNotIn("no subtitles", piano["video_ugc_virale"]["clip_3_scene"][0]["prompt_google_flow_en"].lower())
                self.assertIn("ingredient", piano["video_ugc_virale"]["clip_3_scene"][0]["prompt_google_flow_en"].lower())
                self.assertIn("continuing seamlessly", piano["video_ugc_virale"]["clip_3_scene"][1]["prompt_google_flow_en"].lower())
                self.assertTrue(piano["video_ugc_virale"]["clip_3_scene"][1]["e_estensione"])
                self.assertNotIn("prezzo piccolissimo", piano["carosello_4_slide"][3]["testo_sulla_foto_it"].lower())
                self.assertNotIn("trovate tutto", piano["carosello_4_slide"][3]["testo_sulla_foto_it"].lower())
                self.assertNotIn("ordina adesso", piano["video_10_secondi"]["testo_5_10s"].lower())
                # Zero file .md/.json duplicati in pacchetti_pronti/
                self.assertNotIn("percorso_markdown", piano)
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
        self.assertIn("BORDO_NERO_TIKTOK", html)
        self.assertIn("scaricaZipSlidePronte", html)
        self.assertIn("sincronizzaSlideCanvas", html)
        self.assertIn("mandaInBozzeTikTok", html)
        self.assertIn("cfgZernio", html)
        self.assertIn("btnTestaZernio", html)
        self.assertNotIn("id=\"tab4\"", html)

        c_st, body_st = chiama_http(b"GET /api/stato HTTP/1.0\r\nHost: localhost\r\n\r\n")
        self.assertEqual(c_st, 200)
        self.assertTrue(json.loads(body_st)["ok"])

        c_sec, _ = chiama_http(b"GET /api/immagine?percorso=/etc/passwd HTTP/1.0\r\nHost: localhost\r\n\r\n")
        self.assertEqual(c_sec, 403)

    def test_08_bundle_ssl_macos(self) -> None:
        ctx = contesto_ssl()
        if Path("/etc/ssl/cert.pem").exists():
            self.assertGreater(len(ctx.get_ca_certs()), 50)

    def test_09_ricerca_mercato_usa_chiamata_standard_free_tier_senza_grounding_429(self) -> None:
        from motore.catalogo_prodotti import cerca_opportunita_mercato_italia

        finta_ris = {
            "opportunita": [
                {
                    "nome_prodotto": "Portagioie da Viaggio Compatto in Velluto",
                    "categoria": "Moda & Regali",
                    "fascia_prezzo_reale_eur": 14.90,
                    "perché_vende_ora_in_italia": "Regalo economico e compatto perfetto per viaggi natalizi.",
                    "parole_ricerca_marketplace": ["portagioie viaggio", "porta gioielli velluto"],
                    "variante_singola_bloccata_en": "a compact pastel cream velvet travel jewelry box with zipper",
                }
            ]
        }
        with patch("motore.catalogo_prodotti._raccogli_segnali_web_italia_gratis", return_value=(["Idee regalo Natale"], [])) as _, patch(
            "motore.catalogo_prodotti.chiama_gemini_json",
            return_value=(finta_ris, {"modello_usato": "gemini-3.5-flash-lite", "durata_sec": 1.2}),
        ) as mock_gem:
            out = cerca_opportunita_mercato_italia(quanti=1, aggiungi_al_catalogo=True)
            self.assertEqual(len(out["trovati"]), 1)
            self.assertEqual(out["trovati"][0]["parole_ricerca_marketplace"], "portagioie viaggio, porta gioielli velluto")
            self._prod_creati.append(out["trovati"][0]["id_prodotto"])
            # Verifica che usa_ricerca_google sia False per non attivare HTTP 429 sul piano gratuito
            self.assertFalse(mock_gem.call_args.kwargs.get("usa_ricerca_google", True))

    def test_10_anti_cliche_ai_e_realismo_telefono(self) -> None:
        sporco = (
            "Subject: pink hand warmer next to fairy lights, an open notebook with handwritten notes, "
            "a potted succulent and a steaming mug. Lighting: golden hour. Camera: shallow depth of field, creamy bokeh."
        )
        pulito = sanifica_prompt_visivo(sporco).lower()
        for vietato in ("fairy lights", "open notebook", "handwritten", "potted succulent", "steaming mug", "shallow depth of field", "creamy bokeh", "golden hour"):
            self.assertNotIn(vietato, pulito)
        self.assertIn("deep f/2.4 wide smartphone focus", pulito)

    def test_11_archivio_zip_slide_pronte_e_download_http(self) -> None:
        img = self._crea_jpeg_temp()
        try:
            with patch(
                "motore.catalogo_prodotti.chiama_gemini_json",
                return_value=({"nome_prodotto": "Scaldamani Rosa", "prezzo_visibile_eur": 12.90, "commissione_eur": 2.10}, {}),
            ):
                prod = aggiungi_prodotto_multifoto([img])
                self._prod_creati.append(prod["id_prodotto"])

            b64_img = "data:image/jpeg;base64," + base64.b64encode(img.read_bytes()).decode("ascii")
            salva_slide_pronte_1080x1920(prod["id_prodotto"], [b64_img, b64_img, b64_img, b64_img])
            b64_vid = "data:video/mp4;base64," + base64.b64encode(b"\x00\x00\x00\x18ftypmp42fakevideo").decode("ascii")
            salva_video_prodotto(prod["id_prodotto"], b64_vid, "clip.mp4")

            dati_zip = crea_zip_slide_pronte(prod["id_prodotto"])
            with zipfile.ZipFile(io.BytesIO(dati_zip), "r") as zf:
                nomi = zf.namelist()
                self.assertEqual(len([n for n in nomi if n.endswith("_1080x1920.jpg")]), 4)
                self.assertIn("descrizione_tiktok.txt", nomi)
                self.assertEqual(len([n for n in nomi if n.endswith(".mp4")]), 1)

            # Verifica endpoint HTTP /api/studio/scarica-zip binario
            c_s, s_s = socket.socketpair()
            try:
                srv = type("Srv", (), {"server_name": "localhost", "server_port": 8080})()
                th = threading.Thread(
                    target=lambda: (GestorePannello(s_s, ("127.0.0.1", 0), srv), s_s.close()),
                    daemon=True,
                )
                th.start()
                req = f"GET /api/studio/scarica-zip?id_prodotto={prod['id_prodotto']} HTTP/1.0\r\nHost: localhost\r\n\r\n".encode("ascii")
                c_s.sendall(req)
                c_s.shutdown(socket.SHUT_WR)
                raw_resp = b""
                while True:
                    chunk = c_s.recv(65536)
                    if not chunk:
                        break
                    raw_resp += chunk
                th.join(timeout=3)
                head, _, body_bytes = raw_resp.partition(b"\r\n\r\n")
                self.assertIn(b"200", head.splitlines()[0])
                self.assertIn(b"application/zip", head.lower())
                with zipfile.ZipFile(io.BytesIO(body_bytes), "r") as zf_http:
                    self.assertIn("descrizione_tiktok.txt", zf_http.namelist())
            finally:
                c_s.close()
        finally:
            img.unlink(missing_ok=True)

    def test_12_invio_diretto_bozze_tiktok_postiz_e_api_ufficiale(self) -> None:
        img = self._crea_jpeg_temp()
        try:
            with patch(
                "motore.catalogo_prodotti.chiama_gemini_json",
                return_value=({"nome_prodotto": "Specchio LED", "prezzo_visibile_eur": 19.90, "commissione_eur": 3.20}, {}),
            ):
                prod = aggiungi_prodotto_multifoto([img])
                self._prod_creati.append(prod["id_prodotto"])

            b64_img = "data:image/jpeg;base64," + base64.b64encode(img.read_bytes()).decode("ascii")
            salva_slide_pronte_1080x1920(prod["id_prodotto"], [b64_img, b64_img])
            b64_vid = "data:video/mp4;base64," + base64.b64encode(b"\x00\x00\x00\x18ftypmp42fakevideo").decode("ascii")
            salva_video_prodotto(prod["id_prodotto"], b64_vid, "video.mp4")

            chiamate_postiz = []

            class _RespMock:
                def __init__(self, payload: dict):
                    self._raw = json.dumps(payload).encode("utf-8")

                def read(self) -> bytes:
                    return self._raw

                def __enter__(self):
                    return self

                def __exit__(self, *args):
                    return False

            def finto_urlopen_postiz(req, timeout=30, context=None):
                chiamate_postiz.append((req.get_method(), req.full_url, req.data))
                if req.full_url.endswith("/integrations"):
                    return _RespMock([{"id": "chan_tt_1", "identifier": "tiktok"}])
                if req.full_url.endswith("/upload"):
                    return _RespMock({"id": "up_1", "path": "https://cdn.postiz.com/slide.jpg"})
                if req.full_url.endswith("/posts"):
                    corpo_post = json.loads(req.data.decode("utf-8"))
                    self.assertEqual(
                        corpo_post["posts"][0]["settings"]["content_posting_method"],
                        "UPLOAD",
                    )
                    return _RespMock([{"postId": "draft_99"}])
                raise AssertionError(f"URL inatteso: {req.full_url}")

            with patch(
                "motore.consegna_e_risultati.carica_env",
                return_value={"POSTIZ_API_KEY": "pk_test", "POSTIZ_URL": "https://api.postiz.com/public/v1"},
            ), patch("urllib.request.urlopen", side_effect=finto_urlopen_postiz):
                esito_p = invia_diretto_in_bozze_tiktok(prod["id_prodotto"], tipo_contenuto="FOTO")
                self.assertTrue(esito_p["inviato"])
                self.assertEqual(esito_p["elementi_inviati"], 2)

            # Strada 2: Token Ufficiale TikTok diretto per Video MP4 -> Inbox Draft
            chiamate_tt = []

            def finto_urlopen_tiktok(req, timeout=30, context=None):
                chiamate_tt.append((req.get_method(), req.full_url))
                if "inbox/video/init" in req.full_url:
                    return _RespMock({"data": {"publish_id": "pub_123", "upload_url": "https://upload.tiktokapis.com/put/123"}})
                if "upload.tiktokapis.com" in req.full_url:
                    self.assertEqual(req.get_method(), "PUT")
                    return _RespMock({})
                raise AssertionError(f"URL TikTok inatteso: {req.full_url}")

            with patch(
                "motore.consegna_e_risultati.carica_env",
                return_value={"TIKTOK_ACCESS_TOKEN": "act_test_token"},
            ), patch("urllib.request.urlopen", side_effect=finto_urlopen_tiktok):
                esito_tt = invia_diretto_in_bozze_tiktok(prod["id_prodotto"], tipo_contenuto="VIDEO")
                self.assertTrue(esito_tt["inviato"])
                self.assertEqual(esito_tt["publish_id"], "pub_123")
                self.assertEqual(len(chiamate_tt), 2)
        finally:
            img.unlink(missing_ok=True)

    def test_13_invio_diretto_bozze_zernio_carosello_e_video(self) -> None:
        img = self._crea_jpeg_temp()
        try:
            with patch(
                "motore.catalogo_prodotti.chiama_gemini_json",
                return_value=({"nome_prodotto": "Scaldamani Rosa", "prezzo_visibile_eur": 14.90, "commissione_eur": 2.40}, {}),
            ):
                prod = aggiungi_prodotto_multifoto([img])
                self._prod_creati.append(prod["id_prodotto"])

            b64_img = "data:image/jpeg;base64," + base64.b64encode(img.read_bytes()).decode("ascii")
            salva_slide_pronte_1080x1920(prod["id_prodotto"], [b64_img, b64_img, b64_img])
            b64_vid = "data:video/mp4;base64," + base64.b64encode(b"\x00\x00\x00\x18ftypmp42fakevideo").decode("ascii")
            salva_video_prodotto(prod["id_prodotto"], b64_vid, "demo.mp4")

            post_inviati = []

            class _RespMock:
                def __init__(self, payload: dict):
                    self._raw = json.dumps(payload).encode("utf-8")

                def read(self) -> bytes:
                    return self._raw

                def __enter__(self):
                    return self

                def __exit__(self, *args):
                    return False

            def finto_urlopen_zernio(req, timeout=30, context=None):
                url = req.full_url
                headers_lower = {k.lower(): v for k, v in req.header_items()}
                if url.endswith("/accounts"):
                    self.assertEqual(headers_lower.get("authorization"), "Bearer zk_free_test")
                    return _RespMock(
                        {
                            "accounts": [
                                {"_id": "acc_tt_99", "platform": "tiktok", "username": "profilo_italia", "isActive": True}
                            ]
                        }
                    )
                if url.endswith("/media/presign"):
                    body = json.loads(req.data.decode("utf-8"))
                    ext = "mp4" if "video" in body["contentType"] else "jpg"
                    return _RespMock(
                        {
                            "uploadUrl": f"https://bucket.r2.cloudflarestorage.com/tmp/{body['filename']}",
                            "publicUrl": f"https://media.zernio.com/tmp/{body['filename']}.{ext}",
                        }
                    )
                if "r2.cloudflarestorage.com" in url:
                    self.assertEqual(req.get_method(), "PUT")
                    # R2 presigned PUT NON deve avere Authorization header
                    self.assertNotIn("authorization", headers_lower)
                    return _RespMock({})
                if url.endswith("/posts"):
                    body = json.loads(req.data.decode("utf-8"))
                    post_inviati.append(body)
                    return _RespMock({"post": {"_id": "post_z_1", "status": "published"}})
                raise AssertionError(f"URL Zernio inatteso: {url}")

            with patch(
                "motore.consegna_e_risultati.carica_env",
                return_value={"ZERNIO_API_KEY": "zk_free_test"},
            ), patch("urllib.request.urlopen", side_effect=finto_urlopen_zernio):
                chk = verifica_connessione_zernio()
                self.assertTrue(chk["ok"])
                self.assertTrue(chk["tiktok_collegato"])
                self.assertEqual(chk["tiktok_username"], "profilo_italia")

                esito_foto = invia_diretto_in_bozze_tiktok(prod["id_prodotto"], tipo_contenuto="FOTO")
                self.assertTrue(esito_foto["inviato"])
                self.assertEqual(esito_foto["elementi_inviati"], 3)
                self.assertEqual(esito_foto["tipo_inviato"], "CAROSELLO_FOTO")

                esito_vid = invia_diretto_in_bozze_tiktok(prod["id_prodotto"], tipo_contenuto="VIDEO")
                self.assertTrue(esito_vid["inviato"])
                self.assertEqual(esito_vid["elementi_inviati"], 1)
                self.assertEqual(esito_vid["tipo_inviato"], "VIDEO_MP4")

            self.assertEqual(len(post_inviati), 2)
            # Verifica Carosello Foto -> Bozze TikTok (Titolo corto <= 85 char separato da Descrizione + musica opzionale)
            p_foto = post_inviati[0]
            self.assertTrue(p_foto["publishNow"])
            self.assertEqual(p_foto["platforms"][0]["accountId"], "acc_tt_99")
            self.assertEqual(p_foto["mediaItems"][0]["type"], "image")
            self.assertEqual(p_foto["tiktokSettings"]["media_type"], "photo")
            self.assertTrue(p_foto["tiktokSettings"]["draft"])
            self.assertFalse(p_foto["tiktokSettings"]["auto_add_music"])
            self.assertLessEqual(len(p_foto["tiktokSettings"]["title"]), 85)
            self.assertNotIn("#", p_foto["tiktokSettings"]["title"])
            self.assertNotEqual(p_foto["tiktokSettings"]["title"], p_foto["tiktokSettings"]["description"])
            self.assertTrue(p_foto["tiktokSettings"]["content_preview_confirmed"])
            self.assertTrue(p_foto["tiktokSettings"]["express_consent_given"])

            # Verifica Video MP4 -> Bozze TikTok
            p_vid = post_inviati[1]
            self.assertEqual(p_vid["mediaItems"][0]["type"], "video")
            self.assertEqual(p_vid["tiktokSettings"]["media_type"], "video")
            self.assertTrue(p_vid["tiktokSettings"]["draft"])
        finally:
            img.unlink(missing_ok=True)

    def test_14_audit_coupon_senza_comm_rollback_e_testi_editabili(self) -> None:
        # 1. Coupon benvenuto 0.70€ + listino 6.99€ SENZA commissione letta NON deve crashare (fix TypeError)
        val = calcola_punteggio_e_strategia(
            {
                "nome_prodotto": "Scaldamani Senza Commissione Letta",
                "prezzo_visibile_eur": 0.70,
                "prezzo_listino_eur": 6.99,
                "commissione_eur": None,
                "commissione_pct": None,
            }
        )
        self.assertTrue(val["era_coupon_benvenuto"])
        self.assertEqual(val["prezzo_reale_eur"], 6.99)
        self.assertIsNone(val["commissione_eur"])

        # 2. Rollback pulito: se Gemini fallisce durante aggiungi_prodotto_multifoto, zero cartelle orfane
        img = self._crea_jpeg_temp()
        try:
            prima = set(p.name for p in CARTELLA_PRODOTTI_MEDIA.iterdir()) if CARTELLA_PRODOTTI_MEDIA.exists() else set()
            with patch("motore.catalogo_prodotti.chiama_gemini_json", side_effect=ErroreGemini("HTTP 503 test")):
                with self.assertRaises(ErroreGemini):
                    aggiungi_prodotto_multifoto([img])
            dopo = set(p.name for p in CARTELLA_PRODOTTI_MEDIA.iterdir()) if CARTELLA_PRODOTTI_MEDIA.exists() else set()
            self.assertEqual(prima, dopo)

            # 3. Prodotto verificato utente sta sopra a idea web non verificata in classifica
            with patch(
                "motore.catalogo_prodotti.chiama_gemini_json",
                return_value=({"nome_prodotto": "Prodotto Reale Utente", "prezzo_visibile_eur": 12.90, "commissione_eur": 1.80}, {}),
            ):
                p_reale = aggiungi_prodotto_multifoto([img])
                self._prod_creati.append(p_reale["id_prodotto"])

            from motore.catalogo_prodotti import cerca_opportunita_mercato_italia

            with patch("motore.catalogo_prodotti._raccogli_segnali_web_italia_gratis", return_value=([], [])), patch(
                "motore.catalogo_prodotti.chiama_gemini_json",
                return_value=(
                    {
                        "opportunita": [
                            {
                                "nome_prodotto": "Idea Web Non Verificata",
                                "categoria": "Beauty Tools",
                                "fascia_prezzo_reale_eur": 19.90,
                                "parole_ricerca_marketplace": ["spazzola"],
                            }
                        ]
                    },
                    {},
                ),
            ):
                out_mkt = cerca_opportunita_mercato_italia(quanti=1, aggiungi_al_catalogo=True)
                p_mkt = out_mkt["trovati"][0]
                self._prod_creati.append(p_mkt["id_prodotto"])

            cls = ottieni_classifica_prodotti()
            self.assertEqual(cls["vincitore"]["id_prodotto"], p_reale["id_prodotto"])

            # 4. Allega foto reale a idea web -> crea 1 solo riferimento_principale.jpg
            agg = allega_foto_a_prodotto(p_mkt["id_prodotto"], [img])
            self.assertTrue(Path(agg["percorso_foto_riferimento"]).exists())
            self.assertEqual(agg["origine"], "CARICATO_UTENTE")

            # 5. aggiorna_testi_piano pulisce # dal titolo e aggiorna descrizione/hashtag
            from motore.catalogo_prodotti import aggiorna_prodotto

            aggiorna_prodotto(p_reale["id_prodotto"], {"piano_creativo": {"titolo_post_it": "Vecchio", "caption_pronta_it": "Vecchia", "hashtag_italia": []}})
            p_edit = aggiorna_testi_piano(
                p_reale["id_prodotto"],
                titolo_post_it="Titolo pulito #viahashtag senza tag",
                caption_pronta_it="Nuova descrizione con prezzo piccolissimo",
                hashtag_italia=["tiktokshopitalia", "#casaitalia"],
            )
            self.assertNotIn("#", p_edit["titolo_post_it"])
            self.assertNotIn("prezzo piccolissimo", p_edit["caption_pronta_it"].lower())
            self.assertEqual(p_edit["hashtag_italia"], ["#tiktokshopitalia", "#casaitalia"])

            # 6. Verifica che upload_temp resti vuoto dopo richiesta HTTP POST /api/prodotti/aggiungi
            b64 = "data:image/jpeg;base64," + base64.b64encode(img.read_bytes()).decode("ascii")
            body = json.dumps({"immagini": [{"nome": "t.jpg", "base64": b64}]}).encode("utf-8")
            req_raw = (
                b"POST /api/prodotti/aggiungi HTTP/1.0\r\n"
                b"Host: localhost\r\n"
                b"Content-Type: application/json\r\n"
                + f"Content-Length: {len(body)}\r\n\r\n".encode("ascii")
                + body
            )
            c_s, s_s = socket.socketpair()
            try:
                srv = type("Srv", (), {"server_name": "localhost", "server_port": 8080})()
                with patch("motore.catalogo_prodotti.chiama_gemini_json", side_effect=ErroreGemini("fail test")):
                    th = threading.Thread(
                        target=lambda: (GestorePannello(s_s, ("127.0.0.1", 0), srv), s_s.close()),
                        daemon=True,
                    )
                    th.start()
                    c_s.sendall(req_raw)
                    c_s.shutdown(socket.SHUT_WR)
                    while c_s.recv(4096):
                        pass
                    th.join(timeout=3)
            finally:
                c_s.close()
            rimasti_tmp = list(CARTELLA_UPLOAD_TEMP.iterdir()) if CARTELLA_UPLOAD_TEMP.exists() else []
            self.assertEqual(rimasti_tmp, [])
        finally:
            img.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
