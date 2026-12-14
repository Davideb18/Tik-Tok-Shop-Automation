"""Server Web Locale per TikTok Shop Studio v2 (Dashboard Chiara Bianca & Azzurra).

Zero dipendenze esterne, avvio < 0.1s, supporto multi-foto, classifica mercato,
libreria avatar, compositore slide 1080x1920, consegna Telegram e lettura statistiche.
"""

from __future__ import annotations

import base64
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
from pathlib import Path
import re
import sys
import time
from typing import Any, Dict, List, Tuple
import urllib.parse

from .catalogo_prodotti import (
    CARTELLA_PRODOTTI_MEDIA,
    aggiungi_prodotto_multifoto,
    allega_foto_a_prodotto,
    cambia_foto_riferimento,
    carica_lezioni_conversione,
    cerca_opportunita_mercato_italia,
    elimina_prodotto,
    importa_lista_classifica_da_screenshot,
    ottieni_classifica_prodotti,
    ottieni_prodotto,
    pulisci_residui_orfani,
)
from .consegna_e_risultati import (
    aggiorna_chiavi_connettori,
    crea_zip_slide_pronte,
    importa_screenshot_statistiche,
    invia_diretto_in_bozze_tiktok,
    invia_pacchetto_su_iphone,
    salva_slide_pronte_1080x1920,
    salva_video_prodotto,
    stato_connettori,
    verifica_connessione_zernio,
)
from .gemini_api import (
    CARTELLA_DATI,
    CARTELLA_PACCHETTI,
    CARTELLA_SHOP,
    CARTELLA_UPLOAD_TEMP,
    ErroreGemini,
    assicura_cartelle,
    config,
    fase_calendario,
    pulisci_file_temporanei,
    verifica_connessione_gemini,
)
from .generatore import aggiorna_testi_piano, genera_piano_studio
from .libreria_avatar import (
    CARTELLA_FOTO_AVATAR,
    aggiungi_avatar_da_foto,
    carica_libreria_avatar,
    elimina_avatar,
    progetta_avatar_su_misura,
    scegli_casting_per_prodotto,
)

FILE_HTML = CARTELLA_SHOP / "interfaccia.html"
MAX_UPLOAD_BYTES = 45 * 1024 * 1024  # 45 MB per lotti multi-foto o slide 1080x1920


class ServerRiusabile(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True


class GestorePannello(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args: Any) -> None:
        cmd = getattr(self, "command", "-")
        pth = getattr(self, "path", "-")
        sys.stdout.write(f"[Studio] {cmd} {pth} -> {fmt % args}\n")

    def _json(self, dati: Any, codice: int = HTTPStatus.OK) -> None:
        corpo = json.dumps(dati, ensure_ascii=False).encode("utf-8")
        self.send_response(codice)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(corpo)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(corpo)

    def _leggi_corpo(self) -> Dict[str, Any]:
        n = int(self.headers.get("Content-Length") or "0")
        if n <= 0:
            return {}
        if n > MAX_UPLOAD_BYTES:
            raise ValueError("Dati inviati troppo grandi (massimo 45 MB per invio).")
        return json.loads(self.rfile.read(n).decode("utf-8"))

    def _salva_b64_temp(self, b64_raw: str, nome_file: str = "img.jpg") -> Path:
        if "," in b64_raw and b64_raw.startswith("data:"):
            b64_raw = b64_raw.split(",", 1)[1]
        pulito = re.sub(r"[^a-zA-Z0-9._-]+", "_", nome_file or "img.jpg")
        est = Path(pulito).suffix.lower()
        if est not in (".jpg", ".jpeg", ".png", ".webp"):
            est = ".jpg"
        assicura_cartelle()
        dest = CARTELLA_UPLOAD_TEMP / f"up_{int(time.time() * 1000)}_{len(b64_raw) % 997}{est}"
        dest.write_bytes(base64.b64decode(b64_raw))
        return dest

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        rotta = parsed.path

        if rotta in ("/", "/index.html"):
            html = FILE_HTML.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html)))
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            self.wfile.write(html)
            return

        if rotta == "/api/stato":
            self._json(
                {
                    "ok": True,
                    "calendario": fase_calendario(),
                    "connettori": stato_connettori(),
                    "classifica": ottieni_classifica_prodotti(),
                    "avatar": carica_libreria_avatar(),
                    "lezioni": carica_lezioni_conversione(),
                }
            )
            return

        if rotta == "/api/verifica-gemini":
            self._json(verifica_connessione_gemini())
            return

        if rotta == "/api/consegna/verifica-zernio":
            self._json(verifica_connessione_zernio())
            return

        if rotta == "/api/prodotti":
            self._json(ottieni_classifica_prodotti())
            return

        if rotta == "/api/avatar":
            self._json({"avatar": carica_libreria_avatar()})
            return

        if rotta == "/api/studio/scarica-zip":
            qs = urllib.parse.parse_qs(parsed.query)
            id_p = (qs.get("id_prodotto") or [""])[0]
            try:
                prod = ottieni_prodotto(id_p)
                dati_zip = crea_zip_slide_pronte(id_p)
                slug = (prod or {}).get("slug") or "tiktok"
                self.send_response(HTTPStatus.OK)
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Length", str(len(dati_zip)))
                self.send_header("Content-Disposition", f'attachment; filename="carosello_{slug}_1080x1920.zip"')
                self.end_headers()
                self.wfile.write(dati_zip)
            except Exception as exc:
                self._json({"errore": str(exc)}, HTTPStatus.BAD_REQUEST)
            return

        if rotta == "/api/immagine":
            qs = urllib.parse.parse_qs(parsed.query)
            percorso_str = (qs.get("percorso") or [""])[0]
            if not percorso_str:
                self._json({"errore": "Percorso mancante."}, HTTPStatus.BAD_REQUEST)
                return
            richiesto = Path(percorso_str).resolve()
            radici_ok = (
                CARTELLA_DATI.resolve(),
                CARTELLA_PRODOTTI_MEDIA.resolve(),
                CARTELLA_FOTO_AVATAR.resolve(),
                CARTELLA_PACCHETTI.resolve(),
            )
            autorizzato = any(richiesto == r or r in richiesto.parents for r in radici_ok)
            if not autorizzato or not richiesto.is_file():
                self._json({"errore": "File non autorizzato."}, HTTPStatus.FORBIDDEN)
                return
            dati = richiesto.read_bytes()
            mime, _ = mimetypes.guess_type(str(richiesto))
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", mime or "image/jpeg")
            self.send_header("Content-Length", str(len(dati)))
            self.send_header("Content-Disposition", f'inline; filename="{richiesto.name}"')
            self.end_headers()
            self.wfile.write(dati)
            return

        self._json({"errore": "Indirizzo non trovato."}, HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        rotta = urllib.parse.urlparse(self.path).path
        try:
            dati = self._leggi_corpo()
        except Exception as exc:
            self._json({"errore": f"Dati non validi: {exc}"}, HTTPStatus.BAD_REQUEST)
            return

        try:
            if rotta == "/api/prodotti/aggiungi":
                lista_img = dati.get("immagini") or []
                percorsi: List[Path] = []
                try:
                    for voce in lista_img[:10]:
                        if isinstance(voce, dict) and voce.get("base64"):
                            percorsi.append(self._salva_b64_temp(str(voce["base64"]), str(voce.get("nome") or "foto.jpg")))
                        elif isinstance(voce, str) and voce.strip():
                            percorsi.append(self._salva_b64_temp(voce))
                    prod = aggiungi_prodotto_multifoto(
                        percorsi_immagini=percorsi,
                        note_utente=str(dati.get("note_utente") or ""),
                        dati_manuali=dati.get("dati_manuali") if isinstance(dati.get("dati_manuali"), dict) else None,
                    )
                    casting = scegli_casting_per_prodotto(prod)
                    self._json({"prodotto": prod, "casting": casting, "classifica": ottieni_classifica_prodotti()})
                finally:
                    for p in percorsi:
                        p.unlink(missing_ok=True)
                return

            if rotta == "/api/prodotti/allega-foto":
                id_p = str(dati.get("id_prodotto") or "").strip()
                lista_img = dati.get("immagini") or []
                percorsi = []
                try:
                    for voce in lista_img[:6]:
                        if isinstance(voce, dict) and voce.get("base64"):
                            percorsi.append(self._salva_b64_temp(str(voce["base64"]), str(voce.get("nome") or "foto.jpg")))
                    prod = allega_foto_a_prodotto(id_p, percorsi)
                    self._json({"prodotto": prod, "classifica": ottieni_classifica_prodotti()})
                finally:
                    for p in percorsi:
                        p.unlink(missing_ok=True)
                return

            if rotta == "/api/prodotti/importa-lista":
                lista_img = dati.get("immagini") or []
                percorsi = []
                try:
                    percorsi = [
                        self._salva_b64_temp(str(v["base64"]), str(v.get("nome") or "lista.jpg"))
                        for v in lista_img[:4]
                        if isinstance(v, dict) and v.get("base64")
                    ]
                    estratti = importa_lista_classifica_da_screenshot(percorsi)
                    self._json({"estratti": len(estratti), "classifica": ottieni_classifica_prodotti()})
                finally:
                    for p in percorsi:
                        p.unlink(missing_ok=True)
                return

            if rotta == "/api/prodotti/cerca-mercato":
                quanti = min(max(int(dati.get("quanti") or 4), 1), 6)
                ris = cerca_opportunita_mercato_italia(quanti=quanti, aggiungi_al_catalogo=True)
                self._json({**ris, "classifica": ottieni_classifica_prodotti()})
                return

            if rotta == "/api/prodotti/cambia-foto":
                agg = cambia_foto_riferimento(str(dati.get("id_prodotto") or ""), int(dati.get("indice") or 0))
                self._json({"prodotto": agg})
                return

            if rotta == "/api/prodotti/elimina":
                ok = elimina_prodotto(str(dati.get("id_prodotto") or ""))
                self._json({"eliminato": ok, "classifica": ottieni_classifica_prodotti()})
                return

            if rotta == "/api/studio/genera":
                id_p = str(dati.get("id_prodotto") or "").strip()
                piano = genera_piano_studio(
                    id_prodotto=id_p,
                    id_avatar_forzato=str(dati.get("id_avatar") or ""),
                    angolo_utente=str(dati.get("angolo_utente") or ""),
                )
                self._json({"prodotto": ottieni_prodotto(id_p), "piano": piano})
                return

            if rotta == "/api/studio/aggiorna-testi":
                id_p = str(dati.get("id_prodotto") or "").strip()
                piano = aggiorna_testi_piano(
                    id_prodotto=id_p,
                    titolo_post_it=dati.get("titolo_post_it"),
                    caption_pronta_it=dati.get("caption_pronta_it"),
                    hashtag_italia=dati.get("hashtag_italia"),
                )
                self._json({"prodotto": ottieni_prodotto(id_p), "piano": piano})
                return

            if rotta == "/api/studio/salva-slide":
                id_p = str(dati.get("id_prodotto") or "").strip()
                immagini_b64 = dati.get("slide_base64") or []
                percorsi = salva_slide_pronte_1080x1920(id_p, immagini_b64)
                self._json({"salvate": len(percorsi), "percorsi": percorsi, "prodotto": ottieni_prodotto(id_p)})
                return

            if rotta == "/api/studio/carica-video":
                id_p = str(dati.get("id_prodotto") or "").strip()
                b64_v = str(dati.get("video_base64") or "").strip()
                if not b64_v:
                    self._json({"errore": "Nessun file video ricevuto."}, HTTPStatus.BAD_REQUEST)
                    return
                percorso_v = salva_video_prodotto(id_p, b64_v, str(dati.get("nome_file") or "video.mp4"))
                self._json({"video_salvato": percorso_v, "prodotto": ottieni_prodotto(id_p)})
                return

            if rotta == "/api/consegna/bozze-tiktok":
                id_p = str(dati.get("id_prodotto") or "").strip()
                tipo = str(dati.get("tipo_contenuto") or "AUTO")
                auto_music = bool(dati.get("auto_add_music", False))
                esito = invia_diretto_in_bozze_tiktok(id_p, tipo_contenuto=tipo, auto_add_music=auto_music)
                self._json(esito)
                return

            if rotta == "/api/avatar/progetta":
                id_p = str(dati.get("id_prodotto") or "")
                prod = ottieni_prodotto(id_p) if id_p else None
                progetto = progetta_avatar_su_misura(
                    nome_prodotto=(prod or {}).get("nome_prodotto") or str(dati.get("nome_prodotto") or ""),
                    categoria=(prod or {}).get("categoria") or str(dati.get("categoria") or "Accessori & Casa"),
                    indicazione_utente=str(dati.get("indicazione_utente") or ""),
                )
                self._json({"progetto": progetto})
                return

            if rotta == "/api/avatar/aggiungi-foto":
                b64 = str(dati.get("base64") or "").strip()
                if not b64:
                    self._json({"errore": "Carica la foto dell'avatar."}, HTTPStatus.BAD_REQUEST)
                    return
                tmp = self._salva_b64_temp(b64, str(dati.get("nome_file") or "avatar.jpg"))
                try:
                    nuovo = aggiungi_avatar_da_foto(
                        percorso_foto=tmp,
                        nome=str(dati.get("nome") or ""),
                        note_stile=str(dati.get("note_stile") or ""),
                    )
                    self._json({"avatar_creato": nuovo, "avatar": carica_libreria_avatar()})
                finally:
                    tmp.unlink(missing_ok=True)
                return

            if rotta == "/api/avatar/elimina":
                ok = elimina_avatar(str(dati.get("id_avatar") or ""))
                self._json({"eliminato": ok, "avatar": carica_libreria_avatar()})
                return

            if rotta == "/api/consegna/telegram":
                esito = invia_pacchetto_su_iphone(str(dati.get("id_prodotto") or ""))
                self._json(esito)
                return

            if rotta == "/api/risultati/importa":
                b64 = str(dati.get("base64") or "").strip()
                if not b64:
                    self._json({"errore": "Carica lo screenshot delle statistiche."}, HTTPStatus.BAD_REQUEST)
                    return
                tmp = self._salva_b64_temp(b64, "statistiche.jpg")
                try:
                    voce = importa_screenshot_statistiche(tmp, id_prodotto=str(dati.get("id_prodotto") or ""))
                    self._json({"risultato": voce, "classifica": ottieni_classifica_prodotti()})
                finally:
                    tmp.unlink(missing_ok=True)
                return

            if rotta == "/api/connettori/salva":
                stato = aggiorna_chiavi_connettori(dati.get("chiavi") or {})
                self._json({"connettori": stato})
                return

            self._json({"errore": "Operazione non trovata."}, HTTPStatus.NOT_FOUND)
        except ErroreGemini as exc:
            self._json({"errore": str(exc)}, HTTPStatus.BAD_GATEWAY)
        except Exception as exc:
            self._json({"errore": str(exc)}, HTTPStatus.INTERNAL_SERVER_ERROR)


def _apri_porta(porta_base: int = 8080) -> Tuple[int, ServerRiusabile]:
    for delta in range(10):
        try:
            srv = ServerRiusabile(("127.0.0.1", porta_base + delta), GestorePannello)
            return porta_base + delta, srv
        except OSError:
            continue
    srv = ServerRiusabile(("127.0.0.1", 0), GestorePannello)
    return srv.server_address[1], srv


def avvia_pannello(porta: int = 8080) -> None:
    assicura_cartelle()
    pulisci_file_temporanei()
    pulisci_residui_orfani()
    porta_attiva, srv = _apri_porta(porta)
    print("===============================================================")
    print(f"  TIKTOK SHOP STUDIO ATTIVO: http://127.0.0.1:{porta_attiva}")
    print("  Apri questo indirizzo su Safari o Chrome.")
    print("  (Premi CTRL+C per chiudere)")
    print("===============================================================", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nStudio chiuso.")
    finally:
        srv.server_close()
