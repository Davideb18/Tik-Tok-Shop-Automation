"""Consegna Rapida su iPhone (Slide 1080x1920 + Telegram), Lettura Statistiche e Connettori API Futuri.

1. Salva le slide 1080x1920 già impaginate col testo dal Canvas della Dashboard.
2. Invia slide JPEG + caption direttamente sull'iPhone via Bot Telegram gratuito (zero AirDrop).
3. Legge screenshot delle statistiche di TikTok Studio per imparare quali prodotti convertono.
4. Predispone i connettori API per `fal.ai` (Kling 3.0) e `Postiz` (Bozze ufficiali TikTok) per quando
   l'utente passerà dalla modalità 0 EUR alla modalità full-API.
"""

from __future__ import annotations

import base64
from datetime import datetime
import json
import os
from pathlib import Path
import re
from typing import Any, Dict, List
import urllib.request
import uuid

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

    corpo = b"".join(parti)
    url = f"https://api.telegram.org/bot{token}/sendPhoto"
    req = urllib.request.Request(
        url,
        data=corpo,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20, context=contesto_ssl()) as resp:
        ris = json.loads(resp.read().decode("utf-8"))
    return bool(ris.get("ok"))


def invia_pacchetto_su_iphone(id_prodotto: str) -> Dict[str, Any]:
    """Invia caption, testi e tutte le slide 1080x1920 pronte direttamente su Telegram (iPhone)."""
    config.ricarica()
    if not config.ha_telegram:
        return {
            "inviato": False,
            "errore": "Collega prima il tuo Bot Telegram gratuito nella sezione 'Collegamenti Rapidi' qui sotto (richiede 1 minuto).",
        }

    prod = ottieni_prodotto(id_prodotto)
    if not prod or not prod.get("piano_creativo"):
        return {"inviato": False, "errore": "Genera prima il contenuto per questo prodotto nel Passo 2."}

    piano = prod["piano_creativo"]
    caption_finale = f"{piano['caption_pronta_it']}\n{' '.join(piano['hashtag_italia'])}"
    testo_msg = (
        f"PRONTO DA PUBBLICARE — {prod['nome_prodotto']}\n\n"
        f"DESCRIZIONE DA COPIARE SU TIKTOK:\n{caption_finale}\n\n"
        f"SCRITTE VIDEO 10s:\n- 0-4s: {piano['video_10_secondi']['testo_0_4s']}\n- 5-10s: {piano['video_10_secondi']['testo_5_10s']}\n\n"
        "Ricorda in app: scegli musica in trend + collega Carrello Arancione + attiva 'Contenuto generato dall'AI'."
    )

    url_msg = f"https://api.telegram.org/bot{config.telegram_bot_token}/sendMessage"
    req = urllib.request.Request(
        url_msg,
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
            if p.exists():
                if _invia_foto_multipart_telegram(
                    config.telegram_bot_token,
                    config.telegram_chat_id,
                    p,
                    didascalia=f"Slide {idx} — {prod['nome_prodotto'][:40]}",
                ):
                    foto_inviate += 1
        return {"inviato": ok_msg, "foto_inviate": foto_inviate}
    except Exception as exc:
        return {"inviato": False, "errore": str(exc)}


def importa_screenshot_statistiche(percorso_screenshot: Path, id_prodotto: str = "") -> Dict[str, Any]:
    """Legge uno screenshot di TikTok Studio Analytics e aggiorna la memoria delle conversioni reali."""
    img = Path(percorso_screenshot)
    if not img.exists():
        raise FileNotFoundError("Screenshot statistiche non trovato.")

    prompt = """Analizza questo screenshot delle statistiche di TikTok Studio / TikTok Shop Creator.
Leggi SOLO i numeri realmente visibili (se un dato non è presente metti null).
Restituisci JSON con chiavi esatte:
{
  "visualizzazioni": intero o null,
  "like": intero o null,
  "salvataggi": intero o null,
  "click_prodotto": intero o null,
  "ordini_venduti": intero o null,
  "incasso_eur": numero decimale o null,
  "quota_italia_pct": numero o null,
  "diagnosi_chiara_it": "2 frasi semplici su cosa sta funzionando o dove si bloccano gli utenti",
  "prossima_mossa_consigliata_it": "1 azione concreta da applicare ai prossimi video/caroselli",
  "regola_da_ricordare": "1 riga sintetica da salvare in memoria per migliorare i prossimi prompt"
}"""
    ris, meta = chiama_gemini_json(prompt, percorsi_immagini=[img], temperatura=0.15, timeout_sec=35)
    voce_risultato = {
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
            storico_p = prod.get("risultati_tiktok") or []
            storico_p.insert(0, voce_risultato)
            aggiorna_prodotto(id_prodotto, {"risultati_tiktok": storico_p[:20]})

    regola = str(ris.get("regola_da_ricordare") or "").strip()
    if regola:
        lezioni = carica_lezioni_conversione()
        lezioni.append({"data": voce_risultato["registrato_il"], "regola": regola})
        _scrivi_json_atomico(FILE_LEZIONI, lezioni[-30:])

    return voce_risultato


def stato_connettori() -> Dict[str, Any]:
    """Restituisce lo stato attuale dei collegamenti opzionali (0 EUR oggi + Kling/Postiz futuri)."""
    env = carica_env()
    return {
        "gemini_attivo": bool(env.get("GEMINI_API_KEY", "").strip()),
        "telegram_attivo": bool(env.get("TELEGRAM_BOT_TOKEN", "").strip() and env.get("TELEGRAM_CHAT_ID", "").strip()),
        "fal_kling_attivo": bool(env.get("FAL_API_KEY", "").strip()),
        "postiz_bozze_attivo": bool(env.get("POSTIZ_API_KEY", "").strip()),
        "postiz_url": env.get("POSTIZ_URL", "https://api.postiz.com/public/v1").strip(),
    }


def aggiorna_chiavi_connettori(nuove_chiavi: Dict[str, str]) -> Dict[str, Any]:
    """Salva in modo sicuro nel file .env le chiavi opzionali inserite dalla Dashboard (Telegram / fal.ai / Postiz)."""
    chiavi_ammesse = {"TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID", "FAL_API_KEY", "POSTIZ_API_KEY", "POSTIZ_URL"}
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
