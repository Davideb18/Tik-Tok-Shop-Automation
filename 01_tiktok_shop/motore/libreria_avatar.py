"""Libreria Multi-Avatar & Motore di Casting Automatico Prodotto <-> Stile Visivo.

Decide per ogni prodotto se:
1. Usare 'POV Mani & Casa Vera' (nessun volto: converte di più sul 70% degli oggetti/accessori);
2. Usare uno degli Avatar reali salvati dall'utente in libreria (se compatibile per età/nicchia/stile);
3. Proporre la creazione guidata di un nuovo Avatar studiato sul target italiano di quel prodotto.
"""

from __future__ import annotations

from datetime import datetime
import json
import os
from pathlib import Path
import shutil
import tempfile
from typing import Any, Dict, List, Optional
import uuid

from .gemini_api import CARTELLA_DATI, ErroreGemini, assicura_cartelle, chiama_gemini_json

FILE_LIBRERIA_AVATAR = CARTELLA_DATI / "libreria_avatar.json"
CARTELLA_FOTO_AVATAR = CARTELLA_DATI / "avatar"

STILE_POV_PREDEFINITO: Dict[str, Any] = {
    "id_avatar": "pov_mani_casa",
    "tipo": "SENZA_VOLTO_POV",
    "nome": "Solo Mani & Casa Vera (Senza Volto)",
    "fascia_eta": "Universale 18-45",
    "categorie_ideali": ["Accessori & Cozy", "Casa & Scrivania", "Beauty Tools", "Moda & Borse", "Makeup"],
    "spiegazione_it": (
        "Inquadratura in prima persona da vero iPhone: mani curate e oggetto appoggiato su scrivania, letto o specchio "
        "di una vera casa italiana. Massima naturalezza, zero effetto volto artificiale."
    ),
    "descrizione_visiva_en": (
        "first-person POV handheld iPhone framing showing only natural feminine hands with clean short neutral manicure "
        "interacting gently with the item inside a warm lived-in Italian home interior with natural side window daylight"
    ),
    "percorso_foto": "",
}


def _assicura_storage_avatar() -> None:
    assicura_cartelle()
    CARTELLA_FOTO_AVATAR.mkdir(parents=True, exist_ok=True)


def _scrivi_json_atomico(percorso: Path, dati: Any) -> None:
    _assicura_storage_avatar()
    fd, tmp = tempfile.mkstemp(dir=str(percorso.parent), prefix=".tmp_", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fp:
            json.dump(dati, fp, indent=2, ensure_ascii=False)
        os.replace(tmp, percorso)
    except Exception:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def carica_libreria_avatar() -> List[Dict[str, Any]]:
    """Restituisce sempre l'opzione POV Mani seguita da tutti gli Avatar salvati dall'utente."""
    _assicura_storage_avatar()
    salvati: List[Dict[str, Any]] = []
    if FILE_LIBRERIA_AVATAR.exists():
        try:
            d = json.loads(FILE_LIBRERIA_AVATAR.read_text(encoding="utf-8"))
            if isinstance(d, list):
                salvati = d
        except Exception:
            pass
    return [dict(STILE_POV_PREDEFINITO), *salvati]


def ottieni_avatar(id_avatar: str) -> Optional[Dict[str, Any]]:
    for av in carica_libreria_avatar():
        if av.get("id_avatar") == id_avatar:
            return av
    return None


def aggiungi_avatar_da_foto(
    percorso_foto: Path,
    nome: str = "",
    note_stile: str = "",
) -> Dict[str, Any]:
    """Analizza la foto reale caricata dall'utente e la salva nella Libreria Multi-Avatar."""
    _assicura_storage_avatar()
    src = Path(percorso_foto)
    if not src.exists():
        raise FileNotFoundError(f"Immagine avatar non trovata: {src}")

    id_av = "av_" + uuid.uuid4().hex[:8]
    est = src.suffix.lower() if src.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp") else ".jpg"
    dest = CARTELLA_FOTO_AVATAR / f"{id_av}{est}"
    shutil.copy2(src, dest)

    try:
        prompt = f"""Analizza questa foto avatar caricata dall'utente per video e foto TikTok Shop Italia.
Note utente: "{note_stile or 'nessuna'}".
Descrivi SOLO ciò che vedi realmente nella foto (nessun tratto inventato).
Restituisci JSON con chiavi esatte:
{{
  "nome_ruolo_suggerito": "es. 'Ragazza Universitaria Cozy (22 anni)' se l'utente non ha dato un nome",
  "fascia_eta": "es. '20-25 anni'",
  "genere": "Donna | Uomo",
  "categorie_ideali": ["lista di 2-4 categorie prodotto adatte a questa persona, es. Beauty Tools, Accessori & Cozy, Moda & Borse, Casa & Scrivania"],
  "spiegazione_it": "1 frase chiara in italiano su quali prodotti questa persona vende meglio",
  "descrizione_visiva_en": "30-45 words precise objective English description of this exact person's hair, face, skin tone, outfit, and vibe to keep consistency alongside the attached reference photo"
}}"""
        ris, meta = chiama_gemini_json(prompt, percorsi_immagini=[dest], temperatura=0.15, timeout_sec=35)
        desc_en = str(ris.get("descrizione_visiva_en") or "").strip()
        if not desc_en:
            raise ErroreGemini("Impossibile estrarre la descrizione visiva dalla foto avatar.")
    except Exception:
        dest.unlink(missing_ok=True)
        raise

    nuovo = {
        "id_avatar": id_av,
        "creato_il": datetime.now().isoformat(timespec="seconds"),
        "tipo": "PERSONA_REALE_UTENTE",
        "nome": (nome or str(ris.get("nome_ruolo_suggerito") or "Avatar Personale")).strip(),
        "fascia_eta": str(ris.get("fascia_eta") or "20-30 anni"),
        "genere": str(ris.get("genere") or "Donna"),
        "categorie_ideali": [str(c) for c in (ris.get("categorie_ideali") or ["Beauty Tools", "Accessori & Cozy"])],
        "spiegazione_it": str(ris.get("spiegazione_it") or "Avatar salvato nella tua libreria."),
        "descrizione_visiva_en": desc_en,
        "percorso_foto": str(dest.resolve()),
        "modello_usato": meta.get("modello_usato", ""),
    }

    attuali = [a for a in carica_libreria_avatar() if a.get("id_avatar") != "pov_mani_casa"]
    attuali.insert(0, nuovo)
    _scrivi_json_atomico(FILE_LIBRERIA_AVATAR, attuali)
    return nuovo


def elimina_avatar(id_avatar: str) -> bool:
    if id_avatar == "pov_mani_casa":
        return False
    attuali = [a for a in carica_libreria_avatar() if a.get("id_avatar") != "pov_mani_casa"]
    nuovi = [a for a in attuali if a.get("id_avatar") != id_avatar]
    if len(nuovi) == len(attuali):
        return False
    for a in attuali:
        if a.get("id_avatar") == id_avatar and a.get("percorso_foto"):
            p = Path(a["percorso_foto"])
            if p.exists():
                p.unlink()
    _scrivi_json_atomico(FILE_LIBRERIA_AVATAR, nuovi)
    return True


def progetta_avatar_su_misura(
    nome_prodotto: str = "",
    categoria: str = "Beauty Tools & Accessori",
    indicazione_utente: str = "",
) -> Dict[str, Any]:
    """Progetta un nuovo Avatar calibrato sul mercato italiano e restituisce il prompt pronto per Nano Banana 3."""
    prompt = f"""Progetta un Avatar realistico e credibile per vendere su TikTok Shop Italia (pubblico profilo: 76% donne italiane 18-34 anni, più acquirenti casa/regali 25-45).
Prodotto/Nicchia di riferimento: "{nome_prodotto or categoria}" (Categoria: {categoria}).
Richiesta specifica utente: "{indicazione_utente or 'massima conversione naturale italiana'}".

Regole fondamentali:
- Niente modelle finte da copertina patinata: deve sembrare una vera creator italiana ripresa con iPhone 16 Pro in una casa italiana autentica e luminosa.
- Il prompt inglese per Nano Banana 3 deve seguire l'ordine SLCT ("Subject: ... Lighting: ... Camera: ... Technical: ...") senza parole negative.

Restituisci JSON con chiavi esatte:
{{
  "titolo_profilo": "es. 'Creator Casa & Studio Inverno (23 anni)'",
  "fascia_eta": "es. '22-26 anni'",
  "perche_converte_in_italia": "2 frasi semplici sul perché chi compra questo prodotto si fida subito di questa figura",
  "prompt_nano_banana_3": "Subject: Vertical 9:16 candid iPhone 16 Pro selfie portrait of ... Lighting: ... Camera: ... Technical: ..."
}}"""
    ris, meta = chiama_gemini_json(prompt, temperatura=0.35, timeout_sec=35)
    return {
        "titolo_profilo": str(ris.get("titolo_profilo") or "Creator Italiana Naturale"),
        "fascia_eta": str(ris.get("fascia_eta") or "23-28 anni"),
        "perche_converte_in_italia": str(ris.get("perche_converte_in_italia") or ""),
        "prompt_nano_banana_3": str(ris.get("prompt_nano_banana_3") or ""),
        "modello_usato": meta.get("modello_usato", ""),
    }


def scegli_casting_per_prodotto(prodotto: Dict[str, Any]) -> Dict[str, Any]:
    """Valuta automaticamente se usare POV Mani/Casa oppure uno degli Avatar salvati (o segnala se serve crearne uno)."""
    libreria = carica_libreria_avatar()
    avatar_umani = [a for a in libreria if a.get("id_avatar") != "pov_mani_casa"]
    nome_p = (prodotto.get("nome_prodotto") or "").lower()
    cat_p = (prodotto.get("categoria") or "").lower()

    # Categorie dove POV Mani + Oggetto da vicino converte meglio di un volto
    parole_meglio_pov = (
        "scaldamani",
        "lampada",
        "organizer",
        "scrivania",
        "tazza",
        "borraccia",
        "stampante",
        "portagioie",
        "candela",
        "cuscino",
        "coperta",
    )
    preferisce_pov = any(k in f"{nome_p} {cat_p}" for k in parole_meglio_pov)

    if preferisce_pov:
        return {
            "id_avatar_scelto": "pov_mani_casa",
            "avatar_scelto": STILE_POV_PREDEFINITO,
            "compatibilita_ok": True,
            "suggerisci_creazione_avatar": len(avatar_umani) == 0,
            "motivo_scelta": (
                "Per questo tipo di oggetto le riprese da vicino con mani e ambiente reale (senza volto) "
                "sembrano 100% autentiche e convertono più di un avatar in primo piano."
            ),
        }

    # Cerca match tra gli Avatar salvati dall'utente
    for av in avatar_umani:
        cats_av = " ".join(av.get("categorie_ideali") or []).lower()
        if any(tok in cats_av for tok in cat_p.split() if len(tok) > 3) or "beauty" in cats_av:
            return {
                "id_avatar_scelto": av["id_avatar"],
                "avatar_scelto": av,
                "compatibilita_ok": True,
                "suggerisci_creazione_avatar": False,
                "motivo_scelta": f"Selezionato '{av['nome']}' dalla tua libreria perché coerente con la categoria {prodotto.get('categoria')}.",
            }

    if avatar_umani:
        # Ci sono avatar salvati ma nessuno combacia bene con questa categoria
        return {
            "id_avatar_scelto": "pov_mani_casa",
            "avatar_scelto": STILE_POV_PREDEFINITO,
            "compatibilita_ok": False,
            "suggerisci_creazione_avatar": True,
            "motivo_scelta": (
                "Nessuno degli Avatar salvati è ideale per questo prodotto: impostato in sicurezza su 'Solo Mani & Casa', "
                "oppure premi 'Crea Avatar Adatto' per generarne uno specifico per questa nicchia."
            ),
        }

    return {
        "id_avatar_scelto": "pov_mani_casa",
        "avatar_scelto": STILE_POV_PREDEFINITO,
        "compatibilita_ok": True,
        "suggerisci_creazione_avatar": True,
        "motivo_scelta": (
            "Impostato su 'Solo Mani & Casa Vera' (ottimo per partire subito). Se per questo prodotto vuoi anche un volto "
            "ricorrente, apri la tendina opzionale in cima al Passo 2."
        ),
    }
