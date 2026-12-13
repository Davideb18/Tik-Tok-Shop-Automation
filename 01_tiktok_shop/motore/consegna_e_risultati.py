"""Consegna Diretta nelle Bozze TikTok (Postiz + API Ufficiale TikTok), Export ZIP Slide 1080x1920, Telegram e Statistiche.

1. Salva le slide 1080x1920 e crea un archivio .ZIP unico scaricabile in 1 click su Safari/Chrome.
2. Invia Caroselli Foto e Video MP4 direttamente nelle BOZZE (Inbox Drafts) dell'app TikTok:
   - tramite Postiz API (`POST /upload` + `POST /posts` con `content_posting_method: "UPLOAD"`) per Foto e Video;
   - oppure tramite Token Ufficiale TikTok (`open.tiktokapis.com/v2/post/publish/inbox/video/init/` `FILE_UPLOAD`) per Video MP4.
3. Supporta anche invio rapido su Telegram e lettura screenshot statistiche TikTok Studio.
"""

from __future__ import annotations

import base64
from datetime import datetime
import io
import json
import mimetypes
from pathlib import Path
import re
from typing import Any, Dict, List, Optional
import urllib.error
import urllib.request
import uuid
import zipfile

from .catalogo_prodotti import (
    FILE_LEZIONI,
    _scrivi_json_atomico,
    aggiorna_prodotto,
    carica_lezioni_conversione,
    ottieni_prodotto,
)
from .gemini_api import (
    CARTELLA_PACCHETTI,
    FILE_ENV,
    assicura_cartelle,
    carica_env,
    chiama_gemini_json,
    config,
    contesto_ssl,
)


def salva_slide_pronte_1080x1920(id_prodotto: str, immagini_b64: List[str]) -> List[str]:
    """Salva su disco i file JPEG 1080x1920 generati dal compositore grafico della Dashboard."""
    assicura_cartelle()
    prodotto = ottieni_prodotto(id_prodotto)
    if not prodotto:
        raise ValueError("Prodotto non trovato.")

    cartella = CARTELLA_PACCHETTI / f"slide_pronte_{id_prodotto}"
    cartella.mkdir(parents=True, exist_ok=True)
    # Pulisci vecchie slide per mantenere solo quelle effettivamente caricate ora
    for vecchio in cartella.glob("slide_*.jpg"):
        vecchio.unlink(missing_ok=True)

    percorsi: List[str] = []
    for idx, raw in enumerate(immagini_b64[:10], 1):
        dati_str = str(raw or "").strip()
        if not dati_str:
            continue
        if "," in dati_str and dati_str.startswith("data:"):
            dati_str = dati_str.split(",", 1)[1]
        dest = cartella / f"slide_{idx:02d}_1080x1920.jpg"
        dest.write_bytes(base64.b64decode(dati_str))
        percorsi.append(str(dest.resolve()))

    aggiorna_prodotto(id_prodotto, {"slide_pronte_1080x1920": percorsi})
    return percorsi


def salva_video_prodotto(id_prodotto: str, video_b64: str, nome_file: str = "video_10s.mp4") -> str:
    """Salva un file video .mp4 caricato dall'utente per inviarlo direttamente nelle Bozze di TikTok."""
    assicura_cartelle()
    prod = ottieni_prodotto(id_prodotto)
    if not prod:
        raise ValueError("Prodotto non trovato.")
    if "," in video_b64 and video_b64.startswith("data:"):
        video_b64 = video_b64.split(",", 1)[1]

    cartella = CARTELLA_PACCHETTI / f"slide_pronte_{id_prodotto}"
    cartella.mkdir(parents=True, exist_ok=True)
    est = Path(nome_file).suffix.lower()
    if est not in (".mp4", ".mov"):
        est = ".mp4"
    dest = cartella / f"video_pronto{est}"
    dest.write_bytes(base64.b64decode(video_b64))
    percorso_str = str(dest.resolve())
    aggiorna_prodotto(id_prodotto, {"video_pronto_mp4": percorso_str})
    return percorso_str


def crea_zip_slide_pronte(id_prodotto: str) -> bytes:
    """Crea in memoria un singolo file .ZIP con tutte le slide 1080x1920 + descrizione TikTok (download affidabile al 100%)."""
    prod = ottieni_prodotto(id_prodotto)
    if not prod:
        raise ValueError("Prodotto non trovato.")

    slides = [Path(p) for p in (prod.get("slide_pronte_1080x1920") or []) if Path(p).exists()]
    if not slides:
        raise ValueError("Nessuna slide salvata: carica prima le foto nel Passo 2.")

    piano = prod.get("piano_creativo") or {}
    caption = f"{piano.get('caption_pronta_it', '')}\n{' '.join(piano.get('hashtag_italia') or [])}".strip()

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for idx, sp in enumerate(slides, 1):
            zf.write(sp, arcname=f"{idx:02d}_{prod['slug']}_1080x1920.jpg")
        if prod.get("video_pronto_mp4") and Path(prod["video_pronto_mp4"]).exists():
            vp = Path(prod["video_pronto_mp4"])
            zf.write(vp, arcname=f"video_{prod['slug']}{vp.suffix}")
        zf.writestr("descrizione_tiktok.txt", caption or prod["nome_prodotto"])
    return buf.getvalue()


# ---------------------------------------------------------------------------
# Invio Diretto nelle BOZZE dell'App TikTok (Postiz API + TikTok Official API)
# ---------------------------------------------------------------------------

def _upload_file_postiz(base_url: str, api_key: str, file_path: Path) -> Dict[str, str]:
    """Carica un file media (JPG o MP4) su Postiz /upload ottenendo `{id, path}` HTTPS verificato per TikTok."""
    boundary = "----PostizUpload" + uuid.uuid4().hex[:12]
    mime, _ = mimetypes.guess_type(str(file_path))
    mime = mime or ("video/mp4" if file_path.suffix.lower() in (".mp4", ".mov") else "image/jpeg")

    corpo = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{file_path.name}"\r\n'
        f"Content-Type: {mime}\r\n\r\n"
    ).encode("utf-8") + file_path.read_bytes() + f"\r\n--{boundary}--\r\n".encode("utf-8")

    url = f"{base_url.rstrip('/')}/upload"
    req = urllib.request.Request(
        url,
        data=corpo,
        headers={
            "Authorization": api_key,
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=45, context=contesto_ssl()) as resp:
        dati = json.loads(resp.read().decode("utf-8"))
    return {"id": str(dati.get("id") or uuid.uuid4().hex[:8]), "path": str(dati["path"])}


def _trova_canale_tiktok_postiz(base_url: str, api_key: str, id_manuale: str = "") -> str:
    if id_manuale.strip():
        return id_manuale.strip()
    url = f"{base_url.rstrip('/')}/integrations"
    req = urllib.request.Request(url, headers={"Authorization": api_key}, method="GET")
    with urllib.request.urlopen(req, timeout=15, context=contesto_ssl()) as resp:
        lista = json.loads(resp.read().decode("utf-8"))
    if isinstance(lista, list):
        for can in lista:
            ident = str(can.get("identifier") or can.get("providerIdentifier") or "").lower()
            if "tiktok" in ident and can.get("id"):
                return str(can["id"])
    raise ValueError("Nessun account TikTok trovato su Postiz: collega prima il tuo profilo TikTok dentro Postiz.")


def invia_diretto_in_bozze_tiktok(id_prodotto: str, tipo_contenuto: str = "AUTO") -> Dict[str, Any]:
    """Invia le slide 1080x1920 o il video MP4 direttamente nelle BOZZE (Inbox) dell'app TikTok."""
    env = carica_env()
    postiz_key = env.get("POSTIZ_API_KEY", "").strip()
    postiz_url = env.get("POSTIZ_URL", "https://api.postiz.com/public/v1").strip()
    postiz_channel = env.get("POSTIZ_TIKTOK_ID", "").strip()
    tiktok_token = env.get("TIKTOK_ACCESS_TOKEN", "").strip()

    prod = ottieni_prodotto(id_prodotto)
    if not prod:
        return {"inviato": False, "errore": "Prodotto non trovato."}

    piano = prod.get("piano_creativo") or {}
    caption = f"{piano.get('caption_pronta_it', prod['nome_prodotto'])}\n{' '.join(piano.get('hashtag_italia') or [])}".strip()
    slides = [Path(p) for p in (prod.get("slide_pronte_1080x1920") or []) if Path(p).exists()]
    video_mp4 = Path(prod["video_pronto_mp4"]) if (prod.get("video_pronto_mp4") and Path(prod["video_pronto_mp4"]).exists()) else None

    usa_video = (tipo_contenuto == "VIDEO" or (tipo_contenuto == "AUTO" and video_mp4 is not None and not slides))

    # STRADA 1: Postiz API (supporta SIA Caroselli Foto SIA Video MP4 dritti nelle Bozze dell'app TikTok!)
    if postiz_key:
        try:
            canale_id = _trova_canale_tiktok_postiz(postiz_url, postiz_key, postiz_channel)
            files_da_caricare = [video_mp4] if (usa_video and video_mp4) else slides
            if not files_da_caricare:
                return {
                    "inviato": False,
                    "errore": "Carica prima le foto delle slide nel Passo 2 (oppure il file video MP4 qui sopra) prima di inviare alle Bozze.",
                }
            media_caricati = [_upload_file_postiz(postiz_url, postiz_key, fp) for fp in files_da_caricare if fp]
            payload = {
                "type": "now",
                "shortLink": False,
                "tags": [],
                "posts": [
                    {
                        "integration": {"id": canale_id},
                        "value": [{"content": caption[:2000], "image": media_caricati}],
                        "settings": {
                            "__type": "tiktok",
                            "title": prod["nome_prodotto"][:85],
                            "content_posting_method": "UPLOAD",  # UPLOAD = Manda direttamente in Bozze/Inbox app TikTok!
                        },
                    }
                ],
            }
            req = urllib.request.Request(
                f"{postiz_url.rstrip('/')}/posts",
                data=json.dumps(payload).encode("utf-8"),
                headers={"Authorization": postiz_key, "Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=30, context=contesto_ssl()) as resp:
                ris_p = json.loads(resp.read().decode("utf-8"))
            return {
                "inviato": True,
                "metodo": "Postiz -> Bozze App TikTok",
                "elementi_inviati": len(media_caricati),
                "dettaglio": ris_p,
            }
        except urllib.error.HTTPError as he:
            msg = he.read().decode("utf-8", errors="ignore")[:220]
            return {"inviato": False, "errore": f"Errore Postiz (HTTP {he.code}): {msg}"}
        except Exception as exc:
            return {"inviato": False, "errore": f"Errore invio Bozze tramite Postiz: {exc}"}

    # STRADA 2: Token Ufficiale TikTok Content Posting API diretto (FILE_UPLOAD gratuito per Video MP4 -> Inbox Bozze)
    if tiktok_token:
        if not video_mp4:
            return {
                "inviato": False,
                "errore": "Il Token diretto TikTok supporta l'invio locale di Video MP4 nelle Bozze (per inviare anche Caroselli Foto in Bozze usa la chiave Postiz). Carica il file MP4 qui sopra.",
            }
        try:
            dim_video = video_mp4.stat().st_size
            init_payload = {
                "source_info": {
                    "source": "FILE_UPLOAD",
                    "video_size": dim_video,
                    "chunk_size": dim_video,
                    "total_chunk_count": 1,
                }
            }
            req_init = urllib.request.Request(
                "https://open.tiktokapis.com/v2/post/publish/inbox/video/init/",
                data=json.dumps(init_payload).encode("utf-8"),
                headers={
                    "Authorization": f"Bearer {tiktok_token}",
                    "Content-Type": "application/json; charset=UTF-8",
                },
                method="POST",
            )
            with urllib.request.urlopen(req_init, timeout=20, context=contesto_ssl()) as r_init:
                dati_init = json.loads(r_init.read().decode("utf-8")).get("data") or {}

            upload_url = dati_init.get("upload_url")
            publish_id = dati_init.get("publish_id")
            if not upload_url:
                return {"inviato": False, "errore": f"Risposta TikTok senza upload_url: {dati_init}"}

            video_bytes = video_mp4.read_bytes()
            req_put = urllib.request.Request(
                upload_url,
                data=video_bytes,
                headers={
                    "Content-Type": "video/mp4",
                    "Content-Length": str(dim_video),
                    "Content-Range": f"bytes 0-{dim_video - 1}/{dim_video}",
                },
                method="PUT",
            )
            with urllib.request.urlopen(req_put, timeout=90, context=contesto_ssl()):
                pass

            return {
                "inviato": True,
                "metodo": "API Ufficiale TikTok -> Notifica Bozze in App",
                "publish_id": publish_id,
                "elementi_inviati": 1,
            }
        except urllib.error.HTTPError as he:
            msg = he.read().decode("utf-8", errors="ignore")[:220]
            return {"inviato": False, "errore": f"Errore API TikTok (HTTP {he.code}): {msg}"}
        except Exception as exc:
            return {"inviato": False, "errore": f"Errore caricamento Bozze TikTok: {exc}"}

    return {
        "inviato": False,
        "errore": "Per ricevere i post direttamente nelle Bozze dell'app TikTok inserisci qui sotto la chiave Postiz (consigliata per Foto + Video) oppure il Token TikTok.",
    }


# ---------------------------------------------------------------------------
# Telegram & Statistiche TikTok Studio
# ---------------------------------------------------------------------------

def _invia_foto_multipart_telegram(token: str, chat_id: str, percorso_foto: Path, didascalia: str = "") -> bool:
    boundary = "----TikTokStudioBoundary" + uuid.uuid4().hex[:12]
    parti: List[bytes] = []

    def _campo(nome: str, valore: str) -> None:
        parti.append(f"--{boundary}\r\n".encode("utf-8"))
        parti.append(f'Content-Disposition: form-data; name="{nome}"\r\n\r\n'.encode("utf-8"))
        parti.append(f"{valore}\r\n".encode("utf-8"))

    _campo("chat_id", chat_id)
    if didascalia:
        _campo("caption", didascalia[:950])

    parti.append(f"--{boundary}\r\n".encode("utf-8"))
    parti.append(
        f'Content-Disposition: form-data; name="photo"; filename="{percorso_foto.name}"\r\n'
        f"Content-Type: image/jpeg\r\n\r\n".encode("utf-8")
    )
    parti.append(percorso_foto.read_bytes())
    parti.append(b"\r\n")
    parti.append(f"--{boundary}--\r\n".encode("utf-8"))

    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/sendPhoto",
        data=b"".join(parti),
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20, context=contesto_ssl()) as resp:
        ris = json.loads(resp.read().decode("utf-8"))
    return bool(ris.get("ok"))


def invia_pacchetto_su_iphone(id_prodotto: str) -> Dict[str, Any]:
    config.ricarica()
    if not config.ha_telegram:
        return {"inviato": False, "errore": "Inserisci prima Token e Chat ID Telegram nel riquadro Collegamenti qui sotto."}

    prod = ottieni_prodotto(id_prodotto)
    if not prod or not prod.get("piano_creativo"):
        return {"inviato": False, "errore": "Genera prima il contenuto nel Passo 2."}

    piano = prod["piano_creativo"]
    caption_finale = f"{piano['caption_pronta_it']}\n{' '.join(piano['hashtag_italia'])}"
    testo_msg = (
        f"PRONTO DA PUBBLICARE — {prod['nome_prodotto']}\n\n"
        f"DESCRIZIONE:\n{caption_finale}\n\n"
        f"SCRITTE VIDEO 10s:\n- 0-4s: {piano['video_10_secondi']['testo_0_4s']}\n- 5-10s: {piano['video_10_secondi']['testo_5_10s']}"
    )

    req = urllib.request.Request(
        f"https://api.telegram.org/bot{config.telegram_bot_token}/sendMessage",
        data=json.dumps({"chat_id": config.telegram_chat_id, "text": testo_msg[:3900]}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    foto_inviate = 0
    try:
        with urllib.request.urlopen(req, timeout=12, context=contesto_ssl()) as resp:
            ok_msg = bool(json.loads(resp.read().decode("utf-8")).get("ok"))
        for idx, p_str in enumerate(prod.get("slide_pronte_1080x1920") or [], 1):
            p = Path(p_str)
            if p.exists() and _invia_foto_multipart_telegram(
                config.telegram_bot_token, config.telegram_chat_id, p, f"Slide {idx}"
            ):
                foto_inviate += 1
        return {"inviato": ok_msg, "foto_inviate": foto_inviate}
    except Exception as exc:
        return {"inviato": False, "errore": str(exc)}


def importa_screenshot_statistiche(percorso_screenshot: Path, id_prodotto: str = "") -> Dict[str, Any]:
    img = Path(percorso_screenshot)
    if not img.exists():
        raise FileNotFoundError("Screenshot statistiche non trovato.")

    prompt = """Analizza questo screenshot delle statistiche di TikTok Studio.
Leggi SOLO i numeri realmente visibili (se assenti metti null).
Restituisci JSON:
{
  "visualizzazioni": intero o null,
  "salvataggi": intero o null,
  "click_prodotto": intero o null,
  "ordini_venduti": intero o null,
  "incasso_eur": numero o null,
  "quota_italia_pct": numero o null,
  "diagnosi_chiara_it": "2 frasi semplici su cosa ha funzionato o dove migliorare",
  "prossima_mossa_consigliata_it": "1 consiglio pratico per il prossimo post",
  "regola_da_ricordare": "1 riga sintetica da memorizzare"
}"""
    ris, meta = chiama_gemini_json(prompt, percorsi_immagini=[img], temperatura=0.15, timeout_sec=35)
    voce = {
        "registrato_il": datetime.now().isoformat(timespec="seconds"),
        "id_prodotto": id_prodotto,
        "visualizzazioni": ris.get("visualizzazioni"),
        "salvataggi": ris.get("salvataggi"),
        "click_prodotto": ris.get("click_prodotto"),
        "ordini_venduti": ris.get("ordini_venduti"),
        "incasso_eur": ris.get("incasso_eur"),
        "quota_italia_pct": ris.get("quota_italia_pct"),
        "diagnosi_chiara_it": str(ris.get("diagnosi_chiara_it") or ""),
        "prossima_mossa_consigliata_it": str(ris.get("prossima_mossa_consigliata_it") or ""),
        "modello_usato": meta.get("modello_usato", ""),
    }
    if id_prodotto:
        prod = ottieni_prodotto(id_prodotto)
        if prod:
            st = prod.get("risultati_tiktok") or []
            st.insert(0, voce)
            aggiorna_prodotto(id_prodotto, {"risultati_tiktok": st[:20]})

    regola = str(ris.get("regola_da_ricordare") or "").strip()
    if regola:
        lezioni = carica_lezioni_conversione()
        lezioni.append({"data": voce["registrato_il"], "regola": regola})
        _scrivi_json_atomico(FILE_LEZIONI, lezioni[-30:])
    return voce


def stato_connettori() -> Dict[str, Any]:
    env = carica_env()
    return {
        "gemini_attivo": bool(env.get("GEMINI_API_KEY", "").strip()),
        "bozze_postiz_attivo": bool(env.get("POSTIZ_API_KEY", "").strip()),
        "bozze_tiktok_token_attivo": bool(env.get("TIKTOK_ACCESS_TOKEN", "").strip()),
        "telegram_attivo": bool(env.get("TELEGRAM_BOT_TOKEN", "").strip() and env.get("TELEGRAM_CHAT_ID", "").strip()),
        "fal_kling_attivo": bool(env.get("FAL_API_KEY", "").strip()),
        "postiz_url": env.get("POSTIZ_URL", "https://api.postiz.com/public/v1").strip(),
    }


def aggiorna_chiavi_connettori(nuove_chiavi: Dict[str, str]) -> Dict[str, Any]:
    chiavi_ammesse = {
        "POSTIZ_API_KEY",
        "POSTIZ_URL",
        "POSTIZ_TIKTOK_ID",
        "TIKTOK_ACCESS_TOKEN",
        "TELEGRAM_BOT_TOKEN",
        "TELEGRAM_CHAT_ID",
        "FAL_API_KEY",
    }
    righe_esistenti = FILE_ENV.read_text(encoding="utf-8").splitlines() if FILE_ENV.exists() else []
    aggiornate: set[str] = set()
    nuove_righe: List[str] = []

    for riga in righe_esistenti:
        s = riga.strip()
        if s and not s.startswith("#") and "=" in s:
            k = s.split("=", 1)[0].strip()
            if k in chiavi_ammesse and k in nuove_chiavi and nuove_chiavi[k] is not None:
                val_pulito = re.sub(r"[\r\n]", "", str(nuove_chiavi[k]).strip())
                nuove_righe.append(f"{k}={val_pulito}")
                aggiornate.add(k)
                continue
        nuove_righe.append(riga)

    for k, v in nuove_chiavi.items():
        if k in chiavi_ammesse and k not in aggiornate and v is not None and str(v).strip() != "":
            val_pulito = re.sub(r"[\r\n]", "", str(v).strip())
            nuove_righe.append(f"{k}={val_pulito}")

    FILE_ENV.write_text("\n".join(nuove_righe) + "\n", encoding="utf-8")
    config.ricarica()
    return stato_connettori()
