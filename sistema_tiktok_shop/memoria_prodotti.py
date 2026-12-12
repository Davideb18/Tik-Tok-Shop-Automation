"""Gestione atomica della memoria profilo: Avatar fisso, storico prodotti e rotazione archetipi.

Impedisce di proporre due volte lo stesso prodotto o ripetere lo stesso angolo creativo
in due campagne consecutive.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from sistema_tiktok_shop.configurazione import (
    CARTELLA_MEMORIA,
    FILE_AVATAR,
    FILE_STORICO,
    assicura_cartelle,
    calcola_contesto_stagionale,
)

ARCHETIPI_DISPONIBILI: List[str] = [
    "REGALO_FURBO_SOTTO_BUDGET",
    "PROBLEMA_INVERNALE_SOLUZIONE",
    "CONFRONTO_PROFUMERIA_VS_SHOP",
    "ROUTINE_SERALE_CLEAN_GIRL",
    "GLAM_FESTE_E_CAPODANNO",
]

AVATAR_PREDEFINITO: Dict[str, Any] = {
    "id_avatar": "sofia_milano_24",
    "nome": "Sofia (Creator Beauty Italiana 24 anni)",
    "descrizione_inglese_bloccata": (
        "a naturally gorgeous 24-year-old Italian beauty creator with long glossy dark brunette hair "
        "in soft blowout waves, warm hazel-green almond eyes, sculpted natural cheekbones, full lips "
        "with clear hydrating gloss, radiant Mediterranean skin with authentic natural texture, wearing "
        "an off-the-shoulder cream ribbed knit sweater and small gold hoop earrings"
    ),
    "ambiente_inglese_bloccato": (
        "a warm stylish lived-in Italian apartment bedroom with natural side window daylight "
        "and soft out-of-focus warm December fairy lights in the background"
    ),
    "camera_inglese_bloccata": (
        "captured vertically in 9:16 on an iPhone 16 Pro 24mm main camera at eye level, "
        "authentic handheld smartphone framing with subtle natural sensor grain"
    ),
}


def _scrivi_json_atomico(percorso: Path, dati: Dict[str, Any]) -> None:
    """Salva JSON in modo atomico (nessuna corruzione se il processo viene interrotto)."""
    assicura_cartelle()
    percorso.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(percorso.parent), prefix=".tmp_", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fp:
            json.dump(dati, fp, indent=2, ensure_ascii=False)
        os.replace(tmp_name, percorso)
    except Exception:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)
        raise


def carica_avatar() -> Dict[str, Any]:
    """Restituisce il profilo dell'Avatar Italiano fisso."""
    assicura_cartelle()
    if FILE_AVATAR.exists():
        try:
            dati = json.loads(FILE_AVATAR.read_text(encoding="utf-8"))
            if isinstance(dati, dict) and dati.get("descrizione_inglese_bloccata"):
                return dati
        except Exception:
            pass
    _scrivi_json_atomico(FILE_AVATAR, AVATAR_PREDEFINITO)
    return dict(AVATAR_PREDEFINITO)


def carica_storico() -> Dict[str, Any]:
    """Carica lo storico dei prodotti valutati e degli hook generati."""
    assicura_cartelle()
    stato_base: Dict[str, Any] = {
        "versione": 1,
        "ultimo_archetipo_usato": "",
        "prodotti_valutati": [],
        "hook_generati": [],
    }
    if not FILE_STORICO.exists():
        _scrivi_json_atomico(FILE_STORICO, stato_base)
        return stato_base
    try:
        letto = json.loads(FILE_STORICO.read_text(encoding="utf-8"))
        if isinstance(letto, dict):
            for k, v in stato_base.items():
                letto.setdefault(k, v)
            return letto
    except Exception:
        pass
    return stato_base


def normalizza_nome_prodotto(nome: str) -> str:
    """Riduce un titolo prodotto a token alfanumerici confrontabili."""
    testo = re.sub(r"[^a-z0-9àèéìòù]+", " ", (nome or "").lower()).strip()
    stop = {"di", "da", "per", "con", "in", "il", "la", "un", "una", "set", "kit", "pezzi", "black", "friday"}
    token = [t for t in testo.split() if len(t) > 2 and t not in stop]
    return " ".join(token[:7])


def prodotto_gia_usato(nome_prodotto: str) -> bool:
    """Controlla se un prodotto identico o quasi identico è già stato generato di recente."""
    firma_nuova = set(normalizza_nome_prodotto(nome_prodotto).split())
    if not firma_nuova:
        return False

    storico = carica_storico()
    for voce in storico.get("prodotti_valutati", []):
        if voce.get("esito") == "SCARTATO":
            continue
        firma_vecchia = set(normalizza_nome_prodotto(voce.get("nome_prodotto", "")).split())
        if not firma_vecchia:
            continue
        intersezione = len(firma_nuova & firma_vecchia)
        unione = max(len(firma_nuova | firma_vecchia), 1)
        if intersezione / unione >= 0.6:
            return True
    return False


def scegli_prossimo_archetipo(
    preferito: Optional[str] = None,
    data_rif: Optional[date] = None,
) -> str:
    """Seleziona un archetipo fresco evitando di ripetere l'ultimo usato."""
    if preferito and preferito in ARCHETIPI_DISPONIBILI:
        return preferito

    storico = carica_storico()
    ultimo = storico.get("ultimo_archetipo_usato", "")
    contesto = calcola_contesto_stagionale(data_rif)
    consigliato = contesto.get("archetipo_consigliato", "PROBLEMA_INVERNALE_SOLUZIONE")

    if consigliato != ultimo and consigliato in ARCHETIPI_DISPONIBILI:
        return consigliato

    if ultimo in ARCHETIPI_DISPONIBILI:
        idx = (ARCHETIPI_DISPONIBILI.index(ultimo) + 1) % len(ARCHETIPI_DISPONIBILI)
        return ARCHETIPI_DISPONIBILI[idx]

    return ARCHETIPI_DISPONIBILI[0]


def registra_pacchetto_in_memoria(
    nome_prodotto: str,
    prezzo_eur: float,
    commissione_eur: float,
    esito: str,
    archetipo: str,
    hook_principale: str,
    percorso_file_md: Optional[str] = None,
) -> None:
    """Registra prodotto, archetipo e hook nello storico persistente."""
    storico = carica_storico()
    storico["ultimo_archetipo_usato"] = archetipo
    storico["prodotti_valutati"].append(
        {
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "nome_prodotto": nome_prodotto,
            "prezzo_eur": round(float(prezzo_eur), 2),
            "commissione_eur": round(float(commissione_eur), 2),
            "esito": esito,
            "archetipo": archetipo,
            "percorso_pacchetto": percorso_file_md or "",
        }
    )
    if hook_principale:
        storico["hook_generati"].append(hook_principale.strip())
    # Mantieni gli ultimi 200 record per leggerezza
    storico["prodotti_valutati"] = storico["prodotti_valutati"][-200:]
    storico["hook_generati"] = storico["hook_generati"][-200:]
    _scrivi_json_atomico(FILE_STORICO, storico)
