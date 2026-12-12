"""Invio notifiche e pacchetti giornalieri su Telegram (iPhone + Mac) senza librerie esterne."""

from __future__ import annotations

import json
import logging
import urllib.request
from typing import Any, Dict, List

from sistema_tiktok_shop.configurazione import _contesto_ssl, impostazioni

logger = logging.getLogger("sistema_tiktok_shop")


def formatta_riassunto_telegram(pacchetto: Dict[str, Any]) -> str:
    """Crea un messaggio compatto pronto per il copia-incolla da Telegram su iPhone."""
    val = pacchetto["valutazione"]
    vid = pacchetto["video_breve_flow"]
    query_shop = val.get("query_marketplace_tiktok") or val["nome_prodotto"][:30]
    righe: List[str] = [
        f"TIKTOK SHOP ITALIA — {val['nome_prodotto']}",
        f"Esito: {val['esito']} | {val['prezzo_eur']:.2f} EUR (Guadagno ~{val['commissione_eur']:.2f} EUR)",
        f"Cerca nel Marketplace: {query_shop}",
        f"Archetipo: {pacchetto['archetipo']}",
        "",
        "TESTI CAROSELLO 5 SLIDE:",
    ]
    for sl in pacchetto["carosello_5_slide"]:
        righe.append(f"{sl['numero']}. {sl['testo_nativo_tiktok']}")
    righe.extend(
        [
            "",
            "PROMPT VIDEO FLOW (10s):",
            vid["passo_2_prompt_veo_flow"],
            "",
            "CAPTION PRONTA:",
            f"{pacchetto['caption_seo_italiana']}\n{' '.join(pacchetto['hashtag_italia'])}",
            "",
            f"Musica: {pacchetto['audio_trend_consigliato']}",
        ]
    )
    testo = "\n".join(righe)
    return testo[:3950]


def invia_pacchetto_telegram(pacchetto: Dict[str, Any], timeout_sec: int = 10) -> Dict[str, Any]:
    """Invia il pacchetto pronto al bot Telegram configurato in .env."""
    if not impostazioni.ha_telegram:
        return {
            "inviato": False,
            "motivo": "TELEGRAM_BOT_TOKEN o TELEGRAM_CHAT_ID vuoti in .env (opzionale).",
        }

    url = f"https://api.telegram.org/bot{impostazioni.telegram_bot_token}/sendMessage"
    payload = {
        "chat_id": impostazioni.telegram_chat_id,
        "text": formatta_riassunto_telegram(pacchetto),
        "disable_web_page_preview": True,
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_sec, context=_contesto_ssl()) as resp:
            dati = json.loads(resp.read().decode("utf-8"))
        return {"inviato": bool(dati.get("ok")), "risposta": dati}
    except Exception as exc:
        logger.warning("Invio Telegram non riuscito: %s", exc)
        return {"inviato": False, "motivo": str(exc)}
