"""Client REST diretto per Google Gemini API (zero dipendenze, timeout 60s, zero dati finti).

Correzioni applicate:
- Carica il bundle CA di macOS (/etc/ssl/cert.pem) per evitare errori SSL su Python di sistema.
- Timeout 60s (evita 'The read operation timed out' sui modelli Flash/Multimodal).
- Usa MODEL_TEXT_FAST (es. gemini-3.5-flash-lite) per testo veloce e MODEL_MULTIMODAL per visione.
- Supporta ricerca live via Google Search Grounding per trend reali con fonti vere.
- In caso di errore (chiave, quota, rete, timeout) solleva ErroreGemini chiaro: mai dati mock.
"""

from __future__ import annotations

import base64
from datetime import date
import json
import mimetypes
import os
from pathlib import Path
import re
import ssl
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

RADICE_PROGETTO = Path(__file__).resolve().parent.parent.parent
CARTELLA_SHOP = RADICE_PROGETTO / "01_tiktok_shop"
CARTELLA_DATI = CARTELLA_SHOP / "dati"
CARTELLA_PACCHETTI = CARTELLA_SHOP / "pacchetti_pronti"
CARTELLA_UPLOAD_TEMP = CARTELLA_PACCHETTI / "upload_temp"
CARTELLA_COMUNE = RADICE_PROGETTO / "03_comune"

FILE_ENV = RADICE_PROGETTO / ".env"
FILE_PROFILO_ACCOUNT = CARTELLA_COMUNE / "profilo_account_tiktok.json"


class ErroreGemini(RuntimeError):
    """Errore esplicito e leggibile restituito quando Gemini non è raggiungibile o rifiuta la richiesta."""


def assicura_cartelle() -> None:
    for cartella in (CARTELLA_DATI, CARTELLA_PACCHETTI, CARTELLA_UPLOAD_TEMP, CARTELLA_COMUNE):
        cartella.mkdir(parents=True, exist_ok=True)


def pulisci_file_temporanei() -> int:
    """Elimina file temporanei scaduti in upload_temp/ e vecchie cartelle vuote."""
    rimossi = 0
    if CARTELLA_UPLOAD_TEMP.exists():
        for f in CARTELLA_UPLOAD_TEMP.iterdir():
            if f.is_file():
                try:
                    f.unlink()
                    rimossi += 1
                except Exception:
                    pass
    vecchia_immagini = CARTELLA_PACCHETTI / "immagini"
    if vecchia_immagini.exists() and not any(vecchia_immagini.iterdir()):
        try:
            vecchia_immagini.rmdir()
        except Exception:
            pass
    return rimossi


def carica_env(percorso: Path = FILE_ENV) -> Dict[str, str]:
    valori: Dict[str, str] = {}
    if percorso.exists():
        for riga in percorso.read_text(encoding="utf-8", errors="replace").splitlines():
            s = riga.strip()
            if not s or s.startswith("#") or "=" not in s:
                continue
            k, v = s.split("=", 1)
            k, v = k.strip(), v.strip()
            if len(v) >= 2 and v[0] == v[-1] and v[0] in ("'", '"'):
                v = v[1:-1]
            valori[k] = v
    for k, v in os.environ.items():
        if k in valori or k.startswith(("GEMINI_", "MODEL_", "TELEGRAM_", "PORTA_", "ZERNIO_", "POSTIZ_", "TIKTOK_", "FAL_")):
            valori[k] = v
    return valori


class Configurazione:
    def __init__(self) -> None:
        assicura_cartelle()
        self.ricarica()
        self._modelli_account_cache: Optional[List[str]] = None
        self._grounding_non_disponibile: bool = False

    def ricarica(self) -> None:
        env = carica_env()
        self.gemini_api_key: str = env.get("GEMINI_API_KEY", "").strip()
        self.modello_veloce: str = env.get("MODEL_TEXT_FAST", "gemini-2.5-flash").strip()
        self.modello_visione: str = env.get("MODEL_MULTIMODAL", "gemini-2.5-flash").strip()
        self.telegram_bot_token: str = env.get("TELEGRAM_BOT_TOKEN", "").strip()
        self.telegram_chat_id: str = env.get("TELEGRAM_CHAT_ID", "").strip()
        self.porta_pannello: int = int(env.get("PORTA_PANNELLO", "8080"))

    @property
    def ha_gemini(self) -> bool:
        return bool(self.gemini_api_key)

    @property
    def ha_telegram(self) -> bool:
        return bool(self.telegram_bot_token and self.telegram_chat_id)


config = Configurazione()


def contesto_ssl() -> ssl.SSLContext:
    """Usa il bundle CA di sistema macOS per validazione TLS completa senza errori su Python Xcode."""
    ca_macos = Path("/etc/ssl/cert.pem")
    if ca_macos.exists():
        return ssl.create_default_context(cafile=str(ca_macos))
    return ssl.create_default_context()


def fase_calendario(data_rif: Optional[date] = None) -> Dict[str, str]:
    """Calcola la fase commerciale reale dalla data corrente (Natale -> Capodanno -> Inverno)."""
    oggi = data_rif or date.today()
    m, g = oggi.month, oggi.day
    if m == 12 and g <= 16:
        return {
            "codice": "NATALE_CONSEGNA_RAPIDA",
            "titolo": "Regali di Natale (solo se arriva prima del 24 dicembre)",
            "data_iso": oggi.isoformat(),
            "istruzione": (
                "Controlla la data 'Consegna entro' sullo screenshot: usa angolo regalo di Natale SOLO se arriva "
                "entro il 23 dicembre; se arriva dopo il 24 dicembre usa angolo Capodanno / auto-regalo."
            ),
        }
    if m == 12 and g >= 17:
        return {
            "codice": "CAPODANNO_E_FESTE",
            "titolo": "Capodanno, Feste & Auto-regalo (non promettere consegna per Natale)",
            "data_iso": oggi.isoformat(),
            "istruzione": (
                "Non promettere consegna entro il 25 dicembre. Punta su look/glow per cene delle feste, "
                "Capodanno e auto-regalo di fine anno."
            ),
        }
    if m in (1, 2):
        return {
            "codice": "INVERNO_GLOW",
            "titolo": "Inverno & Routine Skincare/Capelli anti-freddo",
            "data_iso": oggi.isoformat(),
            "istruzione": "Punta su pelle secca dal freddo, idratazione, effetto glow invernale e reset routine.",
        }
    return {
        "codice": "BEAUTY_QUOTIDIANO",
        "titolo": "Beauty & Self-Care Italia (donne 18-34)",
        "data_iso": oggi.isoformat(),
        "istruzione": "Punta su scoperte beauty pratiche e accessibili per donne italiane 18-34.",
    }


def _estrai_json_da_testo(testo: str) -> Dict[str, Any]:
    pulito = (testo or "").strip()
    if pulito.startswith("```"):
        pulito = re.sub(r"^```(?:json)?\s*", "", pulito, flags=re.IGNORECASE)
        pulito = re.sub(r"\s*```$", "", pulito)
    inizio = pulito.find("{")
    fine = pulito.rfind("}")
    if inizio != -1 and fine != -1 and fine > inizio:
        pulito = pulito[inizio : fine + 1]
    return json.loads(pulito)


def scopri_modelli_account(timeout_sec: int = 12) -> List[str]:
    """Interroga /v1beta/models una sola volta per conoscere i modelli realmente attivi sulla chiave."""
    if config._modelli_account_cache is not None:
        return config._modelli_account_cache
    if not config.ha_gemini:
        return []

    url = f"https://generativelanguage.googleapis.com/v1beta/models?key={config.gemini_api_key}"
    try:
        req = urllib.request.Request(url, method="GET")
        with urllib.request.urlopen(req, timeout=timeout_sec, context=contesto_ssl()) as resp:
            dati = json.loads(resp.read().decode("utf-8"))
        attivi: List[str] = []
        for voce in dati.get("models", []):
            if "generateContent" not in (voce.get("supportedGenerationMethods") or []):
                continue
            nome = (voce.get("name") or "").replace("models/", "")
            if not nome.startswith("gemini"):
                continue
            if any(
                x in nome
                for x in ("tts", "image", "embedding", "veo", "aqa", "audio", "omni", "robotics", "computer-use", "deep-research")
            ):
                continue
            attivi.append(nome)
        config._modelli_account_cache = attivi
        return attivi
    except Exception:
        return []


def _lista_modelli_ordinata(per_visione: bool = False, qualita_alta: bool = False) -> List[str]:
    if qualita_alta:
        # Per copywriting italiano, hook virali e prompt video UGC usa modelli completi (Flash/Pro), NON flash-lite!
        preferiti = [
            "gemini-3-flash-preview",
            "gemini-2.5-flash",
            "gemini-flash-latest",
            "gemini-3.1-pro-preview",
            "gemini-2.5-pro",
            "gemini-pro-latest",
            config.modello_veloce,
            "gemini-2.5-flash-lite",
        ]
    else:
        # Per estrazione rapida numeri/prezzi da screenshot: priorità ai Flash-Lite / Flash più rapidi
        preferiti = [
            config.modello_veloce,
            "gemini-2.5-flash-lite",
            "gemini-flash-lite-latest",
            "gemini-2.5-flash",
            "gemini-flash-latest",
            "gemini-3-flash-preview",
            "gemini-2.0-flash",
            config.modello_visione,
            "gemini-2.5-pro",
            "gemini-pro-latest",
        ]
    attivi_account = scopri_modelli_account()
    ordinati: List[str] = []

    if attivi_account:
        for m in preferiti:
            if m and m in attivi_account and m not in ordinati:
                ordinati.append(m)
        for m in sorted(attivi_account, reverse=True):
            if qualita_alta and "lite" in m:
                continue
            if ("flash" in m or "pro" in m) and m not in ordinati:
                ordinati.append(m)
        for m in sorted(attivi_account, reverse=True):
            if "flash" in m and m not in ordinati:
                ordinati.append(m)
    else:
        for m in preferiti:
            if m and m not in ordinati:
                ordinati.append(m)

    return ordinati[:8]


def _leggi_immagine_leggera_b64(path: Path) -> Tuple[str, str]:
    """Comprime una copia temporanea a max 1024px JPEG (~70KB) via macOS sips per velocizzare Gemini Vision ed evitare timeout."""
    tmp_path: Optional[Path] = None
    try:
        fd, tmp_name = tempfile.mkstemp(prefix="vis_", suffix=".jpg")
        os.close(fd)
        tmp_path = Path(tmp_name)
        ris = subprocess.run(
            ["/usr/bin/sips", "-Z", "1024", "-s", "format", "jpeg", "-s", "formatOptions", "82", str(path), "--out", str(tmp_path)],
            capture_output=True,
            timeout=5,
            check=False,
        )
        if ris.returncode == 0 and tmp_path.exists() and tmp_path.stat().st_size > 1000:
            return "image/jpeg", base64.b64encode(tmp_path.read_bytes()).decode("ascii")
    except Exception:
        pass
    finally:
        if tmp_path and tmp_path.exists():
            try:
                tmp_path.unlink()
            except Exception:
                pass
    mime, _ = mimetypes.guess_type(str(path))
    return mime or "image/jpeg", base64.b64encode(path.read_bytes()).decode("ascii")


def chiama_gemini_json(
    prompt: str,
    percorsi_immagini: Optional[List[Path]] = None,
    temperatura: float = 0.25,
    timeout_sec: int = 35,
    usa_ricerca_google: bool = False,
    qualita_alta: bool = False,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Chiama Gemini e restituisce `(dati_json, metadati_chiamata)`.

    Solleva sempre `ErroreGemini` se la chiave manca, la rete è assente, i modelli vanno in timeout
    o la risposta non è valida: non inventa mai dati finti.
    """
    if not config.ha_gemini:
        raise ErroreGemini(
            "GEMINI_API_KEY mancante nel file .env. Apri il file .env nella cartella principale e inserisci la tua chiave."
        )

    parti: List[Dict[str, Any]] = []
    ha_immagini = False
    for p in percorsi_immagini or []:
        path = Path(p)
        if not path.exists():
            raise ErroreGemini(f"File immagine non trovato: {path}")
        mime, b64 = _leggi_immagine_leggera_b64(path)
        parti.append({"inline_data": {"mime_type": mime, "data": b64}})
        ha_immagini = True
    parti.append({"text": prompt})

    modelli = _lista_modelli_ordinata(per_visione=ha_immagini, qualita_alta=qualita_alta)
    if not modelli:
        raise ErroreGemini("Nessun modello Gemini disponibile trovato per la tua chiave API.")

    if usa_ricerca_google and config._grounding_non_disponibile:
        usa_ricerca_google = False

    errori: List[str] = []
    for idx_m, modello in enumerate(modelli):
        max_tentativi = 2 if idx_m < 2 else 1
        for tentativo in range(max_tentativi):
            t0 = time.perf_counter()
            url = (
                f"https://generativelanguage.googleapis.com/v1beta/models/"
                f"{modello}:generateContent?key={config.gemini_api_key}"
            )
            gen_cfg: Dict[str, Any] = {"temperature": temperatura}
            if not usa_ricerca_google:
                gen_cfg["responseMimeType"] = "application/json"

            corpo: Dict[str, Any] = {
                "contents": [{"role": "user", "parts": parti}],
                "generationConfig": gen_cfg,
            }
            if usa_ricerca_google:
                corpo["tools"] = [{"google_search": {}}]

            req = urllib.request.Request(
                url,
                data=json.dumps(corpo).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            try:
                with urllib.request.urlopen(req, timeout=timeout_sec, context=contesto_ssl()) as resp:
                    risposta = json.loads(resp.read().decode("utf-8"))

                durata = round(time.perf_counter() - t0, 2)
                candidati = risposta.get("candidates") or []
                if not candidati:
                    errori.append(f"{modello}: risposta vuota")
                    break

                parti_out = (candidati[0].get("content") or {}).get("parts") or []
                testo = "".join(x.get("text", "") for x in parti_out if "text" in x)
                if not testo.strip():
                    errori.append(f"{modello}: nessun testo restituito")
                    break

                fonti_web: List[Dict[str, str]] = []
                gm = candidati[0].get("groundingMetadata") or {}
                for chunk in gm.get("groundingChunks") or []:
                    web = chunk.get("web") or {}
                    if web.get("uri"):
                        fonti_web.append(
                            {"titolo": str(web.get("title") or web["uri"]), "url": str(web["uri"])}
                        )

                dati_json = _estrai_json_da_testo(testo)
                meta = {"modello_usato": modello, "durata_sec": durata, "fonti_web": fonti_web}
                return dati_json, meta

            except urllib.error.HTTPError as e:
                dettaglio = ""
                try:
                    dettaglio = e.read().decode("utf-8", errors="ignore")[:160]
                except Exception:
                    pass
                if e.code in (401, 403):
                    raise ErroreGemini(
                        f"Chiave GEMINI_API_KEY rifiutata (HTTP {e.code}). Controlla la chiave nel file .env. Dettaglio: {dettaglio}"
                    )
                # Su Google AI Studio Free Tier il tool google_search ha quota 0 (HTTP 429/400/404):
                # disattivalo subito al primo rifiuto senza bruciare chiamate sugli altri modelli!
                if usa_ricerca_google and e.code in (400, 404, 429):
                    config._grounding_non_disponibile = True
                    return chiama_gemini_json(
                        prompt=prompt,
                        percorsi_immagini=percorsi_immagini,
                        temperatura=temperatura,
                        timeout_sec=timeout_sec,
                        usa_ricerca_google=False,
                        qualita_alta=qualita_alta,
                    )
                if e.code in (429, 503) and tentativo + 1 < max_tentativi:
                    time.sleep(1.8)
                    continue
                errori.append(f"{modello} -> HTTP {e.code}")
                break
            except urllib.error.URLError as e:
                motivo = str(e.reason)
                if "timed out" in motivo.lower():
                    errori.append(f"{modello} -> timeout {timeout_sec}s")
                    break
                raise ErroreGemini(
                    f"Impossibile contattare Google Gemini (rete assente o bloccata): {motivo}"
                )
            except TimeoutError:
                errori.append(f"{modello} -> timeout {timeout_sec}s")
                break
            except json.JSONDecodeError as e:
                errori.append(f"{modello} -> JSON non valido ({e})")
                break
            except Exception as e:
                errori.append(f"{modello} -> {e}")
                break

    raise ErroreGemini("Tutti i modelli Gemini provati hanno fallito: " + " | ".join(errori))


def verifica_connessione_gemini() -> Dict[str, Any]:
    """Diagnostica rapida in 1 chiamata reale per verificare chiave, modello attivo e velocità."""
    if not config.ha_gemini:
        return {
            "ok": False,
            "errore": "GEMINI_API_KEY vuota nel file .env.",
            "modelli_account": [],
        }
    modelli = scopri_modelli_account(timeout_sec=10)
    try:
        dati, meta = chiama_gemini_json(
            'Rispondi solo con questo JSON esatto: {"ok": true}',
            temperatura=0.0,
            timeout_sec=30,
        )
        return {
            "ok": bool(dati.get("ok")),
            "modello_attivo": meta["modello_usato"],
            "latenza_sec": meta["durata_sec"],
            "modelli_account": modelli[:8],
        }
    except ErroreGemini as exc:
        return {
            "ok": False,
            "errore": str(exc),
            "modelli_account": modelli[:8],
        }
