"""Configurazione centrale, calendario stagionale automatico e client REST Gemini.

Zero dipendenze esterne: usa esclusivamente la libreria standard di Python 3.9+,
evitando crash da .venv mancanti o pacchetti pesanti e garantendo avvio < 50ms.
"""

from __future__ import annotations

import base64
import json
import logging
import mimetypes
import os
import re
import ssl
import time
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional

logger = logging.getLogger("sistema_tiktok_shop")

RADICE_PROGETTO = Path(__file__).resolve().parent.parent
FILE_ENV = RADICE_PROGETTO / ".env"
CARTELLA_MEMORIA = RADICE_PROGETTO / "memoria"
CARTELLA_PACCHETTI = RADICE_PROGETTO / "pacchetti_giornalieri"
CARTELLA_IMMAGINI_RITAGLIATE = CARTELLA_PACCHETTI / "immagini"
CARTELLA_UPLOAD_TEMP = CARTELLA_PACCHETTI / "upload_screenshot"

FILE_AVATAR = CARTELLA_MEMORIA / "avatar_ufficiale.json"
FILE_STORICO = CARTELLA_MEMORIA / "storico_prodotti.json"


def assicura_cartelle() -> None:
    """Crea tutte le cartelle necessarie al funzionamento del sistema."""
    for cartella in (
        CARTELLA_MEMORIA,
        CARTELLA_PACCHETTI,
        CARTELLA_IMMAGINI_RITAGLIATE,
        CARTELLA_UPLOAD_TEMP,
    ):
        cartella.mkdir(parents=True, exist_ok=True)


def carica_variabili_env(percorso_env: Path = FILE_ENV) -> Dict[str, str]:
    """Legge il file .env senza richiedere python-dotenv."""
    valori: Dict[str, str] = {}
    if percorso_env.exists():
        for riga in percorso_env.read_text(encoding="utf-8", errors="replace").splitlines():
            pulita = riga.strip()
            if not pulita or pulita.startswith("#") or "=" not in pulita:
                continue
            chiave, valore = pulita.split("=", 1)
            chiave = chiave.strip()
            valore = valore.strip()
            if len(valore) >= 2 and valore[0] == valore[-1] and valore[0] in ("'", '"'):
                valore = valore[1:-1]
            valori[chiave] = valore
    # Le variabili d'ambiente esplicite hanno priorità sul file .env
    for k, v in os.environ.items():
        if k in valori or k.startswith(("GEMINI_", "MODEL_", "TELEGRAM_", "PORTA_")):
            valori[k] = v
    return valori


class ImpostazioniSistema:
    """Parametri operativi caricati dinamicamente e profilo audience bloccato."""

    def __init__(self) -> None:
        assicura_cartelle()
        env = carica_variabili_env()
        self.gemini_api_key: str = env.get("GEMINI_API_KEY", "").strip()
        self.modello_testo_preferito: str = env.get("MODEL_TEXT_FAST", "gemini-2.5-flash").strip()
        self.modello_visione_preferito: str = env.get("MODEL_MULTIMODAL", "gemini-2.5-flash").strip()
        self.telegram_bot_token: str = env.get("TELEGRAM_BOT_TOKEN", "").strip()
        self.telegram_chat_id: str = env.get("TELEGRAM_CHAT_ID", "").strip()
        self.porta_pannello: int = int(env.get("PORTA_PANNELLO", "8080"))

        # Parametri economici reali per il mercato impulso TikTok Shop Italia
        self.prezzo_min_impulso_eur: float = 10.0
        self.prezzo_max_impulso_eur: float = 28.5
        self.commissione_min_sana_eur: float = 1.80
        self.commissione_min_pct: float = 12.0

        # Cache in memoria dei modelli attivi scoperti sull'account Google AI Studio
        self._modelli_disponibili_cache: Optional[List[str]] = None
        self._rete_offline_fino_a: float = 0.0

    @property
    def ha_chiave_gemini(self) -> bool:
        return bool(self.gemini_api_key)

    @property
    def ha_telegram(self) -> bool:
        return bool(self.telegram_bot_token and self.telegram_chat_id)


impostazioni = ImpostazioniSistema()


def calcola_contesto_stagionale(data_rif: Optional[date] = None) -> Dict[str, Any]:
    """Restituisce fase commerciale, urgenza spedizioni e angolo copy in base alla data."""
    oggi = data_rif or date.today()
    mese, giorno = oggi.month, oggi.day

    if mese == 12 and giorno <= 16:
        return {
            "codice_fase": "NATALE_CONSEGNA_RAPIDA",
            "etichetta": "Regali di Natale (Finestra Consegna Garantita)",
            "data_iso": oggi.isoformat(),
            "limite_consegna_consigliato": "entro il 22-23 dicembre",
            "angolo_copy": (
                "Regalo furbo di Natale per amica, sorella o auto-regalo sotto budget "
                "che arriva in tempo prima del 25 dicembre."
            ),
            "avviso_spedizione": (
                "Verifica sulla scheda TikTok Shop che la data 'Consegna entro' sia <= 23 dicembre; "
                "se supera il 24 dicembre usa subito l'angolo Capodanno / Auto-regalo."
            ),
            "archetipo_consigliato": "REGALO_FURBO_SOTTO_BUDGET",
        }

    if mese == 12 and giorno >= 17:
        return {
            "codice_fase": "CAPODANNO_E_FESTE",
            "etichetta": "Glam Vigilia, Capodanno & Auto-Regalo Feste",
            "data_iso": oggi.isoformat(),
            "limite_consegna_consigliato": "entro il 29-30 dicembre (NON promettere consegna entro Natale)",
            "angolo_copy": (
                "Trucco luminoso, piega veloce e glow per le cene delle feste e Capodanno, "
                "oppure auto-regalo beauty di fine anno."
            ),
            "avviso_spedizione": (
                "Dal 17 dicembre NON promettere mai arrivo entro il 25 dicembre per evitare commenti negativi "
                "e resi: punta su Capodanno, feste e auto-regalo."
            ),
            "archetipo_consigliato": "GLAM_FESTE_E_CAPODANNO",
        }

    if mese in (1, 2):
        return {
            "codice_fase": "WINTER_GLOW_INVERNO",
            "etichetta": "Winter Glow & Riparazione Freddo Invernale",
            "data_iso": oggi.isoformat(),
            "limite_consegna_consigliato": "spedizione standard 5-9 giorni",
            "angolo_copy": (
                "Idratazione profonda contro pelle spenta dal freddo, effetto glow sano in pieno inverno "
                "(perfetto ponte con il pubblico skincare/abbronzatura)."
            ),
            "avviso_spedizione": "Nessun vincolo festivo: punta su costanza routine e risparmio rispetto alla profumeria.",
            "archetipo_consigliato": "PROBLEMA_INVERNALE_SOLUZIONE",
        }

    return {
        "codice_fase": "BEAUTY_CLEAN_GIRL_ITALIA",
        "etichetta": "Beauty & Self-Care Quotidiano Italia",
        "data_iso": oggi.isoformat(),
        "limite_consegna_consigliato": "spedizione standard 5-9 giorni",
        "angolo_copy": "Scoperta beauty clean-girl accessibile sotto i 25€ per donne 18-34.",
        "avviso_spedizione": "Controlla valutazione venditore >= 4.5 stelle.",
        "archetipo_consigliato": "CONFRONTO_PROFUMERIA_VS_SHOP",
    }


def _contesto_ssl() -> ssl.SSLContext:
    """Carica il bundle CA nativo di macOS (/etc/ssl/cert.pem) evitando CERTIFICATE_VERIFY_FAILED su Xcode Python."""
    ca_macos = Path("/etc/ssl/cert.pem")
    if ca_macos.exists():
        return ssl.create_default_context(cafile=str(ca_macos))
    return ssl.create_default_context()


def scopri_modelli_flash_attivi(timeout_sec: int = 8) -> List[str]:
    """Interroga una sola volta Google AI Studio per trovare i modelli Flash realmente attivi sulla chiave."""
    if impostazioni._modelli_disponibili_cache is not None:
        return impostazioni._modelli_disponibili_cache

    candidati_default = [
        impostazioni.modello_visione_preferito,
        impostazioni.modello_testo_preferito,
        "gemini-2.5-flash",
        "gemini-2.0-flash",
        "gemini-2.5-flash-lite",
    ]
    ordinati_unici: List[str] = []
    for m in candidati_default:
        if m and m not in ordinati_unici:
            ordinati_unici.append(m)

    if not impostazioni.ha_chiave_gemini:
        impostazioni._modelli_disponibili_cache = ordinati_unici
        return ordinati_unici

    url = f"https://generativelanguage.googleapis.com/v1beta/models?key={impostazioni.gemini_api_key}"
    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=timeout_sec, context=_contesto_ssl()) as resp:
            dati = json.loads(resp.read().decode("utf-8"))
        trovati_api: List[str] = []
        for voce in dati.get("models", []):
            metodi = voce.get("supportedGenerationMethods") or []
            nome = (voce.get("name") or "").replace("models/", "")
            if "generateContent" not in metodi:
                continue
            if any(escl in nome for escl in ("tts", "image", "embedding", "veo", "aqa", "audio")):
                continue
            if "gemini" in nome:
                trovati_api.append(nome)

        if trovati_api:
            # Mantieni prima i preferiti configurati se esistono davvero sull'account, poi i flash più recenti
            verificati = [m for m in ordinati_unici if m in trovati_api]
            flash_extra = sorted(
                [m for m in trovati_api if "flash" in m and m not in verificati],
                reverse=True,
            )
            altri = [m for m in trovati_api if m not in verificati and m not in flash_extra]
            impostazioni._modelli_disponibili_cache = (verificati + flash_extra + altri)[:5]
            return impostazioni._modelli_disponibili_cache
    except Exception as exc:
        logger.debug("Discovery modelli saltata (%s), uso lista fallback.", exc)

    impostazioni._modelli_disponibili_cache = ordinati_unici
    return ordinati_unici


def _estrai_json_pulito(testo: str) -> Dict[str, Any]:
    """Estrae in modo robusto un oggetto JSON anche se avvolto in blocchi markdown."""
    pulito = (testo or "").strip()
    if pulito.startswith("```"):
        pulito = re.sub(r"^```(?:json)?\s*", "", pulito, flags=re.IGNORECASE)
        pulito = re.sub(r"\s*```$", "", pulito)
    inizio = pulito.find("{")
    fine = pulito.rfind("}")
    if inizio != -1 and fine != -1 and fine > inizio:
        pulito = pulito[inizio : fine + 1]
    return json.loads(pulito)


def chiama_gemini_json(
    prompt: str,
    istruzione_sistema: Optional[str] = None,
    percorsi_immagini: Optional[List[Path]] = None,
    temperatura: float = 0.3,
    timeout_sec: int = 20,
) -> Optional[Dict[str, Any]]:
    """Chiama Gemini via HTTPS REST (testo o visione multimodale) restituendo un dizionario JSON.

    Gestisce automaticamente fallback tra modelli in caso di 404/429/503 e timeout rigorosi
    così l'interfaccia non resta mai bloccata. Restituisce None se offline o senza chiave.
    """
    if not impostazioni.ha_chiave_gemini:
        return None
    if time.monotonic() < impostazioni._rete_offline_fino_a:
        return None

    parti_utente: List[Dict[str, Any]] = []
    for percorso in percorsi_immagini or []:
        p = Path(percorso)
        if not p.exists():
            continue
        mime, _ = mimetypes.guess_type(str(p))
        mime = mime or "image/jpeg"
        b64 = base64.b64encode(p.read_bytes()).decode("ascii")
        parti_utente.append({"inline_data": {"mime_type": mime, "data": b64}})

    parti_utente.append({"text": prompt})

    modelli = scopri_modelli_flash_attivi()
    for modello in modelli[:3]:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{modello}:generateContent?key={impostazioni.gemini_api_key}"
        )
        corpo: Dict[str, Any] = {
            "contents": [{"role": "user", "parts": parti_utente}],
            "generationConfig": {
                "temperature": temperatura,
                "responseMimeType": "application/json",
            },
        }
        if istruzione_sistema:
            corpo["systemInstruction"] = {"parts": [{"text": istruzione_sistema}]}

        dati_bytes = json.dumps(corpo).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=dati_bytes,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout_sec, context=_contesto_ssl()) as resp:
                risposta = json.loads(resp.read().decode("utf-8"))
            candidati = risposta.get("candidates") or []
            if not candidati:
                continue
            parti = (candidati[0].get("content") or {}).get("parts") or []
            testo = "".join(p.get("text", "") for p in parti if "text" in p)
            if testo:
                return _estrai_json_pulito(testo)
        except urllib.error.HTTPError as http_err:
            logger.warning("Gemini modello '%s' HTTP %s: passo al fallback.", modello, http_err.code)
            continue
        except urllib.error.URLError as net_err:
            # Connessione di rete assente o bloccata: evita 15 tentativi inutili e usa subito il motore locale
            impostazioni._rete_offline_fino_a = time.monotonic() + 20.0
            logger.info("Rete Gemini non raggiungibile (%s): uso fallback locale istantaneo.", net_err.reason)
            break
        except Exception as exc:
            logger.warning("Gemini chiamata fallita su '%s' (%s): passo al fallback.", modello, exc)
            continue

    return None
